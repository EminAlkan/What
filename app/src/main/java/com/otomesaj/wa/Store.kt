package com.otomesaj.wa

import android.content.Context
import android.net.Uri
import kotlinx.coroutines.flow.MutableStateFlow
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

const val APP_VERSION = "3.0"

data class SendSettings(
    val minDelaySec: Int = 45,
    val maxDelaySec: Int = 120,
    val breakEvery: Int = 20,        // her N mesajda bir mola
    val breakMinMin: Int = 10,
    val breakMaxMin: Int = 20,
    val dailyLimit: Int = 100,
    val business: Boolean = false,   // WhatsApp Business kullan
    val sendCommon: Boolean = true,  // özel mesajı olmayanlara ortak mesaj gitsin
    val withFile: Boolean = true,    // "Mesaj + dosya" modu
    val caption: Boolean = false,    // mesajı dosyanın açıklaması olarak ekle
    val useHours: Boolean = true,
    val hourStart: String = "09:00",
    val hourEnd: String = "21:00",
    val countryCode: String = "90",
    val openWaitSec: Int = 3,        // WhatsApp'ın açılması için bekleme
    val waitIdle: Boolean = true,    // telefonu kullanırken araya girme
    val returnToApp: Boolean = true, // gönderimden sonra kullandığınız uygulamaya dön
    val matchByName: Boolean = false, // dosyayı kişinin adından bul ("Ahmet Yılmaz.pdf")
)

data class SendJob(
    val contacts: List<Contact>,
    val commonMessage: String,
    val commonFile: Uri?,
    val commonFileName: String,
    val folder: Uri?,
    val settings: SendSettings,
    val campaignId: String = "",
)

enum class RowKind { WAIT, SENDING, OK, ERROR, SKIP }
data class RowStatus(val kind: RowKind, val text: String)
enum class HintLevel { OK, WARN, BUSY, INFO }
data class Hint(val text: String, val level: HintLevel)
data class Summary(val id: Long, val ok: Int, val error: Int, val skip: Int, val total: Int, val stopped: Boolean)

/** Uygulama, gönderim servisi ve yüzen panel arasında canlı durum paylaşımı. */
object SendState {
    val serviceOn = MutableStateFlow(false)
    val running = MutableStateFlow(false)
    val progress = MutableStateFlow("")
    val fraction = MutableStateFlow(0f)
    val countdown = MutableStateFlow("")
    val hint = MutableStateFlow(Hint("", HintLevel.INFO))
    val log = MutableStateFlow("")
    val statuses = MutableStateFlow<Map<Int, RowStatus>>(emptyMap())
    val summary = MutableStateFlow<Summary?>(null)
    val paused = MutableStateFlow(false)
    var campaignId = ""

    private val time = SimpleDateFormat("HH:mm:ss", Locale("tr", "TR"))
    fun addLog(line: String) {
        val l = "${time.format(Date())}  $line"
        log.value = (l + "\n" + log.value).take(30_000)
    }

    fun setStatus(row: Int, kind: RowKind, text: String) {
        statuses.value = statuses.value + (row to RowStatus(kind, text))
    }
}

/** Ayarlar, gönderilmiş kişiler, günlük sayaç ve rapor. */
class Store(private val ctx: Context) {
    private val sp = ctx.getSharedPreferences("wa_toplu", Context.MODE_PRIVATE)
    private val day = SimpleDateFormat("yyyy-MM-dd", Locale.US)
    private val stamp = SimpleDateFormat("dd.MM.yyyy HH:mm", Locale("tr", "TR"))

    var sheetUri: Uri?
        get() = sp.getString("sheet", null)?.let(Uri::parse)
        set(v) = sp.edit().putString("sheet", v?.toString()).apply()
    var folderUri: Uri?
        get() = sp.getString("folder", null)?.let(Uri::parse)
        set(v) = sp.edit().putString("folder", v?.toString()).apply()
    var commonFileUri: Uri?
        get() = sp.getString("common_file", null)?.let(Uri::parse)
        set(v) = sp.edit().putString("common_file", v?.toString()).apply()
    var commonMessage: String
        get() = sp.getString("common_msg", "") ?: ""
        set(v) = sp.edit().putString("common_msg", v).apply()
    /** "light" / "dark" / "system" */
    var theme: String
        get() = sp.getString("theme", "system") ?: "system"
        set(v) = sp.edit().putString("theme", v).apply()

