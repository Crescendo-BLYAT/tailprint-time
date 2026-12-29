package com.crescendotime.tailprinttime

import android.print.PrintAttributes.MediaSize
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

class Paper(val name: String, val label: String, val width: Double, val height: Double, private val standard: MediaSize? = null) {
    fun mediaSize(): MediaSize = standard
        ?: MediaSize(name, label, (width / 25.4 * 1000).roundToInt(), (height / 25.4 * 1000).roundToInt())
}

/** The same list as the server's (app/tailprint/papers.py), the usual sizes first. */
object Papers {
    val all = listOf(
        Paper("a4", "A4", 210.0, 297.0, MediaSize.ISO_A4),
        Paper("letter", "Letter", 215.9, 279.4, MediaSize.NA_LETTER),
        Paper("legal", "Legal", 215.9, 355.6, MediaSize.NA_LEGAL),
        Paper("f4", "F4", 210.0, 330.0),
        Paper("a3", "A3", 297.0, 420.0, MediaSize.ISO_A3),
        Paper("a5", "A5", 148.0, 210.0, MediaSize.ISO_A5),
        Paper("folio", "Folio (8.5×13 in)", 215.9, 330.2),
        Paper("a6", "A6", 105.0, 148.0, MediaSize.ISO_A6),
        Paper("b4", "B4", 250.0, 353.0, MediaSize.ISO_B4),
        Paper("b5", "B5", 176.0, 250.0, MediaSize.ISO_B5),
        Paper("b6", "B6", 125.0, 176.0, MediaSize.ISO_B6),
        Paper("jis-b4", "B4 (JIS)", 257.0, 364.0, MediaSize.JIS_B4),
        Paper("jis-b5", "B5 (JIS)", 182.0, 257.0, MediaSize.JIS_B5),
        Paper("jis-b6", "B6 (JIS)", 128.0, 182.0, MediaSize.JIS_B6),
        Paper("executive", "Executive", 184.15, 266.7),
        Paper("statement", "Statement", 139.7, 215.9),
        Paper("tabloid", "Tabloid", 279.4, 431.8, MediaSize.NA_TABLOID),
        Paper("quarto", "Quarto", 215.0, 275.0),
        Paper("16k", "16K", 184.0, 260.0),
        Paper("32k", "32K", 130.0, 184.0),
        Paper("big-32k", "Big 32K", 140.0, 203.0),
        Paper("4x6", "4×6 in", 101.6, 152.4),
        Paper("5x7", "5×7 in", 127.0, 177.8),
        Paper("postcard", "Japanese postcard", 100.0, 148.0),
        Paper("env-dl", "Envelope DL", 110.0, 220.0),
        Paper("env-c4", "Envelope C4", 229.0, 324.0),
        Paper("env-c5", "Envelope C5", 162.0, 229.0),
        Paper("env-c6", "Envelope C6", 114.0, 162.0),
        Paper("env-c65", "Envelope C6/5", 114.0, 229.0),
        Paper("env-6", "Envelope #6¾", 92.08, 165.1),
        Paper("env-monarch", "Envelope Monarch", 98.43, 190.5),
        Paper("env-9", "Envelope #9", 98.43, 225.43),
        Paper("env-10", "Envelope #10", 104.78, 241.3),
        Paper("env-11", "Envelope #11", 114.3, 263.53),
        Paper("env-12", "Envelope #12", 120.65, 279.4)
    )

    /** What to send for the size picked in Android's Print dialog: its name, or else its measurements. */
    fun code(m: MediaSize?): String {
        if (m == null) return ""
        all.firstOrNull { it.mediaSize().id == m.id }?.let { return it.name }
        val w = min(m.widthMils, m.heightMils) * 0.0254
        val h = max(m.widthMils, m.heightMils) * 0.0254
        val known = all.firstOrNull { abs(it.width - w) <= 1 && abs(it.height - h) <= 1 }
        return known?.name ?: "${w.roundToInt()}x${h.roundToInt()}mm"
    }
}
