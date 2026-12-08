package com.otomesaj.wa

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.google.android.material.materialswitch.MaterialSwitch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

class MainActivity : AppCompatActivity() {

    private lateinit var store: Store
    private var contacts: List<Contact> = emptyList()

    private lateinit var tvService: TextView
    private lateinit var tvSheet: TextView
    private lateinit var tvFolder: TextView
    private lateinit var tvCommonFile: TextView
    private lateinit var etMessage: EditText
    private lateinit var etMin: EditText
    private lateinit var etMax: EditText
    private lateinit var etBreakEvery: EditText
    private lateinit var etBreakMin: EditText
    private lateinit var etBreakMax: EditText
    private lateinit var etDaily: EditText
    private lateinit var swBusiness: MaterialSwitch
    private lateinit var tvToday: TextView
    private lateinit var tvProgress: TextView
    private lateinit var tvCountdown: TextView
    private lateinit var tvLog: TextView
    private lateinit var btnStart: Button
    private lateinit var btnStop: Button

    private val pickSheet = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.sheetUri = uri
            loadContacts(uri, showWarnings = true)
        }
    }

    private val pickFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.folderUri = uri
            showFolder()
        }
    }

    private val pickCommonFile = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            keepPermission(uri)
            store.commonFileUri = uri
            showCommonFile()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        // Gönderim sırasında ekran kapanırsa WhatsApp'a basılamaz
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        store = Store(this)

        tvService = findViewById(R.id.tvService)
        tvSheet = findViewById(R.id.tvSheet)
        tvFolder = findViewById(R.id.tvFolder)
        tvCommonFile = findViewById(R.id.tvCommonFile)
        etMessage = findViewById(R.id.etMessage)
        etMin = findViewById(R.id.etMin)
        etMax = findViewById(R.id.etMax)
        etBreakEvery = findViewById(R.id.etBreakEvery)
        etBreakMin = findViewById(R.id.etBreakMin)
        etBreakMax = findViewById(R.id.etBreakMax)
        etDaily = findViewById(R.id.etDaily)
        swBusiness = findViewById(R.id.swBusiness)
        tvToday = findViewById(R.id.tvToday)
        tvProgress = findViewById(R.id.tvProgress)
        tvCountdown = findViewById(R.id.tvCountdown)
        tvLog = findViewById(R.id.tvLog)
        btnStart = findViewById(R.id.btnStart)
        btnStop = findViewById(R.id.btnStop)

        findViewById<Button>(R.id.btnService).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        findViewById<Button>(R.id.btnSheet).setOnClickListener {
            pickSheet.launch(
                arrayOf(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "text/csv", "text/comma-separated-values", "text/plain",
                    "application/vnd.ms-excel", "application/octet-stream"
                )
            )
        }
        findViewById<Button>(R.id.btnFolder).setOnClickListener { pickFolder.launch(null) }
        findViewById<Button>(R.id.btnCommonFile).setOnClickListener { pickCommonFile.launch(arrayOf("*/*")) }
        findViewById<Button>(R.id.btnClearFile).setOnClickListener {
            store.commonFileUri = null
            showCommonFile()
        }
        btnStart.setOnClickListener { start() }
        btnStop.setOnClickListener { WaAccessibilityService.instance?.stopJob() }
        findViewById<Button>(R.id.btnReport).setOnClickListener { shareReport() }
        findViewById<Button>(R.id.btnReset).setOnClickListener { confirmReset() }

        // Kayıtlı değerleri geri yükle
        etMessage.setText(store.commonMessage)
        val s = store.settings
        etMin.setText(s.minDelaySec.toString())
        etMax.setText(s.maxDelaySec.toString())
        etBreakEvery.setText(s.breakEvery.toString())
        etBreakMin.setText(s.breakMinMin.toString())
        etBreakMax.setText(s.breakMaxMin.toString())
        etDaily.setText(s.dailyLimit.toString())
        swBusiness.isChecked = s.business
        store.sheetUri?.let { loadContacts(it, showWarnings = false) }
        showFolder()
        showCommonFile()

        observeState()
    }

    override fun onResume() {
        super.onResume()
        updateToday()
    }

    override fun onPause() {
        super.onPause()
        saveForm()
    }

    // ------------------------------------------------------------------

    private fun observeState() {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                launch {
                    SendState.serviceOn.collect { on ->
                        tvService.text = if (on) "✅ Açık — hazır" else
                            "❌ Kapalı. 'İzin ayarlarını aç' > Yüklü uygulamalar > WA Toplu Gönderim > Aç"
                    }
                }
                launch {
                    SendState.running.collect { running ->
                        btnStart.isEnabled = !running
                        btnStop.isEnabled = running
                        updateToday()
                    }
                }
                launch { SendState.progress.collect { tvProgress.text = it } }
                launch { SendState.countdown.collect { tvCountdown.text = it } }
                launch {
                    SendState.log.collect {
                        tvLog.text = it
                        updateToday()
                    }
                }
            }
        }
    }

    private fun start() {
        saveForm()
        val service = WaAccessibilityService.instance
        if (service == null) {
            toast("Önce erişilebilirlik iznini açın (1. adım).")
            return
        }
        if (contacts.isEmpty()) {
            toast("Önce kişi listesini seçin.")
            return
        }
        val s = store.settings
        if (s.minDelaySec < 10) {
            toast("Mesaj arası en az 10 saniye olmalı.")
            return
        }
        val needsCommonMsg = contacts.any { !(it.personalMsg && it.message.isNotBlank()) }
        val commonMsg = store.commonMessage
        val commonFile = store.commonFileUri
        val warn = if (needsCommonMsg && commonMsg.isBlank() && commonFile == null)
            "\n\n⚠ Ortak mesaj ve ortak belge boş. Özel mesajı olmayan kişiler atlanacak." else ""

        val remaining = contacts.count { !store.isSent(it.phone) }
        AlertDialog.Builder(this)
            .setTitle("Gönderim başlasın mı?")
            .setMessage(
                "$remaining kişiye gönderilecek.\n" +
                    "Bugün gönderilen: ${store.todayCount()} / ${s.dailyLimit}\n\n" +
                    "Gönderim sırasında telefonu kullanmayın, ekranı kilitlemeyin ve şarjda tutun.$warn"
            )
            .setPositiveButton("Başlat") { _, _ ->
                val ok = service.startJob(SendJob(contacts, commonMsg, commonFile, store.folderUri, s))
                if (!ok) toast("Zaten çalışıyor.")
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    private fun loadContacts(uri: Uri, showWarnings: Boolean) {
        lifecycleScope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    ContactParser.parse(SheetReader.read(this@MainActivity, uri))
                }
                contacts = result.contacts
                val name = displayName(this@MainActivity, uri) ?: "liste"
                val pm = contacts.count { it.personalMsg }
                val pf = contacts.count { it.personalFile }
                tvSheet.text = "📄 $name: ${contacts.size} kişi  (özel mesaj: $pm, özel belge: $pf)"
                if (showWarnings && result.warnings.isNotEmpty()) {
                    AlertDialog.Builder(this@MainActivity)
                        .setTitle("Listede uyarılar var")
                        .setMessage(result.warnings.take(30).joinToString("\n"))
                        .setPositiveButton("Tamam", null)
                        .show()
                }
                updateToday()
            } catch (e: Exception) {
                contacts = emptyList()
                tvSheet.text = "❌ Dosya okunamadı: ${e.message}\n(.xls değil .xlsx veya .csv kullanın)"
            }
        }
    }

    private fun saveForm() {
        if (!::store.isInitialized) return
        store.commonMessage = etMessage.text.toString()
        fun num(e: EditText, def: Int) = e.text.toString().trim().toIntOrNull() ?: def
        val min = num(etMin, 45)
        val max = num(etMax, 120)
        val bMin = num(etBreakMin, 10)
        val bMax = num(etBreakMax, 20)
        store.settings = SendSettings(
            minDelaySec = minOf(min, max),
            maxDelaySec = maxOf(min, max),
            breakEvery = num(etBreakEvery, 20),
            breakMinMin = minOf(bMin, bMax),
            breakMaxMin = maxOf(bMin, bMax),
            dailyLimit = num(etDaily, 100),
            business = swBusiness.isChecked,
        )
    }

    private fun updateToday() {
        if (!::store.isInitialized) return
        val sent = contacts.count { store.isSent(it.phone) }
        tvToday.text = "Bugün gönderilen: ${store.todayCount()}   •   Bu listede gönderilmiş: $sent / ${contacts.size}"
    }

    private fun showFolder() {
        tvFolder.text = store.folderUri?.let { "📁 " + (it.lastPathSegment?.substringAfterLast(':') ?: "seçildi") }
            ?: "Klasör seçilmedi (sadece özel belge varsa gerekli)"
    }

    private fun showCommonFile() {
        tvCommonFile.text = store.commonFileUri?.let { "📎 " + (displayName(this, it) ?: "seçildi") }
            ?: "Ortak belge yok"
    }

    private fun keepPermission(uri: Uri) {
        try {
            contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: SecurityException) {
        }
    }

    private fun shareReport() {
        val src = store.reportFile
        if (!src.exists()) {
            toast("Henüz rapor yok.")
            return
        }
        val dir = File(cacheDir, "share").apply { mkdirs() }
        val out = File(dir, "gonderim_raporu.csv")
        src.copyTo(out, overwrite = true)
        val uri = FileProvider.getUriForFile(this, "$packageName.files", out)
        val send = Intent(Intent.ACTION_SEND)
            .setType("text/csv")
            .putExtra(Intent.EXTRA_STREAM, uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(send, "Raporu paylaş"))
    }

    private fun confirmReset() {
        AlertDialog.Builder(this)
            .setTitle("Yeni kampanya")
            .setMessage("\"Gönderildi\" kayıtları ve rapor silinsin mi? Sonra aynı kişilere tekrar gönderilebilir.")
            .setPositiveButton("Sil") { _, _ ->
                store.resetCampaign()
                SendState.log.value = ""
                updateToday()
                toast("Sıfırlandı.")
            }
            .setNegativeButton("Vazgeç", null)
            .show()
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
}
