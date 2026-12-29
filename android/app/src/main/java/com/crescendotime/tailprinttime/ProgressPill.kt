package com.crescendotime.tailprinttime

import android.content.Context
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Shader
import android.graphics.Typeface
import android.util.AttributeSet
import android.util.TypedValue
import android.view.View
import android.widget.Button
import androidx.core.content.ContextCompat

/**
 * The update page's one button. While downloading it is the progress bar: a tinted pill that fills with the
 * main gradient from the left, the words in accent over the tint and white over the fill.
 */
class ProgressPill(context: Context, attrs: AttributeSet?) : View(context, attrs) {
    var label = ""
        set(value) { field = value; contentDescription = value; invalidate() }
    var share = 1f
        set(value) { field = value; invalidate() }

    private val tint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ContextCompat.getColor(context, R.color.chip_bg) }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val words = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        typeface = Typeface.DEFAULT_BOLD
        textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 17f, resources.displayMetrics)
    }
    private val accent = ContextCompat.getColor(context, R.color.accent)
    private val pill = Path()

    override fun getAccessibilityClassName(): CharSequence = Button::class.java.name

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        pill.reset()
        pill.addRoundRect(0f, 0f, w.toFloat(), h.toFloat(), h / 2f, h / 2f, Path.Direction.CW)
        fill.shader = LinearGradient(
            0f, 0f, w.toFloat(), 0f, ContextCompat.getColor(context, R.color.grad_cyan),
            ContextCompat.getColor(context, R.color.grad_blue), Shader.TileMode.CLAMP
        )
    }

    override fun onDraw(canvas: Canvas) {
        val x = width / 2f
        val y = height / 2f - (words.ascent() + words.descent()) / 2
        canvas.drawPath(pill, tint)
        words.color = accent
        canvas.drawText(label, x, y, words)
        canvas.save()
        canvas.clipPath(pill)
        canvas.clipRect(0f, 0f, width * share, height.toFloat())
        canvas.drawRect(0f, 0f, width.toFloat(), height.toFloat(), fill)
        words.color = -1  // white
        canvas.drawText(label, x, y, words)
        canvas.restore()
    }
}
