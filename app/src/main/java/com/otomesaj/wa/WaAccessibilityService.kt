package com.otomesaj.wa

import android.accessibilityservice.AccessibilityService
import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.PowerManager
import android.os.SystemClock
import android.provider.OpenableColumns
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import androidx.core.content.FileProvider
import androidx.documentfile.provider.DocumentFile
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import kotlin.random.Random

/**
 * Gönderim motoru. Erişilebilirlik servisi olarak çalışır:
 *  1) WhatsApp'ı ilgili kişinin sohbetiyle açar (mesaj hazır yazılı gelir),
 *  2) ekrandaki "Gönder" düğmesini bulup basar,
 *  3) uygulamaya geri döner ve rastgele süre bekler.
 */
class WaAccessibilityService : AccessibilityService() {

    companion object {
        @Volatile
        var instance: WaAccessibilityService? = null
            private set

        private const val ACTION_TIMEOUT_MS = 25_000L
        private const val MAX_FAILS_IN_ROW = 3
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var job: Job? = null
    private var wakeLock: PowerManager.WakeLock? = null

    /** skip=true: WhatsApp'a hiç gidilmedi (liste/belge hatası) -> güvenlik sayacını artırmaz. */
    private data class Result(val ok: Boolean, val note: String = "", val skip: Boolean = false)

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        SendState.serviceOn.value = true
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) { /* ekranı ihtiyaç anında okuyoruz */ }

    override fun onInterrupt() {}

    override fun onUnbind(intent: Intent?): Boolean {
        shutdown()
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        shutdown()
        scope.cancel()
        super.onDestroy()
    }

    private fun shutdown() {
        job?.cancel()
        instance = null
        SendState.serviceOn.value = false
    }

    // ------------------------------------------------------------------ dış arayüz

    fun startJob(j: SendJob): Boolean {
        if (job?.isActive == true) return false
        job = scope.launch { runJob(j) }
        return true
    }

    fun stopJob() {
        if (job?.isActive == true) {
            job?.cancel()
            SendState.addLog("⏹ Kullanıcı durdurdu.")
        }
    }

    // ------------------------------------------------------------------ ana döngü

    private suspend fun runJob(j: SendJob) {
        val store = Store(this)
        val s = j.settings
        val pkg = if (s.business) "com.whatsapp.w4b" else "com.whatsapp"
        SendState.running.value = true
        acquireWakeLock()
        try {
            if (!isInstalled(pkg)) {
                SendState.addLog("❌ ${if (s.business) "WhatsApp Business" else "WhatsApp"} telefonda yüklü değil.")
                return
            }
            val folderIndex = withContext(Dispatchers.IO) { indexFolder(j.folder) }
            val todo = j.contacts.filter { !store.isSent(it.phone) }
            val skipped = j.contacts.size - todo.size
            SendState.addLog("▶ Başladı: ${todo.size} kişi" + if (skipped > 0) " ($skipped kişi daha önce gönderildi, atlanıyor)" else "")

            var attempts = 0
            var failsInRow = 0
            for ((i, c) in todo.withIndex()) {
                if (store.todayCount() >= s.dailyLimit) {
                    SendState.addLog("⛔ Günlük limit (${s.dailyLimit}) doldu. Yarın 'Başlat'a basınca kaldığı yerden devam eder.")
                    break
                }
                val label = c.name.ifBlank { c.phone }
                SendState.progress.value = "${i + 1} / ${todo.size}  •  $label"

                val result = sendOne(pkg, c, j, folderIndex)
                if (result.skip) {
                    store.appendReport(c, false, result.note)
                    SendState.addLog("⚠ $label (${c.phone}) atlandı — ${result.note}")
                    continue
                }
                bringAppToFront()
                store.appendReport(c, result.ok, result.note)
                if (result.ok) {
                    store.markSent(c.phone)
                    store.incToday()
                    failsInRow = 0
                    SendState.addLog("✅ $label (${c.phone})" + if (result.note.isNotEmpty()) " — ${result.note}" else "")
                } else {
                    failsInRow++
                    SendState.addLog("❌ $label (${c.phone}) — ${result.note}")
                    if (failsInRow >= MAX_FAILS_IN_ROW) {
                        SendState.addLog("⛔ Art arda $MAX_FAILS_IN_ROW hata. Güvenlik için durduruldu. WhatsApp'ı kontrol edin.")
                        break
                    }
                }
                attempts++

                if (i == todo.lastIndex) break
                if (s.breakEvery > 0 && attempts % s.breakEvery == 0) {
                    val sec = randomBetween(s.breakMinMin * 60, s.breakMaxMin * 60)
                    SendState.addLog("☕ Mola: ${sec / 60} dk")
                    countdown(sec, "Mola")
                } else {
                    countdown(randomBetween(s.minDelaySec, s.maxDelaySec), "Sonraki mesaj")
                }
            }
            SendState.addLog("■ Bitti. Bugün gönderilen: ${store.todayCount()}")
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            SendState.addLog("❌ Beklenmeyen hata: ${e.message}")
        } finally {
            SendState.running.value = false
            SendState.countdown.value = ""
            SendState.progress.value = ""
            releaseWakeLock()
        }
    }

