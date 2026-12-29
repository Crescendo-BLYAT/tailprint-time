package com.crescendotime.tailprinttime

import android.content.Context

/**
 * A name inside a sentence, at most [most] characters. Only for names (server, printer, file): never for
 * messages or addresses. The full name stays wherever it is edited or chosen.
 */
fun short(name: String, most: Int = 30): String {
    val line = name.replace(Regex("\\s+"), " ").trim()
    if (line.length <= most) return line
    var end = most - 1
    if (line[end - 1].isHighSurrogate()) end--  // never half an emoji
    return line.substring(0, end).trimEnd() + "…"
}

/** A name on its own line: all the room a phone has, at most 30 characters on a tablet or in DeX. */
fun ownLine(c: Context, name: String): String =
    if (c.resources.configuration.screenWidthDp >= 600) short(name) else name
