package com.crescendotime.tailprinttime

/**
 * How a window is laid out, going by its size alone: tablets, Samsung DeX, split screen and
 * resized desktop windows are all treated the same. No phone's screen is big enough for either.
 */
enum class BigScreen {
    NO,    // the phone layout
    SIDE,  // wide: the sign and menu at the side, the page in two halves
    DOCK;  // tall: the sign on top as on a phone, the menu along the bottom

    companion object {
        /**
         * How much larger than usual to draw a window: a maximised DeX window on a monitor is far
         * bigger than the layout, which then looks small in a lot of empty space. 1 for tablets.
         */
        fun scale(widthDp: Int, heightDp: Int) = minOf(widthDp / 1440f, heightDp / 760f).coerceIn(1f, 1.4f)

        fun of(widthDp: Int, heightDp: Int) = when {
            widthDp >= 600 && heightDp >= 720 && heightDp > widthDp -> DOCK
            widthDp >= 720 && heightDp >= 480 -> SIDE
            widthDp >= 600 && heightDp >= 720 -> DOCK
            else -> NO
        }
    }
}
