package com.crescendotime.tailprinttime

import android.content.Context
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** One published version: what changed, and its app if the release has one. */
class Release(
    val version: String, val date: String, val notes: String,
    val apk: String?, val size: Long, val sha256: String?
)

/**
 * Is there a newer release? GitHub is asked once a day (in the background too), plus at most once an hour when
 * the page is pulled to refresh, and the answer is remembered in between. It reads the small version file in the
 * repository, and asks GitHub's release list if that doesn't work. A version only counts once its app can be
 * downloaded.
 * A print server can also say that a newer version is out, and that is shown at once. The app itself still only
 * ever comes from GitHub.
 * The app is only downloaded when its button on the update page is tapped.
 */
object Updates {
    const val PAGE = "https://github.com/Crescendo-BLYAT/tailprint-time/releases/latest"
    private const val API = "https://api.github.com/repos/Crescendo-BLYAT/tailprint-time/releases"
    private const val VERSION_FILE = "https://raw.githubusercontent.com/Crescendo-BLYAT/tailprint-time/main/update.json"
    private const val DAY = 24 * 60 * 60 * 1000L
    private const val HOUR = 60 * 60 * 1000L

    private val client by lazy { OkHttpClient.Builder().callTimeout(10, TimeUnit.SECONDS).build() }

    private fun sp(c: Context) = c.getSharedPreferences("updates", Context.MODE_PRIVATE)

    private fun numbers(version: String): List<Int>? =
        Regex("""v?(\d+)\.(\d+)\.(\d+)""").matchEntire(version.trim())?.groupValues?.drop(1)?.map { it.toInt() }

    fun newer(latest: String, current: String): Boolean {
        val a = numbers(latest) ?: return false
        val b = numbers(current) ?: return false
        return a.indices.firstOrNull { a[it] != b[it] }?.let { a[it] > b[it] } ?: false
    }

    fun current(c: Context): String =
        try { c.packageManager.getPackageInfo(c.packageName, 0).versionName ?: "" } catch (e: Exception) { "" }

    /** The newer version GitHub or a print server has told of, or null if this one is up to date. */
    fun known(c: Context, current: String): String? =
        listOfNotNull(sp(c).getString("latest", null), sp(c).getString("served", null))
            .filter { newer(it, current) }
            .reduceOrNull { a, b -> if (newer(b, a)) b else a }

    /** A print server says [version] is out. True if that is news. */
    fun hear(c: Context, version: String, current: String): Boolean {
        if (!newer(version, known(c, current) ?: current)) return false
        sp(c).edit().putString("served", version).apply()
        return true
    }

    private fun get(url: String): String {
        val req = Request.Builder().url(url).header("Accept", "application/vnd.github+json").build()
        client.newCall(req).execute().use { r ->
            if (!r.isSuccessful) throw IOException("GitHub answered ${r.code}")
            return r.body!!.string()
        }
    }

    /** [settled] starts the hour and the day over; without it the next time asks again. */
    private fun remember(c: Context, latest: String, settled: Boolean = true) {
        val edit = sp(c).edit().putString("latest", latest)
        if (settled) edit.putLong("checked", System.currentTimeMillis())
        edit.apply()
    }

    private fun downloadable(url: String) =
        client.newCall(Request.Builder().url(url).head().build()).execute().use { it.isSuccessful }

    /**
     * The newest version there is an app for (null if that can't be told), and whether that answer is settled: it
     * isn't while the version file names a release that can't be downloaded yet. Throws without internet.
     */
    private fun latest(current: String): Pair<String?, Boolean> {
        var coming = false
        try {
            val file = JSONObject(get(VERSION_FILE))
            val version = file.getString("version")
            // the file is changed just before a release is published, so make sure the app is really there
            if (!newer(version, current)) return version to true
            coming = true
            if (downloadable(file.getString("apk"))) return version to true
        } catch (e: Exception) {
            // ask the release list instead
        }
        val found = release(JSONObject(get("$API/latest"))).takeIf { it.apk != null }?.version
        return found to (!coming || newer(found ?: "", current))
    }

    /**
     * Like [known], asking GitHub first if the last answer is a day old. With [pulled] (the person asked for a
     * refresh) it also asks if no pull has done so in the last hour; further pulls are ignored. [always] is for
     * the daily background check, which always asks. Not for the UI thread.
     */
    fun check(c: Context, current: String, pulled: Boolean = false, always: Boolean = false): String? {
        val now = System.currentTimeMillis()
        val daily = now - sp(c).getLong("checked", 0) !in 0 until DAY
        val asked = pulled && now - sp(c).getLong("pulled", 0) !in 0 until HOUR
        if (daily || asked || always) {
            try {
                val (found, settled) = latest(current)
                found?.let { remember(c, it, settled) }
                if (pulled && settled) sp(c).edit().putLong("pulled", now).apply()
            } catch (e: Exception) {
                // no internet: say nothing and ask again next time
            }
        }
        return known(c, current)
    }

