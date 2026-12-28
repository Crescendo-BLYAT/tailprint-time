package com.crescendo.tailprinttime

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.Response
import org.json.JSONObject
import java.io.File
import java.util.concurrent.TimeUnit

data class PrintOptions(
    val printer: String = "",
    val copies: Int = 1,
    val duplex: String = "",      // "", "long", "short"
    val mono: Boolean = false,
    val paper: String = "",       // "", "a4", "letter", ...
    val pages: String = "",       // e.g. "1-3,5"
    val hold: Boolean = false,    // print only once the QR on the printer is scanned
    val nup: Int = 1,             // paper saver: 1, 2 or 4 pages on a sheet
    val skipBlank: Boolean = false
)

/** What the server (or, for "waiting", this phone) says happened to a job. */
data class Reply(val status: String, val id: String, val file: String, val printer: String,
                 val warning: String?, val instructions: String?, val saved: Int = 0)

data class WaitingJob(val id: String, val file: String, val printer: String, val stage: String,
                      val instructions: String)

data class JobState(val state: String, val message: String, val printer: String)

/** No answer from the server. [maybeSent]: it may have received the request all the same. */
class Unreachable(message: String, val maybeSent: Boolean) : java.io.IOException(message)

/** The server is still working on this very job. */
class Busy(message: String) : Exception(message)

data class PrinterList(val names: List<String>, val default: String, val latest: String = "")

object Api {
    private val client = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(240, TimeUnit.SECONDS)
        .writeTimeout(240, TimeUnit.SECONDS)
        .build()

    // Listing printers is also the online check, so an unreachable server has to give up soon.
    private val quick = client.newBuilder().callTimeout(15, TimeUnit.SECONDS).build()

    private fun base(s: Server) = if (s.url.startsWith("http")) s.url else "http://${s.url}"

    private fun errorOf(r: Response): String {
        if (r.code == 401) return "Wrong token"
        if (r.code == 403) return "Server refused this device (use Tailscale)"
        val body = r.body?.string().orEmpty()
        val detail = try { JSONObject(body).optString("detail", body) } catch (e: Exception) { body }
        return detail.ifBlank { "HTTP ${r.code}" }
    }

    private fun reply(j: JSONObject) = Reply(
        j.optString("status", "sent"), j.optString("id"), j.optString("file"), j.optString("printer"),
        j.optString("warning").ifBlank { null }, j.optString("instructions").ifBlank { null }, j.optInt("sheets_saved", 0)
    )

    private fun neverSent(e: java.io.IOException) = e is java.net.ConnectException || e is java.net.UnknownHostException ||
        e is java.net.NoRouteToHostException || e.message?.contains("failed to connect", ignoreCase = true) == true

    private fun call(client: OkHttpClient, s: Server, path: String, build: Request.Builder.() -> Unit = {}): JSONObject {
        val req = Request.Builder().url("${base(s)}$path").header("X-Token", s.token).apply(build).build()
        try {
            client.newCall(req).execute().use { r ->
                if (r.code == 409) throw Busy(errorOf(r))
                if (!r.isSuccessful) throw Exception(errorOf(r))
                return JSONObject(r.body!!.string())
            }
        } catch (e: java.io.IOException) {
            throw Unreachable("Can't reach ${short(s.name)}. Is Tailscale on?", !neverSent(e))
        }
    }

    /** What the server can do beyond printing; empty for servers from before 1.4.7. */
    fun features(s: Server): Set<String> {
        val arr = call(quick, s, "/session").optJSONArray("features") ?: return emptySet()
        return (0 until arr.length()).map { arr.getString(it) }.toSet()
    }

    fun jobState(s: Server, id: String): JobState {
        val j = call(quick, s, "/jobs/$id")
        return JobState(j.optString("state"), j.optString("message"), j.optString("printer"))
    }

    fun waiting(s: Server): List<WaitingJob> {
        val arr = call(quick, s, "/waiting").getJSONArray("jobs")
        return (0 until arr.length()).map {
            val j = arr.getJSONObject(it)
            WaitingJob(j.getString("id"), j.optString("file"), j.optString("printer"), j.optString("stage"),
                j.optString("instructions"))
        }
    }

