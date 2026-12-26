package com.crescendo.tailprinttime

/**
 * How a window is laid out, going by its size alone: tablets, Samsung DeX, split screen and
 * resized desktop windows are all treated the same. No phone's screen is big enough for either.
 */
enum class BigScreen {
    NO,    // the phone layout
    SIDE,  // wide: the sign and menu at the side, the page in two halves
    DOCK;  // tall: the sign on top as on a phone, the menu along the bottom

    companion object {
        fun of(widthDp: Int, heightDp: Int) = when {
            widthDp >= 600 && heightDp >= 720 && heightDp > widthDp -> DOCK
            widthDp >= 720 && heightDp >= 480 -> SIDE
            widthDp >= 600 && heightDp >= 720 -> DOCK
            else -> NO
        }
    }
}
