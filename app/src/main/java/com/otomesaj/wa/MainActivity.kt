package com.otomesaj.wa

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Shader
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.core.widget.NestedScrollView
import androidx.documentfile.provider.DocumentFile
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton
import com.google.android.material.button.MaterialButtonToggleGroup
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.progressindicator.LinearProgressIndicator
import com.google.android.material.tabs.TabLayout
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

class MainActivity : AppCompatActivity() {

    private lateinit var store: Store
    private var contacts: List<Contact> = emptyList()
    private val checked = LinkedHashSet<Int>()
    private var previewIndex = 0
    private var folderIndex: Map<String, Uri>? = null
    private var demo = false
    private var lastSummaryShown = 0L
    private var loadedCountryCode = ""

    private lateinit var adapter: ContactAdapter
    private lateinit var tabs: TabLayout
    private lateinit var pageContacts: View
    private lateinit var pageMessage: NestedScrollView
    private lateinit var banner: View
    private lateinit var tvSheet: TextView
    private lateinit var tvCount: TextView
    private lateinit var tvEmpty: TextView
    private lateinit var list: RecyclerView
    private lateinit var cbAll: MaterialCheckBox
    private lateinit var cbSendCommon: MaterialCheckBox
    private lateinit var etMessage: TextInputEditText
    private lateinit var toggleMode: MaterialButtonToggleGroup
    private lateinit var swCaption: MaterialSwitch
    private lateinit var rowCommonFile: LinearLayout
    private lateinit var tvCommonFile: TextView
    private lateinit var tvTo: TextView
    private lateinit var ivPreview: ImageView
    private lateinit var tvDoc: TextView
    private lateinit var tvBubble: TextView
    private lateinit var tvNote: TextView
    private lateinit var tvProgress: TextView
    private lateinit var tvCountdown: TextView
    private lateinit var tvToday: TextView
    private lateinit var progress: LinearProgressIndicator
    private lateinit var btnStart: MaterialButton
    private lateinit var btnStop: MaterialButton

