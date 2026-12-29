package com.crescendotime.tailprinttime

import java.util.concurrent.ConcurrentHashMap

/**
 * One live connection per server while the app is on screen. [changed] is called when a server is found and when
 * it is lost, [latest] with the newest release a server knows of. Both on a background thread.
 */
class Watch(
    val servers: List<Server>,
    private val changed: (Server) -> Unit,
    private val latest: (String) -> Unit
) {
    @Volatile
    private var stopped = false
    private val calls = ConcurrentHashMap<String, okhttp3.Call>()
    private val threads = servers.map { s -> Thread { follow(s) }.apply { isDaemon = true; start() } }

    private fun follow(s: Server) {
        var there: Boolean? = null  // what [changed] last reported; nothing yet
        while (!stopped) {
            var up = false
            var answers = false
            var wait = 5_000L
            try {
                Api.events(s, { calls[s.url] = it; if (stopped) it.cancel() }) { version ->
                    if (!up) {
                        up = true
                        there = true
                        if (!stopped) changed(s)
                    }
                    if (version.isNotEmpty() && !stopped) latest(version)
                }
            } catch (e: java.io.IOException) {
                // off, asleep or out of reach
            } catch (e: Exception) {
                wait = 30_000L  // it answers but has no such page (an older server): just look now and then
                answers = true
                there = true
                if (!stopped) changed(s)
            }
            // lost, or not found at the first try (the screen may still say Online from just before)
            if (!answers && there != false && !stopped) {
                there = false
                changed(s)
            }
            try {
                Thread.sleep(wait)
            } catch (e: InterruptedException) {
                return
            }
        }
    }

    fun stop() {
        stopped = true
        threads.forEach { it.interrupt() }
        val open = calls.values.toList()
        Thread { open.forEach { it.cancel() } }.start()  // closing a socket is not for the UI thread
    }
}
