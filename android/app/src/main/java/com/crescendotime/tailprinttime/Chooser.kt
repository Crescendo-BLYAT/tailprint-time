package com.crescendotime.tailprinttime

import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat

/** A choice from a short list, opened inside the card under the row that shows it. */
class Chooser(
    private val row: View,
    private val value: TextView,
    private val chevron: ImageView,
    private val list: LinearLayout,
    private val onOpen: (Chooser) -> Unit,
    private val onPick: (Int) -> Unit = {}
) {
    private var labels: List<String> = emptyList()
    var selected = -1
        private set

    init {
        show()
        row.setOnClickListener { if (list.visibility == View.VISIBLE) close() else open() }
    }

    /** New choices; [pick] is the one shown as chosen. */
    fun set(choices: List<String>, pick: Int = 0) {
        labels = choices
        selected = if (choices.isEmpty()) -1 else pick.coerceIn(0, choices.size - 1)
        close()
        value.text = labels.getOrNull(selected) ?: "–"
    }

    fun close() {
        list.visibility = View.GONE
        show()
    }

    private fun open() {
        if (labels.isEmpty()) return
        onOpen(this)
        fill()
        list.visibility = View.VISIBLE
        show()
    }

    private fun show() {
        chevron.rotation = if (list.visibility == View.VISIBLE) 90f else 0f
    }

    private fun fill() {
        val c = list.context
        fun dp(v: Int) = (v * c.resources.displayMetrics.density).toInt()
        list.removeAllViews()
        labels.forEachIndexed { i, label ->
            if (i > 0) list.addView(View(c).apply { setBackgroundColor(ContextCompat.getColor(c, R.color.line)) },
                LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1)))
            // names are shown whole here, on as many lines as they need
            val item = TextView(c).apply {
                text = label
                textSize = 15f
                gravity = Gravity.CENTER_VERTICAL
                minHeight = dp(48)
                setPadding(0, dp(8), 0, dp(8))
                setTextColor(ContextCompat.getColor(c, if (i == selected) R.color.accent else R.color.text_primary))
                if (i == selected) {
                    setTypeface(typeface, android.graphics.Typeface.BOLD)
                    setCompoundDrawablesRelativeWithIntrinsicBounds(0, 0, R.drawable.ic_tick, 0)
                    compoundDrawablePadding = dp(8)
                }
                isSelected = i == selected
                isClickable = true
                isFocusable = true
                setOnClickListener {
                    selected = i
                    value.text = label
                    close()
                    onPick(i)
                }
            }
            list.addView(item, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT))
        }
    }
}
