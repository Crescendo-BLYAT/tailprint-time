package com.crescendotime.tailprinttime

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.UUID

/** A job kept on this phone because its server couldn't be reached. */
data class Kept(
    val id: String, val url: String, val serverName: String, val name: String, val mime: String,
    val options: PrintOptions, val created: Long, val maybeSent: Boolean, val error: String
)

/**
 * Sends jobs, keeps them while the server is off, and never prints one twice: every job has an id the
 * server remembers. Called from background threads only.
 */
object Sender {
    private const val KEEP_MS = 3 * 24 * 60 * 60 * 1000L
    private val lock = Any()

    private fun box(c: Context) = File(c.filesDir, "outbox").apply { mkdirs() }

    fun send(c: Context, s: Server, file: File, name: String, mime: String, o: PrintOptions): Reply {
        val id = UUID.randomUUID().toString().replace("-", "").take(16)
        return try {
            val reply = deliver(s, file, name, mime, o, id, maybeSent = false)
            if (reply.saved > 0) Prefs.addSheetsSaved(c, reply.saved)
            if (reply.status == "sent" || reply.status == "queued") Work.follow(c, s.url, reply)
            reply
        } catch (e: Unreachable) {
            keep(c, s, file, Kept(id, s.url, s.name, name, mime, o, System.currentTimeMillis(), e.maybeSent, ""))
            Work.sendLater(c)
            Reply("waiting", id, name, o.printer,
                "${short(s.name)} can't be reached. The job is saved on this phone and goes out when it's back.", null)
        }
    }

    private fun deliver(s: Server, file: File, name: String, mime: String, o: PrintOptions, id: String,
                        maybeSent: Boolean): Reply {
        val known = Api.features(s)
        // an older server would ignore the switch and print at once
        if (o.hold && "hold" !in known) throw Exception("Update TailPrint Time on ${short(s.name)} first: it can't hold jobs yet")
        if (o.duplex.startsWith("hand-") && "flip" !in known) {
            throw Exception("Update TailPrint Time on ${short(s.name)} first: it can't print two-sided by hand yet")
        }
        if (maybeSent && "once" !in known) {
            throw Exception("The connection broke while sending. Check the printer, then send it again if it didn't print")
        }
        return Api.send(s, file, name, mime, o, id)
    }

    private fun keep(c: Context, s: Server, file: File, k: Kept) = synchronized(lock) {
        val dir = File(box(c), k.id).apply { mkdirs() }
        file.copyTo(File(dir, "file"), overwrite = true)
        write(dir, k)
    }

    private fun write(dir: File, k: Kept) {
        val o = k.options
        File(dir, "job.json").writeText(
            JSONObject().put("id", k.id).put("url", k.url).put("serverName", k.serverName).put("name", k.name)
                .put("mime", k.mime).put("created", k.created).put("maybeSent", k.maybeSent).put("error", k.error)
                .put("printer", o.printer).put("copies", o.copies).put("duplex", o.duplex).put("mono", o.mono)
                .put("paper", o.paper).put("pages", o.pages).put("hold", o.hold).put("nup", o.nup).put("skipBlank", o.skipBlank).toString()
        )
    }

    private fun read(dir: File): Kept? = try {
        val j = JSONObject(File(dir, "job.json").readText())
        Kept(
            j.getString("id"), j.getString("url"), j.optString("serverName"), j.getString("name"), j.optString("mime"),
            PrintOptions(j.optString("printer"), j.optInt("copies", 1), j.optString("duplex"), j.optBoolean("mono"),
                j.optString("paper"), j.optString("pages"), j.optBoolean("hold"),
                j.optInt("nup", 1), j.optBoolean("skipBlank")),
            j.optLong("created"), j.optBoolean("maybeSent"), j.optString("error")
        )
    } catch (e: Exception) {
        null
    }

    fun kept(c: Context): List<Kept> =
        box(c).listFiles().orEmpty().mapNotNull { read(it) }.sortedBy { it.created }

    fun drop(c: Context, id: String) = synchronized(lock) { File(box(c), File(id).name).deleteRecursively() }

    /** Tries to send what is kept. Returns true while something is still worth retrying. */
    fun flush(c: Context): Boolean = synchronized(lock) {
        var again = false
        for (k in kept(c)) {
            if (System.currentTimeMillis() - k.created > KEEP_MS) {
                drop(c, k.id)
                Notify.show(c, "Not printed", "${k.name} waited 3 days for ${k.serverName} and was removed.")
                continue
            }
            if (k.error.isNotEmpty()) continue // needs the sender: it stays in the list
            val dir = File(box(c), k.id)
            val server = Prefs.servers(c).firstOrNull { it.url == k.url }
            try {
                if (server == null) throw Exception("${short(k.serverName)} isn't in your server list any more")
                val r = deliver(server, File(dir, "file"), k.name, k.mime, k.options, k.id, k.maybeSent)
                drop(c, k.id)
                if (r.saved > 0) Prefs.addSheetsSaved(c, r.saved)
                when (r.status) {
                    "held" -> Notify.show(c, "Held on the server", "${k.name} comes out when you scan the printer's QR.")
                    "flip" -> Notify.show(c, "Turn the paper over", "${k.name}: ${r.instructions}", openWaiting = true)
                    else -> {
                        if (r.warning != null) Notify.show(c, "Check the printer", r.warning)
                        Work.follow(c, server.url, r)
                    }
                }
            } catch (e: Unreachable) {
                if (e.maybeSent && !k.maybeSent) write(dir, k.copy(maybeSent = true))
                again = true
            } catch (e: IOException) {
                again = true
            } catch (e: Busy) {
                again = true
            } catch (e: Exception) {
                write(dir, k.copy(error = e.message ?: "Couldn't send it"))
                Notify.show(c, "Not printed", "${k.name}: ${e.message}", openWaiting = true)
            }
        }
        again
    }
}
