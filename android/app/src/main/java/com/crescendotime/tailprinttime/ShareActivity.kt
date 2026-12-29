package com.crescendotime.tailprinttime

import android.Manifest
import android.annotation.SuppressLint
import android.graphics.Color
import android.graphics.Typeface
import android.view.MotionEvent
import android.widget.Button
import android.widget.ImageView
import androidx.appcompat.widget.SwitchCompat
import androidx.core.content.ContextCompat
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.view.Gravity
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.IntentCompat
import androidx.core.widget.doAfterTextChanged
import java.io.File

class ShareActivity : AppCompatActivity() {

    private var uris: List<Uri> = emptyList()
    private var text: String? = null // shared text with no file behind it
    private var servers: List<Server> = emptyList()
    private var printers: List<String> = emptyList()

    private val duplexLabels = listOf("Single-sided", "Two-sided (long edge)", "Two-sided (short edge)",
        "By hand (long edge)", "By hand (short edge)")
    private val duplexValues = listOf("", "long", "short", "hand-long", "hand-short")
    private val paperLabels = listOf("Printer default") + Papers.all.map { it.label }
    private val paperValues = listOf("") + Papers.all.map { it.name }

    private val nupValues = listOf(1, 2, 4)

    private lateinit var serverPick: Chooser
    private lateinit var printerPick: Chooser
    private lateinit var sidesPick: Chooser
    private lateinit var paperPick: Chooser
    private var nup = nupValues.first()
    private lateinit var skipBlank: SwitchCompat
    private lateinit var copies: EditText
    private lateinit var pages: EditText
    private lateinit var mono: SwitchCompat
    private lateinit var status: TextView
    private lateinit var printBtn: Button
    private lateinit var hold: SwitchCompat
    private val flips = ArrayList<Reply>() // two-sided by hand: still to be turned over

