package com.crescendotime.tailprinttime

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

object Notify {
    private const val CHANNEL = "prints"

    fun allowed(c: Context) = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(c, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    private const val UPDATES = "updates"
    private const val UPDATE_ID = 7001

    /** A newer release was found in the background. Tapping it opens the update page, home underneath. */
    fun update(c: Context, version: String) {
        if (!allowed(c)) return
        c.getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(UPDATES, "New versions", NotificationManager.IMPORTANCE_DEFAULT)
        )
        val pages = arrayOf(
            Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            Intent(c, UpdateActivity::class.java)
        )
        val n = NotificationCompat.Builder(c, UPDATES)
            .setSmallIcon(R.drawable.ic_stat_tailprint)
            .setContentTitle("Version $version is out")
            .setContentText("Tap to see what's new and update TailPrint Time.")
            .setContentIntent(PendingIntent.getActivities(c, 2, pages,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            .setAutoCancel(true)
            .build()
        try {
            NotificationManagerCompat.from(c).notify(UPDATE_ID, n)
        } catch (e: SecurityException) {
            // permission withdrawn between the check and here
        }
    }

    /** Takes the announcement down once this is the newest version. */
    fun updated(c: Context) = NotificationManagerCompat.from(c).cancel(UPDATE_ID)

    fun show(c: Context, title: String, text: String, openWaiting: Boolean = false, picture: Int = 0) {
        if (!allowed(c)) return
        val manager = c.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "Your prints", NotificationManager.IMPORTANCE_DEFAULT)
        )
        val open = Intent(c, if (openWaiting) WaitingActivity::class.java else MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        val tap = PendingIntent.getActivity(c, if (openWaiting) 1 else 0, open,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(c, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_tailprint)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(tap)
            .setAutoCancel(true)
            .setLargeIcon(if (picture == 0) null else markBitmap(c, picture))
            .build()
        try {
            NotificationManagerCompat.from(c).notify((title + text).hashCode(), n)
        } catch (e: SecurityException) {
            // permission withdrawn between the check and here
        }
    }
}
