package com.otomesaj.wa

import android.accessibilityservice.AccessibilityService
import android.app.KeyguardManager
import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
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
import java.util.Calendar
import kotlin.random.Random

/**
 * Gönderim motoru (erişilebilirlik servisi):
 *  - önce dosya (paylaşım ekranından), sonra mesaj (sohbet linkiyle) gönderir
 *  - "Gönder" düğmesine basar ve gittiğini kontrol eder
 *  - telefonu kullanırken araya girmez; gönderdikten sonra kullandığınız uygulamaya döner
 *  - gönderim boyunca diğer uygulamaların üstünde küçük bir durum paneli gösterir
 */
class WaAccessibilityService : AccessibilityService() {

    companion object {
        @Volatile
        var instance: WaAccessibilityService? = null
            private set

        private const val ACTION_TIMEOUT_MS = 25_000L
        private const val MAX_FAILS_IN_ROW = 3
        private val WA_PACKAGES = setOf("com.whatsapp", "com.whatsapp.w4b")
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var job: Job? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var overlay: OverlayPanel? = null

    @Volatile
    private var lastUserAction = 0L   // kullanıcının telefona son dokunduğu an (elapsedRealtime)

    private data class Result(val ok: Boolean, val note: String = "", val captionDone: Boolean = false)

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        SendState.serviceOn.value = true
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val e = event ?: return
        val pkg = e.packageName?.toString() ?: return
        if (pkg in WA_PACKAGES) return  // WhatsApp'taki hareketler bizim otomasyonumuz
        when (e.eventType) {
            AccessibilityEvent.TYPE_VIEW_CLICKED,
            AccessibilityEvent.TYPE_VIEW_LONG_CLICKED,
            AccessibilityEvent.TYPE_VIEW_SCROLLED,
            AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED -> lastUserAction = SystemClock.elapsedRealtime()
        }
    }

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
        overlay?.hide()
        instance = null
        SendState.serviceOn.value = false
    }

    // ------------------------------------------------------------------ dış arayüz

    fun startJob(j: SendJob): Boolean {
        Lisans.init(this)
        if (!Lisans.izinli() || !Lisans.oz(Lisans.OZ_WHATSAPP)) return false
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

    /** Ekran görüntüsü / tanıtım için paneli örnek verilerle gösterir. */
    fun demoPanel() {
        overlay?.hide()
        overlay = OverlayPanel(this, scope, onStop = { overlay?.hide() }, onOpenApp = { bringAppToFront() })
            .also { it.show("WhatsApp") }
        SendState.progress.value = "3 / 4  •  Mehmet Kaya"
        SendState.countdown.value = "Sonraki mesaj: 0:48"
        SendState.fraction.value = 0.6f
        SendState.hint.value = Hint("Arada telefonu kullanabilirsiniz", HintLevel.OK)
    }

    fun hideDemoPanel() {
        if (job?.isActive == true) return
        overlay?.hide()
        overlay = null
    }

    // ------------------------------------------------------------------ ana döngü

    private suspend fun runJob(j: SendJob) {
        val store = Store(this)
        val s = j.settings
        val pkg = if (s.business) "com.whatsapp.w4b" else "com.whatsapp"
        val total = j.contacts.size
        var ok = 0
        var err = 0
        var skip = 0
        var stopped = false
        SendState.running.value = true
        SendState.paused.value = false
        SendState.campaignId = j.campaignId
        SendState.fraction.value = 0f
        SendState.statuses.value = j.contacts.associate { it.row to RowStatus(RowKind.WAIT, "Sırada") }
        acquireWakeLock()
        overlay = OverlayPanel(this, scope, onStop = { stopJob() }, onOpenApp = { bringAppToFront() })
            .also { it.show(if (s.business) "WhatsApp Business" else "WhatsApp") }
        try {
            if (!isInstalled(pkg)) {
                SendState.addLog("❌ ${if (s.business) "WhatsApp Business" else "WhatsApp"} telefonda yüklü değil.")
                return
            }
            val folderIndex = withContext(Dispatchers.IO) { FileIndex.build(this@WaAccessibilityService, j.folder) }
            SendState.addLog("▶ Başladı: $total kişi")
            hint("Arada telefonu kullanabilirsiniz", HintLevel.OK)

            var attempts = 0
            var failsInRow = 0
            for ((i, c) in j.contacts.withIndex()) {
                waitIfPaused()
                waitForAllowedHours(s)
                if (store.todayCount() >= s.dailyLimit) {
                    SendState.addLog("⛔ Günlük limit (${s.dailyLimit}) doldu. Kalanlar seçili kaldı, yarın devam edebilirsiniz.")
                    break
                }
                SendState.progress.value = "${i + 1} / $total  •  ${c.label}"

                val plan = Planner.planFor(c, s, j.commonMessage, j.commonFile, j.commonFileName, folderIndex, j.folder != null)
                if (plan.note.isNotEmpty()) {
                    skip++
                    CampaignRepo.record(j.campaignId, c.row, "skip", plan.note)
                    store.appendReport(c, false, plan.note)
                    SendState.setStatus(c.row, RowKind.SKIP, plan.note)
                    SendState.addLog("⚠ ${c.label} atlandı — ${plan.note}")
                    continue
                }

                SendState.setStatus(c.row, RowKind.SENDING, "Gönderiliyor…")
                val result = sendOne(pkg, c, plan, s)
                store.appendReport(c, result.ok, result.note)
                CampaignRepo.record(j.campaignId, c.row, if (result.ok) "ok" else "error", result.note)
                if (result.ok) {
                    ok++
                    store.markSent(c.phone)
                    store.incToday()
                    failsInRow = 0
                    SendState.setStatus(c.row, RowKind.OK, "Gönderildi (${result.note})")
                    SendState.addLog("✅ ${c.label} — ${result.note}")
                } else {
                    err++
                    failsInRow++
                    SendState.setStatus(c.row, RowKind.ERROR, result.note)
                    SendState.addLog("❌ ${c.label} — ${result.note}")
                    if (failsInRow >= MAX_FAILS_IN_ROW) {
                        SendState.addLog("⛔ Art arda $MAX_FAILS_IN_ROW hata. Güvenlik için durduruldu.")
                        break
                    }
                }
                attempts++
                SendState.fraction.value = (i + 1).toFloat() / total

                if (i == j.contacts.lastIndex) break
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
            stopped = true
            throw e
        } catch (e: Exception) {
            SendState.addLog("❌ Beklenmeyen hata: ${e.message}")
        } finally {
            SendState.running.value = false
            SendState.countdown.value = ""
            SendState.hint.value = Hint("", HintLevel.INFO)
            overlay?.hide()
            overlay = null
            releaseWakeLock()
            SendState.paused.value = false
            if (j.campaignId.isNotEmpty()) CampaignRepo.finish(j.campaignId, stopped)
            if (ok + err + skip > 0 || stopped) {
                SendState.summary.value = Summary(System.currentTimeMillis(), ok, err, skip, total, stopped)
                bringAppToFront()
            }
        }
    }

    private fun hint(text: String, level: HintLevel) {
        SendState.hint.value = Hint(text, level)
    }

    /** Önce dosya, sonra mesaj. "Açıklama" seçiliyse mesaj dosyanın altına yazılır. */
    private suspend fun sendOne(pkg: String, c: Contact, plan: Plan, s: SendSettings): Result {
        if (s.waitIdle) waitUserIdle()
        waitUnlocked()
        val previous = rootInActiveWindow?.packageName?.toString()
        hint("Gönderiliyor: birkaç saniye ekrana dokunmayın", HintLevel.BUSY)
        try {
            if (plan.files.isNotEmpty()) {
                val wantCaption = s.caption && plan.text.isNotBlank()
                val what = if (plan.files.size == 1) "dosya" else "${plan.files.size} dosya"
                var captionDone = false
                for ((i, file) in plan.files.withIndex()) {
                    if (i > 0) delay(Random.nextLong(1500, 3000))
                    val r = sendFile(pkg, c.phone, file, if (wantCaption && i == 0) plan.text else null, s)
                    if (!r.ok) return if (i == 0) r else Result(false, "$i dosya gitti, sonra: ${r.note}")
                    if (i == 0) captionDone = r.captionDone
                }
                if (plan.text.isBlank()) return Result(true, what)
                if (captionDone) return Result(true, "$what + açıklama")
                delay(Random.nextLong(1500, 3000))
                val t = sendText(pkg, c.phone, plan.text, s)
                return if (t.ok) Result(true, "$what + mesaj") else Result(false, "Dosya gitti, mesaj gitmedi: ${t.note}")
            }
            val t = sendText(pkg, c.phone, plan.text, s)
            return if (t.ok) Result(true, "mesaj") else t
        } finally {
            returnTo(previous, pkg, s)
            hint("Arada telefonu kullanabilirsiniz", HintLevel.OK)
        }
    }

    // ------------------------------------------------------------------ WhatsApp işlemleri

    private suspend fun sendText(pkg: String, phone: String, text: String, s: SendSettings): Result {
        val query = "phone=$phone&text=" + Uri.encode(text)
        fun open(link: String) = startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(link)).setPackage(pkg).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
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
        delay(s.openWaitSec * 500L + 500)
        val r = pressSend(pkg, allowConfirmDialog = false)
        if (!r.ok) return r
        // Doğrulama: mesaj kutusu boşaldı mı?
        val end = SystemClock.uptimeMillis() + 5000
        while (SystemClock.uptimeMillis() < end) {
            val entry = rootInActiveWindow?.findAccessibilityNodeInfosByViewId("$pkg:id/entry")?.firstOrNull()
            if (entry == null || entry.text.isNullOrBlank()) return Result(true)
            delay(400)
        }
        // Bir kez daha dene
        val again = pressSend(pkg, allowConfirmDialog = false)
        return if (again.ok) Result(true) else Result(false, "Mesaj kutuda kaldı, gönderilemedi")
    }

    private suspend fun sendFile(pkg: String, phone: String, source: Uri, caption: String?, s: SendSettings): Result {
        val file = try {
            withContext(Dispatchers.IO) { copyToShare(source) }
        } catch (e: Exception) {
            return Result(false, "Dosya okunamadı: ${e.message}")
        }
        val shareUri = FileProvider.getUriForFile(this, "$packageName.files", file)
        val mime = contentResolver.getType(shareUri) ?: "application/octet-stream"
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = mime
            putExtra(Intent.EXTRA_STREAM, shareUri)
            putExtra("jid", "$phone@s.whatsapp.net")   // doğrudan bu kişiye paylaş
            if (caption != null) putExtra(Intent.EXTRA_TEXT, caption)
            clipData = ClipData.newRawUri(file.name, shareUri)
            setPackage(pkg)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        try {
            startActivity(intent)
        } catch (e: Exception) {
            return Result(false, "Paylaşım açılamadı: ${e.message}")
        }
        delay(s.openWaitSec * 600L + 800)

        // Açıklama: paylaşımla gelmediyse yazı kutusuna yaz
        var captionDone = false
        if (caption != null) {
            captionDone = ensureCaption(pkg, caption)
        }
        val r = pressSend(pkg, allowConfirmDialog = true)
        if (!r.ok) return r
        // Doğrulama: önizleme ekranı kapandı mı (gönder düğmesi kayboldu mu)?
        val end = SystemClock.uptimeMillis() + 8000
        var closed = false
        while (SystemClock.uptimeMillis() < end) {
            val root = rootInActiveWindow
            if (root == null || root.packageName?.toString() != pkg || findSendButton(root, pkg) == null) {
                closed = true
                break
            }
            delay(400)
        }
        if (!closed) {
            pressSend(pkg, allowConfirmDialog = true)
            delay(2000)
        }
        delay(1500 + (file.length() / 1_048_576L) * 300L) // yüklemenin başlaması için
        return Result(true, captionDone = captionDone)
    }

    /** Dosya önizlemesindeki açıklama kutusuna metni yazar; yazıldıysa true. */
    private suspend fun ensureCaption(pkg: String, caption: String): Boolean {
        val probe = caption.trim().take(12)
        repeat(3) {
            val root = rootInActiveWindow
            if (root != null && root.packageName?.toString() == pkg) {
                val box = listOf("$pkg:id/caption", "$pkg:id/media_caption", "$pkg:id/caption_text")
                    .firstNotNullOfOrNull { id -> root.findAccessibilityNodeInfosByViewId(id).firstOrNull() }
                    ?: findEditable(root)
                if (box != null) {
                    if (box.text?.toString()?.contains(probe) == true) return true
                    val args = Bundle().apply {
                        putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, caption)
                    }
                    box.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
                    delay(500)
                    box.refresh()
                    if (box.text?.toString()?.contains(probe) == true) return true
                }
            }
            delay(700)
        }
        return false
    }

    private fun findEditable(node: AccessibilityNodeInfo, depth: Int = 0): AccessibilityNodeInfo? {
        if (depth > 25) return null
        if (node.isEditable && node.isVisibleToUser) return node
        for (i in 0 until node.childCount) {
            val ch = node.getChild(i) ?: continue
            findEditable(ch, depth + 1)?.let { return it }
        }
        return null
    }

    /** WhatsApp ekranında "Gönder" düğmesini (veya onay penceresini) bulup basar. */
    private suspend fun pressSend(pkg: String, allowConfirmDialog: Boolean): Result {
        val end = SystemClock.uptimeMillis() + ACTION_TIMEOUT_MS
        while (SystemClock.uptimeMillis() < end) {
            val root = rootInActiveWindow
            if (root != null && root.packageName?.toString() == pkg) {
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
                        delay(1000)
                        return Result(true)
                    }
                }
            }
            delay(400)
        }
        return Result(false, "Gönder düğmesi bulunamadı (numara WhatsApp'ta olmayabilir)")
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
                        (n.text?.toString()?.equals(label, ignoreCase = true) == true &&
                            n.className?.contains("Button") == true)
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

    private suspend fun humanPause() = delay(Random.nextLong(600, 1800))

    // ------------------------------------------------------------------ kullanıcıya saygı

    /** Kullanıcı telefonu kullanıyorsa (son 3 sn içinde dokunduysa) araya girmez. */
    private suspend fun waitUserIdle() {
        var warned = false
        val start = SystemClock.elapsedRealtime()
        while (SystemClock.elapsedRealtime() - lastUserAction < 3000 &&
            SystemClock.elapsedRealtime() - start < 10 * 60_000
        ) {
            if (!warned) {
                hint("Sıradaki mesaj hazır: ekranı birkaç saniye bırakın", HintLevel.WARN)
                warned = true
            }
            delay(500)
        }
    }

    /** Ekran kilitliyse WhatsApp açılamaz; kilit açılana kadar bekler. */
    private suspend fun waitUnlocked() {
        val km = getSystemService(KeyguardManager::class.java)
        var warned = false
        while (km?.isKeyguardLocked == true) {
            if (!warned) {
                hint("Telefon kilitli: göndermek için kilidi açın", HintLevel.WARN)
                SendState.addLog("🔒 Telefon kilitli, kilidin açılması bekleniyor.")
                warned = true
            }
            delay(1000)
        }
    }

    /** Gönderimden sonra kullanıcının bulunduğu yere döner. */
    private fun returnTo(previous: String?, waPkg: String, s: SendSettings) {
        if (!s.returnToApp || previous == null || previous == packageName || previous == waPkg) {
            bringAppToFront()
            return
        }
        val home = packageManager.resolveActivity(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY
        )?.activityInfo?.packageName
        if (previous == home || previous == "com.android.systemui") {
            performGlobalAction(GLOBAL_ACTION_HOME)
            return
        }
        val launch = packageManager.getLaunchIntentForPackage(previous)
        if (launch != null) {
            try {
                startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return
            } catch (_: Exception) {
            }
        }
        performGlobalAction(GLOBAL_ACTION_HOME)
    }

    // ------------------------------------------------------------------ yardımcılar

    fun bringAppToFront() {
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
        var left = totalSec
        while (left > 0) {
            waitIfPaused()
            SendState.countdown.value = "$label: %d:%02d".format(left / 60, left % 60)
            delay(1000)
            left--
        }
        SendState.countdown.value = ""
    }

    /** "Duraklat"a basıldıysa "Devam"a basılana kadar bekler. */
    private suspend fun waitIfPaused() {
        if (!SendState.paused.value) return
        SendState.addLog("⏸ Duraklatıldı.")
        hint("Duraklatıldı: devam etmek için 'Devam'a basın", HintLevel.WARN)
        while (SendState.paused.value) {
            SendState.countdown.value = "Duraklatıldı"
            delay(500)
        }
        SendState.countdown.value = ""
        SendState.addLog("▶ Devam ediliyor.")
        hint("Arada telefonu kullanabilirsiniz", HintLevel.OK)
    }

    fun togglePause(): Boolean {
        SendState.paused.value = !SendState.paused.value
        return SendState.paused.value
    }

    private suspend fun waitForAllowedHours(s: SendSettings) {
        val wait = secondsUntilAllowed(s)
        if (wait > 0) {
            SendState.addLog("🌙 Gönderim saati dışında. ${s.hourStart}'e kadar bekleniyor.")
            hint("Gönderim saati bekleniyor (${s.hourStart})", HintLevel.INFO)
            val h = wait / 3600
            countdownLong(wait, "Gönderim saati bekleniyor", h > 0)
            hint("Arada telefonu kullanabilirsiniz", HintLevel.OK)
        }
    }

    private suspend fun countdownLong(totalSec: Int, label: String, withHours: Boolean) {
        for (left in totalSec downTo 1) {
            SendState.countdown.value = if (withHours)
                "$label: %d:%02d:%02d".format(left / 3600, (left % 3600) / 60, left % 60)
            else "$label: %d:%02d".format(left / 60, left % 60)
            delay(1000)
        }
        SendState.countdown.value = ""
    }

    private fun secondsUntilAllowed(s: SendSettings): Int {
        if (!s.useHours) return 0
        fun hm(t: String): Pair<Int, Int> {
            val p = t.trim().split(":")
            return (p.getOrNull(0)?.toIntOrNull() ?: 0) to (p.getOrNull(1)?.toIntOrNull() ?: 0)
        }
        val now = Calendar.getInstance()
        val (sh, sm) = hm(s.hourStart)
        val (eh, em) = hm(s.hourEnd)
        val start = (now.clone() as Calendar).apply {
            set(Calendar.HOUR_OF_DAY, sh); set(Calendar.MINUTE, sm); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }
        val end = (now.clone() as Calendar).apply {
            set(Calendar.HOUR_OF_DAY, eh); set(Calendar.MINUTE, em); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }
        val inside = if (!start.after(end)) !now.before(start) && now.before(end)
        else !now.before(start) || now.before(end)
        if (inside) return 0
        if (!now.before(start)) start.add(Calendar.DAY_OF_YEAR, 1)
        return ((start.timeInMillis - now.timeInMillis) / 1000).toInt() + 1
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

    /** Dosya klasöründeki dosyaları "dosyaadi.uzanti" (küçük harf) -> Uri olarak listeler. */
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

    private fun acquireWakeLock() {
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "WaToplu:gonderim")
            .apply { acquire(12 * 60 * 60 * 1000L) }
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
