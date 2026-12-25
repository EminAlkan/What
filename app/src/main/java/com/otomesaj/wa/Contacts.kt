package com.otomesaj.wa

import android.net.Uri
import java.util.Locale
import kotlin.random.Random

data class Contact(
    val row: Int,               // Excel satır numarası (benzersiz kimlik)
    val name: String,
    val phone: String,          // 905321234567 biçiminde
    val rawPhone: String,
    val valid: Boolean,
    val personalMsg: Boolean,   // kişiye özel mesaj var mı
    val message: String,
    val personalFile: Boolean,  // kişiye özel dosya var mı
    val fileName: String,       // Excel'deki dosya adı (yoldan sadece ad alınır)
    val email: String = "",
    val subject: String = "",   // kişiye özel e-posta konusu
) {
    val label: String get() = name.ifBlank { if (phone.isNotEmpty()) "+$phone" else email }
}

/** Gönderim kanalı: WhatsApp, SMS (telefonun hattından) ya da e-posta. */
enum class SendChannel(val key: String, val title: String) {
    WHATSAPP("whatsapp", "WhatsApp"), SMS("sms", "SMS"), EMAIL("email", "E-posta");

    fun ok(c: Contact): Boolean = if (this == EMAIL) TextUtil.isEmail(c.email) else c.valid
    fun sentKey(c: Contact): String = when (this) {
        WHATSAPP -> c.phone
        SMS -> "sms:" + c.phone
        EMAIL -> "mail:" + c.email.lowercase()
    }
    fun address(c: Contact): String = when {
        this == EMAIL -> c.email.ifBlank { "e-posta yok" }
        c.valid -> "+" + c.phone
        else -> c.rawPhone.ifBlank { "numara yok" } + " (geçersiz)"
    }

    companion object {
        fun of(key: String): SendChannel = values().firstOrNull { it.key == key } ?: WHATSAPP
    }
}

data class ParseResult(val contacts: List<Contact>, val warnings: List<String>)

/** Bir kişiye ne gideceği: mesaj, dosya(lar) ve (varsa) gönderilememe nedeni. */
data class Plan(val text: String, val files: List<Uri>, val labels: List<String>, val note: String) {
    val file: Uri? get() = files.firstOrNull()
    val fileLabel: String get() = labels.firstOrNull().orEmpty()
}

/**
 * Dosya klasörünün dizini: tam ad -> dosya ve uzantısız sade ad -> dosyalar.
 * Böylece Excel'e "karne" yazmak yeterli olur (karne.pdf / karne.jpg bulunur).
 */
class FileIndex(
    private val exact: Map<String, Pair<Uri, String>>,
    private val stem: Map<String, List<Pair<Uri, String>>>,
) {
    fun find(ref: String): List<Pair<Uri, String>> {
        val name = ref.trim().trim('"').substringAfterLast('/').substringAfterLast('\\').trim()
        if (name.isEmpty()) return emptyList()
        exact[name.lowercase()]?.let { return listOf(it) }
        return stem[ContactParser.normalize(splitExt(name).first)] ?: emptyList()
    }

    /** Kişinin adıyla (ya da numarasıyla) aynı adlı dosyalar: "Ahmet Yılmaz.pdf". */
    fun byName(c: Contact): List<Pair<Uri, String>> {
        val keys = mutableListOf(ContactParser.normalize(c.name), c.phone)
        if (c.phone.startsWith("90")) { keys += c.phone.substring(2); keys += "0" + c.phone.substring(2) }
        for (k in keys) if (k.isNotEmpty()) stem[k]?.let { return it }
        return emptyList()
    }

    companion object {
        fun splitExt(name: String): Pair<String, String> {
            val m = Regex("^(.*)(\\.[A-Za-z0-9]{1,5})$").find(name)
            return if (m != null && m.groupValues[1].isNotBlank()) m.groupValues[1] to m.groupValues[2] else name to ""
        }

        fun build(ctx: android.content.Context, tree: Uri?): FileIndex? {
            if (tree == null) return null
            val exact = HashMap<String, Pair<Uri, String>>()
            val stem = HashMap<String, MutableList<Pair<Uri, String>>>()
            fun walk(dir: androidx.documentfile.provider.DocumentFile, depth: Int) {
                for (f in dir.listFiles().sortedBy { it.name ?: "" }) {
                    if (f.isDirectory && depth < 2) walk(f, depth + 1)
                    else if (f.isFile) {
                        val n = f.name ?: continue
                        exact.putIfAbsent(n.lowercase(), f.uri to n)
                        val k = ContactParser.normalize(splitExt(n).first)
                        if (k.isNotEmpty()) stem.getOrPut(k) { mutableListOf() }.add(f.uri to n)
                    }
                }
            }
            return try {
                androidx.documentfile.provider.DocumentFile.fromTreeUri(ctx, tree)?.let { walk(it, 0) }
                FileIndex(exact, stem)
            } catch (_: Exception) {
                null
            }
        }
    }
}

