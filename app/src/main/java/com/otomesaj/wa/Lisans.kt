package com.otomesaj.wa

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Lisans istemcisi — MC Yönetim içindeki Lisans Paneli ile çalışır.
 *
 * Merkez (Firebase Realtime Database) yapısı:
 *   firmalar/<KOD>            : lisans kaydı (ad, bitis, durum, uygulama, ozellikler, deneme)
 *   firmalar/<KOD>/son/<cihaz>: bu cihazın son bağlantısı (panelde "Cihazlar")
 *   duyuru/watoplu            : panelden gönderilen duyuru / son sürüm
 *   uygulamalar/watoplu       : uygulama tanımı (ad, destek telefonu)
 *
 * Müşteriye verilen kurulum kodu:  K7P2QX@lisans-merkez-default-rtdb
 * (firma kodu + merkez adresi; Lisans Paneli > firma > Mesaj)
 */
object Lisans {
    const val APP_ID = "watoplu"
    private const val UYARI_GUN = 15     // bitişten bu kadar gün önce uyar
    private const val TOLERANS = 7       // bitişten sonra bu kadar gün daha çalışır
    private const val CEVRIMDISI_GUN = 30 // internet yoksa son doğrulama bu kadar gün geçerli
    private const val DENETIM_ARALIK = 3 * 60 * 60 * 1000L

    /** Özellik anahtarları (panelde Uygulamalar > WA Toplu ile aynı) */
    const val OZ_WHATSAPP = "whatsapp"
    const val OZ_SMS = "sms"
    const val OZ_EPOSTA = "eposta"
    const val OZ_DOSYA = "dosya"

    sealed class Durum {
        object KodYok : Durum()
        object Tamam : Durum()
        data class Uyari(val metin: String, val kritik: Boolean) : Durum()
        data class Kilit(val baslik: String, val metin: String) : Durum()
    }

    data class Kayit(
        val ad: String,
        val durum: String,
        val bitis: String,
        val deneme: Boolean,
        val kapali: Set<String>,
    )

    data class Duyuru(val mesaj: String, val ton: String, val tarih: Long, val surum: String)
    data class Guncelleme(val surum: String, val link: String, val notlar: String)

    private lateinit var sp: SharedPreferences

    fun init(ctx: Context) {
        if (!::sp.isInitialized) sp = ctx.applicationContext.getSharedPreferences("lisans", Context.MODE_PRIVATE)
    }

    val kod: String get() = sp.getString("kod", "").orEmpty()
    val merkez: String get() = sp.getString("merkez", "").orEmpty()
    val kurulumKodu: String get() = if (kod.isEmpty()) "" else kod + "@" + merkez.removePrefix("https://")
        .removeSuffix(".firebaseio.com").removeSuffix(".firebasedatabase.app")
    val destekTel: String get() = sp.getString("tel", "").orEmpty()
    val sonDenetim: Long get() = sp.getLong("dogrulandi", 0L)

    fun kayit(): Kayit? {
        val j = try { JSONObject(sp.getString("kayit", null) ?: return null) } catch (_: Exception) { return null }
        if (j.optBoolean("yok")) return null
        val kapali = HashSet<String>()
        j.optJSONObject("ozellikler")?.let { o -> o.keys().forEach { k -> if (!o.optBoolean(k, true)) kapali += k } }
        return Kayit(j.optString("ad"), j.optString("durum", "aktif"), j.optString("bitis"), j.optBoolean("deneme"), kapali)
    }

    /** Özellik açık mı (panelde kapatılmadıysa açıktır) */
    fun oz(k: String): Boolean = kayit()?.kapali?.contains(k) != true

    fun izinli(): Boolean { val d = durum(); return d is Durum.Tamam || d is Durum.Uyari }

