package com.otomesaj.wa

import android.content.Context
import android.net.Uri
import android.util.Xml
import org.xmlpull.v1.XmlPullParser
import java.io.ByteArrayInputStream
import java.math.BigDecimal
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.Charset
import java.nio.charset.CodingErrorAction
import java.util.zip.ZipInputStream

/**
 * .xlsx ve .csv dosyalarını harici kütüphane olmadan okur.
 * Sonuç: satırlar listesi, her satır hücre metinleri listesi (ilk satır başlıklar).
 */
object SheetReader {

    fun read(context: Context, uri: Uri): List<List<String>> {
        val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
            ?: throw IllegalStateException("Dosya açılamadı")
        // xlsx bir zip dosyasıdır: "PK" ile başlar
        return if (bytes.size > 2 && bytes[0] == 'P'.code.toByte() && bytes[1] == 'K'.code.toByte()) {
            readXlsx(bytes)
        } else {
            readCsv(decodeText(bytes))
        }
    }

    // ---------------- XLSX ----------------

    private const val REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    fun readXlsx(bytes: ByteArray): List<List<String>> {
        val entries = HashMap<String, ByteArray>()
        ZipInputStream(ByteArrayInputStream(bytes)).use { zip ->
            while (true) {
                val e = zip.nextEntry ?: break
                val name = e.name.trimStart('/')
                if (name.startsWith("xl/") && name.endsWith(".xml") || name.endsWith(".rels")) {
                    entries[name] = zip.readBytes()
                }
            }
        }
        val shared = entries["xl/sharedStrings.xml"]?.let { parseSharedStrings(it) } ?: emptyList()
        val sheetPath = firstSheetPath(entries)
            ?: throw IllegalStateException("Excel içinde sayfa bulunamadı")
        val sheet = entries[sheetPath] ?: throw IllegalStateException("Sayfa okunamadı: $sheetPath")
        return parseSheet(sheet, shared)
    }

