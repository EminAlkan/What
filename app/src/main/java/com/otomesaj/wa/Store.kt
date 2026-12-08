package com.otomesaj.wa

import android.content.Context
import android.net.Uri
import kotlinx.coroutines.flow.MutableStateFlow
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class SendSettings(
    val minDelaySec: Int = 45,
    val maxDelaySec: Int = 120,
    val breakEvery: Int = 20,        // her N mesajda bir mola
    val breakMinMin: Int = 10,
    val breakMaxMin: Int = 20,
    val dailyLimit: Int = 100,
    val business: Boolean = false,   // WhatsApp Business kullan
)

data class SendJob(
    val contacts: List<Contact>,
    val commonMessage: String,
    val commonFile: Uri?,
    val folder: Uri?,
    val settings: SendSettings,
)

/** Uygulama ile gönderim servisi arasında canlı durum paylaşımı. */
object SendState {
    val serviceOn = MutableStateFlow(false)
    val running = MutableStateFlow(false)
    val progress = MutableStateFlow("")
    val countdown = MutableStateFlow("")
    val log = MutableStateFlow("")

    private val time = SimpleDateFormat("HH:mm:ss", Locale("tr", "TR"))
    fun addLog(line: String) {
        val l = "${time.format(Date())}  $line"
        val old = log.value
        log.value = (l + "\n" + old).take(20_000)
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

    var settings: SendSettings
        get() = SendSettings(
            minDelaySec = sp.getInt("min", 45),
            maxDelaySec = sp.getInt("max", 120),
            breakEvery = sp.getInt("brk_every", 20),
            breakMinMin = sp.getInt("brk_min", 10),
            breakMaxMin = sp.getInt("brk_max", 20),
            dailyLimit = sp.getInt("daily", 100),
            business = sp.getBoolean("business", false),
        )
        set(s) = sp.edit()
            .putInt("min", s.minDelaySec).putInt("max", s.maxDelaySec)
            .putInt("brk_every", s.breakEvery).putInt("brk_min", s.breakMinMin)
            .putInt("brk_max", s.breakMaxMin).putInt("daily", s.dailyLimit)
            .putBoolean("business", s.business).apply()

    // --- daha önce gönderilenler (yarıda kalırsa kaldığı yerden devam) ---
    fun isSent(phone: String) = sp.getStringSet("sent", emptySet())!!.contains(phone)
    fun markSent(phone: String) {
        val set = HashSet(sp.getStringSet("sent", emptySet())!!)
        set.add(phone)
        sp.edit().putStringSet("sent", set).apply()
    }
    fun sentCount() = sp.getStringSet("sent", emptySet())!!.size

    // --- günlük sayaç ---
    fun todayCount(): Int =
        if (sp.getString("day", "") == day.format(Date())) sp.getInt("day_count", 0) else 0
    fun incToday() {
        val today = day.format(Date())
        val n = todayCount() + 1
        sp.edit().putString("day", today).putInt("day_count", n).apply()
    }

    // --- rapor (Excel'de açılabilen CSV) ---
    val reportFile: File get() = File(ctx.filesDir, "rapor.csv")
    fun appendReport(c: Contact, ok: Boolean, note: String) {
        val f = reportFile
        if (!f.exists()) f.writeText("﻿Tarih;Ad;Telefon;Durum;Açıklama\n")
        fun q(s: String) = "\"" + s.replace("\"", "\"\"") + "\""
        f.appendText(
            listOf(stamp.format(Date()), c.name, c.phone, if (ok) "Gönderildi" else "HATA", note)
                .joinToString(";") { q(it) } + "\n"
        )
    }

    fun resetCampaign() {
        sp.edit().remove("sent").apply()
        reportFile.delete()
    }
}