    fun durum(): Durum {
        if (kod.isEmpty()) return Durum.KodYok
        val raw = sp.getString("kayit", null) ?: return Durum.KodYok
        if (raw.contains("\"yok\":true")) return Durum.Kilit("Lisans kaydı bulunamadı",
            "Bu cihazdaki firma kodunun ($kod) lisans kaydı silinmiş ya da başka uygulamaya ait.")
        val k = kayit() ?: return Durum.KodYok
        if (k.durum == "kapali") return Durum.Kilit("Lisans askıya alındı",
            "${k.ad.ifBlank { "Firmanızın" }} kullanım lisansı askıya alınmıştır.")
        val offlineGun = (System.currentTimeMillis() - sonDenetim) / 86_400_000L
        if (sonDenetim > 0 && offlineGun > CEVRIMDISI_GUN) return Durum.Kilit("Lisans doğrulanamadı",
            "$offlineGun gündür lisans kontrol edilemedi. İnternete bağlanıp 'Tekrar dene'ye basın.")
        val t = gunKaldi(k.bitis)
        if (t != null && t < -TOLERANS) return Durum.Kilit(if (k.deneme) "Deneme süresi bitti" else "Lisans süresi doldu",
            "Kullanım süresi ${tr(k.bitis)} tarihinde sona erdi.")
        if (t != null && t < 0) return Durum.Uyari(
            "Lisans süresi ${tr(k.bitis)} tarihinde doldu. ${TOLERANS + t} gün içinde uygulama kilitlenecek.", true)
        if (t != null && t <= UYARI_GUN) return Durum.Uyari(
            (if (k.deneme) "Deneme sürümü: " else "Lisans süresi ") +
                (if (t == 0) "bugün bitiyor" else "$t gün sonra bitiyor") + " (${tr(k.bitis)}).", t <= 3)
        return Durum.Tamam
    }

    fun duyuru(): Duyuru? {
        val j = try { JSONObject(sp.getString("duyuru", null) ?: return null) } catch (_: Exception) { return null }
        val m = j.optString("mesaj")
        if (m.isBlank()) return null
        val b = j.optString("bitis")
        if (b.length >= 10 && b < bugun()) return null
        val ts = j.optLong("tarih")
        if (sp.getLong("duyuruKapat", -1L) == ts) return null
        return Duyuru(m, j.optString("ton", "bilgi"), ts, j.optString("surum"))
    }

    fun duyuruKapat(d: Duyuru) = sp.edit().putLong("duyuruKapat", d.tarih).apply()

    /** Panelde (Uygulamalar > Güncelleme) daha yeni sürüm ve Android linki yayınlandıysa. Duyurunun bitişi bunu etkilemez. */
    fun guncelleme(): Guncelleme? {
        val j = try { JSONObject(sp.getString("duyuru", null) ?: return null) } catch (_: Exception) { return null }
        val yeni = j.optString("surum").trim().trimStart('v', 'V')
        val link = indirmeLinki(j.optString("apk").takeIf { it != "null" } ?: "")
        if (yeni.isEmpty() || !link.startsWith("https://") || verCmp(yeni, APP_VERSION) <= 0) return null
        return Guncelleme(yeni, link, j.optString("notlar").takeIf { it != "null" } ?: "")
    }

    /** "Sonra" denildiyse bu sürüm 20 saat sorulmaz */
    fun guncellemeSorulsun(surum: String): Boolean {
        val p = sp.getString("gSonra", "")!!.split("|")
        return !(p.size == 2 && p[0] == surum && System.currentTimeMillis() - (p[1].toLongOrNull() ?: 0L) < 20 * 3_600_000L)
    }

    fun guncellemeSonra(surum: String) = sp.edit().putString("gSonra", "$surum|${System.currentTimeMillis()}").apply()

    /** 2.10.0 > 2.9.3 */
    fun verCmp(a: String, b: String): Int {
        fun p(v: String) = v.trim().trimStart('v', 'V').split(".").take(3)
            .map { Regex("^\\d+").find(it)?.value?.toIntOrNull() ?: 0 }.let { it + List(3 - it.size) { 0 } }
        val x = p(a); val y = p(b)
        for (i in 0..2) if (x[i] != y[i]) return if (x[i] < y[i]) -1 else 1
        return 0
    }

