package com.crescendotime.tailprinttime

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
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
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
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

    /** Set when the app starts (TailPrintApp), for the Wi-Fi connection and to remember local addresses. */
    lateinit var app: Context

    private fun base(address: String) =
        if (address.isBlank() || address.startsWith("http")) address.trimEnd('/') else "http://${address.trimEnd('/')}"

    /** Where to send a request now, and the client that can get there. */
    private class Route(val base: String, val client: OkHttpClient)

    /**
     * Pure string check (no DNS lookup) for RFC1918 IPv4 or IPv6 ULA literals.
     * Tailscale addresses (100.64.0.0/10, .ts.net) and public hosts return false.
     */
    private fun isPrivateIp(base: String): Boolean {
        val raw = try {
            java.net.URI(base).host?.trim('[', ']') ?: return false
        } catch (e: Exception) {
            return false
        }
        if (':' in raw) {
            val first = raw.substringBefore(':').toIntOrNull(16) ?: return false
            return first in 0xfc00..0xfdff
        }
        val parts = raw.split('.')
        if (parts.size != 4) return false
        val a = parts[0].toIntOrNull() ?: return false
        val b = parts[1].toIntOrNull() ?: return false
        if (parts[2].toIntOrNull() == null || parts[3].toIntOrNull() == null) return false
        return a == 10 || (a == 172 && b in 16..31) || (a == 192 && b == 168)
    }

    /**
     * The usual address, or the local one while that can't be reached. With the internet down Android
     * prefers mobile data over the Wi-Fi, so local requests are tied to the Wi-Fi (or cable) network.
     */
    private fun route(client: OkHttpClient, s: Server): Route {
        val usual = base(s.url)
        val local = base(s.local)
        if (usual != local && local.isNotEmpty()) {
            if (answers(usual)) {
                if (isPrivateIp(usual)) checkLocal(client, s, usual)
                return Route(usual, client)
            }
            val there = onHomeNetwork(client)
            checkLocal(there, s, local)
            return Route(local, there)
        }
        if (!isPrivateIp(usual)) return Route(usual, client)
        if (answers(usual)) {
            checkLocal(client, s, usual)
            return Route(usual, client)
        }
        val target = local.ifEmpty { usual }
        val there = onHomeNetwork(client)
        checkLocal(there, s, target)
        return Route(target, there)
    }

    private fun answers(base: String): Boolean = try {
        val u = java.net.URI(base)
        java.net.Socket().use { it.connect(java.net.InetSocketAddress(u.host, if (u.port < 0) 80 else u.port), 4000) }
        true
    } catch (e: Exception) {
        false
    }

    @Suppress("DEPRECATION")     // allNetworks: the replacement only reports changes, we need the list now
    private fun onHomeNetwork(client: OkHttpClient): OkHttpClient {
        val cm = app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val home = cm.allNetworks.firstOrNull { n ->
            val c = cm.getNetworkCapabilities(n) ?: return@firstOrNull false
            !c.hasTransport(NetworkCapabilities.TRANSPORT_VPN) &&
                (c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || c.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
        } ?: return client
        return client.newBuilder().socketFactory(home.socketFactory).build()
    }

    private fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it.toInt() and 0xff) }

    /**
     * The local address is plain HTTP and, on another network, may belong to a stranger. So whoever is
     * there has to show it already holds our token before we send it (see devices.prove on the server).
     */
    private fun checkLocal(client: OkHttpClient, s: Server, local: String) {
        val nonce = hex(ByteArray(16).also { SecureRandom().nextBytes(it) })
        val id = hex(MessageDigest.getInstance("SHA-256").digest("tailprint-id:${s.token}".toByteArray())).take(16)
        val want = hex(Mac.getInstance("HmacSHA256").run {
            init(SecretKeySpec(s.token.toByteArray(), "HmacSHA256"))
            doFinal("tailprint-prove:$nonce".toByteArray())
        })
        val name = short(s.name)
        val req = Request.Builder().url("$local/prove?id=$id&nonce=$nonce").build()
        val (code, body) = try {
            client.newBuilder().followRedirects(false).callTimeout(10, TimeUnit.SECONDS).build()
                .newCall(req).execute().use { it.code to it.body?.string().orEmpty() }
        } catch (e: java.io.IOException) {
            throw Unreachable("Can't reach $name through Tailscale or on the local network", false)
        }
        if (code == 403) {
            throw Unreachable("$name is on this network but refuses local devices. Turn on 'home Wi-Fi' or 'Tailscale is on my router' on the server", false)
        }
        if (code == 401) throw Unreachable("Wrong token", false)
        val got = try { JSONObject(body).optString("proof") } catch (e: Exception) { "" }
        if (!MessageDigest.isEqual(got.toByteArray(), want.toByteArray())) {
            throw Unreachable("Whatever answers at ${s.local} isn't $name, so nothing was sent", false)
        }
    }

    private fun errorOf(r: Response): String {
        if (r.code == 401) return "Wrong token"
        if (r.code == 403) return "Server refused this device (use Tailscale, or turn on 'home Wi-Fi' or 'Tailscale is on my router' on the server)"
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
        val to = route(client, s)
        val req = Request.Builder().url("${to.base}$path").header("X-Token", s.token).apply(build).build()
        try {
            to.client.newCall(req).execute().use { r ->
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

    /**
     * Stays connected to the server: [beat] is called for every "still here" line, with the newest release it
     * knows. Returns or throws when the server is gone. [started] gets the call, to cancel it with.
     */
    fun events(s: Server, started: (okhttp3.Call) -> Unit, beat: (String) -> Unit) {
        val live = client.newBuilder().readTimeout(25, TimeUnit.SECONDS).build()
        val to = route(live, s)
        val call = to.client.newCall(Request.Builder().url("${to.base}/events").header("X-Token", s.token).build())
        started(call)
        call.execute().use { r ->
            if (!r.isSuccessful) throw Exception(errorOf(r))
            val source = r.body!!.source()
            while (true) {
                val line = source.readUtf8Line() ?: return
                beat(JSONObject(line).optString("latest", ""))
            }
        }
    }

    /** Lists printers. Also doubles as a connection + token test. */
    fun printers(s: Server): PrinterList {
        val to = route(quick, s)
        val req = Request.Builder().url("${to.base}/printers").header("X-Token", s.token).build()
        to.client.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw Exception(errorOf(r))
            val json = JSONObject(r.body!!.string())
            val arr = json.getJSONArray("printers")
            val local = json.optString("local")
            if (local.isNotBlank()) Prefs.setLocal(app, s, local)     // it may have changed since pairing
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