object ContactParser {

    private val TR = Locale("tr", "TR")

    /** Başlığı karşılaştırma için sadeleştirir: "Özel Mesaj (E/H)" -> "ozelmesajeh" */
    fun normalize(s: String): String = s.trim().lowercase(TR)
        .replace('ç', 'c').replace('ğ', 'g').replace('ı', 'i')
        .replace('ö', 'o').replace('ş', 's').replace('ü', 'u')
        .replace(Regex("[^a-z0-9]"), "")

    private enum class Kind { NAME, PHONE, MSG, FILE, EMAIL, SUBJECT }

    private fun classify(header: String): Kind? {
        val h = normalize(header)
        if (h.isEmpty()) return null
        val fileWord = listOf("belge", "resim", "dosya", "gorsel", "foto").any { h.contains(it) } || h.startsWith("ek")
        return when {
            h.contains("eposta") || h.contains("email") || h == "mail" || h.endsWith("mailadresi") -> Kind.EMAIL
            h.startsWith("konu") || h.startsWith("baslik") -> Kind.SUBJECT
            fileWord && !h.contains("mesaj") -> Kind.FILE
            h.contains("mesaj") || h.startsWith("not") || h == "aciklama" -> Kind.MSG
            h.startsWith("tel") || h.contains("telefon") || h.contains("gsm") || h.contains("numara") || h == "cep" -> Kind.PHONE
            h == "ad" || h.startsWith("adsoyad") || h.startsWith("adi") || h.contains("isim") || h == "musteri" || h == "kisi" -> Kind.NAME
            else -> null
        }
    }

    private val flagWords = setOf(
        "e", "h", "evet", "hayir", "x", "1", "0", "true", "false", "dogru", "yanlis",
        "yes", "no", "y", "n", "var", "yok", "ok"
    )

    private fun isFlagValue(v: String): Boolean =
        v.trim() in setOf("✓", "✔", "☑", "✅", "☐", "✗", "-") || normalize(v) in flagWords

    /** Sütun E/H işareti mi tutuyor, yoksa mesaj / dosya yolu mu? */
    private fun isFlagColumn(header: String, values: List<String>): Boolean {
        val filled = values.filter { it.isNotBlank() }
        if (filled.isNotEmpty()) return filled.all { isFlagValue(it) }
        val h = normalize(header)
        return h.endsWith("eh") || h.contains("isaret")
    }

    fun isChecked(raw: String): Boolean {
        val t = raw.trim()
        if (t.isEmpty()) return false
        if (t in setOf("✓", "✔", "☑", "✅", "x", "X")) return true
        return normalize(t) in setOf("e", "evet", "x", "1", "true", "dogru", "yes", "y", "var", "ok")
    }

    /** 0532.., 532.., +90 532.. -> 90532..  (ülke kodu ayarlardan) */
    fun normalizePhone(raw: String, countryCode: String = "90"): String {
        val cc = countryCode.filter { it.isDigit() }.ifEmpty { "90" }
        var d = raw.filter { it.isDigit() }
        if (d.startsWith("00")) return d.substring(2)
        if (raw.trim().startsWith("+")) return d
        if (d.startsWith(cc) && d.length > 10) return d
        d = d.trimStart('0')
        if (d.length in 7..10) return cc + d
        return d
    }

    fun isValidPhone(p: String): Boolean = p.length >= 11 && (!p.startsWith("90") || p.length == 12)

