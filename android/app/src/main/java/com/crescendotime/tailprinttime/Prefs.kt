package com.crescendotime.tailprinttime

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** [local]: "ip:port" on the local network, for when Tailscale or the internet is down ("" if unknown). */
data class Server(val name: String, val url: String, val token: String, val local: String = "")

/** Servers are a dynamic list (any number), stored as JSON. Old 2-slot installs are migrated on first read. */
object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("tailprint", Context.MODE_PRIVATE)

    fun servers(c: Context): List<Server> {
        val raw = sp(c).getString("servers_json", null)
        if (raw != null) {
            return try {
                val arr = JSONArray(raw)
                List(arr.length()) { i ->
                    val o = arr.getJSONObject(i)
                    Server(o.optString("name"), o.optString("url"), o.optString("token"), o.optString("local"))
                }.filter { it.url.isNotBlank() }
            } catch (e: Exception) {
                emptyList()
            }
        }
        val old = (0..1).map {
            Server(
                sp(c).getString("name$it", "") ?: "",
                sp(c).getString("url$it", "") ?: "",
                sp(c).getString("token$it", "") ?: ""
            )
        }.filter { it.url.isNotBlank() }
        if (old.isNotEmpty()) saveAll(c, old)
        return old
    }

    fun saveAll(c: Context, list: List<Server>) {
        val arr = JSONArray()
        list.forEach {
            arr.put(JSONObject().put("name", it.name.trim()).put("url", it.url.trim().trimEnd('/')).put("token", it.token.trim()).put("local", it.local.trim()))
        }
        sp(c).edit().putString("servers_json", arr.toString()).apply()
    }

    /** Adds [s], or replaces the server whose address is [matchUrl] (defaults to s.url). Names stay unique. */
    fun upsert(c: Context, matchUrl: String?, s: Server) {
        val list = servers(c).toMutableList()
        val key = (matchUrl ?: s.url).trim().trimEnd('/')
        val idx = list.indexOfFirst { it.url == key }
        var name = s.name.trim().ifBlank { "Server" }
        val clash = { n: String -> list.withIndex().any { (i, o) -> i != idx && o.name.equals(n, ignoreCase = true) } }
        var n = 2
        val base = name
        while (clash(name)) name = "$base ($n)".also { n++ }
        val fixed = s.copy(name = name, url = s.url.trim().trimEnd('/'), token = s.token.trim(), local = s.local.trim().trimEnd('/'))
        if (idx >= 0) list[idx] = fixed else list.add(fixed)
        saveAll(c, list)
    }

    fun remove(c: Context, url: String) = saveAll(c, servers(c).filter { it.url != url })

    /** Remembers a saved server's new local address. */
    fun setLocal(c: Context, s: Server, local: String) {
        val list = servers(c)
        if (list.none { it.url == s.url && it.token == s.token && it.local != local }) return
        saveAll(c, list.map { if (it.url == s.url && it.token == s.token) it.copy(local = local) else it })
    }

    fun sheetsSaved(c: Context) = sp(c).getInt("sheets_saved", 0)
    fun addSheetsSaved(c: Context, n: Int) = sp(c).edit().putInt("sheets_saved", sheetsSaved(c) + n).apply()
    fun savedText(n: Int) = "$n sheet${if (n == 1) "" else "s"} of paper saved"

    fun notifyReady(c: Context) = sp(c).getBoolean("notify_ready", true)
    fun setNotifyReady(c: Context, on: Boolean) = sp(c).edit().putBoolean("notify_ready", on).apply()

    /** True once, so that sharing a file asks for notifications only the first time. */
    fun firstNotifyAsk(c: Context): Boolean {
        val first = !sp(c).getBoolean("asked_notify", false)
        if (first) sp(c).edit().putBoolean("asked_notify", true).apply()
        return first
    }

    fun lastServer(c: Context) = sp(c).getInt("last", 0)
    fun setLastServer(c: Context, i: Int) = sp(c).edit().putInt("last", i).apply()
}
