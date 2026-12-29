package com.otomesaj.wa

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Shader
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.widget.GridLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.widget.NestedScrollView
import androidx.documentfile.provider.DocumentFile
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.bottomnavigation.BottomNavigationView
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.button.MaterialButton
import com.google.android.material.button.MaterialButtonToggleGroup
import com.google.android.material.card.MaterialCardView
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.floatingactionbutton.ExtendedFloatingActionButton
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.progressindicator.CircularProgressIndicator
import com.google.android.material.snackbar.Snackbar
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var store: Store
    private var contacts: List<Contact> = emptyList()
    private val checked = LinkedHashSet<Int>()
    private var listName = ""
    private var previewIndex = 0
    private var folderIndex: FileIndex? = null
    private var demo = false
    private var demoLive = false
    private var liveClosed = true
    private var lastSummaryShown = 0L
    private var loadedCountryCode = ""
    private var currentPage = R.id.nav_send
    private var sheetAdapter: ContactAdapter? = null

    private val cache = HashMap<Int, View>()
    private fun <T : View> f(id: Int): T {
        @Suppress("UNCHECKED_CAST")
        return cache.getOrPut(id) { findViewById(id) } as T
    }

    private val summaryValues = HashMap<String, TextView>()
    private val dateFmt = SimpleDateFormat("dd.MM.yyyy HH:mm", Locale("tr", "TR"))
    private val presets = mapOf(
        R.id.spSafe to Triple(45, 120, 20), R.id.spNormal to Triple(20, 45, 25), R.id.spFast to Triple(10, 20, 30)
    )

    private val pickSheet = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.sheetUri = uri
            loadContacts(uri, showWarnings = true)
        }
    }

    private val pickFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            try {
                contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            } catch (_: SecurityException) {
            }
            store.folderUri = uri
            refreshFolderIndex()
        }
    }

    private var afterPermission: (() -> Unit)? = null
    private val askPermissions = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        val smsDenied = res[Manifest.permission.SEND_SMS] == false
        if (smsDenied) {
            afterPermission = null
            MaterialAlertDialogBuilder(this)
                .setTitle("SMS izni gerekli")
                .setMessage("Telefonunuzun hattından SMS gönderebilmek için izin vermelisiniz.\n\n" +
                    "Ayarlar > Uygulamalar > WA Toplu Gönderim > İzinler > SMS")
                .setPositiveButton("Uygulama ayarları") { _, _ ->
                    startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
                }
                .setNegativeButton("Vazgeç", null).show()
        } else {
            afterPermission?.invoke()
            afterPermission = null
        }
    }

    private fun channel() = SendChannel.of(store.settings.channel)

    private val pickCommonFile = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.commonFileUri = uri
            showCommonFile()
            refreshAll()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        demo = intent.getBooleanExtra("demo", false)
        Lisans.init(this)
        if (!demo && !Lisans.izinli()) {
            startActivity(Intent(this, LisansActivity::class.java))
            finish()
            return
        }
        setContentView(R.layout.activity_main)
        CampaignRepo.init(this)
        TemplateRepo.init(this)
        store = Store(this)
        lastSummaryShown = getSharedPreferences("ui", MODE_PRIVATE).getLong("summary", 0L)
        f<TextView>(R.id.tvVersion).text = "v$APP_VERSION"

        f<BottomNavigationView>(R.id.bottomNav).setOnItemSelectedListener { item ->
            if (item.itemId == R.id.nav_settings) {
                startActivity(Intent(this, SettingsActivity::class.java))
                false
            } else {
                showPage(item.itemId)
                true
            }
        }
        f<MaterialButton>(R.id.btnPermission).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        setupSendPage()
        f<ExtendedFloatingActionButton>(R.id.fabTemplate).setOnClickListener { editTemplate(null) }

        if (demo) loadDemo()
        else store.sheetUri?.let { loadContacts(it, showWarnings = false) } ?: renderListCard()
        observeState()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.getBooleanExtra("demo", false)) {
            demo = true
            loadDemo()
        }
    }

    override fun onResume() {
        super.onResume()
        if (!demo && !Lisans.izinli()) { lisansEkrani(); return }
        renderLisans()
        if (!demo) lifecycleScope.launch {
            Lisans.denetle(this@MainActivity)
            if (!Lisans.izinli() && !SendState.running.value) lisansEkrani() else { renderLisans(); applyChannelUi() }
        }
        refreshFolderIndex()
        refreshSpeed()
        applyChannelUi()
        refreshAll()
        val reset = store.consumeResetFlag()
        val sheet = store.sheetUri
        if (!demo && !SendState.running.value && sheet != null && contacts.isNotEmpty() &&
            (reset || store.settings.countryCode != loadedCountryCode)
        ) loadContacts(sheet, showWarnings = false)
        if (currentPage == R.id.nav_campaigns) renderCampaigns()
    }

    // ------------------------------------------------------------------ lisans

    private fun lisansEkrani() {
        startActivity(Intent(this, LisansActivity::class.java))
        finish()
    }

    /** Uyarı (süre bitiyor), deneme ve panelden gelen duyuru şeridi */
    private fun renderLisans() {
        val card = f<MaterialCardView>(R.id.cardLisans)
        val tv = f<TextView>(R.id.tvLisans)
        val btn = f<MaterialButton>(R.id.btnLisans)
        val btn2 = f<MaterialButton>(R.id.btnLisans2)
        btn2.visibility = View.GONE
        val d = Lisans.durum()
        val dy = Lisans.duyuru()
        val g = if (demo) demoGuncelleme() else Lisans.guncelleme()?.takeIf { Lisans.guncellemeSorulsun(it.surum) }
        when {
            g != null -> {
                card.visibility = View.VISIBLE
                card.setCardBackgroundColor(color(R.color.blue_soft))
                tv.setTextColor(color(R.color.blue))
                tv.text = "Yeni sürüm var: ${g.surum}  (bu telefonda $APP_VERSION)" +
                    if (g.notlar.isNotBlank()) "\n" + g.notlar.lineSequence().first().take(120) else ""
                btn.text = "Güncelle"
                btn.setOnClickListener {
                    try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(g.link))) } catch (_: Exception) { toast("Link açılamadı") }
                    toast("İndirilen WaToplu.apk dosyasını açıp \"Güncelle\"ye basın. Verileriniz korunur.")
                }
                btn2.visibility = View.VISIBLE
                btn2.setOnClickListener { Lisans.guncellemeSonra(g.surum); renderLisans() }
            }
            d is Lisans.Durum.Uyari -> {
                card.visibility = View.VISIBLE
                card.setCardBackgroundColor(color(if (d.kritik) R.color.red_soft else R.color.hint_warn_bg))
                tv.setTextColor(color(if (d.kritik) R.color.red else R.color.orange))
                tv.text = d.metin
                btn.text = if (Lisans.destekLink() != null) "Yenile" else "Tamam"
                btn.setOnClickListener {
                    val l = Lisans.destekLink()
                    if (l != null) startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(l))) else card.visibility = View.GONE
                }
            }
            dy != null -> {
                card.visibility = View.VISIBLE
                val kritik = dy.ton == "kritik"
                card.setCardBackgroundColor(color(if (kritik) R.color.red_soft else if (dy.ton == "uyari") R.color.hint_warn_bg else R.color.blue_soft))
                tv.setTextColor(color(if (kritik) R.color.red else if (dy.ton == "uyari") R.color.orange else R.color.blue))
                tv.text = dy.mesaj
                btn.text = "Kapat"
                btn.setOnClickListener { Lisans.duyuruKapat(dy); card.visibility = View.GONE }
            }
            else -> card.visibility = View.GONE
        }
    }

    private fun demoGuncelleme() = if (intent.getBooleanExtra("guncelleme", false))
        Lisans.Guncelleme("3.4.0", "https://example.com/WaToplu.apk", "E-postada şablon desteği, daha hızlı gönderim") else null

    /** Gönderim öncesi: lisans geçerli mi, bu kanal lisansta açık mı */
    private fun lisansUygun(ch: SendChannel): Boolean {
        if (demo) { toast("Demo modunda gönderim yapılmaz."); return false }
        if (!Lisans.izinli()) { lisansEkrani(); return false }
        if (!Lisans.oz(ozFor(ch))) {
            MaterialAlertDialogBuilder(this)
                .setTitle("${ch.title} lisansınızda yok")
                .setMessage("Bu gönderim kanalı lisansınıza dahil değil. Eklemek için satıcınızla görüşün.")
                .setPositiveButton("Tamam", null)
                .apply { Lisans.destekLink()?.let { l -> setNeutralButton("Satıcıya yaz") { _, _ -> startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(l))) } } }
                .show()
            return false
        }
        return true
    }

    private fun ozFor(ch: SendChannel) = when (ch) {
        SendChannel.WHATSAPP -> Lisans.OZ_WHATSAPP
        SendChannel.SMS -> Lisans.OZ_SMS
        SendChannel.EMAIL -> Lisans.OZ_EPOSTA
    }

    // ------------------------------------------------------------------ sayfalar

    private fun showPage(id: Int) {
        currentPage = id
        f<View>(R.id.pageSend).visibility = if (id == R.id.nav_send) View.VISIBLE else View.GONE
        f<View>(R.id.pageCampaigns).visibility = if (id == R.id.nav_campaigns) View.VISIBLE else View.GONE
        f<View>(R.id.pageTemplates).visibility = if (id == R.id.nav_templates) View.VISIBLE else View.GONE
        updateStartBar()
        when (id) {
            R.id.nav_campaigns -> renderCampaigns()
            R.id.nav_templates -> renderTemplates()
            R.id.nav_send -> { renderTemplateChips(); refreshAll() }
        }
    }

    private fun updateStartBar() {
        val running = SendState.running.value || demoLive
        f<View>(R.id.startBar).visibility =
            if (currentPage == R.id.nav_send && !running) View.VISIBLE else View.GONE
    }

    // ------------------------------------------------------------------ GÖNDER sayfası

    private fun setupSendPage() {
        f<MaterialButton>(R.id.btnSheet).setOnClickListener { openSheetPicker() }
        f<MaterialButton>(R.id.btnChange).setOnClickListener { openSheetPicker() }
        f<MaterialButton>(R.id.btnContacts).setOnClickListener { openContactsSheet() }

        val s = store.settings
        val tg = f<MaterialButtonToggleGroup>(R.id.toggleChannel)
        tg.check(when (SendChannel.of(s.channel)) {
            SendChannel.SMS -> R.id.chSms
            SendChannel.EMAIL -> R.id.chMail
            else -> R.id.chWa
        })
        tg.addOnButtonCheckedListener { _, id, isChecked ->
            if (!isChecked) return@addOnButtonCheckedListener
            val key = when (id) { R.id.chSms -> "sms"; R.id.chMail -> "email"; else -> "whatsapp" }
            if (key == store.settings.channel) return@addOnButtonCheckedListener
            store.settings = store.settings.copy(channel = key)
            applyChannelUi()
            recheck(false)
            renderListCard()
            refreshAll()
        }
        val etSub = f<TextInputEditText>(R.id.etSubject)
        etSub.setText(s.emailSubject)
        etSub.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(e: Editable?) {
                store.settings = store.settings.copy(emailSubject = e?.toString().orEmpty())
                refreshPreview()
            }
        })
        applyChannelUi()
        val et = f<TextInputEditText>(R.id.etMessage)
        et.setText(store.commonMessage)
        et.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(e: Editable?) {
                store.commonMessage = e?.toString().orEmpty()
                refreshAll()
            }
        })
        val tokens = f<LinearLayout>(R.id.tokenRow)
        for (t in listOf("{ad}", "{ilkad}", "{Merhaba|Selam}")) {
            val c = chip(t, R.drawable.bg_chip, R.color.wa_green_dark)
            c.setOnClickListener {
                val start = et.selectionStart.coerceAtLeast(0)
                et.text?.insert(start, t)
            }
            tokens.addView(c)
        }
        f<MaterialButton>(R.id.btnSaveTpl).setOnClickListener { saveAsTemplate() }

        val swCommon = f<MaterialSwitch>(R.id.swSendCommon)
        swCommon.isChecked = s.sendCommon
        swCommon.setOnCheckedChangeListener { _, on ->
            store.settings = store.settings.copy(sendCommon = on)
            refreshAll()
        }
        val swFiles = f<MaterialSwitch>(R.id.swFiles)
        swFiles.isChecked = s.withFile
        swFiles.setOnCheckedChangeListener { _, on ->
            store.settings = store.settings.copy(withFile = on)
            f<View>(R.id.filesBody).visibility = if (on) View.VISIBLE else View.GONE
            refreshAll()
        }
        f<View>(R.id.filesBody).visibility = if (s.withFile) View.VISIBLE else View.GONE
        val swCaption = f<MaterialSwitch>(R.id.swCaption)
        swCaption.isChecked = s.caption
        swCaption.setOnCheckedChangeListener { _, on ->
            store.settings = store.settings.copy(caption = on)
            refreshAll()
        }
        f<MaterialButton>(R.id.btnCommonFile).setOnClickListener { pickCommonFile.launch(arrayOf("*/*")) }
        f<MaterialButton>(R.id.btnFolder).setOnClickListener { pickFolder.launch(null) }
        val swByName = f<MaterialSwitch>(R.id.swByName)
        swByName.isChecked = s.matchByName
        swByName.setOnCheckedChangeListener { _, on ->
            store.settings = store.settings.copy(matchByName = on)
            refreshAll()
        }
        f<MaterialButton>(R.id.btnClearFile).setOnClickListener {
            store.commonFileUri = null
            showCommonFile()
            refreshAll()
        }
        f<MaterialButton>(R.id.btnPrev).setOnClickListener { movePreview(-1) }
        f<MaterialButton>(R.id.btnNext).setOnClickListener { movePreview(1) }

        // özet satırları
        val rows = f<LinearLayout>(R.id.summaryRows)
        for ((key, label) in listOf(
            "to" to "Alıcı", "pm" to "Kişiye özel mesaj", "file" to "Dosyalı",
            "eta" to "Tahmini süre", "method" to "Yöntem"
        )) {
            val row = LinearLayout(this)
            row.orientation = LinearLayout.HORIZONTAL
            row.setPadding(0, dp(4), 0, dp(4))
            val l = TextView(this)
            l.text = label
            l.setTextColor(color(R.color.muted))
            l.textSize = 14f
            l.layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            row.addView(l)
            val value = TextView(this)
            value.text = "—"
            value.setTextColor(color(R.color.text))
            value.textSize = 14f
            value.setTypeface(value.typeface, android.graphics.Typeface.BOLD)
            row.addView(value)
            rows.addView(row)
            summaryValues[key] = value
        }
        f<MaterialButtonToggleGroup>(R.id.toggleSpeed).addOnButtonCheckedListener { _, id, isChecked ->
            if (isChecked) {
                presets[id]?.let { p ->
                    store.settings = store.settings.copy(minDelaySec = p.first, maxDelaySec = p.second, breakEvery = p.third)
                    refreshSummary()
                }
            }
        }
        refreshSpeed()

        // canlı gönderim kartı
        f<MaterialButton>(R.id.btnPause).setOnClickListener {
            if (BulkService.instance != null) BulkService.togglePause() else WaAccessibilityService.instance?.togglePause()
        }
        f<MaterialButton>(R.id.btnStop).setOnClickListener {
            if (BulkService.instance != null) BulkService.stop() else WaAccessibilityService.instance?.stopJob()
        }
        f<MaterialButton>(R.id.btnRetry).setOnClickListener { retry(SendState.campaignId, setOf("error")) }
        f<MaterialButton>(R.id.btnCloseLive).setOnClickListener {
            liveClosed = true
            demoLive = false
            f<View>(R.id.liveCard).visibility = View.GONE
            updateStartBar()
        }
        f<MaterialButton>(R.id.btnStart).setOnClickListener { start() }
        showCommonFile()
        renderTemplateChips()
    }

    private fun applyChannelUi() {
        if (!demo) {
            f<View>(R.id.chWa).isEnabled = Lisans.oz(Lisans.OZ_WHATSAPP)
            f<View>(R.id.chSms).isEnabled = Lisans.oz(Lisans.OZ_SMS)
            f<View>(R.id.chMail).isEnabled = Lisans.oz(Lisans.OZ_EPOSTA)
            if (!Lisans.oz(ozFor(channel()))) {
                SendChannel.values().firstOrNull { Lisans.oz(ozFor(it)) }?.let { ok ->
                    store.settings = store.settings.copy(channel = ok.key)
                    f<MaterialButtonToggleGroup>(R.id.toggleChannel).check(when (ok) {
                        SendChannel.SMS -> R.id.chSms; SendChannel.EMAIL -> R.id.chMail; else -> R.id.chWa
                    })
                }
            }
            if (!Lisans.oz(Lisans.OZ_DOSYA) && store.settings.withFile) store.settings = store.settings.copy(withFile = false)
        }
        val ch = channel()
        f<View>(R.id.tilSubject).visibility = if (ch == SendChannel.EMAIL) View.VISIBLE else View.GONE
        f<View>(R.id.cardFiles).visibility =
            if (ch == SendChannel.SMS || (!demo && !Lisans.oz(Lisans.OZ_DOSYA))) View.GONE else View.VISIBLE
        (f<View>(R.id.toggleSpeed).parent as? View)?.visibility =
            if (ch == SendChannel.WHATSAPP) View.VISIBLE else View.GONE
        f<View>(R.id.bannerPermission).visibility =
            if (ch == SendChannel.WHATSAPP && !SendState.serviceOn.value && !demo) View.VISIBLE else View.GONE
        val info = f<TextView>(R.id.tvChannelInfo)
        info.text = when (ch) {
            SendChannel.WHATSAPP -> "WhatsApp uygulamasıyla gönderir. Her mesajda ekran birkaç saniye WhatsApp'a geçer " +
                "(Android kuralı); arada telefonu kullanabilirsiniz."
            SendChannel.SMS -> "Telefonunuzun hattından, ekranı hiç açmadan tamamen arka planda gönderir. " +
                "Dosya gönderilmez. Operatör SMS ücreti / paketi geçerlidir."
            SendChannel.EMAIL -> "Tamamen arka planda gönderir; dosyalar e-postaya ek olarak gider." +
                if (!store.smtp.ready) "\n⚠ Önce Ayarlar > E-posta bölümünde gönderen hesabı girin." else
                    "\nGönderen: ${store.smtp.user}"
        }
        info.setTextColor(color(if (ch == SendChannel.EMAIL && !store.smtp.ready) R.color.orange else R.color.muted))
    }

    private fun recheck(checkAll: Boolean) {
        val ch = channel()
        checked.clear()
        contacts.filter { ch.ok(it) && (checkAll || !store.isSent(ch.sentKey(it))) }.forEach { checked.add(it.row) }
    }

    private fun openSheetPicker() {
        pickSheet.launch(
            arrayOf(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "text/csv", "text/comma-separated-values", "text/plain",
                "application/vnd.ms-excel", "application/octet-stream"
            )
        )
    }

    private fun refreshSpeed() {
        val s = store.settings
        val id = presets.entries.firstOrNull { it.value.first == s.minDelaySec && it.value.second == s.maxDelaySec }?.key
        val g = f<MaterialButtonToggleGroup>(R.id.toggleSpeed)
        if (id != null) g.check(id) else g.clearChecked()
    }

    private fun loadContacts(uri: Uri, showWarnings: Boolean) {
        lifecycleScope.launch {
            try {
                val cc = store.settings.countryCode
                loadedCountryCode = cc
                val result = withContext(Dispatchers.IO) {
                    ContactParser.parse(SheetReader.read(this@MainActivity, uri), cc)
                }
                setContacts(result.contacts, displayName(this@MainActivity, uri) ?: "liste")
                if (showWarnings) {
                    toast("${result.contacts.size} kişi yüklendi")
                    if (result.warnings.isNotEmpty()) {
                        MaterialAlertDialogBuilder(this@MainActivity)
                            .setTitle("Listede uyarılar var")
                            .setMessage(result.warnings.take(30).joinToString("\n"))
                            .setPositiveButton("Tamam", null)
                            .show()
                    }
                }
            } catch (e: Exception) {
                setContacts(emptyList(), "")
                toast("Dosya okunamadı: ${e.message}  (.xlsx veya .csv kullanın)")
            }
        }
    }

    private fun setContacts(list: List<Contact>, name: String, checkAll: Boolean = false) {
        contacts = list
        listName = name
        recheck(checkAll)
        previewIndex = 0
        renderListCard()
        refreshAll()
    }

    private fun renderListCard() {
        val loaded = contacts.isNotEmpty()
        f<View>(R.id.emptyBox).visibility = if (loaded) View.GONE else View.VISIBLE
        f<View>(R.id.loadedBox).visibility = if (loaded) View.VISIBLE else View.GONE
        f<View>(R.id.btnChange).visibility = if (loaded) View.VISIBLE else View.GONE
        if (!loaded) return
        f<TextView>(R.id.tvSheet).text = listName
        f<TextView>(R.id.tvSheetSub).text = "${contacts.size} kişi"
        val pm = contacts.count { it.personalMsg }
        val pf = contacts.count { it.personalFile }
        val ch = channel()
        val bad = contacts.count { !ch.ok(it) }
        val sent = contacts.count { ch.ok(it) && store.isSent(ch.sentKey(it)) }
        f<TextView>(R.id.chipSel).text = "${checked.size} / ${contacts.size} seçili"
        setChip(R.id.chipPm, pm, "$pm özel mesaj")
        setChip(R.id.chipPf, pf, "$pf özel dosya")
        setChip(R.id.chipBad, bad, if (ch == SendChannel.EMAIL) "$bad e-postasız" else "$bad geçersiz")
        setChip(R.id.chipSent, sent, "$sent gönderilmiş")
        f<MaterialButton>(R.id.btnContacts).text = "Kişileri gör ve seç (${contacts.size})"
    }

    private fun setChip(id: Int, n: Int, text: String) {
        val t = f<TextView>(id)
        t.visibility = if (n > 0) View.VISIBLE else View.GONE
        t.text = text
    }

    private fun openContactsSheet() {
        if (contacts.isEmpty()) return
        val d = BottomSheetDialog(this)
        val view = layoutInflater.inflate(R.layout.sheet_contacts, null)
        val h = (resources.displayMetrics.heightPixels * 0.85).toInt()
        d.setContentView(view, android.view.ViewGroup.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, h))
        val list = view.findViewById<RecyclerView>(R.id.sheetList)
        val count = view.findViewById<TextView>(R.id.tvSheetCount)
        val all = view.findViewById<MaterialCheckBox>(R.id.cbSheetAll)
        val search = view.findViewById<TextInputEditText>(R.id.etSearch)
        val adapter = ContactAdapter(onToggle = { c ->
            if (!checked.remove(c.row)) checked.add(c.row)
            sheetAdapter?.let { a -> a.checked = checked.toSet(); a.notifyDataSetChanged() }
            count.text = "${checked.size} / ${contacts.size} seçili"
            all.isChecked = checked.isNotEmpty() && checked.size == contacts.count { channel().ok(it) }
        }, onPreview = { c ->
            previewIndex = contacts.indexOf(c).coerceAtLeast(0)
            d.dismiss()
            refreshPreview()
            val sv = f<NestedScrollView>(R.id.pageSend)
            sv.post { sv.smoothScrollTo(0, f<View>(R.id.previewCard).top) }
        })
        adapter.items = contacts
        adapter.checked = checked.toSet()
        adapter.statuses = SendState.statuses.value
        adapter.channel = channel()
        adapter.sentBefore = contacts.map { channel().sentKey(it) }.filter { store.isSent(it) }.toSet()
        adapter.locked = SendState.running.value
        list.layoutManager = LinearLayoutManager(this)
        list.adapter = adapter
        sheetAdapter = adapter
        count.text = "${checked.size} / ${contacts.size} seçili"
        all.isChecked = checked.isNotEmpty() && checked.size == contacts.count { channel().ok(it) }
        all.setOnClickListener {
            checked.clear()
            if (all.isChecked) contacts.filter { channel().ok(it) }.forEach { checked.add(it.row) }
            adapter.checked = checked.toSet()
            adapter.notifyDataSetChanged()
            count.text = "${checked.size} / ${contacts.size} seçili"
        }
        search.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(e: Editable?) {
                val q = e?.toString()?.trim()?.lowercase().orEmpty()
                adapter.items = if (q.isEmpty()) contacts else contacts.filter {
                    it.name.lowercase().contains(q) || it.phone.contains(q) || it.email.lowercase().contains(q)
                }
                adapter.notifyDataSetChanged()
            }
        })
        view.findViewById<MaterialButton>(R.id.btnSheetDone).setOnClickListener { d.dismiss() }
        d.setOnDismissListener {
            sheetAdapter = null
            refreshAll()
        }
        d.behavior.peekHeight = h
        d.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        d.behavior.skipCollapsed = true
        d.show()
    }

    // ------------------------------------------------------------------ şablonlar (mesaj kartı)

    private fun renderTemplateChips() {
        val row = f<LinearLayout>(R.id.templateRow)
        row.removeAllViews()
        for (t in TemplateRepo.all()) {
            val c = chip("❏ " + t.name, R.drawable.bg_chip_gray, R.color.text)
            c.setOnClickListener {
                f<TextInputEditText>(R.id.etMessage).setText(t.text)
                toast("Şablon uygulandı: ${t.name}")
            }
            row.addView(c)
        }
    }

    private fun saveAsTemplate() {
        val text = f<TextInputEditText>(R.id.etMessage).text?.toString().orEmpty().trim()
        if (text.isEmpty()) {
            toast("Önce bir mesaj yazın")
            return
        }
        val view = layoutInflater.inflate(R.layout.dialog_template, null)
        view.findViewById<TextInputEditText>(R.id.etTplText).setText(text)
        MaterialAlertDialogBuilder(this)
            .setTitle("Şablon olarak kaydet")
            .setView(view)
            .setPositiveButton("Kaydet") { _, _ ->
                val name = view.findViewById<TextInputEditText>(R.id.etTplName).text?.toString()?.trim().orEmpty()
                val body = view.findViewById<TextInputEditText>(R.id.etTplText).text?.toString()?.trim().orEmpty()
                if (name.isNotEmpty() && body.isNotEmpty()) {
                    TemplateRepo.upsert(TemplateRepo.all().firstOrNull { it.name == name }?.id, name, body)
                    renderTemplateChips()
                    toast("Şablon kaydedildi")
                }
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    // ------------------------------------------------------------------ dosya / önizleme / özet

    private fun showCommonFile() {
        val uri = store.commonFileUri
        val tv = f<TextView>(R.id.tvCommonFile)
        tv.text = uri?.let { displayName(this, it) ?: "seçildi" } ?: "Ortak dosya yok"
        tv.setTextColor(color(if (uri != null) R.color.text else R.color.muted))
        f<MaterialButton>(R.id.btnCommonFile).text = if (uri != null) "↻ Değiştir" else "＋ Ortak dosya"
        f<View>(R.id.btnClearFile).visibility = if (uri != null) View.VISIBLE else View.GONE
    }

    private fun movePreview(d: Int) {
        if (contacts.isEmpty()) return
        previewIndex = (previewIndex + d + contacts.size) % contacts.size
        refreshPreview()
    }

    private fun refreshFolderIndex() {
        val tree = store.folderUri
        showFolder()
        if (tree == null) {
            folderIndex = null
            return
        }
        lifecycleScope.launch {
            folderIndex = withContext(Dispatchers.IO) { FileIndex.build(this@MainActivity, tree) }
            refreshAll()
        }
    }

    private fun showFolder() {
        val tree = store.folderUri
        f<TextView>(R.id.tvFolder).text = tree?.let {
            it.lastPathSegment?.substringAfterLast(':')?.ifBlank { "Ana klasör" } ?: "seçildi"
        } ?: "seçilmedi"
    }

    private fun refreshAll() {
        if (!::store.isInitialized) return
        refreshPreview()
        refreshSummary()
        renderListCard()
    }

    private fun commonName(): String = store.commonFileUri?.let { displayName(this, it) } ?: ""

    private fun refreshPreview() {
        val c = contacts.getOrNull(previewIndex)
        val msg = f<TextInputEditText>(R.id.etMessage).text?.toString().orEmpty()
        val iv = f<ImageView>(R.id.ivPreview)
        val doc = f<TextView>(R.id.tvDoc)
        val bubble = f<TextView>(R.id.tvBubble)
        iv.visibility = View.GONE
        doc.visibility = View.GONE
        f<TextView>(R.id.tvTime).text = SimpleDateFormat("HH:mm", Locale.US).format(Date()) + "  ✓✓"
        if (c == null) {
            f<TextView>(R.id.tvAvatar).text = "?"
            f<TextView>(R.id.tvTo).text = "Kişi seçilmedi"
            f<TextView>(R.id.tvTo2).text = "Örnek görünüm"
            bubble.text = msg.ifBlank { "Mesajınız burada görünecek." }
            bubble.visibility = View.VISIBLE
            f<TextView>(R.id.tvNote).text = ""
            return
        }
        f<TextView>(R.id.tvAvatar).text = c.name.trim().take(1).ifEmpty { "?" }.uppercase()
        f<TextView>(R.id.tvTo).text = c.name.ifBlank { "-" }
        val s = store.settings
        val ch = SendChannel.of(s.channel)
        f<TextView>(R.id.tvTo2).text = ch.address(c) + "   •   ${previewIndex + 1} / ${contacts.size}"
        val plan = Planner.planFor(c, s, msg, store.commonFileUri, commonName(), folderIndex,
            store.folderUri != null || demo)
        val label = plan.fileLabel
        val firstFile = plan.file
        val isImage = Regex("\\.(jpe?g|png|gif|webp|bmp)$", RegexOption.IGNORE_CASE).containsMatchIn(label)
        if (label.isNotEmpty()) {
            val bmp = when {
                !isImage -> null
                firstFile != null -> loadThumb(firstFile)
                demo -> demoImage()
                else -> null
            }
            val extra = if (plan.labels.size > 1) "＋ " + plan.labels.drop(1).take(2).joinToString(", ") +
                (if (plan.labels.size > 3) " +${plan.labels.size - 3}" else "") else ""
            if (bmp != null) {
                iv.setImageBitmap(bmp)
                iv.visibility = View.VISIBLE
                if (extra.isNotEmpty()) {
                    doc.text = extra
                    doc.visibility = View.VISIBLE
                }
            } else {
                doc.text = "▤  $label" + if (extra.isNotEmpty()) "\n$extra" else ""
                doc.visibility = View.VISIBLE
            }
        }
        bubble.text = plan.text.ifBlank { "(mesaj yok)" }
        bubble.visibility = if (plan.text.isBlank() && label.isNotEmpty()) View.GONE else View.VISIBLE
        val notes = ArrayList<String>()
        if (plan.note.isNotEmpty()) notes += "⚠ ${plan.note}"
        if (s.caption && s.withFile && label.isNotEmpty() && plan.text.isNotBlank())
            notes += "Mesaj, dosyanın altına açıklama olarak eklenecek."
        if (ch == SendChannel.EMAIL) notes.add(0, "Konu: " + Planner.subjectFor(c, s).ifBlank { "(konu yok)" })
        if (ch == SendChannel.SMS && plan.text.isNotBlank()) {
            val n = try { SmsSender(this).parts(plan.text) } catch (_: Exception) { 1 }
            notes += "${plan.text.length} karakter  •  $n SMS" + if (n > 1) " (Türkçe harfler SMS'i kısaltır)" else ""
        }
        if (ch.ok(c) && store.isSent(ch.sentKey(c))) notes += "Bu kişiye daha önce gönderildi."
        f<TextView>(R.id.tvNote).text = notes.joinToString("\n")
    }

    private fun chosen() = contacts.filter { it.row in checked }

    private fun plansFor(list: List<Contact>): List<Plan> {
        val s = store.settings
        val msg = f<TextInputEditText>(R.id.etMessage).text?.toString().orEmpty()
        val name = commonName()
        return list.map {
            Planner.planFor(it, s, msg, store.commonFileUri, name, folderIndex, store.folderUri != null || demo)
        }
    }

    private fun refreshSummary() {
        if (summaryValues.isEmpty()) return
        val s = store.settings
        val ch = chosen()
        val plans = plansFor(ch)
        val problems = plans.count { it.note.isNotEmpty() }
        val okN = ch.size - problems
        summaryValues["to"]?.text = "${ch.size} kişi"
        summaryValues["pm"]?.text = ch.count { it.personalMsg && it.message.isNotBlank() }.toString()
        summaryValues["file"]?.text =
            plans.count { it.note.isEmpty() && (it.files.isNotEmpty() || it.labels.isNotEmpty()) }.toString()
        summaryValues["eta"]?.text = if (okN > 0) "~ " + fmtDuration(estimateSeconds(okN, s)) else "—"
        summaryValues["method"]?.text = when (SendChannel.of(s.channel)) {
            SendChannel.WHATSAPP -> if (s.business) "WhatsApp Business" else "WhatsApp"
            SendChannel.SMS -> "SMS (arka planda)"
            SendChannel.EMAIL -> "E-posta (arka planda)"
        }
        val pr = f<TextView>(R.id.tvProblems)
        pr.visibility = if (problems > 0) View.VISIBLE else View.GONE
        pr.text = "⚠  $problems kişide sorun var, atlanacak (önizlemeden bakın)"
        f<TextView>(R.id.tvStartHint).text = if (ch.isEmpty()) "Önce kişi listesini açın"
        else "${ch.size} kişi  •  tahmini ${if (okN > 0) fmtDuration(estimateSeconds(okN, s)) else "—"}"
        f<MaterialButton>(R.id.btnStart).isEnabled = ch.isNotEmpty() && !SendState.running.value
    }

    private fun loadThumb(uri: Uri): Bitmap? = try {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, o) }
        var sample = 1
        while (o.outWidth / sample > 900 || o.outHeight / sample > 900) sample *= 2
        contentResolver.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
        }
    } catch (_: Exception) {
        null
    }

    private fun demoImage(): Bitmap {
        val b = Bitmap.createBitmap(640, 420, Bitmap.Config.ARGB_8888)
        val cv = Canvas(b)
        val p = Paint()
        p.shader = LinearGradient(0f, 0f, 0f, 420f, Color.rgb(40, 120, 160), Color.rgb(160, 200, 60), Shader.TileMode.CLAMP)
        cv.drawRect(0f, 0f, 640f, 420f, p)
        val sun = Paint()
        sun.color = Color.rgb(250, 200, 80)
        sun.isAntiAlias = true
        cv.drawCircle(320f, 210f, 90f, sun)
        return b
    }

    // ------------------------------------------------------------------ başlat

    private fun start() {
        if (!lisansUygun(channel())) return
        if (channel() != SendChannel.WHATSAPP) {
            startBackground()
            return
        }
        val service = WaAccessibilityService.instance
        if (service == null) {
            MaterialAlertDialogBuilder(this)
                .setTitle("Erişilebilirlik izni gerekli")
                .setMessage("WhatsApp'ta Gönder düğmesine basabilmek için izni açın:\nYüklü uygulamalar > WA Toplu Gönderim > Aç")
                .setPositiveButton("İzin ayarları") { _, _ -> startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
                .setNegativeButton("Vazgeç", null)
                .show()
            return
        }
        val ch = chosen()
        if (ch.isEmpty()) {
            toast("Gönderilecek kişi seçilmedi.")
            return
        }
        val s = store.settings
        val commonMsg = f<TextInputEditText>(R.id.etMessage).text?.toString().orEmpty()
        val commonFile = store.commonFileUri
        val plans = plansFor(ch)
        val problems = plans.count { it.note.isNotEmpty() }
        val msg = buildString {
            append("${ch.size} kişiye gönderilecek (tahmini ${fmtDuration(estimateSeconds(ch.size - problems, s))}).\n")
            if (problems > 0) append("\n⚠  $problems kişide sorun var (dosya bulunamadı / içerik yok), bunlar atlanacak.\n")
            append("\nBugün gönderilen: ${store.todayCount()} / ${s.dailyLimit}\n\n")
            append("Gönderim sırasında telefonunuzu kullanabilirsiniz. Üstteki küçük panel kırmızıyken birkaç saniye ")
            append("ekrana dokunmayın.")
        }
        MaterialAlertDialogBuilder(this)
            .setTitle("Gönderim başlasın mı?")
            .setMessage(msg)
            .setPositiveButton("Başlat") { _, _ ->
                val name = commonFile?.let { displayName(this, it) } ?: ""
                val cid = CampaignRepo.start(listName.ifBlank { "Liste" }, commonMsg, if (s.withFile) name else "",
                    s.business, ch)
                val ok = service.startJob(SendJob(ch, commonMsg, commonFile, name, store.folderUri, s, cid))
                if (!ok) toast("Zaten çalışıyor.")
                else {
                    liveClosed = false
                    f<NestedScrollView>(R.id.pageSend).smoothScrollTo(0, 0)
                }
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    /** SMS / e-posta: izinleri kontrol eder ve arka plan servisini başlatır. */
    private fun startBackground() {
        val ch = channel()
        val chosenList = chosen()
        if (chosenList.isEmpty()) {
            toast("Gönderilecek kişi seçilmedi.")
            return
        }
        if (ch == SendChannel.EMAIL && !store.smtp.ready) {
            MaterialAlertDialogBuilder(this)
                .setTitle("E-posta hesabı gerekli")
                .setMessage("E-postaların gideceği hesabı (Gmail, Outlook…) Ayarlar > E-posta bölümünde girin.")
                .setPositiveButton("Ayarlar") { _, _ -> startActivity(Intent(this, SettingsActivity::class.java)) }
                .setNegativeButton("Vazgeç", null).show()
            return
        }
        val need = ArrayList<String>()
        if (ch == SendChannel.SMS && ContextCompat.checkSelfPermission(this, Manifest.permission.SEND_SMS)
            != PackageManager.PERMISSION_GRANTED) need += Manifest.permission.SEND_SMS
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
            != PackageManager.PERMISSION_GRANTED && !getSharedPreferences("ui", MODE_PRIVATE).getBoolean("asked_notif", false)
        ) {
            need += Manifest.permission.POST_NOTIFICATIONS
            getSharedPreferences("ui", MODE_PRIVATE).edit().putBoolean("asked_notif", true).apply()
        }
        if (need.isNotEmpty()) {
            afterPermission = { startBackground() }
            askPermissions.launch(need.toTypedArray())
            return
        }
        val s = store.settings
        val commonMsg = f<TextInputEditText>(R.id.etMessage).text?.toString().orEmpty()
        val commonFile = if (ch == SendChannel.SMS) null else store.commonFileUri
        val plans = plansFor(chosenList)
        val problems = plans.count { it.note.isNotEmpty() }
        val msg = buildString {
            append("${chosenList.size} kişiye ${ch.title} gönderilecek (tahmini ${fmtDuration(estimateSeconds(chosenList.size - problems, s))}).\n")
            if (problems > 0) append("\n⚠  $problems kişide sorun var, bunlar atlanacak.\n")
            if (ch == SendChannel.EMAIL) append("\nGönderen: ${store.smtp.user}\nKonu: ${s.emailSubject.ifBlank { "(kişiye özel / boş)" }}\n")
            if (ch == SendChannel.SMS) {
                val parts = plans.filter { it.note.isEmpty() }.sumOf { SmsSender(this@MainActivity).parts(it.text) }
                append("\nToplam yaklaşık $parts SMS (operatör ücreti geçerlidir).\n")
                append("Android çok SMS gönderilince bir onay sorabilir: 'Her zaman izin ver'i seçin.\n")
            }
            append("\nTamamen arka planda gönderilir; uygulamayı kapatıp telefonu kullanabilirsiniz. ")
            append("İlerleme bildirim çubuğunda görünür.")
        }
        MaterialAlertDialogBuilder(this)
            .setTitle("Gönderim başlasın mı?")
            .setMessage(msg)
            .setPositiveButton("Başlat") { _, _ ->
                val name = commonFile?.let { displayName(this, it) } ?: ""
                val cid = CampaignRepo.start(listName.ifBlank { "Liste" }, commonMsg,
                    if (s.withFile && ch != SendChannel.SMS) name else "", false, chosenList, ch.key)
                val ok = BulkService.start(this, SendJob(chosenList, commonMsg, commonFile, name, store.folderUri, s, cid))
                if (!ok) toast("Zaten bir gönderim çalışıyor.")
                else {
                    liveClosed = false
                    f<NestedScrollView>(R.id.pageSend).smoothScrollTo(0, 0)
                }
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    // ------------------------------------------------------------------ canlı durum

    private fun observeState() {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                launch {
                    SendState.serviceOn.collect { on ->
                        f<View>(R.id.bannerPermission).visibility =
                            if (on || demo || channel() != SendChannel.WHATSAPP) View.GONE else View.VISIBLE
                    }
                }
                launch {
                    SendState.running.collect { running ->
                        if (running) liveClosed = false
                        renderLive()
                        updateStartBar()
                        refreshSummary()
                    }
                }
                launch {
                    SendState.paused.collect {
                        f<MaterialButton>(R.id.btnPause).text = if (it) "Devam et" else "Duraklat"
                        renderLive()
                    }
                }
                launch {
                    SendState.progress.collect { t ->
                        val parts = t.split("  •  ", limit = 2)
                        if (parts.size == 2) f<TextView>(R.id.tvLiveName).text = parts[1]
                    }
                }
                launch { SendState.countdown.collect { f<TextView>(R.id.tvLiveCountdown).text = it } }
                launch {
                    SendState.hint.collect { h ->
                        val tv = f<TextView>(R.id.tvLiveHint)
                        tv.visibility = if (h.text.isBlank()) View.GONE else View.VISIBLE
                        tv.text = h.text
                        val pair = when (h.level) {
                            HintLevel.OK -> R.color.ok_green to R.color.hint_ok_bg
                            HintLevel.WARN -> R.color.orange to R.color.hint_warn_bg
                            HintLevel.BUSY -> R.color.red to R.color.hint_busy_bg
                            HintLevel.INFO -> R.color.muted to R.color.hint_info_bg
                        }
                        tv.setTextColor(color(pair.first))
                        (tv.background?.mutate() as? GradientDrawable)?.setColor(color(pair.second))
                    }
                }
                launch {
                    SendState.statuses.collect { map ->
                        map.filterValues { it.kind == RowKind.OK }.keys.forEach { checked.remove(it) }
                        sheetAdapter?.let { a ->
                            a.statuses = map
                            a.checked = checked.toSet()
                            a.notifyDataSetChanged()
                        }
                        renderLive()
                        renderListCard()
                    }
                }
                launch { SendState.summary.collect { it?.let { s -> onSummary(s) } } }
            }
        }
    }

    private fun renderLive() {
        val running = SendState.running.value || demoLive
        val card = f<MaterialCardView>(R.id.liveCard)
        val map = SendState.statuses.value
        val show = running || (!liveClosed && map.isNotEmpty())
        card.visibility = if (show) View.VISIBLE else View.GONE
        if (!show) return
        val total = map.size
        val ok = map.values.count { it.kind == RowKind.OK }
        val err = map.values.count { it.kind == RowKind.ERROR }
        val skip = map.values.count { it.kind == RowKind.SKIP }
        val done = ok + err + skip
        val left = (total - done).coerceAtLeast(0)
        f<TextView>(R.id.tvStatOk).text = ok.toString()
        f<TextView>(R.id.tvStatErr).text = err.toString()
        f<TextView>(R.id.tvStatLeft).text = left.toString()
        f<TextView>(R.id.tvStatEta).text =
            if (left > 0 && running) "~ " + fmtDuration(estimateSeconds(left, store.settings)) else "—"
        val frac = if (total > 0) done.toFloat() / total else 0f
        f<CircularProgressIndicator>(R.id.ring).setProgressCompat((frac * 1000).toInt(), true)
        f<TextView>(R.id.tvRing).text = "${(frac * 100).toInt()}%"
        f<TextView>(R.id.tvLiveTitle).text = when {
            running && SendState.paused.value -> "Duraklatıldı  •  $done / $total"
            running -> "Gönderim sürüyor  •  $done / $total"
            else -> "Gönderim bitti"
        }
        f<View>(R.id.btnPause).visibility = if (running) View.VISIBLE else View.GONE
        f<View>(R.id.btnStop).visibility = if (running) View.VISIBLE else View.GONE
        f<View>(R.id.btnRetry).visibility = if (!running && err > 0) View.VISIBLE else View.GONE
        f<View>(R.id.btnCloseLive).visibility = if (!running) View.VISIBLE else View.GONE
        if (!running) {
            f<TextView>(R.id.tvLiveName).text = "$ok gönderildi, $err hata, $skip atlandı"
            f<TextView>(R.id.tvLiveCountdown).text = ""
            f<View>(R.id.tvLiveHint).visibility = View.GONE
        }
    }

    private fun onSummary(s: Summary) {
        renderLive()
        if (s.id <= lastSummaryShown) return
        lastSummaryShown = s.id
        getSharedPreferences("ui", MODE_PRIVATE).edit().putLong("summary", s.id).apply()
        Snackbar.make(f(R.id.bottomNav), (if (s.stopped) "Durduruldu" else "Tamamlandı") +
            ": ${s.ok} gönderildi, ${s.error} hata", Snackbar.LENGTH_LONG)
            .setAnchorView(R.id.bottomNav)
            .setAction("Rapor") { shareReport(this, store) }
            .show()
    }

    // ------------------------------------------------------------------ KAMPANYALAR

    private fun renderCampaigns() {
        val st = CampaignRepo.stats()
        val grid = f<GridLayout>(R.id.statsGrid)
        grid.removeAllViews()
        val tiles = listOf(
            Triple("Bugün gönderilen", st[0].toString(), R.color.wa_green_dark),
            Triple("Bu hafta", st[1].toString(), R.color.text),
            Triple("Toplam", st[2].toString(), R.color.text),
            Triple("Başarı oranı", "%${st[3]}", R.color.blue)
        )
        val w = (resources.displayMetrics.widthPixels - dp(24)) / 2 - dp(8)
        for ((label, value, col) in tiles) {
            val card = MaterialCardView(this)
            card.radius = dp(14).toFloat()
            card.strokeColor = color(R.color.border)
            card.strokeWidth = dp(1)
            card.cardElevation = 0f
            card.setCardBackgroundColor(color(R.color.card))
            val lp = GridLayout.LayoutParams()
            lp.width = w
            lp.setMargins(dp(4), dp(4), dp(4), dp(4))
            card.layoutParams = lp
            val box = LinearLayout(this)
            box.orientation = LinearLayout.VERTICAL
            box.setPadding(dp(14), dp(12), dp(14), dp(12))
            val l = TextView(this)
            l.text = label
            l.setTextColor(color(R.color.muted))
            l.textSize = 12f
            box.addView(l)
            val vv = TextView(this)
            vv.text = value
            vv.setTextColor(color(col))
            vv.textSize = 24f
            vv.setTypeface(vv.typeface, android.graphics.Typeface.BOLD)
            box.addView(vv)
            card.addView(box)
            grid.addView(card)
        }
        val list = f<LinearLayout>(R.id.campaignList)
        list.removeAllViews()
        val items = CampaignRepo.all()
        f<View>(R.id.tvCampEmpty).visibility = if (items.isEmpty()) View.VISIBLE else View.GONE
        for (c in items) {
            val item = LayoutInflater.from(this).inflate(R.layout.item_campaign, list, false)
            item.findViewById<TextView>(R.id.tvCampTitle).text = c.listName
            val state = when {
                c.stopped -> "durduruldu"
                c.finished > 0 -> "tamamlandı"
                else -> "yarım kaldı"
            }
            val chTitle = SendChannel.of(c.channel).title
            item.findViewById<TextView>(R.id.tvCampSub).text =
                "${dateFmt.format(Date(c.started))}  •  $chTitle  •  ${c.total} kişi  •  $state"
            item.findViewById<TextView>(R.id.tvCampOk).text = "✓ ${c.ok} gönderildi"
            val e = item.findViewById<TextView>(R.id.tvCampErr)
            e.text = "✕ ${c.error} hata"
            e.visibility = if (c.error > 0) View.VISIBLE else View.GONE
            val sk = item.findViewById<TextView>(R.id.tvCampSkip)
            sk.text = "– ${c.skip} atlandı"
            sk.visibility = if (c.skip > 0) View.VISIBLE else View.GONE
            item.findViewById<TextView>(R.id.tvCampMsg).text = c.message.ifBlank { "(ortak mesaj yok)" } +
                (if (c.fileName.isNotBlank()) "\n▤ ${c.fileName}" else "")
            val rb = item.findViewById<MaterialButton>(R.id.btnCampRetry)
            rb.visibility = if (c.error > 0) View.VISIBLE else View.GONE
            rb.setOnClickListener { retry(c.id, setOf("error")) }
            item.findViewById<MaterialButton>(R.id.btnCampAgain).setOnClickListener {
                retry(c.id, setOf("ok", "error", "skip", "wait"))
            }
            item.findViewById<MaterialButton>(R.id.btnCampDetail).setOnClickListener { showCampaignDetail(c) }
            item.findViewById<MaterialButton>(R.id.btnCampDelete).setOnClickListener {
                MaterialAlertDialogBuilder(this).setTitle("Kampanya silinsin mi?")
                    .setMessage("\"${c.listName}\" geçmişten silinir.")
                    .setPositiveButton("Sil") { _, _ -> CampaignRepo.delete(c.id); renderCampaigns() }
                    .setNegativeButton("Vazgeç", null).show()
            }
            list.addView(item)
        }
    }

    private fun showCampaignDetail(c: Campaign) {
        val names = mapOf("ok" to "✓ Gönderildi", "error" to "✕ Hata", "skip" to "– Atlandı", "wait" to "• Gönderilmedi")
        val body = c.results.joinToString("\n") { r ->
            "${r.contact.name.ifBlank { SendChannel.of(c.channel).address(r.contact) }}  —  ${names[r.status] ?: r.status}" +
                (if (r.note.isNotBlank()) "  (${r.note})" else "")
        }
        MaterialAlertDialogBuilder(this)
            .setTitle(c.listName)
            .setMessage(body.take(8000))
            .setPositiveButton("Kapat", null)
            .setNeutralButton("Rapor") { _, _ -> shareReport(this, store) }
            .show()
    }

    private fun retry(cid: String, statuses: Set<String>) {
        val camp = CampaignRepo.get(cid) ?: return
        val list = CampaignRepo.contactsWith(cid, statuses)
        if (list.isEmpty()) {
            toast("Yeniden gönderilecek kişi yok")
            return
        }
        val label = if (statuses == setOf("error")) "hatalılar" else "tekrar"
        if (camp.channel != store.settings.channel) {
            store.settings = store.settings.copy(channel = camp.channel)
            f<MaterialButtonToggleGroup>(R.id.toggleChannel).check(when (camp.channel) {
                "sms" -> R.id.chSms; "email" -> R.id.chMail; else -> R.id.chWa
            })
            applyChannelUi()
        }
        setContacts(list, "${camp.listName} ($label)", checkAll = true)
        if (camp.message.isNotBlank()) f<TextInputEditText>(R.id.etMessage).setText(camp.message)
        liveClosed = true
        demoLive = false
        SendState.statuses.value = emptyMap()
        f<BottomNavigationView>(R.id.bottomNav).selectedItemId = R.id.nav_send
        toast("${list.size} kişi yeniden gönderime hazır")
    }

    // ------------------------------------------------------------------ ŞABLONLAR

    private fun renderTemplates() {
        val list = f<LinearLayout>(R.id.templateList)
        list.removeAllViews()
        for (t in TemplateRepo.all()) {
            val item = LayoutInflater.from(this).inflate(R.layout.item_template, list, false)
            item.findViewById<TextView>(R.id.tvTplName).text = t.name
            item.findViewById<TextView>(R.id.tvTplText).text = t.text
            item.findViewById<MaterialButton>(R.id.btnTplUse).setOnClickListener {
                f<TextInputEditText>(R.id.etMessage).setText(t.text)
                f<BottomNavigationView>(R.id.bottomNav).selectedItemId = R.id.nav_send
                toast("Şablon uygulandı: ${t.name}")
            }
            item.findViewById<MaterialButton>(R.id.btnTplEdit).setOnClickListener { editTemplate(t) }
            item.findViewById<MaterialButton>(R.id.btnTplDelete).setOnClickListener {
                MaterialAlertDialogBuilder(this).setTitle("Şablon silinsin mi?").setMessage(t.name)
                    .setPositiveButton("Sil") { _, _ ->
                        TemplateRepo.delete(t.id)
                        renderTemplates()
                        renderTemplateChips()
                    }
                    .setNegativeButton("Vazgeç", null).show()
            }
            list.addView(item)
        }
    }

    private fun editTemplate(t: Template?) {
        val view = layoutInflater.inflate(R.layout.dialog_template, null)
        val name = view.findViewById<TextInputEditText>(R.id.etTplName)
        val text = view.findViewById<TextInputEditText>(R.id.etTplText)
        name.setText(t?.name.orEmpty())
        text.setText(t?.text.orEmpty())
        MaterialAlertDialogBuilder(this)
            .setTitle(if (t == null) "Yeni şablon" else "Şablonu düzenle")
            .setView(view)
            .setPositiveButton("Kaydet") { _, _ ->
                val n = name.text?.toString()?.trim().orEmpty()
                val b = text.text?.toString()?.trim().orEmpty()
                if (n.isEmpty() || b.isEmpty()) {
                    toast("Şablon adı ve metni gerekli")
                } else {
                    TemplateRepo.upsert(t?.id, n, b)
                    renderTemplates()
                    renderTemplateChips()
                    toast("Şablon kaydedildi")
                }
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    // ------------------------------------------------------------------ demo (ekran görüntüleri için)

    private fun loadDemo() {
        if (intent.getBooleanExtra("lisans", false)) {
            startActivity(Intent(this, LisansActivity::class.java).putExtra("demo", true))
        }
        intent.getStringExtra("channel")?.let { ch ->
            store.settings = store.settings.copy(channel = ch,
                emailSubject = if (ch == "email") "Sınav sonucunuz – {ad}" else store.settings.emailSubject)
            if (ch == "email" && !store.smtp.ready)
                store.smtp = SmtpConfig("smtp.gmail.com", 465, "ssl", "okul@gmail.com", "demo", "Okul Müdürlüğü")
            f<MaterialButtonToggleGroup>(R.id.toggleChannel).check(when (ch) {
                "sms" -> R.id.chSms; "email" -> R.id.chMail; else -> R.id.chWa
            })
            f<TextInputEditText>(R.id.etSubject).setText(store.settings.emailSubject)
            applyChannelUi()
            recheck(false)
        }
        f<TextInputEditText>(R.id.etMessage).setText(
            "{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı! Detaylar için bize yazabilirsiniz."
        )
        if (contacts.isEmpty()) setContacts(ContactParser.demo(), "Kisi_Listesi_Sablonu.xlsx")
        if (CampaignRepo.all().isEmpty()) {
            val cs = ContactParser.demo().filter { it.valid }
            for ((k, okN) in listOf(4, 3, 2).withIndex()) {
                val id = CampaignRepo.start("Musteriler_${k + 1}.xlsx",
                    "{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı!", "", false, cs)
                cs.forEachIndexed { i, c ->
                    CampaignRepo.record(id, c.row, if (i < okN) "ok" else "error", if (i < okN) "mesaj" else "Numara yok")
                }
                CampaignRepo.finish(id, false)
                Thread.sleep(2)
            }
        }
        previewIndex = 2
        demoLive = intent.getBooleanExtra("live", false)
        if (demoLive) {
            liveClosed = false
            SendState.statuses.value = mapOf(
                2 to RowStatus(RowKind.OK, "Gönderildi (dosya + mesaj)"),
                3 to RowStatus(RowKind.SENDING, "Gönderiliyor…"),
                4 to RowStatus(RowKind.WAIT, "Sırada"),
                5 to RowStatus(RowKind.WAIT, "Sırada"),
            )
            SendState.progress.value = "2 / 4  •  Ayşe Demir"
            SendState.countdown.value = "Sonraki mesaj: 1:12"
            SendState.hint.value = Hint("Arada telefonu kullanabilirsiniz", HintLevel.OK)
        } else {
            liveClosed = true
            SendState.statuses.value = emptyMap()
        }
        renderLive()
        val page = when (intent.getStringExtra("page")) {
            "campaigns" -> R.id.nav_campaigns
            "templates" -> R.id.nav_templates
            else -> R.id.nav_send
        }
        f<BottomNavigationView>(R.id.bottomNav).selectedItemId = page
        showPage(page)
        val scroll = f<NestedScrollView>(R.id.pageSend)
        if (intent.getBooleanExtra("scroll", false)) {
            scroll.postDelayed({ scroll.scrollTo(0, f<View>(R.id.previewCard).top - dp(12)) }, 700)
        } else {
            scroll.post { scroll.scrollTo(0, 0) }
        }
        if (intent.getBooleanExtra("sheet", false)) scroll.postDelayed({ openContactsSheet() }, 800)
        if (intent.getBooleanExtra("settings", false)) startActivity(Intent(this, SettingsActivity::class.java))
        if (intent.getBooleanExtra("panel", false)) WaAccessibilityService.instance?.demoPanel()
        else WaAccessibilityService.instance?.hideDemoPanel()
    }

    // ------------------------------------------------------------------ yardımcılar

    private fun chip(text: String, bg: Int, fg: Int): TextView {
        val t = TextView(this)
        t.text = text
        t.setBackgroundResource(bg)
        t.setTextColor(color(fg))
        t.textSize = 13f
        t.setTypeface(t.typeface, android.graphics.Typeface.BOLD)
        t.setPadding(dp(12), dp(6), dp(12), dp(6))
        t.gravity = Gravity.CENTER
        val lp = LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT)
        lp.marginEnd = dp(6)
        t.layoutParams = lp
        t.isClickable = true
        t.isFocusable = true
        return t
    }

    private fun color(id: Int) = ContextCompat.getColor(this, id)
    private fun dp(x: Int) = (x * resources.displayMetrics.density).toInt()

    private fun keepPermission(uri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: SecurityException) {
        }
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()

    companion object {
        fun shareReport(act: AppCompatActivity, store: Store) {
            val src = store.reportFile
            if (!src.exists()) {
                Toast.makeText(act, "Henüz rapor yok.", Toast.LENGTH_LONG).show()
                return
            }
            val dir = File(act.cacheDir, "share").apply { mkdirs() }
            val out = File(dir, "gonderim_raporu.csv")
            src.copyTo(out, overwrite = true)
            val uri = FileProvider.getUriForFile(act, "${act.packageName}.files", out)
            val send = Intent(Intent.ACTION_SEND)
                .setType("text/csv")
                .putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            act.startActivity(Intent.createChooser(send, "Raporu paylaş"))
        }
    }
}