    /**
     * İki düzen desteklenir:
     *  Basit:    Ad | Telefon | Kişiye Özel Mesaj | Kişiye Özel Resim  (hücre doluysa özel, boşsa ortak)
     *  İşaretli: ... | Özel Mesaj (E/H) | Mesaj | Özel Belge (E/H) | Belge Yolu
     */
    fun parse(allRows: List<List<String>>, countryCode: String = "90"): ParseResult {
        val warnings = ArrayList<String>()
        val rows = allRows.filter { r -> r.any { it.isNotBlank() } }
        if (rows.isEmpty()) return ParseResult(emptyList(), listOf("Dosya boş."))

        val header = rows[0]
        val data = rows.drop(1)
        fun column(i: Int) = data.map { it.getOrNull(i).orEmpty() }

        var nameCol: Int? = null
        var phoneCol: Int? = null
        var msgCol: Int? = null
        var msgFlagCol: Int? = null
        var fileCol: Int? = null
        var fileFlagCol: Int? = null
        var emailCol: Int? = null
        var subjectCol: Int? = null
        header.forEachIndexed { i, h ->
            when (classify(h)) {
                Kind.EMAIL -> if (emailCol == null) emailCol = i
                Kind.SUBJECT -> if (subjectCol == null) subjectCol = i
                Kind.NAME -> if (nameCol == null) nameCol = i
                Kind.PHONE -> if (phoneCol == null) phoneCol = i
                Kind.MSG -> if (isFlagColumn(h, column(i))) {
                    if (msgFlagCol == null) msgFlagCol = i
                } else if (msgCol == null) msgCol = i
                Kind.FILE -> if (isFlagColumn(h, column(i))) {
                    if (fileFlagCol == null) fileFlagCol = i
                } else if (fileCol == null) fileCol = i
                null -> {}
            }
        }
        val pCol = phoneCol
        if (pCol == null && emailCol == null)
            return ParseResult(emptyList(), listOf("\"Telefon\" ya da \"E-posta\" sütunu bulunamadı. İlk satırda başlıklar olmalı."))
        if (nameCol == null) warnings.add("\"Ad\" sütunu bulunamadı; {ad} boş kalacak.")

        fun cell(r: List<String>, c: Int?): String = c?.let { r.getOrNull(it) }?.trim() ?: ""

        val seen = HashSet<String>()
        val out = ArrayList<Contact>()
        for ((idx, r) in data.withIndex()) {
            val rawPhone = cell(r, pCol)
            val email = cell(r, emailCol).trim().removePrefix("mailto:")
            if (rawPhone.isEmpty() && email.isEmpty()) continue
            val phone = if (rawPhone.isEmpty()) "" else normalizePhone(rawPhone, countryCode)
            val lineNo = idx + 2
            val valid = rawPhone.isNotEmpty() && isValidPhone(phone)
            if (rawPhone.isNotEmpty() && !valid) {
                warnings.add("Satır $lineNo: geçersiz numara \"$rawPhone\".")
            } else if (valid && !seen.add(phone)) {
                warnings.add("Satır $lineNo: $phone listede tekrar ediyor, atlandı.")
                continue
            }
            if (email.isNotEmpty() && !TextUtil.isEmail(email)) warnings.add("Satır $lineNo: geçersiz e-posta \"$email\".")
            val message = cell(r, msgCol)
            val fileRef = cell(r, fileCol)
            out.add(
                Contact(
                    row = lineNo,
                    name = cell(r, nameCol),
                    phone = phone,
                    rawPhone = rawPhone,
                    valid = valid,
                    personalMsg = if (msgFlagCol != null) isChecked(cell(r, msgFlagCol)) else message.isNotBlank(),
                    message = message,
                    personalFile = if (fileFlagCol != null) isChecked(cell(r, fileFlagCol)) else fileRef.isNotBlank(),
                    fileName = fileRef,
                    email = email,
                    subject = cell(r, subjectCol),
                )
            )
        }
        return ParseResult(out, warnings)
    }

    /** Ekran görüntüsü / tanıtım için örnek liste. */
    fun demo(): List<Contact> = listOf(
        Contact(2, "Ahmet Yılmaz", "905321234567", "05321234567", true, true,
            "Sayın {ad}, siparişiniz hazırdır.", true, "ahmet_fatura.pdf", "ahmet@ornek.com"),
        Contact(3, "Ayşe Demir", "905339876543", "5339876543", true, false, "", false, "", "ayse@ornek.com"),
        Contact(4, "Mehmet Kaya", "905441112233", "+90 544 111 22 33", true, false, "", true, "mehmet_teklif.jpg",
            "mehmet@ornek.com"),
        Contact(5, "Zeynep Şahin", "905551234567", "905551234567", true, true,
            "{Merhaba|Selam} {ilkad} Hanım, randevunuz Cuma 14:00'te.", false, "", "zeynep@ornek.com"),
        Contact(6, "Can Öztürk", "5550000", "5550000", false, false, "", false, ""),
    )
}