    var settings: SendSettings
        get() = SendSettings(
            minDelaySec = sp.getInt("min", 45),
            maxDelaySec = sp.getInt("max", 120),
            breakEvery = sp.getInt("brk_every", 20),
            breakMinMin = sp.getInt("brk_min", 10),
            breakMaxMin = sp.getInt("brk_max", 20),
            dailyLimit = sp.getInt("daily", 100),
            business = sp.getBoolean("business", false),
            sendCommon = sp.getBoolean("send_common", true),
            withFile = sp.getBoolean("with_file", true),
            caption = sp.getBoolean("caption", false),
            useHours = sp.getBoolean("use_hours", true),
            hourStart = sp.getString("h_start", "09:00") ?: "09:00",
            hourEnd = sp.getString("h_end", "21:00") ?: "21:00",
            countryCode = sp.getString("cc", "90") ?: "90",
            openWaitSec = sp.getInt("open_wait", 3),
            waitIdle = sp.getBoolean("wait_idle", true),
            returnToApp = sp.getBoolean("return_app", true),
            matchByName = sp.getBoolean("by_name", false),
        )
        set(s) = sp.edit()
            .putInt("min", s.minDelaySec).putInt("max", s.maxDelaySec)
            .putInt("brk_every", s.breakEvery).putInt("brk_min", s.breakMinMin)
            .putInt("brk_max", s.breakMaxMin).putInt("daily", s.dailyLimit)
            .putBoolean("business", s.business).putBoolean("send_common", s.sendCommon)
            .putBoolean("with_file", s.withFile).putBoolean("caption", s.caption)
            .putBoolean("use_hours", s.useHours).putString("h_start", s.hourStart)
            .putString("h_end", s.hourEnd).putString("cc", s.countryCode)
            .putInt("open_wait", s.openWaitSec).putBoolean("wait_idle", s.waitIdle)
            .putBoolean("return_app", s.returnToApp)
            .putBoolean("by_name", s.matchByName)
            .apply()

    // --- daha önce gönderilenler ---
    fun isSent(phone: String) = sp.getStringSet("sent", emptySet())!!.contains(phone)
    fun markSent(phone: String) {
        val set = HashSet(sp.getStringSet("sent", emptySet())!!)
        set.add(phone)
        sp.edit().putStringSet("sent", set).apply()
    }

    // --- günlük sayaç ---
    fun todayCount(): Int =
        if (sp.getString("day", "") == day.format(Date())) sp.getInt("day_count", 0) else 0
    fun incToday() {
        val n = todayCount() + 1
        sp.edit().putString("day", day.format(Date())).putInt("day_count", n).apply()
    }

    // --- rapor (Excel'de açılabilen CSV) ---
    val reportFile: File get() = File(ctx.filesDir, "rapor.csv")
    fun appendReport(c: Contact, ok: Boolean, note: String) {
        val f = reportFile
        if (!f.exists()) f.writeText("﻿Tarih;Satır;Ad;Telefon;Durum;Açıklama\n")
        fun q(s: String) = "\"" + s.replace("\"", "\"\"") + "\""
        f.appendText(
            listOf(stamp.format(Date()), c.row.toString(), c.name, c.phone, if (ok) "Gönderildi" else "HATA", note)
                .joinToString(";") { q(it) } + "\n"
        )
    }

    fun resetCampaign() {
        sp.edit().remove("sent").putBoolean("reset_flag", true).apply()
        reportFile.delete()
    }

    /** Ayarlar ekranında kayıtlar sıfırlandıysa ana ekran listeyi yeniden yükler. */
    fun consumeResetFlag(): Boolean {
        val f = sp.getBoolean("reset_flag", false)
        if (f) sp.edit().putBoolean("reset_flag", false).apply()
        return f
    }
}