    /** -> the printer the code is for, and this device's held jobs that are now printing. */
    fun release(s: Server, code: String): Pair<String, List<Reply>> {
        val j = call(client, s, "/waiting/release") { post(okhttp3.FormBody.Builder().add("code", code).build()) }
        val arr = j.getJSONArray("jobs")
        return j.optString("printer") to (0 until arr.length()).map { reply(arr.getJSONObject(it)) }
    }

    fun flipContinue(s: Server, id: String): Reply =
        reply(call(client, s, "/waiting/$id/continue") { post(okhttp3.FormBody.Builder().build()) })

    fun cancel(s: Server, id: String) {
        call(quick, s, "/waiting/$id") { delete() }
    }

    /** Lists printers. Also doubles as a connection + token test. */
    fun printers(s: Server): PrinterList {
        val req = Request.Builder().url("${base(s)}/printers").header("X-Token", s.token).build()
        quick.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw Exception(errorOf(r))
            val json = JSONObject(r.body!!.string())
            val arr = json.getJSONArray("printers")
            return PrinterList(List(arr.length()) { arr.getString(it) }, json.optString("default", ""),
                json.optString("latest", ""))
        }
    }

    /** Copies a shared file into [dir] -> the copy, the name to print it under and its type. */
    fun take(ctx: Context, uri: Uri, dir: File): Triple<File, String, String> {
        var name = "document"
        ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                val n = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (n >= 0 && !c.isNull(n)) name = c.getString(n)
            }
        }
        val mime = ctx.contentResolver.getType(uri) ?: "application/octet-stream"
        // the server goes by the extension, and some apps share a file under a name without one
        val ext = extensionFor(mime)
        // (a shared "notes.md" is plain text, so it goes as notes.md.txt)
        if (ext != null && !name.endsWith(ext, ignoreCase = true) && !(mime.startsWith("image/") && name.contains('.'))) {
            name += ext
        }
        val copy = File.createTempFile("job-", ".tmp", dir)
        ctx.contentResolver.openInputStream(uri)!!.use { input -> copy.outputStream().use { input.copyTo(it) } }
        return Triple(copy, name, mime)
    }

    private fun extensionFor(mime: String): String? = when (mime) {
        "application/pdf" -> ".pdf"
        "image/png" -> ".png"
        "text/plain" -> ".txt"
        "application/msword" -> ".doc"
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document" -> ".docx"
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" -> ".xlsx"
        "application/vnd.openxmlformats-officedocument.presentationml.presentation" -> ".pptx"
        "application/vnd.oasis.opendocument.text" -> ".odt"
        "application/vnd.oasis.opendocument.spreadsheet" -> ".ods"
        "application/vnd.oasis.opendocument.presentation" -> ".odp"
        else -> if (mime.startsWith("image/")) ".jpg" else null
    }

    /** One upload. [jobId] lets the server recognise a repeat, so nothing prints twice. */
    fun send(s: Server, file: File, name: String, mime: String, o: PrintOptions, jobId: String): Reply {
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("printer", o.printer)
            .addFormDataPart("copies", o.copies.toString())
            .addFormDataPart("duplex", o.duplex.removePrefix("hand-"))
            .addFormDataPart("mono", o.mono.toString())
            .addFormDataPart("paper", o.paper)
            .addFormDataPart("pages", o.pages)
            .addFormDataPart("nup", o.nup.toString())
            .addFormDataPart("skip_blank", o.skipBlank.toString())
            .addFormDataPart("job_id", jobId)
            .apply {
                if (o.hold) addFormDataPart("hold", "true")
                if (o.duplex.startsWith("hand-")) addFormDataPart("by_hand", "true")
            }
            .addFormDataPart("file", name, file.asRequestBody(mime.toMediaTypeOrNull()))
            .build()
        val json = call(client, s, "/print") { post(form) }
        val r = reply(json)
        if ((o.nup > 1 || o.skipBlank) && !json.has("sheets_saved")) {
            return r.copy(warning = ("${short(s.name)} runs an older TailPrint Time, so the paper saver wasn't used. " +
                "Update it there. ${r.warning.orEmpty()}").trim())
        }
        return r
    }
}
