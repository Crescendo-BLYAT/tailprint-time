package com.tailprint

import android.content.Context

data class Server(val name: String, val url: String, val token: String)

object Prefs {
    const val SLOTS = 2
    private fun sp(c: Context) = c.getSharedPreferences("tailprint", Context.MODE_PRIVATE)

    fun server(c: Context, i: Int) = Server(
        sp(c).getString("name$i", "") ?: "",
        sp(c).getString("url$i", "") ?: "",
        sp(c).getString("token$i", "") ?: ""
    )

    /** Only the servers that actually have an address. */
    fun servers(c: Context): List<Server> = (0 until SLOTS).map { server(c, it) }.filter { it.url.isNotBlank() }

    fun save(c: Context, servers: List<Server>) {
        sp(c).edit().apply {
            servers.forEachIndexed { i, s ->
                putString("name$i", s.name.trim())
                putString("url$i", s.url.trim().trimEnd('/'))
                putString("token$i", s.token.trim())
            }
        }.apply()
    }

    fun lastServer(c: Context) = sp(c).getInt("last", 0)
    fun setLastServer(c: Context, i: Int) = sp(c).edit().putInt("last", i).apply()
}
