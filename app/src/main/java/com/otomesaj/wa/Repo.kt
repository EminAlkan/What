package com.otomesaj.wa

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/** Kampanyadaki bir kişinin sonucu. */
data class CampaignResult(val contact: Contact, var status: String, var note: String, var time: String)

data class Campaign(
    val id: String,
    val started: Long,
    var finished: Long,
    val listName: String,
    val message: String,
    val fileName: String,
    val business: Boolean,
    var stopped: Boolean,
    val results: MutableList<CampaignResult>,
    val channel: String = "whatsapp",
) {
    val total get() = results.size
    val ok get() = results.count { it.status == "ok" }
    val error get() = results.count { it.status == "error" }
    val skip get() = results.count { it.status == "skip" }
}

/** Kampanya geçmişi (uygulama içinde tek kopya; servis ve ekranlar paylaşır). */
object CampaignRepo {
    private var file: File? = null
    private val items = ArrayList<Campaign>()
    private val time = SimpleDateFormat("HH:mm:ss", Locale.US)

    @Synchronized
    fun init(ctx: Context) {
        if (file != null) return
        file = File(ctx.filesDir, "kampanyalar.json")
        try {
            val arr = JSONArray(file!!.readText())
            for (i in 0 until arr.length()) items.add(fromJson(arr.getJSONObject(i)))
        } catch (_: Exception) {
        }
    }

    @Synchronized
    fun all(): List<Campaign> = items.toList()

    @Synchronized
    fun get(id: String): Campaign? = items.firstOrNull { it.id == id }

    @Synchronized
    fun start(listName: String, message: String, fileName: String, business: Boolean, contacts: List<Contact>,
              channel: String = "whatsapp"): String {
        val id = System.currentTimeMillis().toString()
        items.add(0, Campaign(id, System.currentTimeMillis(), 0, listName, message, fileName, business, false,
            contacts.map { CampaignResult(it, "wait", "", "") }.toMutableList(), channel))
        save()
        return id
    }

    @Synchronized
    fun record(id: String, row: Int, status: String, note: String) {
        val c = get(id) ?: return
        c.results.firstOrNull { it.contact.row == row }?.let {
            it.status = status; it.note = note; it.time = time.format(Date())
        }
        if (status == "ok" || status == "error" || status == "skip") save()
    }

    @Synchronized
    fun finish(id: String, stopped: Boolean) {
        val c = get(id) ?: return
        c.finished = System.currentTimeMillis()
        c.stopped = stopped
        save()
    }

    @Synchronized
    fun delete(id: String) {
        items.removeAll { it.id == id }
        save()
    }

    @Synchronized
    fun contactsWith(id: String, statuses: Set<String>): List<Contact> =
        get(id)?.results?.filter { it.status in statuses }?.map { it.contact } ?: emptyList()

    /** Bugün / bu hafta / toplam gönderilen ve başarı oranı. */
    @Synchronized
    fun stats(): IntArray {
        val now = Calendar.getInstance()
        val today = now.get(Calendar.YEAR) * 1000 + now.get(Calendar.DAY_OF_YEAR)
        val week = now.get(Calendar.YEAR) * 100 + now.get(Calendar.WEEK_OF_YEAR)
        var t = 0; var w = 0; var all = 0; var err = 0
        val cal = Calendar.getInstance()
        for (c in items) {
            cal.timeInMillis = c.started
            val ok = c.ok
            all += ok; err += c.error
            if (cal.get(Calendar.YEAR) * 1000 + cal.get(Calendar.DAY_OF_YEAR) == today) t += ok
            if (cal.get(Calendar.YEAR) * 100 + cal.get(Calendar.WEEK_OF_YEAR) == week) w += ok
        }
        val rate = if (all + err > 0) 100 * all / (all + err) else 0
        return intArrayOf(t, w, all, rate)
    }

    private fun save() {
        val f = file ?: return
        val arr = JSONArray()
        for (c in items) arr.put(toJson(c))
        val tmp = File(f.parentFile, f.name + ".tmp")
        tmp.writeText(arr.toString())
        tmp.renameTo(f)
    }

