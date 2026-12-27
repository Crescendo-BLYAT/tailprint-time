package com.crescendo.tailprinttime

import android.content.Intent
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.ColorFilter
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.BulletSpan
import android.text.style.StyleSpan
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding
import kotlin.concurrent.thread

/** What changed in every version this phone missed, and the button that downloads and installs the newest. */
class UpdateActivity : AppCompatActivity() {
    private lateinit var button: TextView
    private lateinit var note: TextView
    private lateinit var list: LinearLayout
    private lateinit var fill: Fill
    private var newest: Release? = null
    private var failedToAsk = false
    private var installWhenReady = false  // tapped Download here: go on to the install box by itself

    // Android asks once per app whether it may install others; we come back here afterwards
    private val allow = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (packageManager.canRequestPackageInstalls()) install()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        setContentView(R.layout.activity_update)
        button = findViewById(R.id.updateAction)
        note = findViewById(R.id.updateNote)
        list = findViewById(R.id.updateNotes)
        installWhenReady = savedInstanceState?.getBoolean("installWhenReady") ?: false

        val night = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
        WindowCompat.getInsetsController(window, window.decorView).isAppearanceLightStatusBars = !night

        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.updatePage)) { page, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            page.updatePadding(left = bars.left, top = bars.top, right = bars.right, bottom = bars.bottom)
            insets
        }
        // one readable column, however the window is dragged
        val column = findViewById<View>(R.id.updateColumn)
        column.addOnLayoutChangeListener { _, left, _, right, _, _, _, _, _ ->
            val side = maxOf(dp(20), (right - left - dp(720)) / 2)
            if (column.paddingLeft != side) column.post { column.updatePadding(left = side, right = side) }
        }
        fit()

        fill = Fill(ContextCompat.getColor(this, R.color.update_track),
            ContextCompat.getColor(this, R.color.grad_cyan), ContextCompat.getColor(this, R.color.grad_blue))
        button.background = fill
        button.setOnClickListener { act() }
        findViewById<View>(R.id.updateBack).setOnClickListener { finish() }
        ask()
    }

    /** Very big windows are drawn larger here as on the home page. */
    private fun fit() {
        val config = resources.configuration
        findViewById<ScaleFrame>(R.id.updateScale).factor = BigScreen.scale(config.screenWidthDp, config.screenHeightDp)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        fit()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean("installWhenReady", installWhenReady)
    }

    override fun onResume() {
        super.onResume()
        Download.listener = { show() }
        show()
    }

    override fun onPause() {
        Download.listener = null
        super.onPause()
    }

    override fun finish() {
        super.finish()
        @Suppress("DEPRECATION")
        overridePendingTransition(R.anim.page_back_in, R.anim.page_back_out)
    }

    private fun ask() {
        failedToAsk = false
        show()
        val app = applicationContext
        val current = Updates.current(this)
        thread {
            val found = try { Updates.missed(app, current) } catch (e: Exception) { null }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                failedToAsk = found == null
                if (found != null) {
                    newest = found.firstOrNull()
                    newest?.let { Download.look(app, it) }
                    write(found, current)
                }
                show()
            }
        }
    }

    private fun write(releases: List<Release>, current: String) {
        val title = findViewById<TextView>(R.id.updateTitle)
        val sub = findViewById<TextView>(R.id.updateSub)
        title.text = releases.firstOrNull()?.let { "Version ${it.version} is out" } ?: "You're up to date"
        sub.text = "You have $current."
        list.removeAllViews()
        releases.forEach { r ->
            val card = layoutInflater.inflate(R.layout.item_release, list, false)
            card.findViewById<TextView>(R.id.releaseVersion).text = "Version ${r.version}"
            card.findViewById<TextView>(R.id.releaseDate).text = r.date
            card.findViewById<TextView>(R.id.releaseNotes).text = notes(r.notes)
            list.addView(card)
        }
    }

    /** The few bits of Markdown the release notes use: bullets, bold, and lines wrapped by hand. */
    private fun notes(markdown: String): CharSequence {
        val blocks = mutableListOf<Pair<Boolean, String>>()  // bullet?, text
        var open = false
        markdown.replace("\r", "").lines().forEach { raw ->
            val line = raw.trim()
            when {
                line.isEmpty() -> open = false
                line.startsWith("- ") || line.startsWith("* ") -> { blocks.add(true to line.drop(2)); open = true }
                line.startsWith("#") -> { blocks.add(false to "**" + line.trimStart('#', ' ') + "**"); open = false }
                open && blocks.isNotEmpty() -> blocks[blocks.lastIndex] = blocks.last().first to blocks.last().second + " " + line
                else -> { blocks.add(false to line); open = true }
            }
        }
        val out = SpannableStringBuilder()
        blocks.forEachIndexed { i, (bullet, text) ->
            if (i > 0) out.append(if (bullet && blocks[i - 1].first) "\n" else "\n\n")
            val start = out.length
            val plain = text.replace(Regex("""\[([^\]]*)\]\([^)]*\)"""), "$1").replace("`", "")
            plain.split("**").forEachIndexed { part, piece ->
                val from = out.length
                out.append(piece)
                if (part % 2 == 1) out.setSpan(StyleSpan(Typeface.BOLD), from, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
            if (bullet) out.setSpan(BulletSpan(dp(8)), start, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        return out
    }

    private fun show() {
        val r = newest
        var label: String? = "Download"
        var said = ""
        var progress = 100
        var enabled = true
        when {
            failedToAsk -> { label = "Try again"; said = "Couldn't reach GitHub. Check the internet and try again." }
            r == null -> {
                // still asking, or nothing newer after all
                label = if (list.childCount == 0 && findViewById<TextView>(R.id.updateSub).text.isEmpty()) "Checking…" else null
                enabled = false
            }
            r.apk == null -> { label = "Open the Releases page"; said = "This release has no Android app attached yet." }
            Download.state == Download.State.RUNNING -> {
                label = "Downloading… ${Download.percent}%"
                progress = Download.percent
                enabled = false
            }
            Download.state == Download.State.READY -> label = "Install"
            Download.state == Download.State.FAILED -> said = "The download didn't finish. Tap to try again."
        }
        button.visibility = if (label == null) View.GONE else View.VISIBLE
        button.text = label
        button.isEnabled = enabled
        fill.share = progress / 100f
        note.text = said
        note.visibility = if (said.isEmpty()) View.GONE else View.VISIBLE
        if (installWhenReady && r != null && Download.state == Download.State.READY) {
            installWhenReady = false
            install()
        } else if (Download.state == Download.State.FAILED) installWhenReady = false
    }

    private fun act() {
        val r = newest
        when {
            failedToAsk -> ask()
            r == null -> Unit
            r.apk == null -> open(Intent(Intent.ACTION_VIEW, Uri.parse(Updates.PAGE)))
            Download.state == Download.State.READY -> install()
            else -> { installWhenReady = true; Download.start(this, r) }
        }
    }

    /** Opens Android's own "update this app?" box. Closing it leaves the button saying Install. */
    private fun install() {
        val r = newest ?: return
        if (!packageManager.canRequestPackageInstalls()) {
            try {
                allow.launch(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
            } catch (e: Exception) {
                showSnack(findViewById(R.id.updatePage), "Allow installs for TailPrint Time in Android's settings")
            }
            return
        }
        val apk = FileProvider.getUriForFile(this, "$packageName.updates", Download.file(this, r.version))
        open(
            Intent(Intent.ACTION_VIEW)
                .setDataAndType(apk, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        )
    }

    private fun open(intent: Intent) {
        try {
            startActivity(intent)
        } catch (e: Exception) {
            showSnack(findViewById(R.id.updatePage), "This device can't open that")
        }
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    /** The pill: a gradient that fills from the left over a quiet track while downloading. */
    private class Fill(track: Int, private val from: Int, private val to: Int) : Drawable() {
        var share = 1f
            set(value) { field = value; invalidateSelf() }
        private val back = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = track }
        private val front = Paint(Paint.ANTI_ALIAS_FLAG)
        private val pill = Path()

        override fun onBoundsChange(bounds: android.graphics.Rect) {
            val radius = bounds.height() / 2f
            pill.reset()
            pill.addRoundRect(RectF(bounds), radius, radius, Path.Direction.CW)
            front.shader = LinearGradient(bounds.left.toFloat(), 0f, bounds.right.toFloat(), 0f, from, to, Shader.TileMode.CLAMP)
        }

        override fun draw(canvas: Canvas) {
            canvas.drawPath(pill, back)
            canvas.save()
            canvas.clipPath(pill)
            canvas.drawRect(bounds.left.toFloat(), bounds.top.toFloat(), bounds.left + bounds.width() * share, bounds.bottom.toFloat(), front)
            canvas.restore()
        }

        override fun setAlpha(alpha: Int) = Unit
        override fun setColorFilter(filter: ColorFilter?) = Unit
        @Deprecated("Deprecated in Java")
        override fun getOpacity() = PixelFormat.TRANSLUCENT
    }
}
