package com.crescendotime.tailprinttime

import android.app.Activity
import android.content.res.ColorStateList
import android.graphics.Color
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.view.updateLayoutParams

/** The menu big windows have on every page: menu_side.xml or menu_dock.xml. */
object BigMenu {
    /** Shows the one that suits [shape]; [heightDp] is the window's, after scaling. */
    fun show(activity: Activity, shape: BigScreen, heightDp: Int) {
        activity.findViewById<View>(R.id.sidebar).visibility = if (shape == BigScreen.SIDE) View.VISIBLE else View.GONE
        activity.findViewById<View>(R.id.dock).visibility = if (shape == BigScreen.DOCK) View.VISIBLE else View.GONE
        // the sign shrinks on a low window so the menu under it stays whole
        val sign = ((heightDp - 250).coerceIn(140, 228) * activity.resources.displayMetrics.density).toInt()
        activity.findViewById<View>(R.id.sideSign).updateLayoutParams { width = sign; height = sign }
        val version = try {
            activity.packageManager.getPackageInfo(activity.packageName, 0).versionName
        } catch (e: Exception) { "" }
        activity.findViewById<TextView>(R.id.sideFooter).text = "Made by\nCrescendo_BLYAT · v$version"
    }

    /** Marks the page that is open. */
    fun select(activity: Activity, waiting: Boolean) {
        fun mark(id: Int, on: Boolean, background: Int) {
            val item = activity.findViewById<ViewGroup>(id)
            if (on) item.setBackgroundResource(background) else item.background = null
            val icon = item.getChildAt(0) as ImageView
            icon.setBackgroundResource(if (on) R.drawable.bg_tile_blue else R.drawable.bg_nav_tile)
            icon.imageTintList = ColorStateList.valueOf(
                if (on) Color.WHITE else ContextCompat.getColor(activity, R.color.accent)
            )
        }
        mark(R.id.sideHome, !waiting, R.drawable.bg_nav_on)
        mark(R.id.sideWaiting, waiting, R.drawable.bg_nav_on)
        mark(R.id.dockHome, !waiting, R.drawable.bg_nav_dock_on)
        mark(R.id.dockWaiting, waiting, R.drawable.bg_nav_dock_on)
    }
}