    private val askToNotify = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_share)
        // a dialog window shrinks to its content, which hid the Pages box and squeezed the Print button
        sizeWindow()

        uris = when (intent.action) {
            Intent.ACTION_SEND ->
                listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
            Intent.ACTION_SEND_MULTIPLE ->
                IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
            else -> emptyList()
        }
        if (uris.isEmpty() && intent.action == Intent.ACTION_SEND) {
            text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()?.ifBlank { null }
        }
        servers = Prefs.servers(this)

        if (servers.isEmpty()) {
            Toast.makeText(this, "Set up TailPrint first", Toast.LENGTH_LONG).show()
            startActivity(Intent(this, MainActivity::class.java))
            finish(); return
        }
        if (uris.isEmpty() && text == null) {
            Toast.makeText(this, "Nothing to print", Toast.LENGTH_SHORT).show()
            finish(); return
        }

        findViewById<TextView>(R.id.fileInfo).text = when {
            text != null -> "Text ready to print"
            uris.size == 1 -> "1 file ready to print"
            else -> "${uris.size} files ready to print"
        }
        copies = findViewById(R.id.copies)
        pages = findViewById(R.id.pages)
        mono = findViewById(R.id.mono)
        status = findViewById(R.id.status)
        printBtn = findViewById(R.id.print)
        skipBlank = findViewById(R.id.skipBlank)
        hold = findViewById(R.id.hold)
        if (Build.VERSION.SDK_INT >= 33 && !Notify.allowed(this) && Prefs.firstNotifyAsk(this)) {
            askToNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        serverPick = chooser(R.id.serverRow, R.id.serverValue, R.id.serverChevron, R.id.serverList) { loadPrinters(it) }
        printerPick = chooser(R.id.printerRow, R.id.printerValue, R.id.printerChevron, R.id.printerList)
        sidesPick = chooser(R.id.sidesRow, R.id.sidesValue, R.id.sidesChevron, R.id.sidesList)
        paperPick = chooser(R.id.paperRow, R.id.paperValue, R.id.paperChevron, R.id.paperList)
        sidesPick.set(duplexLabels)
        paperPick.set(paperLabels)
        printerPick.set(emptyList())
        findViewById<ImageView>(R.id.printerIcon).setImageResource(R.drawable.title_printer)
        serverPick.set(servers.map { it.name.ifBlank { it.url } }, Prefs.lastServer(this))
        setUpCopies()
        setUpNup()
        setUpDragToClose()
        printBtn.setOnClickListener { doPrint() }
        status.doAfterTextChanged { showStatus() }
        arrange()
        loadPrinters(serverPick.selected)
    }

    private fun chooser(row: Int, value: Int, chevron: Int, list: Int, onPick: (Int) -> Unit = {}) =
        Chooser(findViewById(row), findViewById(value), findViewById(chevron), findViewById(list),
            // one list open at a time
            onOpen = { opened -> listOf(serverPick, printerPick, sidesPick, paperPick).filter { it !== opened }.forEach { it.close() } },
            onPick = onPick)

    private fun setUpCopies() {
        fun step(by: Int) {
            val now = copies.text.toString().toIntOrNull() ?: 1
            copies.setText((now + by).coerceIn(1, 99).toString())
        }
        findViewById<View>(R.id.fewer).setOnClickListener { step(-1) }
        findViewById<View>(R.id.more).setOnClickListener { step(1) }
    }

    private fun setUpNup() {
        val segments = listOf(R.id.nup1, R.id.nup2, R.id.nup4).map { findViewById<TextView>(it) }
        fun choose(value: Int) {
            nup = value
            segments.zip(nupValues).forEach { (view, v) ->
                view.isSelected = v == value
                view.setTextColor(if (v == value) Color.WHITE else ContextCompat.getColor(this, R.color.text_secondary))
                view.setTypeface(null, if (v == value) Typeface.BOLD else Typeface.NORMAL)
                view.contentDescription = if (v == 1) "1 page per sheet" else "$v pages per sheet"
            }
        }
        segments.zip(nupValues).forEach { (view, v) -> view.setOnClickListener { choose(v) } }
        choose(nup)
    }

    /** The handle on the phone's sheet: drag it (or the title) down to close. */
    @SuppressLint("ClickableViewAccessibility") // tapping outside and Back close it too
    private fun setUpDragToClose() {
        var from = 0f
        findViewById<View>(R.id.header).setOnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> from = e.rawY
                MotionEvent.ACTION_UP ->
                    if (!twoColumns() && e.rawY - from > 80 * resources.displayMetrics.density) finish()
            }
            true
        }
    }

    /** A phone held sideways (or any screen this low and wide). */
    private fun isShort(): Boolean {
        val c = resources.configuration
        return c.screenHeightDp < 520 && c.screenWidthDp >= 560
    }

    /** Two columns on a short screen, and on a tablet or big DeX window. */
    private fun twoColumns() =
        isShort() || BigScreen.of(resources.configuration.screenWidthDp, resources.configuration.screenHeightDp) != BigScreen.NO &&
            resources.configuration.screenWidthDp >= 720

    /**
     * Upright phone: one column in a sheet along the bottom. Otherwise two columns in the middle of the
     * screen, the switches under the server and Print under the other options.
     */
    private fun arrange() {
        val short = isShort()
        val two = twoColumns()
        fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
        findViewById<View>(R.id.grab).visibility = if (two) View.GONE else View.VISIBLE
        val columns = findViewById<LinearLayout>(R.id.columns)
        columns.orientation = if (two) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        val main = findViewById<LinearLayout>(R.id.colMain)
        val more = findViewById<LinearLayout>(R.id.colMore)
        for (col in listOf(main, more)) {
            col.layoutParams = LinearLayout.LayoutParams(
                if (two) 0 else LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT, if (two) 1f else 0f
            ).apply { if (two && col === more) marginStart = dp(14) }
        }
        val checks = findViewById<View>(R.id.checks)
        val home = if (two) main else more
        if (checks.parent !== home) {
            (checks.parent as ViewGroup).removeView(checks)
            home.addView(checks)
        }

        val bottom = findViewById<LinearLayout>(R.id.bottom)
        bottom.orientation = if (two) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        bottom.setPadding(dp(16), dp(if (short) 4 else 8), dp(16), dp(if (short) 8 else 16))
        val wrap = LinearLayout.LayoutParams.WRAP_CONTENT
        val full = LinearLayout.LayoutParams.MATCH_PARENT
        status.layoutParams = LinearLayout.LayoutParams(if (two) 0 else full, wrap, if (two) 1f else 0f)
        status.setPadding(dp(6), 0, dp(6), if (two) 0 else dp(8))
        printBtn.layoutParams = LinearLayout.LayoutParams(if (two) 0 else full, dp(if (short) 48 else 60),
            if (two) 1f else 0f).apply { if (two) marginStart = dp(14) }
        showStatus()
    }

    /** Empty, the status takes no line; beside Print it keeps its half so the button stays put. */
    private fun showStatus() {
        status.visibility = when {
            status.text.isNotEmpty() -> View.VISIBLE
            twoColumns() -> View.INVISIBLE
            else -> View.GONE
        }
    }

    /** A sheet along the bottom of an upright phone; a window in the middle otherwise. */
    private fun sizeWindow() {
        val metrics = resources.displayMetrics
        val two = twoColumns()
        window.setBackgroundDrawableResource(if (two) R.drawable.bg_popup else R.drawable.bg_sheet)
        window.setGravity(if (two) Gravity.CENTER else Gravity.BOTTOM)
        val width = if (two) minOf((metrics.widthPixels * 0.92f).toInt(), (720 * metrics.density).toInt())
        else minOf(metrics.widthPixels, (520 * metrics.density).toInt())
        window.setLayout(width, ViewGroup.LayoutParams.WRAP_CONTENT)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (!::hold.isInitialized) return
        sizeWindow()
        arrange()
    }

    private fun loadPrinters(pos: Int) {
        val s = servers[pos]
        // short names get the server's picture from the home page
        val pi = s.name.contains("pi", ignoreCase = true) || s.name.contains("raspberry", ignoreCase = true)
        findViewById<ImageView>(R.id.serverIcon)
            .setImageResource(if (pi) R.drawable.ic_mark_chip else R.drawable.ic_mark_laptop)
        printers = emptyList()
        printerPick.set(emptyList())
        canPrint(false)
        status.show("Connecting to ${short(s.name)}…")
        Thread {
            try {
                val list = Api.printers(s)
                runOnUiThread {
                    if (serverPick.selected != pos) return@runOnUiThread // another server was chosen meanwhile
                    printers = list.names
                    printerPick.set(list.names, list.names.indexOf(list.default))
                    status.show(if (list.names.isEmpty()) "No printers enabled on ${short(s.name)}" else "")
                    canPrint(list.names.isNotEmpty())
                }
            } catch (e: Exception) {
                runOnUiThread { if (serverPick.selected == pos) status.show("Can't reach ${short(s.name)}: ${e.message}\nIs Tailscale on?", R.drawable.ic_mark_failed) }
            }
        }.start()
    }

    private fun doPrint() {
        val pos = serverPick.selected
        val s = servers[pos]
        Prefs.setLastServer(this, pos)
        val opts = PrintOptions(
            printer = printers.getOrElse(printerPick.selected) { "" },
            copies = (copies.text.toString().toIntOrNull() ?: 1).coerceIn(1, 99),
            duplex = duplexValues[sidesPick.selected],
            mono = mono.isChecked,
            paper = paperValues[paperPick.selected],
            pages = pages.text.toString().trim(),
            nup = nup,
            skipBlank = skipBlank.isChecked,
            hold = hold.isChecked
        )
        canPrint(false)

        Thread {
            var warning: String? = null
            var held = false
            var waiting = false
            var saved = 0
            try {
                val files = mutableListOf<Triple<File, String, String>>()
                text?.let {
                    val f = File.createTempFile("text-", ".tmp", cacheDir).apply { writeText(it) }
                    files += Triple(f, "shared-text.txt", "text/plain")
                }
                uris.forEach { files += Api.take(this, it, cacheDir) }
                files.forEachIndexed { i, (file, name, mime) ->
                    runOnUiThread { status.show("Sending ${i + 1}/${files.size}…") }
                    val r = Sender.send(this, s, file, name, mime, opts)
                    file.delete()
                    when (r.status) {
                        "flip" -> flips.add(r)
                        "held" -> held = true
                        "waiting" -> waiting = true
                    }
                    warning = r.warning ?: warning
                    saved += r.saved
                }
                runOnUiThread {
                    val w = warning
                    when {
                        flips.isNotEmpty() -> askToTurn(s)
                        // stays on screen; the job is queued or saved, so printing again would double it
                        w != null -> status.show(w, if (waiting) R.drawable.ic_mark_holding else R.drawable.ic_mark_warning)
                        else -> {
                            val done = when {
                                held -> "Held. Scan the printer's QR to print it"
                                saved > 0 -> "Sent · ${Prefs.savedText(saved)}"
                                else -> "Sent to printer"
                            }
                            // a toast can't carry our drawing, so say it here for a moment before closing
                            status.show(done, if (held) R.drawable.ic_mark_holding else R.drawable.ic_mark_sent)
                            status.visibility = View.VISIBLE
                            status.postDelayed({ finish() }, 1500)
                        }
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    status.show("${e.message}", R.drawable.ic_mark_failed)
                    canPrint(true)
                }
            }
        }.start()
    }

    private fun canPrint(on: Boolean) {
        printBtn.isEnabled = on
        printBtn.alpha = if (on) 1f else 0.5f
    }

    /** The fronts are printed: say what to do with the stack, and print the backs on Continue. */
    private fun askToTurn(s: Server) {
        val job = flips.first()
        status.show("${short(job.file)}: ${job.instructions}")
        printBtn.text = "Continue (print the other side)"
        printBtn.textSize = 16f
        canPrint(true)
        printBtn.setOnClickListener {
            canPrint(false)
            status.show("Printing the other side…")
            Thread {
                try {
                    val r = Api.flipContinue(s, job.id)
                    Work.follow(this, s.url, r)
                    runOnUiThread {
                        flips.removeAt(0)
                        when {
                            flips.isNotEmpty() -> askToTurn(s)
                            r.warning != null -> status.show("${r.warning}", R.drawable.ic_mark_warning)
                            else -> finish()
                        }
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        status.show("${e.message}", R.drawable.ic_mark_failed)
                        canPrint(true)
                    }
                }
            }.start()
        }
    }
}
