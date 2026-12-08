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

    private enum class Kind { NAME, PHONE, MSG, FILE }

    private fun classify(header: String): Kind? {
        val h = normalize(header)
        if (h.isEmpty()) return null
        val fileWord = listOf("belge", "resim", "dosya", "gorsel", "foto").any { h.contains(it) } || h.startsWith("ek")
        return when {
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

    /** Türkiye numaralarını 90XXXXXXXXXX biçimine getirir; diğer ülke kodlarını olduğu gibi bırakır. */
    fun normalizePhone(raw: String): String {
        var d = raw.filter { it.isDigit() }
        if (d.startsWith("00")) d = d.substring(2)
        if (d.length == 11 && d.startsWith("0")) d = "9$d"           // 05321234567 -> 905321234567
        if (d.length == 10 && d.startsWith("5")) d = "90$d"          // 5321234567  -> 905321234567
        return d
    }

    /**
     * İki düzen desteklenir:
     *  Basit:    Ad | Telefon | Kişiye Özel Mesaj | Kişiye Özel Resim  (hücre doluysa özel, boşsa ortak)
     *  İşaretli: ... | Özel Mesaj (E/H) | Mesaj | Özel Belge (E/H) | Belge Yolu
     */
    fun parse(allRows: List<List<String>>): ParseResult {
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
        header.forEachIndexed { i, h ->
            when (classify(h)) {
                Kind.NAME -> if (nameCol == null) nameCol = i
                Kind.PHONE -> if (phoneCol == null) phoneCol = i
                Kind.MSG -> if (isFlagColumn(h, column(i))) { if (msgFlagCol == null) msgFlagCol = i }
                            else if (msgCol == null) msgCol = i
                Kind.FILE -> if (isFlagColumn(h, column(i))) { if (fileFlagCol == null) fileFlagCol = i }
                             else if (fileCol == null) fileCol = i
                null -> {}
            }
        }
        val pCol = phoneCol
            ?: return ParseResult(emptyList(), listOf("\"Telefon\" / \"Numara\" sütunu bulunamadı. İlk satırda başlıklar olmalı."))
        if (nameCol == null) warnings.add("\"Ad\" sütunu bulunamadı; {ad} boş kalacak.")

        fun cell(r: List<String>, c: Int?): String = c?.let { r.getOrNull(it) }?.trim() ?: ""

        val seen = HashSet<String>()
        val out = ArrayList<Contact>()
        for ((idx, r) in data.withIndex()) {
            val rawPhone = r.getOrNull(pCol)?.trim().orEmpty()
            if (rawPhone.isEmpty()) continue
            val phone = normalizePhone(rawPhone)
            val lineNo = idx + 2
            val valid = phone.length >= 11 || (!phone.startsWith("90") && phone.length >= 10)
            if (!valid) {
                warnings.add("Satır $lineNo: geçersiz numara \"$rawPhone\" atlandı.")
                continue
            }
            if (!seen.add(phone)) {
                warnings.add("Satır $lineNo: $phone listede tekrar ediyor, atlandı.")
                continue
            }
            val message = cell(r, msgCol)
            val fileRef = cell(r, fileCol).substringAfterLast('/').substringAfterLast('\\').trim()
            out.add(
                Contact(
                    name = cell(r, nameCol),
                    phone = phone,
                    personalMsg = if (msgFlagCol != null) isChecked(cell(r, msgFlagCol)) else message.isNotBlank(),
                    message = message,
                    personalFile = if (fileFlagCol != null) isChecked(cell(r, fileFlagCol)) else fileRef.isNotBlank(),
                    fileName = fileRef,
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