    private suspend fun sendOne(pkg: String, c: Contact, j: SendJob, folderIndex: Map<String, Uri>): Result {
        // 1) Mesaj metni: özel işaretliyse kişinin mesajı, değilse ortak mesaj
        val template = if (c.personalMsg && c.message.isNotBlank()) c.message else j.commonMessage
        val text = TextUtil.render(template, c.name)

        // 2) Belge: özel işaretliyse klasörden kişinin dosyası, değilse ortak belge
        val fileUri: Uri? = if (c.personalFile) {
            if (c.fileName.isBlank()) return Result(false, "Özel belge işaretli ama Belge Yolu boş", skip = true)
            if (j.folder == null) return Result(false, "Özel belge için 'Belge klasörü' seçilmemiş", skip = true)
            folderIndex[c.fileName.lowercase()]
                ?: return Result(false, "Belge klasörde bulunamadı: ${c.fileName}", skip = true)
        } else j.commonFile

        if (text.isBlank() && fileUri == null) return Result(false, "Gönderilecek mesaj/belge yok", skip = true)

        if (text.isNotBlank()) {
            val r = sendText(pkg, c.phone, text)
            if (!r.ok) return r
        }
        if (fileUri != null) {
            if (text.isNotBlank()) delay(randomBetween(2, 5) * 1000L)
            val r = sendFile(pkg, c.phone, fileUri)
            if (!r.ok) return Result(false, if (text.isNotBlank()) "Mesaj gitti, belge gitmedi: ${r.note}" else r.note)
        }
        return Result(true, if (fileUri != null) "mesaj + belge" else "")
    }

    // ------------------------------------------------------------------ WhatsApp işlemleri

