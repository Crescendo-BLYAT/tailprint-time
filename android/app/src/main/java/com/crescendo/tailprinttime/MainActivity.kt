package com.crescendo.tailprinttime

import android.app.ActivityOptions
import android.content.ComponentName
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Rect
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.util.DisplayMetrics
import android.view.Display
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
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.Toolbar
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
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
import com.google.android.material.snackbar.Snackbar
import com.google.android.material.textfield.TextInputEditText
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlin.math.abs

private data class Health(val ok: Boolean, val text: String)

class MainActivity : AppCompatActivity() {
    private companion object {
        const val LOGO_TOP = 0.14f
        const val LOGO_BOTTOM = 0.89f
        const val SHAPED = "shaped"
        const val PHONE_WIDTH = 412         // dp: the screen the DeX page is laid out for
        const val PHONE_HEIGHT = 893
        const val PHONE_SHAPE = 19.5f / 9f  // height over width
        const val TITLE_BAR = 32            // dp the desktop window's own title bar takes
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
    private val health = HashMap<String, Health>()
    private var lastCollapsed: Boolean? = null
    private var wide = false  // logo beside the page instead of above it
    private var barsTop = 0
    private var phoneScale = 1f  // how much the DeX page is scaled
    private var arranged: List<Int>? = null  // window size and top inset applyWindow() last laid out for
    private var openSheet: BottomSheetDialog? = null
    private var sheetState: (() -> Bundle)? = null  // what is typed in the open server sheet

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        if (inDex() && savedInstanceState == null && reopenPhoneShaped()) return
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
        swipe.setOnRefreshListener { refreshHealth() }

        ViewCompat.setOnApplyWindowInsetsListener(frame) { _, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            barsTop = bars.top
            frame.updatePadding(left = bars.left, right = bars.right)  // side nav bar or camera in landscape
            toolbar.updateLayoutParams<ViewGroup.MarginLayoutParams> { topMargin = bars.top }
            swipe.setProgressViewOffset(false, bars.top - dp(40), bars.top + dp(24))  // below the status bar
            content.updatePadding(bottom = bars.bottom + dp(32))
            findViewById<View>(R.id.logoPane).updateLayoutParams<ViewGroup.MarginLayoutParams> {
                topMargin = bars.top + dp(20)
                bottomMargin = bars.bottom + dp(20)
            }
            applyWindow()
            insets
        }
        // keep the page a readable column, however wide the window is dragged
        scroll.addOnLayoutChangeListener { _, left, _, right, _, _, _, _, _ ->
            val side = maxOf(dp(20), (right - left - dp(600)) / 2)
            if (content.paddingLeft != side) content.post { content.updatePadding(left = side, right = side) }
        }
        if (inDex()) drawAsPhone()
        applyWindow()

        appbar.addOnOffsetChangedListener { ab, offset ->
            headerOffset = offset
            val range = ab.totalScrollRange.coerceAtLeast(1)
            val frac = (-offset.toFloat() / range).coerceIn(0f, 1f)
            titleBox.alpha = ((frac - 0.55f) / 0.35f).coerceIn(0f, 1f)
            // solid before the title and the dark status-bar icons show, so neither sits on the logo
            barBg.alpha = if (wide) 1f else ((frac - 0.45f) / 0.35f).coerceIn(0f, 1f)
            updateBars(wide || frac > 0.8f)
        }

        findViewById<View>(R.id.btnScan).setOnClickListener { scanQr() }
        findViewById<View>(R.id.updateBanner).setOnClickListener { openUrl(Updates.PAGE) }
        findViewById<View>(R.id.btnAdd).setOnClickListener { showServerSheet(null) }
        addCard.setOnClickListener { showServerSheet(null) }
        findViewById<View>(R.id.cardWaiting).setOnClickListener {
            startActivity(Intent(this, WaitingActivity::class.java))
        }
        findViewById<View>(R.id.rowPrintSettings).setOnClickListener { openPrintSettings() }
        findViewById<View>(R.id.cardPrintService).setOnClickListener { openPrintSettings() }
        findViewById<View>(R.id.btnKofi).setOnClickListener { openUrl("https://ko-fi.com/coffeetime_with_crescendo") }
        findViewById<View>(R.id.btnPaypal).setOnClickListener { openUrl("https://paypal.me/CrescendoCoffeeTime") }
        findViewById<View>(R.id.btnReddit).setOnClickListener { openUrl("https://www.reddit.com/r/CrescendoTime/") }

        val version = try { packageManager.getPackageInfo(packageName, 0).versionName } catch (e: Exception) { "" }
        findViewById<TextView>(R.id.footer).text = "Made by Crescendo_BLYAT · v$version"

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
            text = "🌱 ${Prefs.savedText(saved)}"
        }
        if (Sender.kept(this).isNotEmpty()) Work.sendLater(this)
    }

    /** The banner for a newer release: what was last heard at once, then GitHub if that is a day old. */
    private fun checkForUpdate() {
        val app = applicationContext
        val current = try { packageManager.getPackageInfo(packageName, 0).versionName ?: "" } catch (e: Exception) { "" }
        fun show(latest: String?) {
            findViewById<View>(R.id.updateBanner).visibility = if (latest == null) View.GONE else View.VISIBLE
            if (latest != null) {
                findViewById<TextView>(R.id.updateText).text = "Version $latest is out"
                findViewById<TextView>(R.id.updateCurrent).text = "You have $current."
            }
        }
        show(Updates.known(app, current))
        Thread {
            val latest = Updates.check(app, current)
            runOnUiThread { if (!isFinishing && !isDestroyed) show(latest) }
        }.start()
    }

    // ------------------------------------------------------------------ chrome
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    /**
     * Draws the page as a phone's screen, centred and scaled to fit the window, so it keeps that shape
     * however the window is dragged. DeX won't hold a window to it, so the space around stays plain.
     */
    private fun drawAsPhone() {
        val page = swipe
        val window = page.parent as ViewGroup
        page.layoutParams = FrameLayout.LayoutParams(dp(PHONE_WIDTH), dp(PHONE_HEIGHT), Gravity.CENTER)
        // the window's own bars are kept off the page here, so the page inside has none to make room for
        ViewCompat.setOnApplyWindowInsetsListener(window) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.updatePadding(bars.left, bars.top, bars.right, bars.bottom)
            WindowInsetsCompat.CONSUMED
        }
        window.addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ ->
            val w = (v.width - v.paddingLeft - v.paddingRight).toFloat()
            val h = (v.height - v.paddingTop - v.paddingBottom).toFloat()
            val scale = minOf(w / dp(PHONE_WIDTH), h / dp(PHONE_HEIGHT))
            if (scale <= 0f) return@addOnLayoutChangeListener
            phoneScale = scale
            // a child taller or wider than the window is centred on the window only if told so
            page.pivotX = dp(PHONE_WIDTH) / 2f
            page.pivotY = dp(PHONE_HEIGHT) / 2f
            page.scaleX = scale
            page.scaleY = scale
            page.translationX = (w - dp(PHONE_WIDTH)) / 2f - (page.left - v.paddingLeft)
            page.translationY = (h - dp(PHONE_HEIGHT)) / 2f - (page.top - v.paddingTop)
            v.post { openSheet?.let { fitSheet(it) } }  // an open sheet follows the new width
        }
    }

    /** In DeX a sheet is as wide as the page under it. */
    private fun fitSheet(sheet: BottomSheetDialog) {
        if (!inDex()) return
        sheet.behavior.maxWidth = (dp(PHONE_WIDTH) * phoneScale).toInt()
        sheet.findViewById<View>(com.google.android.material.R.id.design_bottom_sheet)?.requestLayout()
    }

    /**
     * DeX opens windows at a shape of its own choosing. Opens ours again as a window shaped like a
     * 19.5:9 phone, so the page fills it. The manifest can't ask for this without also putting black
     * bars on phones whose screens are another shape.
     */
    @Suppress("DEPRECATION")  // the replacements need Android 11
    private fun reopenPhoneShaped(): Boolean {
        if (intent.getBooleanExtra(SHAPED, false)) return false
        val config = resources.configuration
        val shape = config.screenHeightDp.toFloat() / config.screenWidthDp.coerceAtLeast(1)
        if (abs(shape - PHONE_SHAPE) < 0.05f) return false
        val screen = DisplayMetrics().also { windowManager.defaultDisplay.getRealMetrics(it) }
        val height = (screen.heightPixels * 0.85f).toInt()
        val width = ((height - dp(TITLE_BAR)) / PHONE_SHAPE).toInt()
        val left = (screen.widthPixels - width) / 2
        val top = (screen.heightPixels - height) / 3
        val bounds = ActivityOptions.makeBasic().setLaunchBounds(Rect(left, top, left + width, top + height))
        val again = Intent(intent).setClass(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
            .putExtra(SHAPED, true)
        finish()
        startActivity(again, bounds.toBundle())
        return true
    }

    /** Samsung DeX, or any other desktop or second screen. */
    @Suppress("DEPRECATION")  // the replacement needs Android 11
    private fun inDex() =
        (resources.configuration.uiMode and Configuration.UI_MODE_TYPE_MASK) == Configuration.UI_MODE_TYPE_DESK ||
            windowManager.defaultDisplay.displayId != Display.DEFAULT_DISPLAY

    /**
     * Fits the header to the window, which DeX, split screen and rotation resize while the app runs.
     * Narrow windows keep the logo above the page; from 720dp (landscape, DeX) it sits beside it.
     */
    private fun applyWindow() {
        val config = resources.configuration
        // in DeX the page is always laid out for a phone's screen, whatever the window measures
        val dex = inDex()
        val widthDp = if (dex) PHONE_WIDTH else config.screenWidthDp
        val heightDp = if (dex) PHONE_HEIGHT else config.screenHeightDp
        // The insets arrive again without anything moving (on some phones whenever the status bar icons
        // change colour). Opening the header on those made it flip between the logo and the title bar.
        val size = listOf(widthDp, heightDp, barsTop)
        if (size == arranged) return
        arranged = size
        val width = dp(widthDp)
        wide = widthDp >= 720

        val pane = findViewById<View>(R.id.logoPane)
        pane.visibility = if (wide) View.VISIBLE else View.GONE
        pane.updateLayoutParams { this.width = minOf((width * 0.42f).toInt(), dp(520)) }

        val header = if (wide) View.GONE else View.VISIBLE
        findViewById<View>(R.id.heroBox).visibility = header
        toolbar.visibility = header

        // The whole neon sign stays clear: it starts below the status bar or camera cut-out, and the fade
        // into the page only begins under "TIME". The picture's sign spans LOGO_TOP..LOGO_BOTTOM of its height.
        val squareWidth = if (width > 0) width else resources.displayMetrics.widthPixels
        val fade = dp(96)
        val clear = barsTop + dp(8)
        val maxHeight = (dp(heightDp) * 0.6f).toInt()  // leave room for the page on short windows
        val logo = minOf(
            squareWidth,
            ((maxHeight - fade) / LOGO_BOTTOM).toInt(),
            ((maxHeight - fade - clear) / (LOGO_BOTTOM - LOGO_TOP)).toInt()
        ).coerceAtLeast(dp(120))
        val shift = (clear - (logo * LOGO_TOP).toInt()).coerceAtLeast(0)
        val height = shift + (logo * LOGO_BOTTOM).toInt() + fade
        val collapsing = findViewById<CollapsingToolbarLayout>(R.id.collapsing)
        collapsing.updateLayoutParams { this.height = if (wide) barsTop else height }
        collapsing.minimumHeight = if (wide) barsTop else dp(56) + barsTop
        findViewById<View>(R.id.barBg).apply {
            updateLayoutParams { this.height = if (wide) barsTop else dp(56) + barsTop }
            if (wide) alpha = 1f
        }
        findViewById<ImageView>(R.id.hero).updateLayoutParams<FrameLayout.LayoutParams> {
            this.width = logo
            this.height = logo
            topMargin = shift
        }
        findViewById<View>(R.id.heroFade).updateLayoutParams { this.height = fade }

        findViewById<AppBarLayout>(R.id.appbar).setExpanded(true, false)
        lastCollapsed = null
        updateBars(wide)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (::swipe.isInitialized) applyWindow()  // not when we are reopening at another size
    }

    /** F5 or Ctrl+R checks the servers again: pulling down is awkward with a mouse. */
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (keyCode == KeyEvent.KEYCODE_F5 || (keyCode == KeyEvent.KEYCODE_R && event.isCtrlPressed)) {
            swipe.isRefreshing = true
            refreshHealth()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    /** Light status-bar icons over the dark logo; dark icons once the header has collapsed (light theme). */
    private fun updateBars(collapsed: Boolean) {
        if (lastCollapsed == collapsed) return
        lastCollapsed = collapsed
        val night = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES
        WindowCompat.getInsetsController(window, window.decorView).isAppearanceLightStatusBars = collapsed && !night
    }

    private fun snack(text: String) = Snackbar.make(root, text, Snackbar.LENGTH_SHORT).show()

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
        servers.forEachIndexed { i, s ->
            val v = layoutInflater.inflate(R.layout.item_server, serversBox, false)
            v.findViewById<TextView>(R.id.name).text = s.name.ifBlank { s.url }
            v.findViewById<TextView>(R.id.address).text = s.url
            val pi = s.name.contains("pi", ignoreCase = true) || s.name.contains("raspberry", ignoreCase = true)
            v.findViewById<View>(R.id.tile).setBackgroundResource(
                when {
                    pi -> R.drawable.bg_tile_green
                    i % 2 == 0 -> R.drawable.bg_tile_blue
                    else -> R.drawable.bg_tile_orange
                }
            )
            v.findViewById<ImageView>(R.id.tileIcon).setImageResource(if (pi) R.drawable.ic_chip else R.drawable.ic_laptop)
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
                    status.text = h.text
                }
                else -> {
                    dot.backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this, R.color.red))
                    status.text = h.text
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
        for (s in list) {
            Thread {
                val h = try {
                    val names = Api.printers(s).names
                    Health(
                        true,
                        when {
                            names.isEmpty() -> "Online · no printers shared"
                            names.size == 1 -> "Online · ${names[0]}"
                            else -> "Online · ${names[0]} +${names.size - 1}"
                        }
                    )
                } catch (e: java.io.IOException) {
                    Health(false, "Offline")  // switched off, asleep or not reachable
                } catch (e: Exception) {
                    Health(false, (e.message ?: "Offline").take(60))
                }
                runOnUiThread {
                    if (round != healthRound || isFinishing) return@runOnUiThread
                    health[s.url] = h
                    renderServers()
                    if (--pending == 0) swipe.isRefreshing = false
                }
            }.start()
        }
    }

    private fun showServerSheet(existing: Server?, typed: Bundle? = null) {
        val sheet = BottomSheetDialog(this)
        val v = layoutInflater.inflate(R.layout.sheet_server, null)
        val fName = v.findViewById<TextInputEditText>(R.id.fName)
        val fUrl = v.findViewById<TextInputEditText>(R.id.fUrl)
        val fToken = v.findViewById<TextInputEditText>(R.id.fToken)
        val err = v.findViewById<TextView>(R.id.sheetError)
        val remove = v.findViewById<View>(R.id.btnRemove)
        v.findViewById<TextView>(R.id.sheetTitle).text = if (existing == null) "Add a server" else "Edit server"
        if (existing != null) {
            fName.setText(existing.name); fUrl.setText(existing.url); fToken.setText(existing.token)
            remove.visibility = View.VISIBLE
        }
        if (typed != null) {
            fName.setText(typed.getString("name"))
            fUrl.setText(typed.getString("url"))
            fToken.setText(typed.getString("token"))
        }
        openSheet = sheet
        sheetState = {
            Bundle().apply {
                putString("editing", existing?.url)
                putString("name", fName.text.toString())
                putString("url", fUrl.text.toString())
                putString("token", fToken.text.toString())
            }
        }
        v.findViewById<View>(R.id.btnSave).setOnClickListener {
            val url = fUrl.text.toString().trim()
            val token = fToken.text.toString().trim()
            if (url.isEmpty() || token.isEmpty()) {
                err.text = "Address and token are required"
                err.visibility = View.VISIBLE
                return@setOnClickListener
            }
            Prefs.upsert(this, existing?.url, Server(fName.text.toString().trim().ifBlank { "Server" }, url, token))
            health.clear()
            sheet.dismiss()
            renderServers()
            refreshHealth()
        }
        remove.setOnClickListener {
            val target = existing ?: return@setOnClickListener
            MaterialAlertDialogBuilder(this)
                .setTitle("Remove ${target.name}?")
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
        fitSheet(sheet)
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

    /** tailprint://pair?name=..&url=host:port&token=.. */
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
        Prefs.upsert(this, url, Server(name, url, token))
        health.clear()
        renderServers()
        refreshHealth()
        snack("Paired with $name ✔")
    }
}