    /** Google Drive paylaşım linkini doğrudan indirme linkine çevirir */
    fun indirmeLinki(u: String): String {
        val m = Regex("/file/d/([\\w-]{10,})|[?&]id=([\\w-]{10,})").find(u)
        if (m != null && u.contains("google.com")) {
            val id = m.groupValues[1].ifEmpty { m.groupValues[2] }
            return "https://drive.usercontent.google.com/download?id=$id&export=download&confirm=t"
        }
        return u.trim()
    }

    /** "K7P2QX@lisans-merkez-default-rtdb" → (KOD, https://…firebaseio.com) */
    fun cozumle(girdi: String): Pair<String, String>? {
        val s = girdi.trim().replace(" ", "").replace("\n", "")
        val at = s.indexOf('@')
        if (at <= 0) return null
        val k = s.substring(0, at).uppercase(Locale.ROOT).replace(Regex("[^A-Z0-9]"), "")
        var h = s.substring(at + 1).removePrefix("https://").removePrefix("http://").trimEnd('/')
        if (k.length < 4 || h.isEmpty() || !Regex("^[a-z0-9.-]+$").matches(h.lowercase(Locale.ROOT))) return null
        h = h.lowercase(Locale.ROOT)
        val url = when {
            h.endsWith(".firebaseio.com") || h.endsWith(".firebasedatabase.app") -> "https://$h"
            h.contains('.') -> "https://$h.firebasedatabase.app"
            else -> "https://$h.firebaseio.com"
        }
        return k to url
    }

    /** Kodu doğrular ve bu cihaza kaydeder. Hata varsa açıklamasıyla Exception fırlatır. */
    suspend fun etkinlestir(ctx: Context, girdi: String, kim: String = ""): Kayit = withContext(Dispatchers.IO) {
        val (k, url) = cozumle(girdi) ?: throw IllegalArgumentException(
            "Kod biçimi hatalı. Satıcınızın gönderdiği kodu olduğu gibi yapıştırın (ör. K7P2QX@lisans-merkez).")
        val x = try { al("$url/firmalar/$k.json") } catch (e: Exception) {
            throw IllegalStateException("Lisans merkezine ulaşılamadı. İnternet bağlantınızı kontrol edin.")
        }
        if (x == null) throw IllegalArgumentException("Bu firma kodu bulunamadı.")
        if (x.optString("uygulama", "kasatakip") != APP_ID)
            throw IllegalArgumentException("Bu kod WA Toplu Gönderim için tanımlanmamış.")
        if (x.optString("durum") == "kapali") throw IllegalArgumentException("${x.optString("ad", "Firma")} lisansı askıya alınmış.")
        sp.edit().putString("kod", k).putString("merkez", url).remove("son").remove("duyuru").apply()
        kaydet(x)
        ekBilgi(url, k, ctx, kim)
        kayit()!!
    }

    fun cikis() {
        sp.edit().remove("kod").remove("merkez").remove("kayit").remove("dogrulandi").remove("son")
            .remove("duyuru").apply()
    }

    /** Merkezden güncel durumu çeker (en fazla 3 saatte bir; zorla=true ise hemen). */
    suspend fun denetle(ctx: Context, zorla: Boolean = false, kim: String = ""): Durum = withContext(Dispatchers.IO) {
        val k = kod
        val url = merkez
        if (k.isEmpty() || url.isEmpty()) return@withContext durum()
        if (!zorla && System.currentTimeMillis() - sp.getLong("denendi", 0L) < DENETIM_ARALIK) return@withContext durum()
        sp.edit().putLong("denendi", System.currentTimeMillis()).apply()
        try {
            val x = al("$url/firmalar/$k.json")
            if (x == null || x.optString("uygulama", "kasatakip") != APP_ID) {
                sp.edit().putString("kayit", "{\"yok\":true}").putLong("dogrulandi", System.currentTimeMillis()).apply()
            } else {
                kaydet(x)
                ekBilgi(url, k, ctx, kim)
            }
        } catch (_: Exception) { /* çevrimdışı: son kayıt geçerli */ }
        durum()
    }

    // ------------------------------------------------------------------ iç işler