    private suspend fun sendText(pkg: String, phone: String, text: String): Result {
        val query = "phone=$phone&text=" + Uri.encode(text)
        fun open(link: String) = startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(link))
                .setPackage(pkg)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        )
        try {
            open("https://api.whatsapp.com/send?$query")
        } catch (e: Exception) {
            try {
                open("whatsapp://send?$query")
            } catch (e2: Exception) {
                return Result(false, "WhatsApp açılamadı: ${e2.message}")
            }
        }
        delay(1500)
        return pressSend(pkg, allowConfirmDialog = false)
    }

    private suspend fun sendFile(pkg: String, phone: String, source: Uri): Result {
        val file = try {
            withContext(Dispatchers.IO) { copyToShare(source) }
        } catch (e: Exception) {
            return Result(false, "Belge okunamadı: ${e.message}")
        }
        val shareUri = FileProvider.getUriForFile(this, "$packageName.files", file)
        val mime = contentResolver.getType(shareUri) ?: "application/octet-stream"
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = mime
            putExtra(Intent.EXTRA_STREAM, shareUri)
            putExtra("jid", "$phone@s.whatsapp.net")   // doğrudan bu kişiye paylaş
            clipData = ClipData.newRawUri(file.name, shareUri)
            setPackage(pkg)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        try {
            startActivity(intent)
        } catch (e: Exception) {
            return Result(false, "Paylaşım açılamadı: ${e.message}")
        }
        delay(2000)
        val r = pressSend(pkg, allowConfirmDialog = true)
        if (r.ok) delay(2500) // yüklemenin başlaması için
        return r
    }

    /** WhatsApp ekranında "Gönder" düğmesini (veya onay penceresini) bulup basar. */
    private suspend fun pressSend(pkg: String, allowConfirmDialog: Boolean): Result {
        val end = SystemClock.uptimeMillis() + ACTION_TIMEOUT_MS
        while (SystemClock.uptimeMillis() < end) {
            val root = rootInActiveWindow
            if (root != null && root.packageName?.toString() == pkg) {
                // Açılır pencere var mı? (ör. "Bu numara WhatsApp'ta değil" ya da "X kişisine gönderilsin mi?")
                val dialogMsg = root.findAccessibilityNodeInfosByViewId("android:id/message")
                    .firstOrNull()?.text?.toString()
                val button1 = root.findAccessibilityNodeInfosByViewId("android:id/button1")
                    .firstOrNull { it.isVisibleToUser }
                if (dialogMsg != null || button1 != null) {
                    val msg = dialogMsg.orEmpty()
                    val looksError = Regex("değil|not on|isn't|geçersiz|invalid", RegexOption.IGNORE_CASE)
                        .containsMatchIn(msg)
                    if (allowConfirmDialog && !looksError && button1 != null) {
                        humanPause()
                        button1.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                        return Result(true)
                    }
                    if (looksError || (!allowConfirmDialog && dialogMsg != null)) {
                        button1?.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                        return Result(false, msg.ifBlank { "WhatsApp uyarı gösterdi" }.take(120))
                    }
                }

                val send = findSendButton(root, pkg)
                if (send != null) {
                    humanPause()
                    if (clickable(send).performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
                        delay(1200)
                        return Result(true)
                    }
                }
            }
            delay(400)
        }
        return Result(false, "Gönder düğmesi bulunamadı (zaman aşımı). Numara WhatsApp'ta olmayabilir.")
    }

    private fun findSendButton(root: AccessibilityNodeInfo, pkg: String): AccessibilityNodeInfo? {
        for (id in listOf("$pkg:id/send", "$pkg:id/send_media_btn", "$pkg:id/send_btn")) {
            root.findAccessibilityNodeInfosByViewId(id)
                .firstOrNull { it.isVisibleToUser && it.isEnabled }
                ?.let { return it }
        }
        for (label in listOf("Gönder", "Send")) {
            root.findAccessibilityNodeInfosByText(label).firstOrNull { n ->
                n.isVisibleToUser && (
                    n.contentDescription?.toString()?.equals(label, ignoreCase = true) == true ||
                        (n.text?.toString()?.equals(label, ignoreCase = true) == true && n.className?.contains("Button") == true)
                    )
            }?.let { return it }
        }
        return null
    }

    private fun clickable(node: AccessibilityNodeInfo): AccessibilityNodeInfo {
        var n: AccessibilityNodeInfo? = node
        var depth = 0
        while (n != null && depth < 5) {
            if (n.isClickable) return n
            n = n.parent
            depth++
        }
        return node
    }

    /** Düğmeye basmadan önce insan gibi kısa, rastgele bekleme. */
    private suspend fun humanPause() = delay(Random.nextLong(700, 2200))

    // ------------------------------------------------------------------ yardımcılar

    private fun bringAppToFront() {
        try {
            startActivity(
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
            )
        } catch (_: Exception) {
            performGlobalAction(GLOBAL_ACTION_BACK)
        }
    }

    private suspend fun countdown(totalSec: Int, label: String) {
        for (left in totalSec downTo 1) {
            SendState.countdown.value = "$label: %d:%02d".format(left / 60, left % 60)
            delay(1000)
        }
        SendState.countdown.value = ""
    }

    private fun randomBetween(a: Int, b: Int): Int {
        val lo = minOf(a, b).coerceAtLeast(1)
        val hi = maxOf(a, b).coerceAtLeast(lo)
        return Random.nextInt(lo, hi + 1)
    }

    private fun isInstalled(pkg: String): Boolean = try {
        packageManager.getPackageInfo(pkg, 0); true
    } catch (e: PackageManager.NameNotFoundException) {
        false
    }

    /** Belge klasöründeki dosyaları "dosyaadi.uzanti" (küçük harf) -> Uri olarak listeler. */
    private fun indexFolder(tree: Uri?): Map<String, Uri> {
        if (tree == null) return emptyMap()
        val map = HashMap<String, Uri>()
        fun walk(dir: DocumentFile, depth: Int) {
            for (f in dir.listFiles()) {
                if (f.isDirectory && depth < 2) walk(f, depth + 1)
                else if (f.isFile) f.name?.let { map.putIfAbsent(it.lowercase(), f.uri) }
            }
        }
        DocumentFile.fromTreeUri(this, tree)?.let { walk(it, 0) }
        return map
    }

    /** Dosyayı WhatsApp ile paylaşılabilecek önbellek klasörüne kopyalar (orijinal adıyla). */
    private fun copyToShare(source: Uri): File {
        val dir = File(cacheDir, "share").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        val name = displayName(this, source)
            ?.replace(Regex("[\\\\/:*?\"<>|]"), "_")
            ?: "belge"
        val out = File(dir, name)
        contentResolver.openInputStream(source)!!.use { input ->
            out.outputStream().use { input.copyTo(it) }
        }
        return out
    }

    @Suppress("DEPRECATION")
    private fun acquireWakeLock() {
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = pm.newWakeLock(
            PowerManager.SCREEN_DIM_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP,
            "WaToplu:gonderim"
        ).apply { acquire(12 * 60 * 60 * 1000L) }
    }

    private fun releaseWakeLock() {
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
    }
}

fun displayName(ctx: Context, uri: Uri): String? = try {
    ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) c.getString(0) else null
    }
} catch (_: Exception) {
    null
}
