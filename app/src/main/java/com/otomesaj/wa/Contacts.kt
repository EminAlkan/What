package com.otomesaj.wa

import java.util.Locale
import kotlin.random.Random

data class Contact(
    val name: String,
    val phone: String,          // 905321234567 biçiminde
    val personalMsg: Boolean,   // Özel Mesaj işaretli mi
    val message: String,        // Kişiye özel mesaj
    val personalFile: Boolean,  // Özel Belge işaretli mi
    val fileName: String,       // Kişiye özel belge dosya adı
)

data class ParseResult(val contacts: List<Contact>, val warnings: List<String>)

object ContactParser {

    private val TR = Locale("tr", "TR")

    /** Başlığı karşılaştırma için sadeleştirir: "Özel Mesaj (E/H)" -> "ozelmesajeh" */
    fun normalize(s: String): String = s.trim().lowercase(TR)
        .replace('ç', 'c').replace('ğ', 'g').replace('ı', 'i')
        .replace('ö', 'o').replace('ş', 's').replace('ü', 'u')
        .replace(Regex("[^a-z0-9]"), "")

    private enum class Col { NAME, PHONE, FLAG_MSG, MESSAGE, FLAG_FILE, FILE }

    private fun classify(header: String): Col? {
        val h = normalize(header)
        if (h.isEmpty()) return null
        val ozel = h.contains("ozel")
        val fileWord = h.contains("belge") || h.contains("resim") || h.contains("dosya") || h.contains("gorsel")
        return when {
            ozel && h.contains("mesaj") -> Col.FLAG_MSG
            ozel && fileWord -> Col.FLAG_FILE
            fileWord -> Col.FILE
            h.contains("mesaj") || h == "not" || h.startsWith("not") -> Col.MESSAGE
            h.startsWith("tel") || h.contains("telefon") || h.contains("gsm") || h.contains("numara") -> Col.PHONE
            h == "ad" || h.startsWith("adsoyad") || h.startsWith("adi") || h.contains("isim") || h == "musteri" -> Col.NAME
            else -> null
        }
    }

    fun isChecked(raw: String): Boolean {
        val t = raw.trim()
        if (t.isEmpty()) return false
        if (t in setOf("✓", "✔", "☑", "✅", "x", "X")) return true
        return normalize(t) in setOf("e", "evet", "x", "1", "true", "dogru", "yes", "y", "var", "ok")
    }

    /** Türkiye numaralarını 90XXXXXXXXXX biçimine getirir; diğer ülke kodlarını olduğu gibi bırakır. */
    fun normalizePhone(raw: String): String {
        var d = raw.filter { it.isDigit() }
        if (d.startsWith("00")) d = d.substring(2)
        if (d.length == 11 && d.startsWith("0")) d = "9$d"           // 05321234567 -> 905321234567
        if (d.length == 10 && d.startsWith("5")) d = "90$d"          // 5321234567  -> 905321234567
        return d
    }

    fun parse(rows: List<List<String>>): ParseResult {
        val warnings = ArrayList<String>()
        if (rows.isEmpty()) return ParseResult(emptyList(), listOf("Dosya boş."))

        val header = rows[0]
        val cols = HashMap<Col, Int>()
        header.forEachIndexed { i, h -> classify(h)?.let { c -> cols.putIfAbsent(c, i) } }

        val phoneCol = cols[Col.PHONE]
            ?: return ParseResult(emptyList(), listOf("\"Telefon\" sütunu bulunamadı. İlk satırda başlıklar olmalı."))
        if (cols[Col.NAME] == null) warnings.add("\"Ad\" sütunu bulunamadı; {ad} boş kalacak.")

        fun cell(r: List<String>, c: Col): String = cols[c]?.let { r.getOrNull(it) }?.trim() ?: ""

        val seen = HashSet<String>()
        val out = ArrayList<Contact>()
        for ((idx, r) in rows.drop(1).withIndex()) {
            val rawPhone = r.getOrNull(phoneCol)?.trim().orEmpty()
            if (rawPhone.isEmpty()) continue
            val phone = normalizePhone(rawPhone)
            val lineNo = idx + 2
            if (phone.length < 10) {
                warnings.add("Satır $lineNo: geçersiz telefon \"$rawPhone\" atlandı.")
                continue
            }
            if (!seen.add(phone)) {
                warnings.add("Satır $lineNo: $phone listede tekrar ediyor, atlandı.")
                continue
            }
            out.add(
                Contact(
                    name = cell(r, Col.NAME),
                    phone = phone,
                    personalMsg = isChecked(cell(r, Col.FLAG_MSG)),
                    message = cell(r, Col.MESSAGE),
                    personalFile = isChecked(cell(r, Col.FLAG_FILE)),
                    fileName = cell(r, Col.FILE).substringAfterLast('/').substringAfterLast('\\').trim(),
                )
            )
        }
        return ParseResult(out, warnings)
    }
}

object TextUtil {
    private val spin = Regex("\\{([^{}]*\\|[^{}]*)\\}")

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