object Planner {
    /**
     * Kişiye gidecekler: özel mesaj doluysa o, değilse (seçiliyse) ortak mesaj.
     * Dosya modunda: özel dosya(lar) klasörden (uzantısız ad yeter, ';' ile birden fazla),
     * yoksa (seçiliyse) kişinin adıyla aynı adlı dosya, o da yoksa ortak dosya.
     */
    fun planFor(c: Contact, s: SendSettings, commonMessage: String, commonFile: Uri?,
                commonFileName: String, index: FileIndex?, folderChosen: Boolean): Plan {
        val template = if (c.personalMsg && c.message.isNotBlank()) c.message
        else if (s.sendCommon) commonMessage else ""
        val text = TextUtil.render(template, c.name)
        val files = ArrayList<Uri>()
        val labels = ArrayList<String>()
        var note = ""
        val ch = SendChannel.of(s.channel)
        if (!ch.ok(c)) {
            val why = if (ch == SendChannel.EMAIL) "E-posta adresi yok ya da geçersiz" else "Telefon numarası yok ya da geçersiz"
            return Plan(text, files, labels, why)
        }
        if (s.withFile && ch != SendChannel.SMS) {
            val refs = c.fileName.split(';', '\n').map { it.trim().trim('"') }.filter { it.isNotEmpty() }
            if (c.personalFile && refs.isNotEmpty()) {
                when {
                    !folderChosen -> note = "Özel dosya için 'Dosya klasörü' seçin"
                    index == null -> refs.forEach { labels += it.substringAfterLast('/').substringAfterLast('\\') }
                    else -> {
                        val missing = ArrayList<String>()
                        for (r in refs) {
                            val hits = index.find(r)
                            if (hits.isEmpty()) missing += r.substringAfterLast('/').substringAfterLast('\\')
                            for ((u, n) in hits) if (u !in files) { files += u; labels += n }
                        }
                        if (missing.isNotEmpty()) note = "Dosya bulunamadı: " + missing.joinToString(", ")
                    }
                }
            } else if (c.personalFile) {
                note = "Özel dosya işaretli ama dosya adı boş"
            } else {
                if (s.matchByName && index != null) {
                    for ((u, n) in index.byName(c)) { files += u; labels += n }
                }
                if (files.isEmpty() && commonFile != null) {
                    files += commonFile
                    labels += commonFileName
                }
                if (files.isEmpty() && s.matchByName) {
                    note = if (!folderChosen) "Kişi adından bulmak için 'Dosya klasörü' seçin"
                    else if (index == null) "" else "Adına dosya bulunamadı (${c.label})"
                }
            }
        }
        if (note.isEmpty() && text.isBlank() && files.isEmpty() && labels.isEmpty()) note = "Gönderilecek mesaj/dosya yok"
        if (note.isEmpty() && ch == SendChannel.SMS && text.isBlank()) note = "SMS için mesaj boş"
        return Plan(text, files, labels, note)
    }

    /** E-posta konusu: kişiye özel konu doluysa o, değilse ortak konu ({ad} desteklenir). */
    fun subjectFor(c: Contact, s: SendSettings): String =
        TextUtil.render(c.subject.ifBlank { s.emailSubject }, c.name)
}

object TextUtil {
    private val spin = Regex("\\{([^{}]*\\|[^{}]*)\\}")
    private val emailRe = Regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]{2,}$")

    fun isEmail(s: String): Boolean = emailRe.matches(s.trim())

    /**
     * {ad} / {isim} -> kişinin adı, {ilkad} -> sadece ilk ismi,
     * {Merhaba|Selam|İyi günler} -> rastgele biri (her kişiye farklı metin = daha az spam izi).
     */
    fun render(template: String, name: String): String {
        val full = name.trim()
        val first = full.substringBefore(' ')
        var s = template
            .replace(Regex("\\{\\s*ilk\\s*ad\\s*\\}", RegexOption.IGNORE_CASE), Regex.escapeReplacement(first))
            .replace(Regex("\\{\\s*(ad|isim|ad soyad|adsoyad)\\s*\\}", RegexOption.IGNORE_CASE), Regex.escapeReplacement(full))
            .replace("{İsim}", full).replace("{İSİM}", full).replace("{İlkad}", first)
        var guard = 0
        while (guard++ < 50) {
            val m = spin.find(s) ?: break
            val options = m.groupValues[1].split('|')
            s = s.replaceRange(m.range, options[Random.nextInt(options.size)])
        }
        return s.trim()
    }
}