    private fun toJson(c: Campaign) = JSONObject().apply {
        put("id", c.id); put("started", c.started); put("finished", c.finished)
        put("listName", c.listName); put("message", c.message); put("fileName", c.fileName)
        put("business", c.business); put("stopped", c.stopped); put("channel", c.channel)
        put("results", JSONArray().apply {
            for (r in c.results) put(JSONObject().apply {
                val k = r.contact
                put("row", k.row); put("name", k.name); put("phone", k.phone); put("rawPhone", k.rawPhone)
                put("valid", k.valid); put("pm", k.personalMsg); put("message", k.message)
                put("pf", k.personalFile); put("fileName", k.fileName)
                put("email", k.email); put("subject", k.subject)
                put("status", r.status); put("note", r.note); put("time", r.time)
            })
        })
    }

    private fun fromJson(o: JSONObject): Campaign {
        val res = ArrayList<CampaignResult>()
        val arr = o.optJSONArray("results") ?: JSONArray()
        for (i in 0 until arr.length()) {
            val r = arr.getJSONObject(i)
            res.add(
                CampaignResult(
                    Contact(r.optInt("row"), r.optString("name"), r.optString("phone"), r.optString("rawPhone"),
                        r.optBoolean("valid", true), r.optBoolean("pm"), r.optString("message"),
                        r.optBoolean("pf"), r.optString("fileName"), r.optString("email"), r.optString("subject")),
                    r.optString("status"), r.optString("note"), r.optString("time")
                )
            )
        }
        return Campaign(o.optString("id"), o.optLong("started"), o.optLong("finished"), o.optString("listName"),
            o.optString("message"), o.optString("fileName"), o.optBoolean("business"), o.optBoolean("stopped"), res,
            o.optString("channel", "whatsapp"))
    }
}

data class Template(val id: String, var name: String, var text: String)

object TemplateRepo {
    private var file: File? = null
    private val items = ArrayList<Template>()

    @Synchronized
    fun init(ctx: Context) {
        if (file != null) return
        file = File(ctx.filesDir, "sablonlar.json")
        try {
            val arr = JSONArray(file!!.readText())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                items.add(Template(o.optString("id"), o.optString("name"), o.optString("text")))
            }
        } catch (_: Exception) {
            items.add(Template("1", "Kampanya duyurusu",
                "{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı! Detaylar için bize yazabilirsiniz."))
            items.add(Template("2", "Randevu hatırlatma",
                "Sayın {ad}, yarınki randevunuzu hatırlatmak isteriz. Görüşmek üzere."))
            items.add(Template("3", "Teşekkür", "{Merhaba|Selam} {ilkad}, bizi tercih ettiğiniz için teşekkür ederiz."))
        }
    }

    @Synchronized
    fun all(): List<Template> = items.toList()

    @Synchronized
    fun upsert(id: String?, name: String, text: String) {
        val t = id?.let { i -> items.firstOrNull { it.id == i } }
        if (t != null) { t.name = name; t.text = text } else items.add(0, Template(System.currentTimeMillis().toString(), name, text))
        save()
    }

    @Synchronized
    fun delete(id: String) {
        items.removeAll { it.id == id }
        save()
    }

    private fun save() {
        val f = file ?: return
        val arr = JSONArray()
        for (t in items) arr.put(JSONObject().apply { put("id", t.id); put("name", t.name); put("text", t.text) })
        f.writeText(arr.toString())
    }
}

/** n kişilik gönderimin yaklaşık süresi (saniye). */
fun estimateSeconds(n: Int, s: SendSettings): Int {
    if (n <= 0) return 0
    when (s.channel) {
        "email" -> return n * 6
        "sms" -> return n * 3 + (n - 1).coerceAtLeast(0) * (SMS_MIN_SEC + SMS_MAX_SEC) / 2
    }
    val avgWait = (s.minDelaySec + s.maxDelaySec) / 2.0
    var total = n * 14.0 + (n - 1).coerceAtLeast(0) * avgWait
    if (s.breakEvery > 0) total += ((n - 1) / s.breakEvery) * (s.breakMinMin + s.breakMaxMin) / 2.0 * 60
    return total.toInt()
}

fun fmtDuration(sec: Int): String {
    if (sec < 60) return "$sec sn"
    val m = sec / 60
    val h = m / 60
    val mm = m % 60
    return if (h > 0) (if (mm > 0) "$h sa $mm dk" else "$h sa") else "$m dk"
}

/** SMS ve e-posta için mesajlar arası bekleme (saniye). */
const val SMS_MIN_SEC = 8
const val SMS_MAX_SEC = 25
const val MAIL_MIN_SEC = 2
const val MAIL_MAX_SEC = 6