    private fun kaydet(x: JSONObject) {
        val v = JSONObject()
            .put("ad", x.optString("ad"))
            .put("durum", x.optString("durum", "aktif"))
            .put("bitis", x.optString("bitis").takeIf { it != "null" } ?: "")
            .put("deneme", x.optBoolean("deneme"))
            .put("ozellikler", x.optJSONObject("ozellikler") ?: JSONObject())
        sp.edit().putString("kayit", v.toString()).putLong("dogrulandi", System.currentTimeMillis()).apply()
    }

    /** Cihazı "son bağlantı" olarak bildirir (günde bir), duyuruyu ve destek telefonunu alır. */
    private fun ekBilgi(url: String, k: String, ctx: Context, kim: String) {
        if (sp.getString("son", "") != bugun()) {
            try {
                val body = JSONObject()
                    .put("ts", System.currentTimeMillis())
                    .put("surum", APP_VERSION)
                    .put("kim", kim.ifBlank { Build.MANUFACTURER.replaceFirstChar { it.uppercase() } + " " + Build.MODEL })
                    .put("plat", "android")
                if (yaz("$url/firmalar/$k/son/${cihaz()}.json", body.toString())) sp.edit().putString("son", bugun()).apply()
            } catch (_: Exception) {}
        }
        try {
            val d = al("$url/duyuru/$APP_ID.json")
            sp.edit().putString("duyuru", d?.toString()).apply()
        } catch (_: Exception) {}
        try {
            al("$url/uygulamalar/$APP_ID.json")?.optString("tel")?.takeIf { it.isNotBlank() }
                ?.let { sp.edit().putString("tel", it).apply() }
        } catch (_: Exception) {}
    }

    private fun cihaz(): String {
        var c = sp.getString("cihaz", null)
        if (c == null) {
            c = "A" + System.currentTimeMillis().toString(36).uppercase(Locale.ROOT) +
                (1..4).map { "ABCDEFGHJKLMNPRSTUVYZ23456789".random() }.joinToString("")
            sp.edit().putString("cihaz", c).apply()
        }
        return c
    }

    private fun al(adres: String): JSONObject? {
        val c = URL(adres).openConnection() as HttpURLConnection
        c.connectTimeout = 15_000
        c.readTimeout = 20_000
        try {
            if (c.responseCode !in 200..299) throw IllegalStateException("Merkez hatası ${c.responseCode}")
            val t = c.inputStream.bufferedReader().use { it.readText() }.trim()
            return if (t == "null" || t.isEmpty() || !t.startsWith("{")) null else JSONObject(t)
        } finally { c.disconnect() }
    }

    private fun yaz(adres: String, json: String): Boolean {
        val c = URL(adres).openConnection() as HttpURLConnection
        c.requestMethod = "PUT"
        c.doOutput = true
        c.connectTimeout = 15_000
        c.readTimeout = 20_000
        c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        return try {
            c.outputStream.use { it.write(json.toByteArray()) }
            c.responseCode in 200..299
        } finally { c.disconnect() }
    }

    private fun bugun(): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())

    fun tr(t: String): String = if (t.length >= 10) t.substring(8, 10) + "." + t.substring(5, 7) + "." + t.substring(0, 4) else t

    /** "2027-01-31" → bugünden kaç gün sonra (geçmişse eksi) */
    fun gunKaldi(t: String): Int? {
        if (t.length < 10) return null
        return try {
            val f = SimpleDateFormat("yyyy-MM-dd", Locale.US)
            val a = f.parse(t.substring(0, 10))!!.time
            val b = f.parse(f.format(Date()))!!.time
            Math.round((a - b) / 86_400_000.0).toInt()
        } catch (_: Exception) { null }
    }

    /** WhatsApp ile satıcıya yazma bağlantısı */
    fun destekLink(): String? {
        var n = destekTel.replace(Regex("\\D"), "")
        if (n.length == 11 && n[0] == '0') n = "9$n" else if (n.length == 10) n = "90$n"
        if (n.length < 11) return null
        val k = kayit()
        val msg = "Merhaba, ${k?.ad ?: ""} (firma kodu $kod) için WA Toplu Gönderim lisansı hakkında görüşmek istiyorum."
        return "https://wa.me/$n?text=" + java.net.URLEncoder.encode(msg, "UTF-8")
    }
}
