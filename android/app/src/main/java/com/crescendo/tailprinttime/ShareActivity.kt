package com.crescendo.tailprinttime

import android.Manifest
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.view.Gravity
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.Spinner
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

    private val nupLabels = listOf("1 page", "2 pages", "4 pages")
    private val nupValues = listOf(1, 2, 4)

    private lateinit var nupSpinner: Spinner
    private lateinit var skipBlank: CheckBox
    private lateinit var serverSpinner: Spinner
    private lateinit var printerSpinner: Spinner
    private lateinit var duplexSpinner: Spinner
    private lateinit var paperSpinner: Spinner
    private lateinit var copies: EditText
    private lateinit var pages: EditText
    private lateinit var mono: CheckBox
    private lateinit var status: TextView
    private lateinit var printBtn: Button
    private lateinit var hold: CheckBox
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
        serverSpinner = findViewById(R.id.serverSpinner)
        printerSpinner = findViewById(R.id.printerSpinner)
        duplexSpinner = findViewById(R.id.duplexSpinner)
        paperSpinner = findViewById(R.id.paperSpinner)
        copies = findViewById(R.id.copies)
        pages = findViewById(R.id.pages)
        mono = findViewById(R.id.mono)
        status = findViewById(R.id.status)
        printBtn = findViewById(R.id.print)
        nupSpinner = findViewById(R.id.nupSpinner)
        skipBlank = findViewById(R.id.skipBlank)
        nupSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, nupLabels)
        hold = findViewById(R.id.hold)
        if (Build.VERSION.SDK_INT >= 33 && !Notify.allowed(this) && Prefs.firstNotifyAsk(this)) {
            askToNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        duplexSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, duplexLabels)
        paperSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, paperLabels)
        serverSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item,
            servers.map { it.name.ifBlank { it.url } })
        serverSpinner.setSelection(Prefs.lastServer(this).coerceIn(0, servers.size - 1))
        serverSpinner.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) = loadPrinters(pos)
            override fun onNothingSelected(p: AdapterView<*>?) {}
        }
        printBtn.setOnClickListener { doPrint() }
        status.doAfterTextChanged { showStatus() }
        arrange()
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

    /** Upright phone: one column, Hold above Print. Otherwise two columns, Hold beside Print. */
    private fun arrange() {
        val short = isShort()
        val two = twoColumns()
        fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
        // sideways, the title takes room the choices need; hidden here so it comes back when turned upright
        findViewById<View>(androidx.appcompat.R.id.title)?.visibility = if (short) View.GONE else View.VISIBLE
        val columns = findViewById<LinearLayout>(R.id.columns)
        columns.orientation = if (two) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        columns.setPadding(dp(24), dp(if (short) 8 else 24), dp(24), 0)
        for (id in listOf(R.id.colMain, R.id.colMore)) {
            val col = findViewById<View>(id)
            col.layoutParams = LinearLayout.LayoutParams(
                if (two) 0 else LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT, if (two) 1f else 0f
            ).apply { if (two && id == R.id.colMore) marginStart = dp(24) }
        }
        // tighter gaps when short: (view, upright, short)
        for ((id, tall, low) in listOf(
            Triple(R.id.sendLabel, 16, 4), Triple(R.id.printerLabel, 8, 2), Triple(R.id.copiesRow, 8, 0),
            Triple(R.id.sidesLabel, 8, 0), Triple(R.id.paperLabel, 8, 2), Triple(R.id.nupLabel, 8, 2),
            Triple(R.id.skipBlank, 0, 4)
        )) {
            val v = findViewById<View>(id)
            v.layoutParams = (v.layoutParams as LinearLayout.LayoutParams).apply { topMargin = dp(if (short) low else tall) }
        }
        findViewById<LinearLayout>(R.id.checks).orientation =
            if (short) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL

        val bottom = findViewById<LinearLayout>(R.id.bottom)
        bottom.setPadding(dp(24), 0, dp(24), dp(if (short) 4 else 16))
        (hold.parent as ViewGroup).removeView(hold)
        (printBtn.parent as ViewGroup).removeView(printBtn)
        (status.parent as ViewGroup).removeView(status)
        bottom.removeAllViews()
        val wrap = LinearLayout.LayoutParams.WRAP_CONTENT
        val full = LinearLayout.LayoutParams.MATCH_PARENT
        fun params(w: Int, weight: Float = 0f, top: Int = 0) =
            LinearLayout.LayoutParams(w, wrap, weight).apply { topMargin = dp(top) }
        if (two) {
            bottom.addView(status, params(full))
            val row = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
            row.addView(hold, params(0, 1f))
            row.addView(printBtn, params(0, 1f).apply { marginStart = dp(24) })
            bottom.addView(row, params(full))
        } else {
            bottom.addView(hold, params(wrap))
            bottom.addView(status, params(full, top = 4))
            bottom.addView(printBtn, params(full, top = 4))
        }
        showStatus()
    }

    /** Sideways, an empty status line would take a line the choices need. */
    private fun showStatus() {
        status.visibility = if (isShort() && status.text.isEmpty()) View.GONE else View.VISIBLE
    }

    /** Nearly the window's width on a phone; a normal dialog, not a banner, in DeX or landscape. */
    private fun sizeWindow() {
        val metrics = resources.displayMetrics
        val most = if (twoColumns()) 720 else 480
        val width = minOf((metrics.widthPixels * 0.92f).toInt(), (most * metrics.density).toInt())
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
        printBtn.isEnabled = false
        status.show("Connecting to ${s.name}…")
        Thread {
            try {
                val list = Api.printers(s)
                runOnUiThread {
                    printers = list.names
                    printerSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item,
                        list.names)
                    val def = list.names.indexOf(list.default)
                    if (def >= 0) printerSpinner.setSelection(def)
                    status.show(if (list.names.isEmpty()) "No printers enabled on ${s.name}" else "")
                    printBtn.isEnabled = list.names.isNotEmpty()
                }
            } catch (e: Exception) {
                runOnUiThread { status.show("Can't reach ${s.name}: ${e.message}\nIs Tailscale on?", R.drawable.ic_mark_failed) }
            }
        }.start()
    }

    private fun doPrint() {
        val pos = serverSpinner.selectedItemPosition
        val s = servers[pos]
        Prefs.setLastServer(this, pos)
        val opts = PrintOptions(
            printer = printers.getOrElse(printerSpinner.selectedItemPosition) { "" },
            copies = (copies.text.toString().toIntOrNull() ?: 1).coerceIn(1, 99),
            duplex = duplexValues[duplexSpinner.selectedItemPosition],
            mono = mono.isChecked,
            paper = paperValues[paperSpinner.selectedItemPosition],
            pages = pages.text.toString().trim(),
            nup = nupValues[nupSpinner.selectedItemPosition],
            skipBlank = skipBlank.isChecked,
            hold = hold.isChecked
        )
        printBtn.isEnabled = false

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
                    printBtn.isEnabled = true
                }
            }
        }.start()
    }

    /** The fronts are printed: say what to do with the stack, and print the backs on Continue. */
    private fun askToTurn(s: Server) {
        val job = flips.first()
        status.show("${job.file}: ${job.instructions}")
        printBtn.text = "Continue (print the other side)"
        printBtn.isEnabled = true
        printBtn.setOnClickListener {
            printBtn.isEnabled = false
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
                        printBtn.isEnabled = true
                    }
                }
            }.start()
        }
    }
}
