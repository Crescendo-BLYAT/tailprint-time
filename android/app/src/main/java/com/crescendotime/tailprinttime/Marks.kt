package com.crescendotime.tailprinttime

import android.content.Context
import android.graphics.Bitmap
import android.view.View
import android.widget.TextView
import androidx.annotation.DrawableRes
import androidx.core.content.ContextCompat
import androidx.core.graphics.drawable.toBitmap
import com.google.android.material.snackbar.Snackbar

/** Our drawn icons (docs/design, "Drawn icons") where a message used to carry an emoji. */
private const val MARK_DP = 28

private fun Context.px(dp: Int) = (dp * resources.displayMetrics.density).toInt()

/** Puts the drawing before the text; 0 takes it away again. */
fun TextView.mark(@DrawableRes icon: Int) {
    val drawing = if (icon == 0) null else ContextCompat.getDrawable(context, icon)
    drawing?.setBounds(0, 0, context.px(MARK_DP), context.px(MARK_DP))
    compoundDrawablePadding = context.px(8)
    setCompoundDrawablesRelative(drawing, null, null, null)
}

fun TextView.show(message: CharSequence, @DrawableRes icon: Int = 0) {
    mark(icon)
    text = message
}

fun showSnack(root: View, message: String, @DrawableRes icon: Int = 0, length: Int = Snackbar.LENGTH_SHORT) {
    val bar = Snackbar.make(root, message, length)
    bar.view.findViewById<TextView>(com.google.android.material.R.id.snackbar_text).apply {
        mark(icon)
        gravity = android.view.Gravity.CENTER_VERTICAL
    }
    // above the menu along the bottom of a tall window, not on top of it
    root.rootView.findViewById<View>(R.id.dock)?.takeIf { it.isShown }?.let { bar.anchorView = it }
    bar.show()
}

fun markBitmap(c: Context, @DrawableRes icon: Int): Bitmap? =
    ContextCompat.getDrawable(c, icon)?.toBitmap(c.px(48), c.px(48))
