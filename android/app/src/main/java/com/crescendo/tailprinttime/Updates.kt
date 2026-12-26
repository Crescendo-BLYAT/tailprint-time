package com.crescendo.tailprinttime

import android.content.Context
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Is there a newer release? GitHub is asked at most once a day, and the answer is remembered in between.
 * Nothing is downloaded: the banner only opens the Releases page.
 */
object Updates {
    const val PAGE = "https://github.com/Crescendo-BLYAT/tailprint-time/releases/latest"
    private const val API = "https://api.github.com/repos/Crescendo-BLYAT/tailprint-time/releases/latest"
    private const val DAY = 24 * 60 * 60 * 1000L

    private val client by lazy { OkHttpClient.Builder().callTimeout(10, TimeUnit.SECONDS).build() }

    private fun sp(c: Context) = c.getSharedPreferences("updates", Context.MODE_PRIVATE)

    private fun numbers(version: String): List<Int>? =
        Regex("""v?(\d+)\.(\d+)\.(\d+)""").matchEntire(version.trim())?.groupValues?.drop(1)?.map { it.toInt() }

    private fun newer(latest: String, current: String): Boolean {
        val a = numbers(latest) ?: return false
        val b = numbers(current) ?: return false
        return a.indices.firstOrNull { a[it] != b[it] }?.let { a[it] > b[it] } ?: false
    }

    /** The newer version found by the last check, or null if this one is up to date. */
    fun known(c: Context, current: String): String? =
        sp(c).getString("latest", null)?.takeIf { newer(it, current) }

    /** Like [known], asking GitHub first if the last answer is a day old. Not for the UI thread. */
    fun check(c: Context, current: String): String? {
        val now = System.currentTimeMillis()
        if (now - sp(c).getLong("checked", 0) !in 0 until DAY) {
            try {
                val req = Request.Builder().url(API).header("Accept", "application/vnd.github+json").build()
                client.newCall(req).execute().use { r ->
                    if (r.isSuccessful) {
                        val latest = JSONObject(r.body!!.string()).getString("tag_name").trim().removePrefix("v")
                        sp(c).edit().putString("latest", latest).putLong("checked", now).apply()
                    }
                }
            } catch (e: Exception) {
                // no internet: say nothing and ask again next time
            }
        }
        return known(c, current)
    }
}
