package com.crescendo.tailprinttime

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.snackbar.Snackbar
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions

/** Jobs that aren't finished: held until you're at the printer, to be turned over, or not sent yet. */
class WaitingActivity : AppCompatActivity() {

    private lateinit var root: View
    private lateinit var list: LinearLayout
    private var onServers: List<Pair<Server, WaitingJob>> = emptyList()

    private val scanner = registerForActivityResult(ScanContract()) { result ->
        result.contents?.let { release(Uri.parse(it)) }
    }
    private val askToNotify = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        setContentView(R.layout.activity_waiting)
        root = findViewById(R.id.waitingRoot)
        list = findViewById(R.id.waitingList)
        val content = findViewById<View>(R.id.waitingContent)

        val night = resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK ==
            android.content.res.Configuration.UI_MODE_NIGHT_YES
        WindowCompat.getInsetsController(window, window.decorView).isAppearanceLightStatusBars = !night

        val pad = dp(20)
        ViewCompat.setOnApplyWindowInsetsListener(root) { _, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            root.updatePadding(left = bars.left, top = bars.top, right = bars.right)
            content.updatePadding(bottom = bars.bottom + dp(32))
            insets
        }
        // one readable column, also in DeX or landscape
        root.addOnLayoutChangeListener { _, left, _, right, _, _, _, _, _ ->
            val side = maxOf(pad, (right - left - dp(600)) / 2)
            if (content.paddingLeft != side) content.post { content.updatePadding(left = side, right = side) }
        }

        findViewById<View>(R.id.btnScanPrinter).setOnClickListener {
            scanner.launch(
                ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                    .setPrompt("Point the camera at the QR code on the printer")
                    .setBeepEnabled(false).setOrientationLocked(false)
            )
        }
        val ready = findViewById<MaterialSwitch>(R.id.readySwitch)
        ready.isChecked = Prefs.notifyReady(this)
        ready.setOnCheckedChangeListener { _, on ->
            Prefs.setNotifyReady(this, on)
            if (on) wantNotifications()
        }
        if (savedInstanceState == null) fromLink(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        fromLink(intent)
    }

    override fun onResume() {
        super.onResume()
        render()
        reload()
        if (Sender.kept(this).isNotEmpty()) Work.sendLater(this)
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun say(text: String) = Snackbar.make(root, text, Snackbar.LENGTH_LONG).show()

    private fun wantNotifications() {
        if (Build.VERSION.SDK_INT >= 33 && !Notify.allowed(this)) {
            askToNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    /** A release code opened from outside (the camera app, say): ask before anything prints. */
    private fun fromLink(intent: Intent) {
        val uri = intent.data ?: return
        if (uri.scheme != "tailprint" || uri.host != "release") return
        val printer = uri.getQueryParameter("printer") ?: "this printer"
        MaterialAlertDialogBuilder(this)
            .setTitle("Print your held jobs?")
            .setMessage("They come out on $printer now.")
            .setPositiveButton("Print") { _, _ -> release(uri) }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun release(uri: Uri) {
        val code = uri.getQueryParameter("code")
        if (uri.scheme != "tailprint" || uri.host != "release" || code.isNullOrBlank()) {
            say("That's not the QR code of a TailPrint printer")
            return
        }
        val name = uri.getQueryParameter("name").orEmpty()
        // the server the code came from first
        val servers = Prefs.servers(this).sortedByDescending { it.name.equals(name, ignoreCase = true) }
        say("Asking the server…")
        Thread {
            var message = "Add the server in TailPrint Time first"
            for (s in servers) {
                try {
                    val (printer, jobs) = Api.release(s, code)
                    message = if (jobs.isEmpty()) "Nothing of yours is held for $printer"
                    else "Printing ${jobs.size} held job(s) on $printer ✅"
                    for (job in jobs) {
                        job.warning?.let { message = it }
                        if (job.saved > 0) Prefs.addSheetsSaved(this, job.saved)
                        if (job.status != "flip") Work.follow(this, s.url, job)
                    }
                    break
                } catch (e: Exception) {
                    message = e.message ?: "Couldn't release the jobs"
                }
            }
            runOnUiThread {
                say(message)
                reload()
            }
        }.start()
    }

    private fun reload() {
        Thread {
            val found = mutableListOf<Pair<Server, WaitingJob>>()
            for (s in Prefs.servers(this)) {
                try {
                    Api.waiting(s).forEach { found += s to it }
                } catch (e: Exception) {
                    // off, or older than 1.4.7
                }
            }
            runOnUiThread {
                if (!isFinishing) {
                    onServers = found
                    render()
                }
            }
        }.start()
    }

    /** Runs a request, says how it went and refreshes the list. */
    private fun run(done: String, action: () -> String?) {
        say("Working…")
        Thread {
            val message = try {
                action() ?: done
            } catch (e: Exception) {
                e.message ?: "That didn't work"
            }
            runOnUiThread {
                say(message)
                render()
                reload()
            }
        }.start()
    }

    private fun render() {
        list.removeAllViews()
        for (k in Sender.kept(this)) {
            card(k.name, k.error.ifEmpty { "Not sent yet: waiting for ${k.serverName}" }, null) {
                Sender.drop(this, k.id)
                render()
            }
        }
        for ((s, job) in onServers) {
            val flip = job.stage == "flip"
            card(
                job.file,
                if (flip) job.instructions else "Held on ${s.name} for ${job.printer} until you scan its QR code",
                if (!flip) null else ({
                    run("Back side sent ✅") {
                        val r = Api.flipContinue(s, job.id)
                        Work.follow(this, s.url, r)
                        r.warning
                    }
                })
            ) {
                run("Cancelled") {
                    Api.cancel(s, job.id)
                    null
                }
            }
        }
        findViewById<View>(R.id.waitingEmpty).visibility = if (list.childCount == 0) View.VISIBLE else View.GONE
    }

    private fun card(title: String, text: String, onContinue: (() -> Unit)?, onCancel: () -> Unit) {
        val v = layoutInflater.inflate(R.layout.item_waiting, list, false)
        v.findViewById<TextView>(R.id.waitingName).text = title
        v.findViewById<TextView>(R.id.waitingText).text = text
        val go = v.findViewById<Button>(R.id.waitingContinue)
        go.visibility = if (onContinue == null) View.GONE else View.VISIBLE
        go.setOnClickListener {
            go.isEnabled = false // the back side must go once
            onContinue?.invoke()
        }
        v.findViewById<View>(R.id.waitingCancel).setOnClickListener { onCancel() }
        list.addView(v)
    }
}