    /** True the first time it is asked about [version], so each release is announced once. */
    fun firstTold(c: Context, version: String): Boolean {
        if (sp(c).getString("told", null) == version) return false
        sp(c).edit().putString("told", version).apply()
        return true
    }

    /** Every release after [current], newest first. Throws without internet. Not for the UI thread. */
    fun missed(c: Context, current: String): List<Release> {
        val all = JSONArray(get("$API?per_page=50"))
        val found = (0 until all.length()).map { all.getJSONObject(it) }
            .filter { !it.optBoolean("draft") && !it.optBoolean("prerelease") }
            .filter { newer(it.getString("tag_name"), current) }
            .map { release(it) }
            .sortedWith { a, b -> if (newer(a.version, b.version)) -1 else if (newer(b.version, a.version)) 1 else 0 }
        sp(c).edit().remove("served").apply()  // GitHub's own list settles what there is to download
        remember(c, found.firstOrNull()?.version ?: current)
        return found
    }

    private fun release(o: JSONObject): Release {
        val version = o.getString("tag_name").trim().removePrefix("v")
        val assets = o.getJSONArray("assets")
        val apk = (0 until assets.length()).map { assets.getJSONObject(it) }
            .firstOrNull { it.getString("name") == "TailPrintTime-$version.apk" }
        return Release(
            version, o.optString("published_at").take(10),
            if (o.isNull("body")) "" else o.getString("body"),
            apk?.getString("browser_download_url"), apk?.optLong("size") ?: 0,
            apk?.optString("digest")?.takeIf { it.startsWith("sha256:") }?.removePrefix("sha256:")
        )
    }
}

/**
 * The download of the new app. It lives outside the screen, so turning the phone, resizing the window
 * or leaving the page doesn't stop or restart it.
 */
object Download {
    enum class State { NONE, RUNNING, READY, FAILED }

    var state = State.NONE
        private set
    var version = ""
        private set
    var percent = 0
        private set

    /** The open update page, told on the main thread whenever something above changes. */
    var listener: (() -> Unit)? = null

    private val client by lazy { OkHttpClient.Builder().readTimeout(30, TimeUnit.SECONDS).build() }

    private fun folder(c: Context) = File(c.cacheDir, "updates")

    fun file(c: Context, version: String) = File(folder(c), "TailPrintTime-$version.apk")

    /** Removes downloaded apps, once there is nothing left to install. */
    fun tidy(c: Context) {
        if (state == State.RUNNING) return
        state = State.NONE
        folder(c).deleteRecursively()
    }

    /** What is already here for [r]: a finished download survives the app being closed. */
    fun look(c: Context, r: Release) {
        if (state == State.RUNNING) return
        val done = file(c, r.version)
        state = if (done.isFile && done.length() == r.size) State.READY else if (version == r.version && state == State.FAILED) state else State.NONE
        version = r.version
    }

    fun start(c: Context, r: Release) {
        val url = r.apk ?: return
        if (state == State.RUNNING) return
        state = State.RUNNING
        version = r.version
        percent = 0
        listener?.invoke()
        val app = c.applicationContext
        val main = android.os.Handler(android.os.Looper.getMainLooper())
        thread {
            val ok = try {
                fetch(app, url, r)
                true
            } catch (e: Exception) {
                false
            }
            main.post {
                state = if (ok) State.READY else State.FAILED
                listener?.invoke()
            }
        }
    }

    private fun fetch(app: Context, url: String, r: Release) {
        val main = android.os.Handler(android.os.Looper.getMainLooper())
        folder(app).deleteRecursively()  // older versions, and half a download from before
        folder(app).mkdirs()
        val part = File(folder(app), "download.part")
        val hash = MessageDigest.getInstance("SHA-256")
        client.newCall(Request.Builder().url(url).build()).execute().use { res ->
            if (!res.isSuccessful) throw IOException("download answered ${res.code}")
            val body = res.body!!
            val total = if (r.size > 0) r.size else body.contentLength()
            var done = 0L
            part.outputStream().use { out ->
                val buffer = ByteArray(64 * 1024)
                val input = body.byteStream()
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    out.write(buffer, 0, n)
                    hash.update(buffer, 0, n)
                    done += n
                    val now = if (total > 0) (done * 100 / total).toInt().coerceIn(0, 100) else 0
                    if (now != percent) {
                        percent = now
                        main.post { listener?.invoke() }
                    }
                }
            }
        }
        // a cut or altered file is never offered for installing
        if (r.size > 0 && part.length() != r.size) throw IOException("the download is incomplete")
        val got = hash.digest().joinToString("") { "%02x".format(it) }
        if (r.sha256 != null && !got.equals(r.sha256, ignoreCase = true)) throw IOException("the download is damaged")
        if (!part.renameTo(file(app, r.version))) throw IOException("could not save the download")
    }
}
