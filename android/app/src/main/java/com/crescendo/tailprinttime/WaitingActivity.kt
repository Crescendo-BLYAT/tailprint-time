package com.crescendo.tailprinttime

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updateLayoutParams
import androidx.core.view.updatePadding
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.snackbar.Snackbar
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions

/** Jobs that aren't finished: held until you're at the printer, to be turned over, or not sent yet. */
class WaitingActivity : AppCompatActivity() {

    companion object {
        const val FROM_HOME = "fromHome"  // the home page is underneath
    }

    private lateinit var root: View
    private var hasMenu = false  // a big window, where this is a page of the menu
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

        // big windows keep the home page's menu; a resize rebuilds this screen, so once is enough
        val config = resources.configuration
        val scale = BigScreen.scale(config.screenWidthDp, config.screenHeightDp)
        findViewById<ScaleFrame>(R.id.waitingScale).factor = scale
        val shape = BigScreen.of((config.screenWidthDp / scale).toInt(), (config.screenHeightDp / scale).toInt())
        hasMenu = shape != BigScreen.NO
        BigMenu.show(this, shape, (config.screenHeightDp / scale).toInt())
        BigMenu.select(this, waiting = true)
        for (id in listOf(R.id.sideHome, R.id.dockHome)) {
            findViewById<View>(id).setOnClickListener { goHome() }
        }

        val pad = dp(20)
        val frame = findViewById<View>(R.id.waitingFrame)
        ViewCompat.setOnApplyWindowInsetsListener(frame) { _, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            frame.updatePadding(left = bars.left, right = bars.right)
            root.updatePadding(top = bars.top)
            content.updatePadding(bottom = bars.bottom + dp(if (shape == BigScreen.DOCK) 104 else 32))
            findViewById<View>(R.id.sidebar).updatePadding(top = bars.top + dp(12), bottom = bars.bottom + dp(12))
            findViewById<View>(R.id.dock).updateLayoutParams<ViewGroup.MarginLayoutParams> {
                bottomMargin = bars.bottom + dp(16)
            }
            insets
        }
        // one readable column, also in DeX or landscape
        // set before anything is drawn, or the page shows full width first and then jumps narrower
        root.viewTreeObserver.addOnPreDrawListener {
            val side = maxOf(pad, (root.width - dp(if (shape == BigScreen.NO) 600 else 720)) / 2)
            (content.paddingLeft == side).also { fits ->
                if (!fits) content.updatePadding(left = side, right = side)  // and skip this frame
            }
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

    /** The menu's Home: back to the home page, also when a printer's QR code opened this one. */
    private fun goHome() {
        // opened from the home page, it is right underneath: closing this one is all it takes
        if (!intent.getBooleanExtra(FROM_HOME, false)) {
            startActivity(
                Intent(this, MainActivity::class.java).addFlags(
                    Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP or
                        Intent.FLAG_ACTIVITY_NO_ANIMATION
                )
            )
        }
        finish()
    }

    /** From the menu, Home or Back is a change of page: no window sliding away. */
    @Suppress("DEPRECATION")  // the replacement needs Android 14
    override fun finish() {
        super.finish()
        if (hasMenu) overridePendingTransition(0, 0)
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun say(text: String, icon: Int = 0) = showSnack(root, text, icon, Snackbar.LENGTH_LONG)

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
            .setMessage("They come out on ${short(printer)} now.")
            .setPositiveButton("Print") { _, _ -> release(uri) }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun release(uri: Uri) {
        val code = uri.getQueryParameter("code")
        if (uri.scheme != "tailprint" || uri.host != "release" || code.isNullOrBlank()) {
            say("That's not the QR code of a TailPrint printer", R.drawable.ic_mark_failed)
            return
        }
        val name = uri.getQueryParameter("name").orEmpty()
        // the server the code came from first
        val servers = Prefs.servers(this).sortedByDescending { it.name.equals(name, ignoreCase = true) }
        say("Asking the server…")
        Thread {
            var message = "Add the server in TailPrint Time first"
            var icon = 0
            for (s in servers) {
                try {
                    val (printer, jobs) = Api.release(s, code)
                    message = if (jobs.isEmpty()) "Nothing of yours is held for ${short(printer)}"
                    else "Printing ${jobs.size} held job(s) on ${short(printer)}"
                    icon = if (jobs.isEmpty()) 0 else R.drawable.ic_mark_sent
                    for (job in jobs) {
                        job.warning?.let {
                            message = it
                            icon = R.drawable.ic_mark_warning
                        }
                        if (job.saved > 0) Prefs.addSheetsSaved(this, job.saved)
                        if (job.status != "flip") Work.follow(this, s.url, job)
                    }
                    break
                } catch (e: Exception) {
                    message = e.message ?: "Couldn't release the jobs"
                    icon = R.drawable.ic_mark_failed
                }
            }
            runOnUiThread {
                say(message, icon)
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
    private fun run(done: String, doneIcon: Int = 0, action: () -> String?) {
        say("Working…")
        Thread {
            var icon = doneIcon
            val message = try {
                action()?.also { icon = R.drawable.ic_mark_warning } ?: done
            } catch (e: Exception) {
                icon = R.drawable.ic_mark_failed
                e.message ?: "That didn't work"
            }
            runOnUiThread {
                say(message, icon)
                render()
                reload()
            }
        }.start()
    }

    private fun render() {
        list.removeAllViews()
        for (k in Sender.kept(this)) {
            card(k.name, k.error.ifEmpty { "Not sent yet: waiting for ${short(k.serverName)}" }, null) {
                Sender.drop(this, k.id)
                render()
            }
        }
        for ((s, job) in onServers) {
            val flip = job.stage == "flip"
            card(
                job.file,
                if (flip) job.instructions else "Held on ${short(s.name)} for ${short(job.printer)} until you scan its QR code",
                if (!flip) null else ({
                    run("Back side sent", R.drawable.ic_mark_sent) {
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
        v.findViewById<TextView>(R.id.waitingName).text = ownLine(this, title)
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
