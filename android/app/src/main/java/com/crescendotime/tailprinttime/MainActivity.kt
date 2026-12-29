package com.crescendotime.tailprinttime

import android.Manifest
import android.content.ComponentName
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.TextUtils
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.Toolbar
import androidx.core.content.ContextCompat
import androidx.core.graphics.ColorUtils
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.doOnPreDraw
import androidx.core.view.updateLayoutParams
import androidx.core.view.updatePadding
import androidx.core.widget.NestedScrollView
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout
import com.google.android.material.appbar.AppBarLayout
import com.google.android.material.appbar.CollapsingToolbarLayout
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.textfield.TextInputEditText
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlin.math.roundToInt

private data class Health(val ok: Boolean, val text: String, val more: String = "")

class MainActivity : AppCompatActivity() {
    private companion object {
        const val LOGO_TOP = 0.14f   // where the sign's lettering starts, as a share of the picture's height
        const val FADE_FROM = 0.70f  // where the fade into the page starts, as a share of the same
        const val FADE_STEPS = 12
    }

    private lateinit var root: View
    private lateinit var toolbar: Toolbar
    private lateinit var serversBox: LinearLayout
    private lateinit var addCard: TextView
    private lateinit var printSwitch: MaterialSwitch
    private lateinit var printState: TextView
    private lateinit var swipe: SwipeRefreshLayout
    private lateinit var scroll: NestedScrollView
    private var headerOffset = 0
    private var pullFromTop = false  // was the page fully at the top when this touch began?
    private var healthRound = 0
    private var watch: Watch? = null
    private var started = false
    private val health = HashMap<String, Health>()
    private var lastCollapsed: Boolean? = null
    private var wide = false  // no logo above the page: it is beside it, or in the menu
    private var shape = BigScreen.NO
    private var columnMax = 600  // dp the page is allowed to stretch to
    private var barsTop = 0
    private var barsBottom = 0
    private var arranged: List<Int>? = null  // window size and top inset applyWindow() last laid out for
    private var openSheet: BottomSheetDialog? = null
    private var sheetState: (() -> Bundle)? = null  // what is typed in the open server sheet

    private val askToNotify = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        setContentView(R.layout.activity_main)

        root = findViewById(R.id.root)
        toolbar = findViewById(R.id.toolbar)
        serversBox = findViewById(R.id.serversBox)
        addCard = findViewById(R.id.addCard)
        printSwitch = findViewById(R.id.printSwitch)
        printState = findViewById(R.id.printState)
        val appbar = findViewById<AppBarLayout>(R.id.appbar)
        val collapsing = findViewById<CollapsingToolbarLayout>(R.id.collapsing)
        val titleBox = findViewById<View>(R.id.titleBox)
        val content = findViewById<View>(R.id.content)
        val frame = findViewById<View>(R.id.frame)
        val barBg = findViewById<View>(R.id.barBg)

        // Pull down to check the servers again. Only a pull that starts with the header fully open and the
        // page at the top counts, so the swipe that opens the header can't also refresh.
        scroll = findViewById(R.id.scroll)
        swipe = findViewById(R.id.swipe)
        swipe.setColorSchemeResources(R.color.accent)
        swipe.setProgressBackgroundColorSchemeResource(R.color.card_bg)
        swipe.setOnChildScrollUpCallback { _, _ -> !pullFromTop || !atTop() }
        swipe.setOnRefreshListener {
            refreshHealth()
            checkForUpdate(pulled = true)
        }

        ViewCompat.setOnApplyWindowInsetsListener(frame) { _, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            barsTop = bars.top
            barsBottom = bars.bottom
            frame.updatePadding(left = bars.left, right = bars.right)  // side nav bar or camera in landscape
            toolbar.updateLayoutParams<ViewGroup.MarginLayoutParams> { topMargin = bars.top }
            swipe.setProgressViewOffset(false, bars.top - dp(40), bars.top + dp(24))  // below the status bar
            content.updatePadding(bottom = bottomRoom())
            findViewById<View>(R.id.sidebar).updatePadding(top = bars.top + dp(12), bottom = bars.bottom + dp(12))
            findViewById<View>(R.id.dock).updateLayoutParams<ViewGroup.MarginLayoutParams> {
                bottomMargin = bars.bottom + dp(16)
            }
            findViewById<View>(R.id.logoPane).updateLayoutParams<ViewGroup.MarginLayoutParams> {
                topMargin = bars.top + dp(20)
                bottomMargin = bars.bottom + dp(20)
            }
            applyWindow()
            insets
        }
        // keep the page a readable width, however wide the window is dragged
        scroll.addOnLayoutChangeListener { _, left, _, right, _, _, _, _, _ ->
            val side = maxOf(dp(20), (right - left - dp(columnMax)) / 2)
            if (content.paddingLeft != side) content.post { content.updatePadding(left = side, right = side) }
        }
        findViewById<View>(R.id.heroFade).background = heroFade()
        applyWindow()

