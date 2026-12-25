package com.crescendo.tailprinttime

import android.Manifest
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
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
    }

    /** Nearly the window's width on a phone; a normal dialog, not a banner, in DeX or landscape. */
    private fun sizeWindow() {
        val metrics = resources.displayMetrics
        val width = minOf((metrics.widthPixels * 0.92f).toInt(), (480 * metrics.density).toInt())
        window.setLayout(width, ViewGroup.LayoutParams.WRAP_CONTENT)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        sizeWindow()
    }

    private fun loadPrinters(pos: Int) {
        val s = servers[pos]
        printBtn.isEnabled = false
        status.text = "Connecting to ${s.name}…"
        Thread {
            try {
                val list = Api.printers(s)
                runOnUiThread {
                    printers = list.names
                    printerSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item,
                        list.names)
                    val def = list.names.indexOf(list.default)
                    if (def >= 0) printerSpinner.setSelection(def)
                    status.text = if (list.names.isEmpty()) "No printers enabled on ${s.name}" else ""
                    printBtn.isEnabled = list.names.isNotEmpty()
                }
            } catch (e: Exception) {
                runOnUiThread { status.text = "❌ Can't reach ${s.name}: ${e.message}\nIs Tailscale on?" }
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
                    runOnUiThread { status.text = "Sending ${i + 1}/${files.size}…" }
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
                        w != null -> status.text = if (waiting) "⏳ $w" else "⚠️ $w"
                        else -> {
                            val done = when {
                                held -> "Held. Scan the printer's QR to print it"
                                saved > 0 -> "Sent ✅ ${Prefs.savedText(saved)}"
                                else -> "Sent to printer ✅"
                            }
                            Toast.makeText(this, done, Toast.LENGTH_LONG).show()
                            finish()
                        }
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    status.text = "❌ ${e.message}"
                    printBtn.isEnabled = true
                }
            }
        }.start()
    }

    /** The fronts are printed: say what to do with the stack, and print the backs on Continue. */
    private fun askToTurn(s: Server) {
        val job = flips.first()
        status.text = "${job.file}: ${job.instructions}"
        printBtn.text = "Continue (print the other side)"
        printBtn.isEnabled = true
        printBtn.setOnClickListener {
            printBtn.isEnabled = false
            status.text = "Printing the other side…"
            Thread {
                try {
                    val r = Api.flipContinue(s, job.id)
                    Work.follow(this, s.url, r)
                    runOnUiThread {
                        flips.removeAt(0)
                        when {
                            flips.isNotEmpty() -> askToTurn(s)
                            r.warning != null -> status.text = "⚠️ ${r.warning}"
                            else -> finish()
                        }
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        status.text = "❌ ${e.message}"
                        printBtn.isEnabled = true
                    }
                }
            }.start()
        }
    }
}
