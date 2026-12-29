package com.otomesaj.wa

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Calendar
import kotlin.random.Random

/**
 * SMS ve e-posta gönderimi: ekranı hiç kullanmadan, tamamen arka planda çalışan servis.
 * Bildirim çubuğunda ilerleme, Duraklat ve Durdur düğmeleri görünür.
 */
class BulkService : Service() {

    companion object {
        @Volatile
        var instance: BulkService? = null
            private set
        private var pending: SendJob? = null
        private const val CHANNEL_ID = "gonderim"
        private const val NOTIF_ID = 42
        private const val ACTION_STOP = "stop"
        private const val ACTION_PAUSE = "pause"
        private const val MAX_FAILS_IN_ROW = 3

        fun start(ctx: Context, job: SendJob): Boolean {
            if (SendState.running.value) return false
            Lisans.init(ctx)
            val oz = if (job.settings.channel == "sms") Lisans.OZ_SMS else Lisans.OZ_EPOSTA
            if (!Lisans.izinli() || !Lisans.oz(oz)) return false
            pending = job
            SendState.running.value = true
            ContextCompat.startForegroundService(ctx, Intent(ctx, BulkService::class.java))
            return true
        }

        fun stop() { instance?.stopJob() }
        fun togglePause() { SendState.paused.value = !SendState.paused.value }
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var job: Job? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var title = "Gönderim"

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        if (Build.VERSION.SDK_INT >= 26) {
            val ch = NotificationChannel(CHANNEL_ID, "Toplu gönderim", NotificationManager.IMPORTANCE_LOW)
            ch.setShowBadge(false)
            getSystemService(NotificationManager::class.java).createNotificationChannel(ch)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> { stopJob(); return START_NOT_STICKY }
            ACTION_PAUSE -> { togglePause(); return START_NOT_STICKY }
        }
        val j = pending
        pending = null
        val type = if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0
        ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(), type)
        if (j == null || job?.isActive == true) {
            if (job?.isActive != true) { SendState.running.value = false; stopSelf() }
            return START_NOT_STICKY
        }
        title = SendChannel.of(j.settings.channel).title
        job = scope.launch { runJob(j) }
        scope.launch { notificationLoop() }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        instance = null
        scope.cancel()
        releaseWakeLock()
        super.onDestroy()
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
        val ch = SendChannel.of(s.channel)
        val total = j.contacts.size
        var ok = 0
        var err = 0
        var skip = 0
        var stopped = false
        var mailer: Mailer? = null
        SendState.running.value = true
        SendState.paused.value = false
        SendState.campaignId = j.campaignId
        SendState.fraction.value = 0f
        SendState.statuses.value = j.contacts.associate { it.row to RowStatus(RowKind.WAIT, "Sırada") }
        acquireWakeLock()
        try {
            val index = if (ch == SendChannel.EMAIL)
                withContext(Dispatchers.IO) { FileIndex.build(this@BulkService, j.folder) } else null
            val sms = if (ch == SendChannel.SMS) SmsSender(this) else null
            if (ch == SendChannel.SMS && ContextCompat.checkSelfPermission(this, Manifest.permission.SEND_SMS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                SendState.addLog("❌ SMS izni verilmedi.")
                return
            }
            if (ch == SendChannel.EMAIL) {
                hint("E-posta sunucusuna bağlanılıyor…", HintLevel.INFO)
                val m = Mailer(this, store.smtp)
                val problem = withContext(Dispatchers.IO) { m.connect() }
                if (problem != null) {
                    SendState.addLog("❌ $problem")
                    hint(problem, HintLevel.BUSY)
                    return
                }
                mailer = m
                SendState.addLog("✓ E-posta sunucusuna bağlanıldı (${store.smtp.user})")
            }
            SendState.addLog("▶ Başladı: $total kişi  •  ${ch.title}")
            hint("Tamamen arka planda gönderiliyor, telefonu kullanabilirsiniz", HintLevel.OK)

            var failsInRow = 0
            for ((i, c) in j.contacts.withIndex()) {
                waitIfPaused()
                if (ch == SendChannel.SMS) waitForAllowedHours(s)
                SendState.progress.value = "${i + 1} / $total  •  ${c.label}"

                val plan = Planner.planFor(c, s, j.commonMessage, j.commonFile, j.commonFileName, index, j.folder != null)
                val addr = ch.address(c)
                if (plan.note.isNotEmpty()) {
                    skip++
                    CampaignRepo.record(j.campaignId, c.row, "skip", plan.note)
                    store.appendReport(c, false, plan.note, addr)
                    SendState.setStatus(c.row, RowKind.SKIP, plan.note)
                    SendState.addLog("⚠ ${c.label} atlandı — ${plan.note}")
                    SendState.fraction.value = (i + 1).toFloat() / total
                    continue
                }

                SendState.setStatus(c.row, RowKind.SENDING, "Gönderiliyor…")
                val result = if (ch == SendChannel.EMAIL) {
                    val subject = Planner.subjectFor(c, s)
                    withContext(Dispatchers.IO) { mailer!!.send(c, plan.text, plan.files, plan.labels, subject) }
                } else {
                    sms!!.send(c.phone, plan.text)
                }
                store.appendReport(c, result.ok, result.note, addr)
                CampaignRepo.record(j.campaignId, c.row, if (result.ok) "ok" else "error", result.note)
                if (result.ok) {
                    ok++
                    failsInRow = 0
                    store.markSent(ch.sentKey(c))
                    SendState.setStatus(c.row, RowKind.OK, "Gönderildi (${result.note})")
                    SendState.addLog("✅ ${c.label} ($addr) — ${result.note}")
                } else {
                    err++
                    failsInRow++
                    SendState.setStatus(c.row, RowKind.ERROR, result.note)
                    SendState.addLog("❌ ${c.label} ($addr) — ${result.note}")
                    if (failsInRow >= MAX_FAILS_IN_ROW) {
                        SendState.addLog("⛔ Art arda $MAX_FAILS_IN_ROW hata. Güvenlik için durduruldu.")
                        break
                    }
                }
                SendState.fraction.value = (i + 1).toFloat() / total
                if (i == j.contacts.lastIndex) break
                val wait = if (ch == SendChannel.SMS) randomBetween(SMS_MIN_SEC, SMS_MAX_SEC)
                else randomBetween(MAIL_MIN_SEC, MAIL_MAX_SEC)
                countdown(wait, if (ch == SendChannel.SMS) "Sonraki SMS" else "Sonraki e-posta")
            }
            SendState.addLog("■ Bitti.")
        } catch (e: CancellationException) {
            stopped = true
            throw e
        } catch (e: Exception) {
            SendState.addLog("❌ Beklenmeyen hata: ${e.message}")
        } finally {
            withContext(kotlinx.coroutines.NonCancellable + Dispatchers.IO) { mailer?.close() }
            SendState.running.value = false
            SendState.countdown.value = ""
            SendState.hint.value = Hint("", HintLevel.INFO)
            SendState.paused.value = false
            releaseWakeLock()
            if (j.campaignId.isNotEmpty()) CampaignRepo.finish(j.campaignId, stopped)
            if (ok + err + skip > 0 || stopped) {
                SendState.summary.value = Summary(System.currentTimeMillis(), ok, err, skip, total, stopped)
                showDoneNotification(ok, err, skip, stopped)
            }
            ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_DETACH)
            stopSelf()
        }
    }

    private fun hint(text: String, level: HintLevel) {
        SendState.hint.value = Hint(text, level)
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
        hint("Tamamen arka planda gönderiliyor, telefonu kullanabilirsiniz", HintLevel.OK)
    }

    private suspend fun waitForAllowedHours(s: SendSettings) {
        val wait = secondsUntilAllowed(s)
        if (wait <= 0) return
        SendState.addLog("🌙 Gönderim saati dışında. ${s.hourStart}'e kadar bekleniyor.")
        hint("Gönderim saati bekleniyor (${s.hourStart})", HintLevel.INFO)
        for (left in wait downTo 1) {
            waitIfPaused()
            SendState.countdown.value = "Gönderim saati: %d:%02d:%02d".format(left / 3600, (left % 3600) / 60, left % 60)
            delay(1000)
        }
        SendState.countdown.value = ""
        hint("Tamamen arka planda gönderiliyor, telefonu kullanabilirsiniz", HintLevel.OK)
    }

    // ------------------------------------------------------------------ bildirim

    private suspend fun notificationLoop() {
        var last = ""
        while (job?.isActive == true) {
            val key = SendState.progress.value + SendState.countdown.value + SendState.paused.value
            if (key != last) {
                last = key
                notifySafe(NOTIF_ID, buildNotification())
            }
            delay(1000)
        }
    }

    private fun buildNotification(): android.app.Notification {
        val open = PendingIntent.getActivity(
            this, 0,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        fun action(a: String, code: Int) = PendingIntent.getService(
            this, code, Intent(this, BulkService::class.java).setAction(a),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val paused = SendState.paused.value
        val progress = SendState.progress.value.ifBlank { "Hazırlanıyor…" }
        val pct = (SendState.fraction.value * 100).toInt()
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(if (paused) "$title gönderimi duraklatıldı" else "$title gönderiliyor")
            .setContentText(progress + SendState.countdown.value.let { if (it.isNotBlank()) "  •  $it" else "" })
            .setProgress(100, pct, false)
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setSilent(true)
            .setContentIntent(open)
            .addAction(0, if (paused) "Devam et" else "Duraklat", action(ACTION_PAUSE, 1))
            .addAction(0, "Durdur", action(ACTION_STOP, 2))
            .build()
    }

    private fun showDoneNotification(ok: Int, err: Int, skip: Int, stopped: Boolean) {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val n = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle("$title gönderimi " + if (stopped) "durduruldu" else "tamamlandı")
            .setContentText("$ok gönderildi, $err hata, $skip atlandı")
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        notifySafe(NOTIF_ID + 1, n)
    }

    private fun notifySafe(id: Int, n: android.app.Notification) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) return
        try { NotificationManagerCompat.from(this).notify(id, n) } catch (_: SecurityException) {}
    }

    // ------------------------------------------------------------------ yardımcılar

    private fun acquireWakeLock() {
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "WaToplu:arkaplan")
            .apply { acquire(12 * 60 * 60 * 1000L) }
    }

    private fun releaseWakeLock() {
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
    }

    private fun randomBetween(a: Int, b: Int): Int {
        val lo = minOf(a, b).coerceAtLeast(1)
        val hi = maxOf(a, b).coerceAtLeast(lo)
        return Random.nextInt(lo, hi + 1)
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
}