        appbar.addOnOffsetChangedListener { ab, offset ->
            headerOffset = offset
            val range = ab.totalScrollRange.coerceAtLeast(1)
            val frac = (-offset.toFloat() / range).coerceIn(0f, 1f)
            // the sign sinks (parallax) and fades as a whole, so the bar never cuts a straight edge across it
            findViewById<View>(R.id.heroBox).alpha = (1f - frac / 0.55f).coerceIn(0f, 1f)
            titleBox.alpha = ((frac - 0.55f) / 0.35f).coerceIn(0f, 1f)
            // solid before the title shows, so it never sits on the logo
            barBg.alpha = if (wide) 1f else ((frac - 0.45f) / 0.35f).coerceIn(0f, 1f)
            updateBars(wide || frac > 0.3f)  // the sign is half faded here
        }

        findViewById<View>(R.id.btnScan).setOnClickListener { scanQr() }
        findViewById<View>(R.id.updateBanner).setOnClickListener {
            startActivity(Intent(this, UpdateActivity::class.java))
            @Suppress("DEPRECATION")
            overridePendingTransition(R.anim.page_in, R.anim.page_under)
        }
        findViewById<View>(R.id.btnAdd).setOnClickListener { showServerSheet(null) }
        addCard.setOnClickListener { showServerSheet(null) }
        for (id in listOf(R.id.cardWaiting, R.id.sideWaiting, R.id.dockWaiting)) {
            findViewById<View>(id).setOnClickListener {
                val open = Intent(this, WaitingActivity::class.java).putExtra(WaitingActivity.FROM_HOME, true)
                // from the menu it is a change of page, not a new screen sliding in
                if (id != R.id.cardWaiting) open.addFlags(Intent.FLAG_ACTIVITY_NO_ANIMATION)
                startActivity(open)
            }
        }
        for (id in listOf(R.id.sideHome, R.id.dockHome)) {
            findViewById<View>(id).setOnClickListener {
                scroll.smoothScrollTo(0, 0)
                appbar.setExpanded(true, true)
            }
        }
        findViewById<View>(R.id.rowPrintSettings).setOnClickListener { openPrintSettings() }
        findViewById<View>(R.id.cardPrintService).setOnClickListener { openPrintSettings() }
        findViewById<View>(R.id.btnKofi).setOnClickListener { openUrl("https://ko-fi.com/coffeetime_with_crescendo") }
        findViewById<View>(R.id.btnPaypal).setOnClickListener { openUrl("https://paypal.me/CrescendoCoffeeTime") }
        findViewById<View>(R.id.btnReddit).setOnClickListener { openUrl("https://www.reddit.com/r/CrescendoTime/") }
        // Google Play: one tip button (Ko-fi), and it says that a tip buys nothing
        if (BuildConfig.PLAY_STORE) {
            findViewById<View>(R.id.btnPaypal).visibility = View.GONE
            findViewById<View>(R.id.kofiLogo).visibility = View.GONE
            findViewById<View>(R.id.tipContent).visibility = View.VISIBLE
            // on a narrow phone, two short lines: text that wraps by itself leaves the margins uneven
            findViewById<TextView>(R.id.tipLabel).addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ ->
                val label = v as TextView
                if (label.lineCount > 1 && '\n' !in label.text) label.post { label.text = "Tip the\ndeveloper" }
            }
            findViewById<TextView>(R.id.supportText).text =
                "If it saved you a trip to the printer, buy me a coffee. Tips are 100% voluntary and unlock nothing in the app."
        }

        val version = try { packageManager.getPackageInfo(packageName, 0).versionName } catch (e: Exception) { "" }
        findViewById<TextView>(R.id.footer).text = "Made by Crescendo_BLYAT · v$version"
        // Play wants the privacy policy inside the app as well as in the store listing
        if (BuildConfig.PLAY_STORE) findViewById<TextView>(R.id.footer).apply {
            append("\nPrivacy policy")
            setOnClickListener { openUrl("https://github.com/Crescendo-BLYAT/tailprint-time/blob/main/docs/play/privacy-policy.md") }
        }
        BigMenu.select(this, waiting = false)
        Work.watchForUpdates(this)
        // for the new-version notice; asked once, here or at the first share
        if (savedInstanceState == null && Build.VERSION.SDK_INT >= 33 && !Notify.allowed(this) && Prefs.firstNotifyAsk(this)) {
            askToNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        // Moving between the phone and DeX, or switching dark mode, rebuilds the screen: put the sheet back
        val typed = savedInstanceState?.getBundle("sheet")
        if (typed != null) {
            showServerSheet(Prefs.servers(this).firstOrNull { it.url == typed.getString("editing") }, typed)
        }
        // a rebuild hands us the old intent again, which would undo later edits to that pairing
        if (savedInstanceState == null) intent?.data?.let { applyPairing(it) }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (openSheet?.isShowing == true) sheetState?.let { outState.putBundle("sheet", it()) }
    }

    override fun onDestroy() {
        openSheet?.dismiss()
        super.onDestroy()
    }

    private fun atTop() = headerOffset == 0 && !scroll.canScrollVertically(-1)

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (ev.actionMasked == MotionEvent.ACTION_DOWN) pullFromTop = atTop()
        return super.dispatchTouchEvent(ev)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.data?.let { applyPairing(it) }
    }

    override fun onResume() {
        super.onResume()
        renderServers()
        refreshHealth()
        checkForUpdate()
        updatePrintSwitch()
        val saved = Prefs.sheetsSaved(this)
        findViewById<TextView>(R.id.savedCount).apply {
            visibility = if (saved > 0) View.VISIBLE else View.GONE
            show(Prefs.savedText(saved), R.drawable.ic_mark_leaf)
        }
        if (Sender.kept(this).isNotEmpty()) Work.sendLater(this)
    }

    /** The banner for a newer release: what was last heard at once, then GitHub if it is time to ask again. */
    private fun checkForUpdate(pulled: Boolean = false) {
        val app = applicationContext
        val current = Updates.current(app)
        if (Updates.known(app, current) == null) {  // installed, or never needed
            Download.tidy(app)
            Notify.updated(app)
        }
        fun show(latest: String?) {
            findViewById<View>(R.id.updateBanner).visibility = if (latest == null) View.GONE else View.VISIBLE
            if (latest != null) {
                findViewById<TextView>(R.id.updateText).text = "Version $latest is out"
                findViewById<TextView>(R.id.updateCurrent).text = "You have $current."
            }
        }
        show(Updates.known(app, current))
        Thread {
            val latest = Updates.check(app, current, pulled)
            runOnUiThread { if (!isFinishing && !isDestroyed) show(latest) }
        }.start()
    }

    // ------------------------------------------------------------------ chrome
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    /**
     * Fits the header to the window, which DeX, split screen and rotation resize while the app runs.
     * Big windows (tablets, DeX) get the menu at the side or along the bottom, see [BigScreen].
     * Smaller ones keep the logo above the page; from 720dp (a phone sideways) it sits beside it.
     */
    private fun applyWindow() {
        val config = resources.configuration
        // The insets arrive again without anything moving (on some phones whenever the status bar icons
        // change colour). Opening the header on those made it flip between the logo and the title bar.
        val size = listOf(config.screenWidthDp, config.screenHeightDp, barsTop)
        if (size == arranged) return
        arranged = size
        // very big windows are drawn larger, so from here on the sizes are what the layout gets
        val scale = BigScreen.scale(config.screenWidthDp, config.screenHeightDp)
        findViewById<ScaleFrame>(R.id.mainScale).factor = scale
        val widthDp = (config.screenWidthDp / scale).toInt()
        val heightDp = (config.screenHeightDp / scale).toInt()
        val width = dp(widthDp)
        shape = BigScreen.of(widthDp, heightDp)
        val side = shape == BigScreen.SIDE
        wide = side || (shape == BigScreen.NO && widthDp >= 720)
        arrange(widthDp, heightDp)

        val pane = findViewById<View>(R.id.logoPane)
        pane.visibility = if (wide && !side) View.VISIBLE else View.GONE
        pane.updateLayoutParams { this.width = minOf((width * 0.42f).toInt(), dp(520)) }

        val header = if (wide) View.GONE else View.VISIBLE
        findViewById<View>(R.id.heroBox).apply { visibility = header; alpha = 1f }  // open again after this
        findViewById<View>(R.id.heroFade).visibility = header
        toolbar.visibility = header

        // The sign is a square that fades into the page from just under the printer, over "TIME", down to its
        // bottom edge. The top of "TailPrint" starts below the status bar or camera cut-out.
        val squareWidth = if (width > 0) width else resources.displayMetrics.widthPixels
        val clear = barsTop + dp(8)
        // leave room for the page on short windows, and for both halves of it under a tablet's sign
        val part = if (shape == BigScreen.DOCK) 0.42f else 0.6f
        val maxHeight = (dp(heightDp) * part).toInt()
        val logo = minOf(squareWidth, maxHeight, ((maxHeight - clear) / (1 - LOGO_TOP)).toInt())
            .coerceAtLeast(dp(120))
        val shift = (clear - (logo * LOGO_TOP).toInt()).coerceAtLeast(0)
        val height = shift + logo
        val fade = logo - (logo * FADE_FROM).toInt()
        val collapsing = findViewById<CollapsingToolbarLayout>(R.id.collapsing)
        collapsing.updateLayoutParams { this.height = if (wide) barsTop else height }
        collapsing.minimumHeight = if (wide) barsTop else dp(56) + barsTop
        findViewById<View>(R.id.barBg).apply {
            updateLayoutParams { this.height = if (wide) barsTop else dp(56) + barsTop }
            alpha = if (wide) 1f else 0f  // the header is open again after this
        }
        findViewById<View>(R.id.titleBox).alpha = 0f
        findViewById<ImageView>(R.id.hero).updateLayoutParams<FrameLayout.LayoutParams> {
            this.width = logo
            this.height = logo
            topMargin = shift
        }
        findViewById<View>(R.id.heroFade).updateLayoutParams { this.height = fade }

        findViewById<AppBarLayout>(R.id.appbar).setExpanded(true, false)
        // back to the top with it, or a resized window hides the scan button under the open header
        scroll.scrollTo(0, 0)
        lastCollapsed = null
        updateBars(wide)
    }

    /** Room under the page for the navigation bar, and for the dock when it floats there. */
    private fun bottomRoom() = barsBottom + dp(if (shape == BigScreen.DOCK) 104 else 32)

    /** Moves the page's parts to where this size of window wants them. Sizes come from the window alone. */
    private fun arrange(widthDp: Int, heightDp: Int) {
        val side = shape == BigScreen.SIDE
        val big = shape != BigScreen.NO
        val pageWidth = widthDp - if (side) 260 else 0
        val two = big && pageWidth >= 600
        // the scan button and the flat update banner need more room than two columns of cards
        val flat = big && pageWidth >= 640
        columnMax = if (two) 1200 else 600

        BigMenu.show(this, shape, heightDp)
        findViewById<View>(R.id.cardWaiting).visibility = if (big) View.GONE else View.VISIBLE
        findViewById<View>(R.id.footer).visibility = if (side && !BuildConfig.PLAY_STORE) View.GONE else View.VISIBLE

        val content = findViewById<LinearLayout>(R.id.content)
        val edge = maxOf(dp(20), (dp(pageWidth) - dp(columnMax)) / 2)
        content.updatePadding(left = edge, right = edge, top = dp(if (side) 16 else 4), bottom = bottomRoom())

        // beside the menu the warning comes first; otherwise it follows the scan button, as on the phone
        val lead = findViewById<LinearLayout>(R.id.lead)
        val banner = findViewById<LinearLayout>(R.id.updateBanner)
        content.removeView(banner)
        content.addView(banner, content.indexOfChild(lead) + if (side) 0 else 1)
        banner.updateLayoutParams<ViewGroup.MarginLayoutParams> {
            topMargin = dp(if (side) 0 else 16)
            bottomMargin = dp(if (side) 16 else 0)
        }

        val leadRow = side && two
        lead.orientation = if (leadRow) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        lead.gravity = Gravity.CENTER
        findViewById<View>(R.id.intro).layoutParams = halves(leadRow)
        findViewById<View>(R.id.btnScan).layoutParams = halves(leadRow).apply {
            height = dp(64)
            // in a row a top margin would push the button out of the row and cut it off
            topMargin = dp(if (leadRow) 0 else 16)
            if (leadRow) marginStart = dp(24)
            else if (big) {
                width = minOf(dp(600), dp(pageWidth - 40))
                gravity = Gravity.CENTER_HORIZONTAL
            }
        }

        banner.orientation = if (flat) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        banner.gravity = Gravity.CENTER_VERTICAL
        findViewById<View>(R.id.updateRow).layoutParams = halves(flat)
        findViewById<View>(R.id.updateGo).apply {
            setPadding(dp(if (flat) 24 else 0), 0, dp(if (flat) 24 else 0), 0)
            layoutParams = LinearLayout.LayoutParams(
                if (flat) LinearLayout.LayoutParams.WRAP_CONTENT else LinearLayout.LayoutParams.MATCH_PARENT, dp(44)
            ).apply { if (flat) marginStart = dp(16) else topMargin = dp(12) }
        }

        findViewById<LinearLayout>(R.id.columns).orientation = if (two) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        findViewById<View>(R.id.colServers).layoutParams = halves(two)
        findViewById<View>(R.id.colMore).layoutParams = halves(two).apply { if (two) marginStart = dp(24) }
    }

    /** Equal shares of a row, or the full width in a column. */
    private fun halves(row: Boolean) = LinearLayout.LayoutParams(
        if (row) 0 else LinearLayout.LayoutParams.MATCH_PARENT,
        LinearLayout.LayoutParams.WRAP_CONTENT, if (row) 1f else 0f
    )

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        applyWindow()
    }

    /**
     * Clear to the page colour along a smoothstep curve, so neither end of the fade shows as a line.
     * Three-stop XML gradients can't draw that curve.
     */
    private fun heroFade(): Drawable {
        val page = ContextCompat.getColor(this, R.color.page_bg)
        val colors = IntArray(FADE_STEPS + 1) {
            val t = it.toFloat() / FADE_STEPS
            ColorUtils.setAlphaComponent(page, (t * t * (3 - 2 * t) * 255).roundToInt())
        }
        val fade = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, colors)
        // a solid last couple of pixels: rounding could leave one dark row of the picture under the header
        return LayerDrawable(arrayOf(fade, ColorDrawable(page))).apply {
            setLayerGravity(1, Gravity.BOTTOM or Gravity.FILL_HORIZONTAL)
            setLayerHeight(1, 2)
        }
    }

    /** F5 or Ctrl+R checks the servers again: pulling down is awkward with a mouse. */
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (keyCode == KeyEvent.KEYCODE_F5 || (keyCode == KeyEvent.KEYCODE_R && event.isCtrlPressed)) {
            swipe.isRefreshing = true
            refreshHealth()
            checkForUpdate(pulled = true)
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    /** Light status-bar icons over the dark logo; dark icons once the header has collapsed (light theme). */
    private fun updateBars(collapsed: Boolean) {
        if (lastCollapsed == collapsed) return
        lastCollapsed = collapsed
        val night = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES
        darkBarIcons(collapsed && !night)
    }

    private fun snack(text: String, icon: Int = 0) = showSnack(root, text, icon)

    private fun openUrl(url: String) {
        try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } catch (e: Exception) { snack("No browser found") }
    }

    private fun openPrintSettings() {
        try {
            startActivity(Intent(Settings.ACTION_PRINT_SETTINGS))
        } catch (e: Exception) {
            snack("Open Settings and search for “Printing”, then turn on TailPrint Time")
        }
    }

    /**
     * Whether Android has our print service switched on, or null if this phone won't say. Installed
     * print services are on by default (minSdk 26), and Android only lists the ones turned off.
     * The old "enabled_print_services" list has been unused since Android 7.
     */
    private fun printServiceEnabled(): Boolean? = try {
        val ours = ComponentName(this, TailPrintService::class.java)
        (Settings.Secure.getString(contentResolver, "disabled_print_services") ?: "")
            .split(':')
            .none { ComponentName.unflattenFromString(it) == ours }
    } catch (e: SecurityException) {
        null
    }

    private fun updatePrintSwitch() {
        val on = printServiceEnabled()
        // no switch rather than one that could be wrong
        printSwitch.visibility = if (on == null) View.GONE else View.VISIBLE
        printSwitch.isChecked = on == true
        printState.text = when (on) {
            true -> "On · printers show in Chrome, Gallery, Docs…"
            false -> "Off · tap to turn on"
            null -> "Tap to check in Android settings"
        }
    }

    // ------------------------------------------------------------------ servers
    private fun renderServers() {
        serversBox.removeAllViews()
        val servers = Prefs.servers(this)
        servers.forEach { s ->
            val v = layoutInflater.inflate(R.layout.item_server, serversBox, false)
            v.findViewById<TextView>(R.id.name).text = ownLine(this, s.name.ifBlank { s.url })
            v.findViewById<TextView>(R.id.address).text = s.url
            val pi = s.name.contains("pi", ignoreCase = true) || s.name.contains("raspberry", ignoreCase = true)
            v.findViewById<ImageView>(R.id.tileIcon)
                .setImageResource(if (pi) R.drawable.ic_mark_chip else R.drawable.ic_mark_laptop)
            val h = health[s.url]
            val dot = v.findViewById<View>(R.id.dot)
            val status = v.findViewById<TextView>(R.id.status)
            when {
                h == null -> {
                    dot.backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this, R.color.text_secondary))
                    status.text = "Checking…"
                }
                h.ok -> {
                    dot.backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this, R.color.green))
                    status.text = h.text + h.more
                    // the count of the other printers stays: the name gives way to it
                    if (h.more.isNotEmpty()) status.doOnPreDraw {
                        val room = status.width - status.paint.measureText(h.more)
                        val name = TextUtils.ellipsize(h.text, status.paint, room, TextUtils.TruncateAt.END)
                        status.text = "$name${h.more}"
                    }
                }
                else -> {
                    dot.backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this, R.color.red))
                    status.text = h.text
                    status.isSingleLine = false // an error is read to the end
                }
            }
            v.setOnClickListener { showServerSheet(s) }
            serversBox.addView(v)
        }
        addCard.text = if (servers.isEmpty()) "＋  Add your first server" else "＋  Add another server"
    }

    /** Asks every server at once, so one that is off doesn't hold up the others. */
    private fun refreshHealth() {
        val list = Prefs.servers(this)
        val round = ++healthRound  // answers from an earlier check are dropped
        var pending = list.size    // only touched on the UI thread
        if (pending == 0) swipe.isRefreshing = false
        if (started) watchServers(list)
        for (s in list) checkServer(s, round) { if (--pending == 0) swipe.isRefreshing = false }
    }

    /** Asks one server how it is; the answer is dropped if a newer full check has started meanwhile. */
    private fun checkServer(s: Server, round: Int, done: () -> Unit = {}) {
        Thread {
            var latest = ""
            val h = try {
                val answer = Api.printers(s)
                latest = answer.latest
                val names = answer.names
                when {
                    names.isEmpty() -> Health(true, "Online · no printers shared")
                    names.size == 1 -> Health(true, "Online · ${ownLine(this, names[0])}")
                    else -> Health(true, "Online · ${short(names[0])}", " +${names.size - 1}")
                }
            } catch (e: java.io.IOException) {
                Health(false, "Offline")  // switched off, asleep or not reachable
            } catch (e: Exception) {
                Health(false, e.message ?: "Offline")
            }
            runOnUiThread {
                if (round != healthRound || isFinishing) return@runOnUiThread
                health[s.url] = h
                renderServers()
                done()
                // the server knows of a newer version than this phone does
                if (Updates.hear(this, latest, Updates.current(this))) checkForUpdate()
            }
        }.start()
    }

    /** Keeps a live connection to each server while the app is on screen. */
    private fun watchServers(list: List<Server>) {
        fun key(servers: List<Server>) = servers.map { Triple(it.url, it.token, it.local) }
        val now = watch
        if (now != null && key(now.servers) == key(list)) return
        now?.stop()
        watch = Watch(list, changed = { s -> runOnUiThread { if (started) checkServer(s, healthRound) } }) { version ->
            runOnUiThread { if (started && Updates.hear(this, version, Updates.current(this))) checkForUpdate() }
        }
    }

    override fun onStart() {
        super.onStart()
        started = true  // onResume follows and connects
    }

    override fun onStop() {
        started = false
        watch?.stop()
        watch = null
        super.onStop()
    }

    private fun showServerSheet(existing: Server?, typed: Bundle? = null) {
        val sheet = BottomSheetDialog(this)
        val v = layoutInflater.inflate(R.layout.sheet_server, null)
        val fName = v.findViewById<TextInputEditText>(R.id.fName)
        val fUrl = v.findViewById<TextInputEditText>(R.id.fUrl)
        val fToken = v.findViewById<TextInputEditText>(R.id.fToken)
        val fLocal = v.findViewById<TextInputEditText>(R.id.fLocal)
        val err = v.findViewById<TextView>(R.id.sheetError)
        val remove = v.findViewById<View>(R.id.btnRemove)
        v.findViewById<TextView>(R.id.sheetTitle).text = if (existing == null) "Add a server" else "Edit server"
        if (existing != null) {
            fName.setText(existing.name); fUrl.setText(existing.url); fToken.setText(existing.token); fLocal.setText(existing.local)
            remove.visibility = View.VISIBLE
        }
        if (typed != null) {
            fName.setText(typed.getString("name"))
            fUrl.setText(typed.getString("url"))
            fToken.setText(typed.getString("token"))
            fLocal.setText(typed.getString("local"))
        }
        openSheet = sheet
        sheetState = {
            Bundle().apply {
                putString("editing", existing?.url)
                putString("name", fName.text.toString())
                putString("url", fUrl.text.toString())
                putString("token", fToken.text.toString())
                putString("local", fLocal.text.toString())
            }
        }
        v.findViewById<View>(R.id.btnSave).setOnClickListener {
            val local = fLocal.text.toString().trim()
            val url = fUrl.text.toString().trim().ifEmpty { local }   // with no Tailscale there is only the local one
            val token = fToken.text.toString().trim()
            if (url.isEmpty() || token.isEmpty()) {
                err.text = "Address (or Local IP) and token are required"
                err.visibility = View.VISIBLE
                return@setOnClickListener
            }
            Prefs.upsert(this, existing?.url, Server(fName.text.toString().trim().ifBlank { "Server" }, url, token, local))
            health.clear()
            sheet.dismiss()
            renderServers()
            refreshHealth()
        }
        remove.setOnClickListener {
            val target = existing ?: return@setOnClickListener
            MaterialAlertDialogBuilder(this)
                .setTitle("Remove ${short(target.name)}?")
                .setMessage("Its printers will disappear from the app and the Android print menu.")
                .setPositiveButton("Remove") { _, _ ->
                    Prefs.remove(this, target.url)
                    health.remove(target.url)
                    sheet.dismiss()
                    renderServers()
                    refreshHealth()
                }
                .setNegativeButton("Cancel", null)
                .show()
        }
        // Enter in the last field saves, for keyboard users
        fToken.setOnEditorActionListener { _, action, key ->
            if (action == EditorInfo.IME_ACTION_DONE ||
                (key?.keyCode == KeyEvent.KEYCODE_ENTER && key.action == KeyEvent.ACTION_DOWN)
            ) v.findViewById<View>(R.id.btnSave).performClick()
            true
        }
        sheet.setContentView(v)
        // fully open: half open would hide Save in landscape and DeX windows
        sheet.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        sheet.behavior.skipCollapsed = true
        sheet.show()
    }

    // ------------------------------------------------------------------ pairing
    private val scanner = registerForActivityResult(ScanContract()) { result ->
        val raw = result.contents
        if (raw != null) applyPairing(Uri.parse(raw)) else snack("Scan cancelled")
    }

    private fun scanQr() {
        scanner.launch(
            ScanOptions()
                .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                .setPrompt("Point the camera at the QR code on your computer")
                .setBeepEnabled(false)
                .setOrientationLocked(false)
        )
    }

    /** tailprint://pair?name=..&url=host:port&token=..&local=ip:port */
    private fun applyPairing(uri: Uri) {
        if (uri.scheme != "tailprint") {
            snack("That's not a TailPrint Time QR code")
            return
        }
        if (uri.host == "release") { // the QR on a printer, scanned with the pairing scanner
            startActivity(Intent(Intent.ACTION_VIEW, uri, this, WaitingActivity::class.java))
            return
        }
        val url = uri.getQueryParameter("url")
        val token = uri.getQueryParameter("token")
        if (url.isNullOrBlank() || token.isNullOrBlank()) {
            snack("Incomplete pairing code")
            return
        }
        val name = uri.getQueryParameter("name") ?: "My PC"
        Prefs.upsert(this, url, Server(name, url, token, uri.getQueryParameter("local").orEmpty()))
        health.clear()
        renderServers()
        refreshHealth()
        snack("Paired with ${short(name)}", R.drawable.ic_mark_sent)
    }
}
