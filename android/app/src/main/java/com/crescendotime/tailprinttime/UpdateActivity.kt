package com.crescendotime.tailprinttime

import android.content.Intent
import android.content.res.Configuration
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.BulletSpan
import android.text.style.StyleSpan
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.graphics.ColorUtils
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import kotlin.concurrent.thread

/** What changed in every version this phone missed, and the button that downloads and installs the newest. */
class UpdateActivity : AppCompatActivity() {
    private lateinit var button: ProgressPill
    private lateinit var note: TextView
    private lateinit var list: LinearLayout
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
        darkBarIcons(!night)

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

        findViewById<View>(R.id.updateFade).background = fade()
        button.setOnClickListener { act() }
        findViewById<View>(R.id.updateBack).setOnClickListener { finish() }
        ask()
    }

    /** Very big windows are drawn larger here as on the home page. */
    private fun fit() {
        val config = resources.configuration
        val scale = BigScreen.scale(config.screenWidthDp, config.screenHeightDp)
        findViewById<ScaleFrame>(R.id.updateScale).factor = scale
        // tablets and wide windows: a "Back" pill beside the title; a phone has the arrow alone
        val big = config.screenWidthDp >= 600
        findViewById<TextView>(R.id.updateBack).apply {
            text = if (big) "‹  Back" else "‹"
            textSize = if (big) 15f else 34f
            setBackgroundResource(if (big) R.drawable.bg_chip else 0)
            setPadding(dp(if (big) 16 else 0), 0, dp(if (big) 16 else 0), 0)
        }
    }

    /** What scrolls under the button fades into the page instead of being cut off. */
    private fun fade(): GradientDrawable {
        val page = ContextCompat.getColor(this, R.color.page_bg)
        val colors = IntArray(9) {
            val x = it / 8f
            ColorUtils.setAlphaComponent(page, (x * x * (3 - 2 * x) * 255).toInt())
        }
        return GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, colors)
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
        list.removeAllViews()
        val top = releases.firstOrNull()
        val head = layoutInflater.inflate(R.layout.item_update_head, list, false)
        head.findViewById<ImageView>(R.id.headSign).clipToOutline = true
        head.findViewById<TextView>(R.id.headTitle).text = top?.let { "Version ${it.version}" } ?: "You're up to date"
        val size = top?.takeIf { it.size > 0 && !BuildConfig.PLAY_STORE }?.let { " · ${maxOf(1L, (it.size + 500_000) / 1_000_000)} MB" } ?: ""
        head.findViewById<TextView>(R.id.headSub).text = "You have $current$size"
        head.findViewById<View>(R.id.headCaption).visibility = if (top == null) View.GONE else View.VISIBLE
        list.addView(head)
        releases.forEach { r ->
            val item = layoutInflater.inflate(R.layout.item_release, list, false)
            item.findViewById<TextView>(R.id.releaseVersion).text = r.version
            item.findViewById<TextView>(R.id.releaseDate).text = date(r.date)
            item.findViewById<TextView>(R.id.releaseNotes).text = notes(r.notes)
            list.addView(item)
        }
    }

    private fun date(iso: String): String = try {
        LocalDate.parse(iso).format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM))
    } catch (e: Exception) { iso }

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
                label = if (list.childCount == 0) "Checking…" else null
                enabled = false
            }
            BuildConfig.PLAY_STORE -> label = "Open Google Play"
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
        button.label = label.orEmpty()
        button.isEnabled = enabled
        button.share = progress / 100f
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
            // Google Play installs its own updates
            BuildConfig.PLAY_STORE -> open(Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=$packageName")))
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
}
