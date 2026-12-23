package com.tailprint

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning

class MainActivity : AppCompatActivity() {

    private lateinit var names: List<EditText>
    private lateinit var urls: List<EditText>
    private lateinit var tokens: List<EditText>
    private lateinit var status: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        names = listOf(R.id.name0, R.id.name1).map { findViewById<EditText>(it) }
        urls = listOf(R.id.url0, R.id.url1).map { findViewById<EditText>(it) }
        tokens = listOf(R.id.token0, R.id.token1).map { findViewById<EditText>(it) }
        status = findViewById(R.id.status)

        for (i in 0 until Prefs.SLOTS) {
            val s = Prefs.server(this, i)
            names[i].setText(s.name.ifBlank { if (i == 0) "Laptop" else "Pi" })
            urls[i].setText(s.url)
            tokens[i].setText(s.token)
        }

        findViewById<Button>(R.id.save).setOnClickListener { saveAndTest() }
        findViewById<Button>(R.id.scan).setOnClickListener { scanQr() }
        findViewById<Button>(R.id.sysprint).setOnClickListener {
            try {
                startActivity(Intent(Settings.ACTION_PRINT_SETTINGS))
            } catch (e: Exception) {
                status.text = "Open Settings and search for “Printing”, then turn on TailPrint Time."
            }
        }
        intent?.data?.let { applyPairing(it) }

        // Support / about links
        listOf(
            R.id.kofi to "https://ko-fi.com/coffeetime_with_crescendo",
            R.id.paypal to "https://paypal.me/CrescendoCoffeeTime",
            R.id.reddit to "https://www.reddit.com/user/Crescendo_BLYAT/"
        ).forEach { (id, url) ->
            findViewById<Button>(id).setOnClickListener {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.data?.let { applyPairing(it) }
    }

    private fun scanQr() {
        GmsBarcodeScanning.getClient(this).startScan()
            .addOnSuccessListener { code ->
                val raw = code.rawValue
                if (raw != null) applyPairing(Uri.parse(raw)) else status.text = "Empty QR code"
            }
            .addOnFailureListener { status.text = "Couldn't scan: ${it.message}" }
    }

    /** tailprint://pair?name=..&url=host:port&token=.. */
    private fun applyPairing(uri: Uri) {
        if (uri.scheme != "tailprint") {
            status.text = "That's not a TailPrint QR code"
            return
        }
        val url = uri.getQueryParameter("url")
        val tok = uri.getQueryParameter("token")
        if (url.isNullOrBlank() || tok.isNullOrBlank()) {
            status.text = "Incomplete pairing code"
            return
        }
        val slot = (0 until Prefs.SLOTS).firstOrNull { urls[it].text.toString().trim() == url }
            ?: (0 until Prefs.SLOTS).firstOrNull { urls[it].text.isNullOrBlank() }
            ?: 0
        names[slot].setText(uri.getQueryParameter("name") ?: "PC")
        urls[slot].setText(url)
        tokens[slot].setText(tok)
        saveAndTest()
    }

    private fun saveAndTest() {
        val list = (0 until Prefs.SLOTS).map {
            Server(names[it].text.toString(), urls[it].text.toString(), tokens[it].text.toString())
        }
        Prefs.save(this, list)
        status.text = "Testing…"
        Thread {
            val lines = Prefs.servers(this).map { s ->
                try {
                    val p = Api.printers(s)
                    "✅ ${s.name}: ${p.names.size} printer(s)\n    ${p.names.joinToString()}"
                } catch (e: Exception) {
                    "❌ ${s.name}: ${e.message}\n    (is Tailscale on?)"
                }
            }
            runOnUiThread {
                status.text = lines.joinToString("\n\n").ifBlank { "Add at least one server." }
            }
        }.start()
    }
}
