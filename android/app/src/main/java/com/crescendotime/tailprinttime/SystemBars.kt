package com.crescendotime.tailprinttime

import android.app.Activity
import android.app.ActivityManager
import android.graphics.Color
import android.os.Build
import android.view.WindowInsetsController
import androidx.core.view.WindowCompat

/**
 * Dark icons for a light page, light icons for a dark one: the status bar's, and on Android 15 and newer
 * also the minimise, maximise and close buttons of a desktop window, which don't follow by themselves.
 */
fun Activity.darkBarIcons(dark: Boolean) {
    WindowCompat.getInsetsController(window, window.decorView).isAppearanceLightStatusBars = dark
    // The plainer title bar of some desktop modes ignores that flag and picks its buttons from this colour
    // instead, as the colour of the page behind them. Alpha 1 of 255, so it paints nothing.
    if (Build.VERSION.SDK_INT >= 33) {
        val page = if (dark) Color.argb(1, 255, 255, 255) else Color.argb(1, 0, 0, 0)
        setTaskDescription(ActivityManager.TaskDescription.Builder().setStatusBarColor(page).build())
    }
    if (Build.VERSION.SDK_INT >= 35) {
        val caption = WindowInsetsController.APPEARANCE_LIGHT_CAPTION_BARS
        window.insetsController?.setSystemBarsAppearance(if (dark) caption else 0, caption)
    }
}
