package com.crescendo.tailprinttime

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okio.BufferedSink
import okio.source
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
    val nup: Int = 1,             // paper saver: 1, 2 or 4 pages on a sheet
    val skipBlank: Boolean = false
)

/** The server's warning when the job is queued but something needs a look, and the sheets of paper saved. */
data class Sent(val warning: String?, val saved: Int = 0)

data class PrinterList(val names: List<String>, val default: String)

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

    private fun sentOf(r: Response, s: Server, o: PrintOptions): Sent {
        val json = try { JSONObject(r.body!!.string()) } catch (e: Exception) { return Sent(null) }
        var warning = json.optString("warning").ifBlank { null }
        if ((o.nup > 1 || o.skipBlank) && !json.has("sheets_saved")) {
            warning = "${s.name} runs an older TailPrint Time, so the paper saver wasn't used. " +
                "Update it there. ${warning.orEmpty()}".trim()
        }
        return Sent(warning, json.optInt("sheets_saved", 0))
    }

    /** Lists printers. Also doubles as a connection + token test. */
    fun printers(s: Server): PrinterList {
        val req = Request.Builder().url("${base(s)}/printers").header("X-Token", s.token).build()
        quick.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw Exception(errorOf(r))
            val json = JSONObject(r.body!!.string())
            val arr = json.getJSONArray("printers")
            return PrinterList(List(arr.length()) { arr.getString(it) }, json.optString("default", ""))
        }
    }

    fun print(ctx: Context, s: Server, uri: Uri, o: PrintOptions): Sent {
        var name = "document"
        var size = -1L
        ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                val n = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (n >= 0 && !c.isNull(n)) name = c.getString(n)
                val z = c.getColumnIndex(OpenableColumns.SIZE)
                if (z >= 0 && !c.isNull(z)) size = c.getLong(z)
            }
        }
        val mime = ctx.contentResolver.getType(uri) ?: "application/octet-stream"
        // the server goes by the extension, and some apps share a file under a name without one
        val ext = extensionFor(mime)
        // (a shared "notes.md" is plain text, so it goes as notes.md.txt)
        if (ext != null && !name.endsWith(ext, ignoreCase = true) && !(mime.startsWith("image/") && name.contains('.'))) {
            name += ext
        }

        val fileBody = object : RequestBody() {
            override fun contentType() = mime.toMediaTypeOrNull()
            override fun contentLength() = size
            override fun writeTo(sink: BufferedSink) {
                ctx.contentResolver.openInputStream(uri)!!.use { sink.writeAll(it.source()) }
            }
        }
        return send(s, name, fileBody, o)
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

    /** Sends shared text that isn't a file (a selection, a note) as a .txt file. */
    fun printText(s: Server, text: String, o: PrintOptions): Sent =
        send(s, "shared-text.txt", text.toRequestBody("text/plain; charset=utf-8".toMediaTypeOrNull()), o)

    /** Sends a ready PDF file (used by the Android print service). */
    fun printFile(s: Server, file: File, name: String, o: PrintOptions): String? =
        send(s, name, file.asRequestBody("application/pdf".toMediaTypeOrNull()), o).warning

    private fun send(s: Server, name: String, body: RequestBody, o: PrintOptions): Sent {
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("printer", o.printer)
            .addFormDataPart("copies", o.copies.toString())
            .addFormDataPart("duplex", o.duplex)
            .addFormDataPart("mono", o.mono.toString())
            .addFormDataPart("paper", o.paper)
            .addFormDataPart("pages", o.pages)
            .addFormDataPart("nup", o.nup.toString())
            .addFormDataPart("skip_blank", o.skipBlank.toString())
            .addFormDataPart("file", name, body)
            .build()
        val req = Request.Builder().url("${base(s)}/print").header("X-Token", s.token).post(form).build()
        client.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw Exception(errorOf(r))
            return sentOf(r, s, o)
        }
    }
}
