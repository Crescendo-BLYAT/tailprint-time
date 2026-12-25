package com.crescendo.tailprinttime

import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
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
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.IntentCompat

class ShareActivity : AppCompatActivity() {

    private var uris: List<Uri> = emptyList()
    private var text: String? = null // shared text with no file behind it
    private var servers: List<Server> = emptyList()
    private var printers: List<String> = emptyList()

    private val duplexLabels = listOf("Single-sided", "Two-sided (long edge)", "Two-sided (short edge)")
    private val duplexValues = listOf("", "long", "short")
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
            skipBlank = skipBlank.isChecked
        )
        printBtn.isEnabled = false

        Thread {
            try {
                var warning: String? = null
                var saved = 0
                fun note(sent: Sent) {
                    warning = sent.warning ?: warning
                    saved += sent.saved
                    if (sent.saved > 0) Prefs.addSheetsSaved(this, sent.saved)
                }
                text?.let {
                    runOnUiThread { status.text = "Sending…" }
                    note(Api.printText(s, it, opts))
                }
                uris.forEachIndexed { i, uri ->
                    runOnUiThread { status.text = "Sending ${i + 1}/${uris.size}…" }
                    note(Api.print(this, s, uri, opts))
                }
                runOnUiThread {
                    val w = warning
                    if (w != null) {
                        status.text = "⚠️ $w" // stays on screen; the job is queued, so printing again would double it
                    } else {
                        val done = if (saved > 0) "Sent ✅ ${Prefs.savedText(saved)}" else "Sent to printer ✅"
                        Toast.makeText(this, done, Toast.LENGTH_SHORT).show()
                        finish()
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