    private val pickSheet = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.sheetUri = uri
            loadContacts(uri, showWarnings = true)
        }
    }

    private val pickCommonFile = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.commonFileUri = uri
            showCommonFile()
            updatePreview()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        store = Store(this)
        demo = intent.getBooleanExtra("demo", false)
        lastSummaryShown = getSharedPreferences("ui", MODE_PRIVATE).getLong("summary", 0L)

        tabs = findViewById(R.id.tabs)
        pageContacts = findViewById(R.id.pageContacts)
        pageMessage = findViewById(R.id.pageMessage)
        banner = findViewById(R.id.bannerPermission)
        tvSheet = findViewById(R.id.tvSheet)
        tvCount = findViewById(R.id.tvCount)
        tvEmpty = findViewById(R.id.tvEmpty)
        list = findViewById(R.id.list)
        cbAll = findViewById(R.id.cbAll)
        cbSendCommon = findViewById(R.id.cbSendCommon)
        etMessage = findViewById(R.id.etMessage)
        toggleMode = findViewById(R.id.toggleMode)
        swCaption = findViewById(R.id.swCaption)
        rowCommonFile = findViewById(R.id.rowCommonFile)
        tvCommonFile = findViewById(R.id.tvCommonFile)
        tvTo = findViewById(R.id.tvTo)
        ivPreview = findViewById(R.id.ivPreview)
        tvDoc = findViewById(R.id.tvDoc)
        tvBubble = findViewById(R.id.tvBubble)
        tvNote = findViewById(R.id.tvNote)
        tvProgress = findViewById(R.id.tvProgress)
        tvCountdown = findViewById(R.id.tvCountdown)
        tvToday = findViewById(R.id.tvToday)
        progress = findViewById(R.id.progress)
        btnStart = findViewById(R.id.btnStart)
        btnStop = findViewById(R.id.btnStop)
        findViewById<TextView>(R.id.tvVersion).text = "v$APP_VERSION"

        adapter = ContactAdapter(onToggle = { toggle(it) }, onPreview = { c ->
            previewIndex = contacts.indexOf(c).coerceAtLeast(0)
            tabs.getTabAt(1)?.select()
            updatePreview()
        })
        list.layoutManager = LinearLayoutManager(this)
        list.adapter = adapter

        tabs.addOnTabSelectedListener(object : TabLayout.OnTabSelectedListener {
            override fun onTabSelected(tab: TabLayout.Tab) = showTab(tab.position)
            override fun onTabUnselected(tab: TabLayout.Tab) {}
            override fun onTabReselected(tab: TabLayout.Tab) {}
        })

        findViewById<ImageButton>(R.id.btnSettings).setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }
        findViewById<MaterialButton>(R.id.btnPermission).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        findViewById<MaterialButton>(R.id.btnSheet).setOnClickListener {
            pickSheet.launch(
                arrayOf(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "text/csv", "text/comma-separated-values", "text/plain",
                    "application/vnd.ms-excel", "application/octet-stream"
                )
            )
        }
        cbAll.setOnClickListener { setAll(cbAll.isChecked) }

        // --- Mesaj sekmesi
        val s = store.settings
        etMessage.setText(store.commonMessage)
        cbSendCommon.isChecked = s.sendCommon
        toggleMode.check(if (s.withFile) R.id.btnWithFile else R.id.btnTextOnly)
        swCaption.isChecked = s.caption
        cbSendCommon.setOnCheckedChangeListener { _, _ -> saveMessageOptions(); updatePreview() }
        swCaption.setOnCheckedChangeListener { _, _ -> saveMessageOptions(); updatePreview() }
        toggleMode.addOnButtonCheckedListener { _, _, isChecked ->
            if (isChecked) { saveMessageOptions(); applyModeUi(); updatePreview() }
        }
        etMessage.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(e: Editable?) {
                store.commonMessage = e?.toString().orEmpty()
                updatePreview()
            }
        })
        findViewById<MaterialButton>(R.id.btnCommonFile).setOnClickListener { pickCommonFile.launch(arrayOf("*/*")) }
        findViewById<MaterialButton>(R.id.btnClearFile).setOnClickListener {
            store.commonFileUri = null
            showCommonFile()
            updatePreview()
        }
        findViewById<MaterialButton>(R.id.btnPrev).setOnClickListener { movePreview(-1) }
        findViewById<MaterialButton>(R.id.btnNext).setOnClickListener { movePreview(1) }

        btnStart.setOnClickListener { start() }
        btnStop.setOnClickListener { WaAccessibilityService.instance?.stopJob() }

        applyModeUi()
        showCommonFile()
        if (demo) loadDemo()
        else store.sheetUri?.let { loadContacts(it, showWarnings = false) } ?: renderList()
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
        refreshFolderIndex()
        updateToday()
        val reset = store.consumeResetFlag()
        val sheet = store.sheetUri
        if (!demo && !SendState.running.value && sheet != null && contacts.isNotEmpty() &&
            (reset || store.settings.countryCode != loadedCountryCode)
        ) loadContacts(sheet, showWarnings = false)
    }

    // ------------------------------------------------------------------ sekmeler

    private fun showTab(i: Int) {
        pageContacts.visibility = if (i == 0) View.VISIBLE else View.GONE
        pageMessage.visibility = if (i == 1) View.VISIBLE else View.GONE
        if (i == 1) updatePreview()
    }

    // ------------------------------------------------------------------ liste

    private fun loadContacts(uri: Uri, showWarnings: Boolean) {
        lifecycleScope.launch {
            try {
                val cc = store.settings.countryCode
                loadedCountryCode = cc
                val result = withContext(Dispatchers.IO) {
                    ContactParser.parse(SheetReader.read(this@MainActivity, uri), cc)
                }
                setContacts(result.contacts, displayName(this@MainActivity, uri) ?: "liste")
                if (showWarnings && result.warnings.isNotEmpty()) {
                    MaterialAlertDialogBuilder(this@MainActivity)
                        .setTitle("Listede uyarılar var")
                        .setMessage(result.warnings.take(30).joinToString("\n"))
                        .setPositiveButton("Tamam", null)
                        .show()
                }
            } catch (e: Exception) {
                setContacts(emptyList(), "")
                tvSheet.text = "Dosya okunamadı: ${e.message}\n(.xls değil .xlsx veya .csv kullanın)"
            }
        }
    }

    private fun setContacts(list: List<Contact>, fileName: String) {
        contacts = list
        checked.clear()
        contacts.filter { it.valid && !store.isSent(it.phone) }.forEach { checked.add(it.row) }
        previewIndex = 0
        if (fileName.isNotEmpty()) tvSheet.text = fileName
        SendState.statuses.value = emptyMap()
        renderList()
        updatePreview()
        val before = contacts.count { it.valid && store.isSent(it.phone) }
        if (before > 0) tvProgress.text = "$before kişi daha önce gönderildiği için seçilmedi"
    }

    private fun renderList() {
        adapter.items = contacts
        adapter.checked = checked.toSet()
        adapter.sentBefore = contacts.filter { store.isSent(it.phone) }.map { it.phone }.toSet()
        adapter.notifyDataSetChanged()
        tvEmpty.visibility = if (contacts.isEmpty()) View.VISIBLE else View.GONE
        list.visibility = if (contacts.isEmpty()) View.GONE else View.VISIBLE
        updateCounts()
    }

    private fun toggle(c: Contact) {
        if (!checked.remove(c.row)) checked.add(c.row)
        adapter.checked = checked.toSet()
        adapter.notifyItemChanged(contacts.indexOf(c))
        updateCounts()
    }

    private fun setAll(on: Boolean) {
        if (SendState.running.value) return
        checked.clear()
        if (on) contacts.filter { it.valid }.forEach { checked.add(it.row) }
        adapter.checked = checked.toSet()
        adapter.notifyDataSetChanged()
        updateCounts()
    }

    private fun updateCounts() {
        val valid = contacts.count { it.valid }
        tvCount.text = if (contacts.isEmpty()) "" else "${contacts.size} kişi  •  ${checked.size} seçili"
        cbAll.isChecked = valid > 0 && checked.size == valid
    }

    // ------------------------------------------------------------------ mesaj / önizleme

    private fun saveMessageOptions() {
        store.settings = store.settings.copy(
            sendCommon = cbSendCommon.isChecked,
            withFile = toggleMode.checkedButtonId == R.id.btnWithFile,
            caption = swCaption.isChecked,
        )
    }

    private fun applyModeUi() {
        val withFile = toggleMode.checkedButtonId == R.id.btnWithFile
        swCaption.isEnabled = withFile
        rowCommonFile.alpha = if (withFile) 1f else 0.4f
        for (i in 0 until rowCommonFile.childCount) rowCommonFile.getChildAt(i).isEnabled = withFile
    }

    private fun showCommonFile() {
        tvCommonFile.text = store.commonFileUri?.let { displayName(this, it) ?: "seçildi" } ?: "Ortak dosya yok"
    }

    private fun movePreview(d: Int) {
        if (contacts.isEmpty()) return
        previewIndex = (previewIndex + d + contacts.size) % contacts.size
        updatePreview()
    }

    private fun refreshFolderIndex() {
        val tree = store.folderUri ?: run { folderIndex = null; return }
        lifecycleScope.launch {
            folderIndex = withContext(Dispatchers.IO) {
                try {
                    val map = HashMap<String, Uri>()
                    fun walk(dir: DocumentFile, depth: Int) {
                        for (f in dir.listFiles()) {
                            if (f.isDirectory && depth < 2) walk(f, depth + 1)
                            else if (f.isFile) f.name?.let { map.putIfAbsent(it.lowercase(), f.uri) }
                        }
                    }
                    DocumentFile.fromTreeUri(this@MainActivity, tree)?.let { walk(it, 0) }
                    map
                } catch (_: Exception) {
                    null
                }
            }
            updatePreview()
        }
    }

    private fun updatePreview() {
        if (!::tvTo.isInitialized) return
        val c = contacts.getOrNull(previewIndex)
        if (c == null) {
            tvTo.text = "Kişi listesi yüklenmedi"
            ivPreview.visibility = View.GONE
            tvDoc.visibility = View.GONE
            tvBubble.text = etMessage.text?.toString().orEmpty().ifBlank { "(mesaj yok)" }
            tvNote.text = ""
            return
        }
        tvTo.text = "Kime: ${c.name.ifBlank { "-" }}  •  " + (if (c.valid) "+${c.phone}" else "${c.rawPhone} (geçersiz)") +
            "   (${previewIndex + 1}/${contacts.size})"
        val s = store.settings.copy(
            sendCommon = cbSendCommon.isChecked,
            withFile = toggleMode.checkedButtonId == R.id.btnWithFile,
            caption = swCaption.isChecked,
        )
        val common = store.commonFileUri
        val plan = Planner.planFor(
            c, s, etMessage.text?.toString().orEmpty(), common,
            common?.let { displayName(this, it) } ?: "", folderIndex, store.folderUri != null || demo
        )
        // dosya
        val fileLabel = plan.fileLabel
        val isImage = Regex("\\.(jpe?g|png|gif|webp|bmp)$", RegexOption.IGNORE_CASE).containsMatchIn(fileLabel)
        ivPreview.visibility = View.GONE
        tvDoc.visibility = View.GONE
        if (fileLabel.isNotEmpty()) {
            val bmp = when {
                !isImage -> null
                plan.file != null -> loadThumb(plan.file)
                demo -> demoImage()
                else -> null
            }
            if (bmp != null) {
                ivPreview.setImageBitmap(bmp)
                ivPreview.visibility = View.VISIBLE
            } else {
                tvDoc.text = "▤  $fileLabel"
                tvDoc.visibility = View.VISIBLE
            }
        }
        tvBubble.text = plan.text.ifBlank { "(mesaj yok)" }
        tvBubble.visibility = if (plan.text.isBlank() && fileLabel.isNotEmpty()) View.GONE else View.VISIBLE
        val notes = ArrayList<String>()
        if (plan.note.isNotEmpty()) notes += "⚠ ${plan.note}"
        if (s.caption && s.withFile && fileLabel.isNotEmpty() && plan.text.isNotBlank())
            notes += "Mesaj, dosyanın altına açıklama olarak eklenecek."
        if (c.valid && store.isSent(c.phone)) notes += "Bu kişiye daha önce gönderildi."
        tvNote.text = notes.joinToString("\n")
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
        val b = Bitmap.createBitmap(640, 480, Bitmap.Config.ARGB_8888)
        val cv = Canvas(b)
        val p = Paint().apply {
            shader = LinearGradient(0f, 0f, 0f, 480f, Color.rgb(40, 120, 160), Color.rgb(160, 200, 60), Shader.TileMode.CLAMP)
        }
        cv.drawRect(0f, 0f, 640f, 480f, p)
        cv.drawCircle(320f, 240f, 100f, Paint().apply { color = Color.rgb(250, 200, 80); isAntiAlias = true })
        return b
    }

    // ------------------------------------------------------------------ gönderim

    private fun start() {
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
        val chosen = contacts.filter { it.row in checked }
        if (chosen.isEmpty()) {
            toast("Gönderilecek kişi seçilmedi.")
            return
        }
        saveMessageOptions()
        val s = store.settings
        val commonMsg = etMessage.text?.toString().orEmpty()
        val commonFile = store.commonFileUri
        val plans = chosen.map {
            Planner.planFor(it, s, commonMsg, commonFile, "", folderIndex, store.folderUri != null)
        }
        val problems = plans.count { it.note.isNotEmpty() }
        val withFile = plans.count { it.note.isEmpty() && (it.file != null || it.fileLabel.isNotEmpty()) }
        val personal = chosen.count { it.personalMsg && it.message.isNotBlank() }
        val msg = buildString {
            append("${chosen.size} kişiye gönderilecek.\n\n")
            append("•  Kişiye özel mesaj: $personal\n")
            append("•  Ortak mesaj: ${chosen.size - personal}\n")
            append("•  Dosyalı: $withFile\n")
            if (problems > 0) append("\n⚠  $problems kişide sorun var (dosya bulunamadı / içerik yok), bunlar atlanacak.\n")
            append("\nBugün gönderilen: ${store.todayCount()} / ${s.dailyLimit}\n\n")
            append("Gönderim sırasında telefonunuzu kullanabilirsiniz. Ekranın üstündeki küçük panel durumu gösterir; ")
            append("panel kırmızıyken birkaç saniye ekrana dokunmayın.")
        }
        MaterialAlertDialogBuilder(this)
            .setTitle("Gönderim başlasın mı?")
            .setMessage(msg)
            .setPositiveButton("Başlat") { _, _ ->
                val ok = service.startJob(
                    SendJob(chosen, commonMsg, commonFile, commonFile?.let { displayName(this, it) } ?: "",
                        store.folderUri, s)
                )
                if (!ok) toast("Zaten çalışıyor.")
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    private fun observeState() {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                launch { SendState.serviceOn.collect { on -> banner.visibility = if (on || demo) View.GONE else View.VISIBLE } }
                launch {
                    SendState.running.collect { running ->
                        btnStart.isEnabled = !running
                        btnStop.isEnabled = running
                        btnStart.text = if (running) "Gönderiliyor…" else "WhatsApp ile Gönder"
                        adapter.locked = running
                        adapter.notifyDataSetChanged()
                        updateToday()
                    }
                }
                launch { SendState.progress.collect { if (it.isNotBlank()) tvProgress.text = it } }
                launch { SendState.countdown.collect { tvCountdown.text = it } }
                launch { SendState.fraction.collect { progress.setProgressCompat((it * 1000).toInt(), true) } }
                launch {
                    SendState.statuses.collect { map ->
                        // gönderilenlerin işaretini kaldır
                        map.filterValues { it.kind == RowKind.OK }.keys.forEach { checked.remove(it) }
                        adapter.statuses = map
                        adapter.checked = checked.toSet()
                        adapter.notifyDataSetChanged()
                        updateCounts()
                        updateToday()
                    }
                }
                launch { SendState.summary.collect { it?.let { s -> showSummary(s) } } }
            }
        }
    }

    private fun showSummary(s: Summary) {
        if (s.id <= lastSummaryShown) return
        lastSummaryShown = s.id
        getSharedPreferences("ui", MODE_PRIVATE).edit().putLong("summary", s.id).apply()
        tvProgress.text = if (s.stopped) "Durduruldu" else "Tamamlandı"
        MaterialAlertDialogBuilder(this)
            .setTitle(if (s.stopped) "Gönderim durduruldu" else "Gönderim tamamlandı")
            .setMessage("✓  Gönderildi: ${s.ok}\n✕  Hata: ${s.error}\n–  Atlandı: ${s.skip}\n\nToplam seçili: ${s.total}")
            .setPositiveButton("Tamam", null)
            .setNeutralButton("Raporu paylaş") { _, _ -> shareReport(this, store) }
            .show()
    }

    private fun updateToday() {
        if (!::store.isInitialized) return
        tvToday.text = "Bugün gönderilen: ${store.todayCount()} / ${store.settings.dailyLimit}"
    }

    // ------------------------------------------------------------------ demo (ekran görüntüleri için)

    private fun loadDemo() {
        etMessage.setText("{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı! Detaylar için bize yazabilirsiniz.")
        setContacts(ContactParser.demo(), "Kisi_Listesi_Sablonu.xlsx")
        checked.clear(); checked.addAll(listOf(3, 4, 5))
        SendState.statuses.value = mapOf(
            2 to RowStatus(RowKind.OK, "Gönderildi (dosya + mesaj)"),
            3 to RowStatus(RowKind.SENDING, "Gönderiliyor…"),
            4 to RowStatus(RowKind.WAIT, "Sırada"),
            5 to RowStatus(RowKind.WAIT, "Sırada"),
        )
        SendState.progress.value = "2 / 4  •  Ayşe Demir"
        SendState.countdown.value = "Sonraki mesaj: 1:12"
        SendState.fraction.value = 0.4f
        previewIndex = 2
        updatePreview()
        val tab = intent.getIntExtra("tab", 0)
        tabs.getTabAt(tab)?.select()
        showTab(tab)
        if (intent.getBooleanExtra("scroll", false)) {
            pageMessage.postDelayed({ pageMessage.fullScroll(View.FOCUS_DOWN) }, 600)
        } else {
            pageMessage.post { pageMessage.scrollTo(0, 0) }
        }
        if (intent.getBooleanExtra("settings", false)) {
            startActivity(Intent(this, SettingsActivity::class.java))
        }
        if (intent.getBooleanExtra("panel", false)) {
            WaAccessibilityService.instance?.demoPanel()
        }
    }

    // ------------------------------------------------------------------ yardımcılar

    private fun keepPermission(uri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: SecurityException) {
        }
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_LONG).show()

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
