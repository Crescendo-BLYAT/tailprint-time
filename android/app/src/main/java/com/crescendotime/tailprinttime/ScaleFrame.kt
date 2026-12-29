package com.crescendotime.tailprinttime

import android.content.Context
import android.util.AttributeSet
import android.widget.FrameLayout

/**
 * Draws its one child [factor] times larger: the child is laid out in a space that much smaller and
 * scaled up to fill this one. Touches and resizing follow, with no screen rebuild.
 */
class ScaleFrame(context: Context, attrs: AttributeSet?) : FrameLayout(context, attrs) {
    var factor = 1f
        set(value) {
            if (field != value) {
                field = value
                requestLayout()
            }
        }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val width = MeasureSpec.getSize(widthMeasureSpec)
        val height = MeasureSpec.getSize(heightMeasureSpec)
        getChildAt(0).measure(
            MeasureSpec.makeMeasureSpec((width / factor).toInt(), MeasureSpec.EXACTLY),
            MeasureSpec.makeMeasureSpec((height / factor).toInt(), MeasureSpec.EXACTLY)
        )
        setMeasuredDimension(width, height)
    }

    override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
        val child = getChildAt(0)
        child.layout(0, 0, child.measuredWidth, child.measuredHeight)
        child.pivotX = 0f
        child.pivotY = 0f
        child.scaleX = factor
        child.scaleY = factor
    }
}
