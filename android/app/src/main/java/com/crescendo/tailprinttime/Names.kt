package com.crescendo.tailprinttime

import android.content.Context
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.TextView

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

/** A menu of names: the closed menu keeps to one line ending in "…", the open list shows them whole. */
fun names(c: Context, list: List<String>): ArrayAdapter<String> =
    object : ArrayAdapter<String>(c, android.R.layout.simple_spinner_dropdown_item, list) {
        override fun getView(position: Int, convertView: View?, parent: ViewGroup) =
            (super.getView(position, convertView, parent) as TextView).apply {
                isSingleLine = true
                ellipsize = TextUtils.TruncateAt.END
            }

        override fun getDropDownView(position: Int, convertView: View?, parent: ViewGroup) =
            (super.getDropDownView(position, convertView, parent) as TextView).apply {
                isSingleLine = false
                ellipsize = null
                // the standard row is one line high, which would cut the rest of a long name off
                val dp = resources.displayMetrics.density
                layoutParams?.height = ViewGroup.LayoutParams.WRAP_CONTENT
                minHeight = (48 * dp).toInt()
                gravity = Gravity.CENTER_VERTICAL
                setPadding(paddingLeft, (8 * dp).toInt(), paddingRight, (8 * dp).toInt())
            }
    }