    private fun newParser(data: ByteArray): XmlPullParser {
        val p = Xml.newPullParser()
        p.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, true)
        p.setInput(ByteArrayInputStream(data), null)
        return p
    }

    /** workbook.xml'deki ilk sayfanın dosya yolunu bulur. */
    private fun firstSheetPath(entries: Map<String, ByteArray>): String? {
        val workbook = entries["xl/workbook.xml"]
        val rels = entries["xl/_rels/workbook.xml.rels"]
        if (workbook != null && rels != null) {
            var firstId: String? = null
            val p = newParser(workbook)
            while (p.next() != XmlPullParser.END_DOCUMENT) {
                if (p.eventType == XmlPullParser.START_TAG && p.name == "sheet") {
                    firstId = p.getAttributeValue(REL_NS, "id")
                    break
                }
            }
            if (firstId != null) {
                val r = newParser(rels)
                while (r.next() != XmlPullParser.END_DOCUMENT) {
                    if (r.eventType == XmlPullParser.START_TAG && r.name == "Relationship" &&
                        r.getAttributeValue(null, "Id") == firstId
                    ) {
                        val target = r.getAttributeValue(null, "Target") ?: break
                        val path = if (target.startsWith("/")) target.trimStart('/') else "xl/$target"
                        if (entries.containsKey(path)) return path
                        break
                    }
                }
            }
        }
        // Yedek: xl/worksheets/sheet1.xml veya ilk bulunan sayfa
        if (entries.containsKey("xl/worksheets/sheet1.xml")) return "xl/worksheets/sheet1.xml"
        return entries.keys.filter { it.startsWith("xl/worksheets/") && it.endsWith(".xml") }.minOrNull()
    }

    private fun parseSharedStrings(data: ByteArray): List<String> {
        val list = ArrayList<String>()
        val p = newParser(data)
        val sb = StringBuilder()
        var inPhonetic = false
        while (p.next() != XmlPullParser.END_DOCUMENT) {
            when (p.eventType) {
                XmlPullParser.START_TAG -> when (p.name) {
                    "si" -> sb.setLength(0)
                    "rPh" -> inPhonetic = true
                    "t" -> if (!inPhonetic) sb.append(p.nextText())
                }
                XmlPullParser.END_TAG -> when (p.name) {
                    "si" -> list.add(sb.toString())
                    "rPh" -> inPhonetic = false
                }
            }
        }
        return list
    }

    private fun parseSheet(data: ByteArray, shared: List<String>): List<List<String>> {
        val rows = sortedMapOf<Int, MutableMap<Int, String>>()
        val p = newParser(data)
        var rowIdx = 0
        var colIdx = -1
        var cellType: String? = null
        var value: String? = null
        val inline = StringBuilder()
        var inInline = false

        while (p.next() != XmlPullParser.END_DOCUMENT) {
            when (p.eventType) {
                XmlPullParser.START_TAG -> when (p.name) {
                    "row" -> {
                        rowIdx = p.getAttributeValue(null, "r")?.toIntOrNull() ?: (rowIdx + 1)
                        colIdx = -1
                    }
                    "c" -> {
                        val ref = p.getAttributeValue(null, "r")
                        colIdx = if (ref != null) columnIndex(ref) else colIdx + 1
                        cellType = p.getAttributeValue(null, "t")
                        value = null
                        inline.setLength(0)
                    }
                    "v" -> value = p.nextText()
                    "is" -> inInline = true
                    "t" -> if (inInline) inline.append(p.nextText())
                }
                XmlPullParser.END_TAG -> when (p.name) {
                    "is" -> inInline = false
                    "c" -> {
                        val text = when (cellType) {
                            "s" -> value?.trim()?.toIntOrNull()?.let { shared.getOrNull(it) } ?: ""
                            "b" -> if (value?.trim() == "1") "TRUE" else "FALSE"
                            "inlineStr" -> inline.toString()
                            "str", "e" -> value ?: ""
                            else -> value?.let { normalizeNumber(it) } ?: ""
                        }
                        if (text.isNotEmpty() && colIdx >= 0) {
                            rows.getOrPut(rowIdx) { sortedMapOf() }[colIdx] = text
                        }
                    }
                }
            }
        }

        return rows.values.map { cells ->
            val max = cells.keys.maxOrNull() ?: -1
            (0..max).map { cells[it] ?: "" }
        }
    }

    /** "AB12" -> 27 (0 tabanlı) */
    private fun columnIndex(ref: String): Int {
        var n = 0
        for (ch in ref) {
            if (ch in 'A'..'Z') n = n * 26 + (ch - 'A' + 1)
            else if (ch in 'a'..'z') n = n * 26 + (ch - 'a' + 1)
            else break
        }
        return n - 1
    }

    /** 9.05321234567E11 veya 905321234567.0 gibi değerleri düz metne çevirir. */
    private fun normalizeNumber(v: String): String = try {
        BigDecimal(v.trim()).stripTrailingZeros().toPlainString()
    } catch (e: NumberFormatException) {
        v
    }

    // ---------------- CSV ----------------

    /** Önce UTF-8 dener; olmazsa Türkçe Windows kodlaması (Excel'in kaydettiği CSV). */
    private fun decodeText(bytes: ByteArray): String {
        var b = bytes
        if (b.size >= 3 && b[0] == 0xEF.toByte() && b[1] == 0xBB.toByte() && b[2] == 0xBF.toByte()) {
            b = b.copyOfRange(3, b.size)
        }
        return try {
            Charsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(b)).toString()
        } catch (e: CharacterCodingException) {
            String(b, Charset.forName("windows-1254"))
        }
    }

    fun readCsv(text: String): List<List<String>> {
        val firstLine = text.lineSequence().firstOrNull() ?: return emptyList()
        val delim = listOf(';', ',', '\t').maxByOrNull { d -> firstLine.count { it == d } } ?: ';'

        val rows = ArrayList<List<String>>()
        var row = ArrayList<String>()
        val cell = StringBuilder()
        var inQuotes = false
        var i = 0
        while (i < text.length) {
            val c = text[i]
            if (inQuotes) {
                if (c == '"') {
                    if (i + 1 < text.length && text[i + 1] == '"') {
                        cell.append('"'); i++
                    } else inQuotes = false
                } else cell.append(c)
            } else when (c) {
                '"' -> inQuotes = true
                delim -> { row.add(cell.toString()); cell.setLength(0) }
                '\r' -> {}
                '\n' -> {
                    row.add(cell.toString()); cell.setLength(0)
                    rows.add(row); row = ArrayList()
                }
                else -> cell.append(c)
            }
            i++
        }
        if (cell.isNotEmpty() || row.isNotEmpty()) {
            row.add(cell.toString()); rows.add(row)
        }
        return rows.filter { r -> r.any { it.isNotBlank() } }
    }
}
