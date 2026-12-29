package com.otomesaj.wa

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.ImageButton
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class SettingsActivity : AppCompatActivity() {

    private lateinit var store: Store
    private val et = HashMap<String, TextInputEditText>()
    private lateinit var swHours: MaterialSwitch
    private lateinit var swIdle: MaterialSwitch
    private lateinit var swReturn: MaterialSwitch
    private lateinit var swBusiness: MaterialSwitch
    private lateinit var tvFolder: TextView

    private val pickFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            try {
                contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            } catch (_: SecurityException) {
            }
            store.folderUri = uri
            showFolder()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)
        store = Store(this)

        for ((key, id) in listOf(
            "min" to R.id.etMin, "max" to R.id.etMax, "every" to R.id.etBreakEvery, "daily" to R.id.etDaily,
            "bmin" to R.id.etBreakMin, "bmax" to R.id.etBreakMax, "hs" to R.id.etHourStart,
            "he" to R.id.etHourEnd, "wait" to R.id.etOpenWait, "cc" to R.id.etCountry,
        )) et[key] = findViewById(id)
        swHours = findViewById(R.id.swHours)
        swIdle = findViewById(R.id.swIdle)
        swReturn = findViewById(R.id.swReturn)
        swBusiness = findViewById(R.id.swBusiness)
        tvFolder = findViewById(R.id.tvFolder)

        val s = store.settings
        et["min"]!!.setText(s.minDelaySec.toString())
        et["max"]!!.setText(s.maxDelaySec.toString())
        et["every"]!!.setText(s.breakEvery.toString())
        et["daily"]!!.setText(s.dailyLimit.toString())
        et["bmin"]!!.setText(s.breakMinMin.toString())
        et["bmax"]!!.setText(s.breakMaxMin.toString())
        et["hs"]!!.setText(s.hourStart)
        et["he"]!!.setText(s.hourEnd)
        et["wait"]!!.setText(s.openWaitSec.toString())
        et["cc"]!!.setText(s.countryCode)
        swHours.isChecked = s.useHours
        swIdle.isChecked = s.waitIdle
        swReturn.isChecked = s.returnToApp
        swBusiness.isChecked = s.business
        showFolder()

        setupMail()
        setupLisans()
        findViewById<ImageButton>(R.id.btnBack).setOnClickListener { finish() }
        findViewById<MaterialButton>(R.id.btnService).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        findViewById<MaterialButton>(R.id.btnSafe).setOnClickListener { preset(45, 120, 20) }
        findViewById<MaterialButton>(R.id.btnNormal).setOnClickListener { preset(20, 45, 25) }
        findViewById<MaterialButton>(R.id.btnFast).setOnClickListener { preset(10, 20, 30) }
        findViewById<MaterialButton>(R.id.btnFolder).setOnClickListener { pickFolder.launch(null) }
        findViewById<MaterialButton>(R.id.btnReport).setOnClickListener { MainActivity.shareReport(this, store) }
        findViewById<MaterialButton>(R.id.btnLog).setOnClickListener {
            MaterialAlertDialogBuilder(this)
                .setTitle("Günlük")
                .setMessage(SendState.log.value.ifBlank { "Henüz kayıt yok." }.take(6000))
                .setPositiveButton("Kapat", null)
                .show()
        }
        findViewById<MaterialButton>(R.id.btnReset).setOnClickListener {
            MaterialAlertDialogBuilder(this)
                .setTitle("Kayıtlar sıfırlansın mı?")
                .setMessage("\"Gönderildi\" kayıtları ve rapor silinir. Listedeki herkes yeniden seçilebilir hale gelir.")
                .setPositiveButton("Sıfırla") { _, _ ->
                    store.resetCampaign()
                    SendState.statuses.value = emptyMap()
                    Toast.makeText(this, "Sıfırlandı. Listeyi yeniden açın.", Toast.LENGTH_LONG).show()
                }
                .setNegativeButton("Vazgeç", null)
                .show()
        }
        findViewById<TextView>(R.id.tvAbout).text = "WA Toplu Gönderim  •  sürüm $APP_VERSION"
        val themeGroup = findViewById<com.google.android.material.button.MaterialButtonToggleGroup>(R.id.toggleTheme)
        themeGroup.check(when (store.theme) { "light" -> R.id.thLight; "dark" -> R.id.thDark; else -> R.id.thSystem })
        themeGroup.addOnButtonCheckedListener { _, id, isChecked ->
            if (isChecked) {
                val t = when (id) { R.id.thLight -> "light"; R.id.thDark -> "dark"; else -> "system" }
                if (t != store.theme) {
                    store.theme = t
                    WaApp.applyTheme(t)
                }
            }
        }

        val tvService = findViewById<TextView>(R.id.tvService)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                SendState.serviceOn.collect { on ->
                    tvService.text = if (on) "✓  Açık, hazır" else "✕  Kapalı: Yüklü uygulamalar > WA Toplu Gönderim > Aç"
                    tvService.setTextColor(ContextCompat.getColor(this@SettingsActivity, if (on) R.color.ok_green else R.color.red))
                }
            }
        }
    }

    override fun onPause() {
        super.onPause()
        save()
        saveMail()
    }

    // ------------------------------------------------------------------ lisans

    private fun setupLisans() {
        renderLisans()
        findViewById<MaterialButton>(R.id.btnLicCheck).setOnClickListener { b ->
            b.isEnabled = false
            lifecycleScope.launch {
                Lisans.denetle(this@SettingsActivity, zorla = true)
                b.isEnabled = true
                renderLisans()
                android.widget.Toast.makeText(this@SettingsActivity,
                    if (Lisans.izinli()) "Lisans güncel." else "Lisans geçerli değil.", android.widget.Toast.LENGTH_SHORT).show()
            }
        }
        findViewById<MaterialButton>(R.id.btnLicContact).setOnClickListener {
            Lisans.destekLink()?.let { startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(it))) }
        }
        findViewById<MaterialButton>(R.id.btnLicChange).setOnClickListener {
            com.google.android.material.dialog.MaterialAlertDialogBuilder(this)
                .setTitle("Lisans kodu değiştirilsin mi?")
                .setMessage("Bu cihazdaki lisans kaldırılır, yeni kod girmeniz istenir. Kişi listeleri ve geçmiş silinmez.")
                .setPositiveButton("Değiştir") { _, _ ->
                    Lisans.cikis()
                    startActivity(android.content.Intent(this, LisansActivity::class.java)
                        .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_CLEAR_TASK))
                    finish()
                }
                .setNegativeButton("Vazgeç", null).show()
        }
    }

    private fun renderLisans() {
        val k = Lisans.kayit()
        findViewById<TextView>(R.id.tvLicFirm).text = k?.ad?.ifBlank { null } ?: "Lisans yok"
        val t = k?.let { Lisans.gunKaldi(it.bitis) }
        val oz = mapOf(Lisans.OZ_WHATSAPP to "WhatsApp", Lisans.OZ_SMS to "SMS", Lisans.OZ_EPOSTA to "E-posta", Lisans.OZ_DOSYA to "Dosya")
        val kapali = oz.filterKeys { !Lisans.oz(it) }.values
        val son = Lisans.sonDenetim
        findViewById<TextView>(R.id.tvLicInfo).text = buildString {
            append("Firma kodu: ${Lisans.kod.ifBlank { "—" }}\n")
            append(when {
                k == null -> ""
                t == null -> "Süresiz lisans"
                t < 0 -> "Süresi ${Lisans.tr(k.bitis)} tarihinde doldu"
                else -> (if (k.deneme) "Deneme • " else "") + "Bitiş: ${Lisans.tr(k.bitis)} ($t gün)"
            })
            if (kapali.isNotEmpty()) append("\nLisansta olmayan: " + kapali.joinToString(", "))
            if (son > 0) append("\nSon kontrol: " + java.text.SimpleDateFormat("dd.MM.yyyy HH:mm", java.util.Locale("tr")).format(java.util.Date(son)))
        }
        findViewById<View>(R.id.btnLicContact).visibility = if (Lisans.destekLink() != null) View.VISIBLE else View.GONE
    }

    // ------------------------------------------------------------------ e-posta hesabı

    private fun mailField(id: Int) = findViewById<TextInputEditText>(id)

    private fun setupMail() {
        val c = store.smtp
        mailField(R.id.etMailUser).setText(c.user)
        mailField(R.id.etMailPass).setText(c.pass)
        mailField(R.id.etMailName).setText(c.name)
        mailField(R.id.etSmtpHost).setText(c.host)
        mailField(R.id.etSmtpPort).setText(c.port.toString())
        val sec = findViewById<com.google.android.material.button.MaterialButtonToggleGroup>(R.id.toggleSec)
        sec.check(if (c.security == "starttls") R.id.secTls else R.id.secSsl)
        val row = findViewById<android.widget.LinearLayout>(R.id.presetRow)
        for ((name, p) in SmtpConfig.PRESETS) {
            val b = MaterialButton(this, null, com.google.android.material.R.attr.materialButtonOutlinedStyle)
            b.text = name
            b.textSize = 12f
            val lp = android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT, android.widget.LinearLayout.LayoutParams.WRAP_CONTENT)
            lp.marginEnd = (6 * resources.displayMetrics.density).toInt()
            b.layoutParams = lp
            b.setOnClickListener { applyPreset(p) }
            row.addView(b)
        }
        mailField(R.id.etMailUser).setOnFocusChangeListener { _, has ->
            if (!has && mailField(R.id.etSmtpHost).text.isNullOrBlank()) {
                SmtpConfig.guess(mailField(R.id.etMailUser).text.toString().trim())?.let { applyPreset(it) }
            }
        }
        val tv = findViewById<TextView>(R.id.tvMailTest)
        findViewById<MaterialButton>(R.id.btnMailTest).setOnClickListener {
            saveMail()
            val cfg = store.smtp
            if (!cfg.ready) {
                tv.text = "E-posta, şifre ve sunucu gerekli"
                tv.setTextColor(ContextCompat.getColor(this, R.color.orange))
                return@setOnClickListener
            }
            tv.text = "Bağlanılıyor…"
            tv.setTextColor(ContextCompat.getColor(this, R.color.muted))
            lifecycleScope.launch {
                val m = Mailer(this@SettingsActivity, cfg)
                val err = withContext(Dispatchers.IO) { m.connect().also { m.close() } }
                tv.text = if (err == null) "✓ Bağlantı başarılı" else "✕ $err"
                tv.setTextColor(ContextCompat.getColor(this@SettingsActivity, if (err == null) R.color.ok_green else R.color.red))
            }
        }
    }

    private fun applyPreset(p: Triple<String, Int, String>) {
        mailField(R.id.etSmtpHost).setText(p.first)
        mailField(R.id.etSmtpPort).setText(p.second.toString())
        findViewById<com.google.android.material.button.MaterialButtonToggleGroup>(R.id.toggleSec)
            .check(if (p.third == "starttls") R.id.secTls else R.id.secSsl)
    }

    private fun saveMail() {
        val sec = findViewById<com.google.android.material.button.MaterialButtonToggleGroup>(R.id.toggleSec)
        store.smtp = SmtpConfig(
            host = mailField(R.id.etSmtpHost).text?.toString()?.trim().orEmpty(),
            port = mailField(R.id.etSmtpPort).text?.toString()?.trim()?.toIntOrNull() ?: 465,
            security = if (sec.checkedButtonId == R.id.secTls) "starttls" else "ssl",
            user = mailField(R.id.etMailUser).text?.toString()?.trim().orEmpty(),
            pass = mailField(R.id.etMailPass).text?.toString()?.replace(" ", "").orEmpty(),
            name = mailField(R.id.etMailName).text?.toString()?.trim().orEmpty(),
        )
    }

    private fun preset(a: Int, b: Int, every: Int) {
        et["min"]!!.setText(a.toString())
        et["max"]!!.setText(b.toString())
        et["every"]!!.setText(every.toString())
        Toast.makeText(this, "Hız ayarı uygulandı", Toast.LENGTH_SHORT).show()
    }

    private fun showFolder() {
        tvFolder.text = store.folderUri?.let { folderLabel(it) } ?: "Klasör seçilmedi"
    }

    private fun folderLabel(uri: Uri): String =
        "📁 " + (uri.lastPathSegment?.substringAfterLast(':')?.ifBlank { "Ana klasör" } ?: "seçildi")

    private fun num(key: String, def: Int): Int = et[key]!!.text?.toString()?.trim()?.toIntOrNull() ?: def

    private fun hm(key: String, def: String): String {
        val t = et[key]!!.text?.toString()?.trim().orEmpty()
        return if (Regex("^([01]?\\d|2[0-3]):[0-5]\\d$").matches(t)) t else def
    }

    private fun save() {
        val old = store.settings
        val a = num("min", 45).coerceAtLeast(10)
        val b = num("max", 120).coerceAtLeast(10)
        val bm = num("bmin", 10).coerceAtLeast(1)
        val bx = num("bmax", 20).coerceAtLeast(1)
        val cc = et["cc"]!!.text?.toString()?.filter { it.isDigit() }.orEmpty().ifEmpty { "90" }
        store.settings = old.copy(
            minDelaySec = minOf(a, b), maxDelaySec = maxOf(a, b),
            breakEvery = num("every", 20).coerceAtLeast(0),
            breakMinMin = minOf(bm, bx), breakMaxMin = maxOf(bm, bx),
            dailyLimit = num("daily", 100).coerceAtLeast(1),
            useHours = swHours.isChecked,
            hourStart = hm("hs", old.hourStart), hourEnd = hm("he", old.hourEnd),
            openWaitSec = num("wait", 3).coerceIn(1, 15),
            countryCode = cc,
            waitIdle = swIdle.isChecked,
            returnToApp = swReturn.isChecked,
            business = swBusiness.isChecked,
        )
    }
}
