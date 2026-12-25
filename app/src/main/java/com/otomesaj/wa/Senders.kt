package com.otomesaj.wa

import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.Build
import android.telephony.SmsManager
import androidx.core.content.ContextCompat
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.withTimeout
import java.util.Date
import java.util.Properties
import javax.activation.DataHandler
import javax.mail.AuthenticationFailedException
import javax.mail.Message
import javax.mail.MessagingException
import javax.mail.Session
import javax.mail.Transport
import javax.mail.internet.InternetAddress
import javax.mail.internet.MimeBodyPart
import javax.mail.internet.MimeMessage
import javax.mail.internet.MimeMultipart
import javax.mail.internet.MimeUtility
import javax.mail.util.ByteArrayDataSource
import kotlinx.coroutines.channels.Channel as KChannel

data class SendResult(val ok: Boolean, val note: String)

/**
 * SMS: telefonun kendi hattından (varsayılan SIM), ekranı açmadan gönderir.
 * Her parçanın "gönderildi" sonucunu bekler, böylece gerçekten gidip gitmediği bilinir.
 */
class SmsSender(private val ctx: Context) {

    private val mgr: SmsManager = run {
        val subId = SmsManager.getDefaultSmsSubscriptionId()
        if (Build.VERSION.SDK_INT >= 31) {
            val m = ctx.getSystemService(SmsManager::class.java)
            if (subId != -1) m.createForSubscriptionId(subId) else m
        } else {
            @Suppress("DEPRECATION")
            if (subId != -1) SmsManager.getSmsManagerForSubscriptionId(subId) else SmsManager.getDefault()
        }
    }

    fun parts(text: String): Int = try { mgr.divideMessage(text).size } catch (_: Exception) { 1 }

    suspend fun send(phone: String, text: String): SendResult {
        val parts = mgr.divideMessage(text)
        val action = "${ctx.packageName}.SMS_SENT.${System.nanoTime()}"
        val results = KChannel<Int>(parts.size + 1)
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(c: Context?, i: Intent?) {
                results.trySend(resultCode)
            }
        }
        ContextCompat.registerReceiver(ctx, receiver, IntentFilter(action), ContextCompat.RECEIVER_NOT_EXPORTED)
        try {
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            val sent = ArrayList<PendingIntent>()
            for (i in parts.indices) {
                sent += PendingIntent.getBroadcast(ctx, i, Intent(action).setPackage(ctx.packageName), flags)
            }
            val dest = "+$phone"
            if (parts.size == 1) mgr.sendTextMessage(dest, null, parts[0], sent[0], null)
            else mgr.sendMultipartTextMessage(dest, null, parts, sent, null)
            var fail: Int? = null
            withTimeout(90_000) {
                repeat(parts.size) {
                    val r = results.receive()
                    if (r != Activity.RESULT_OK && fail == null) fail = r
                }
            }
            val f = fail
            return if (f == null) SendResult(true, if (parts.size > 1) "SMS (${parts.size} parça)" else "SMS")
            else SendResult(false, errorText(f))
        } catch (e: TimeoutCancellationException) {
            return SendResult(false, "SMS sonucu alınamadı (şebeke yanıt vermedi)")
        } catch (e: SecurityException) {
            return SendResult(false, "SMS izni yok")
        } catch (e: IllegalArgumentException) {
            return SendResult(false, "Geçersiz numara / boş mesaj")
        } finally {
            try { ctx.unregisterReceiver(receiver) } catch (_: Exception) {}
        }
    }

    private fun errorText(code: Int): String = when (code) {
        SmsManager.RESULT_ERROR_GENERIC_FAILURE -> "SMS gönderilemedi (bakiye / SMS paketi ya da operatör engeli olabilir)"
        SmsManager.RESULT_ERROR_RADIO_OFF -> "Telefon hattı kapalı (uçak modu?)"
        SmsManager.RESULT_ERROR_NULL_PDU -> "SMS oluşturulamadı"
        SmsManager.RESULT_ERROR_NO_SERVICE -> "Şebeke yok"
        5 -> "Android SMS sınırı aşıldı (izin penceresinde 'Her zaman izin ver' seçin)"
        else -> "SMS gönderilemedi (kod $code)"
    }
}

/** E-posta: SMTP ile (Gmail / Outlook / Yandex…), ekleriyle, tamamen arka planda. */
class Mailer(private val ctx: Context, private val cfg: SmtpConfig) {

    private var session: Session? = null
    private var transport: Transport? = null

    /** Bağlanır; sorun varsa açıklamasını döndürür. */
    fun connect(): String? {
        close()
        return try {
            val p = Properties()
            p["mail.smtp.host"] = cfg.host
            p["mail.smtp.port"] = cfg.port.toString()
            p["mail.smtp.auth"] = "true"
            p["mail.smtp.connectiontimeout"] = "20000"
            p["mail.smtp.timeout"] = "60000"
            p["mail.smtp.writetimeout"] = "60000"
            if (cfg.security == "ssl") {
                p["mail.smtp.ssl.enable"] = "true"
            } else {
                p["mail.smtp.starttls.enable"] = "true"
                p["mail.smtp.starttls.required"] = "true"
            }
            p["mail.smtp.ssl.checkserveridentity"] = "true"
            p["mail.mime.charset"] = "UTF-8"
            val ses = Session.getInstance(p)
            val t = ses.getTransport("smtp")
            t.connect(cfg.host, cfg.port, cfg.user, cfg.pass)
            session = ses
            transport = t
            null
        } catch (e: AuthenticationFailedException) {
            "Giriş reddedildi: e-posta / şifre yanlış ya da 'uygulama şifresi' gerekiyor"
        } catch (e: MessagingException) {
            "Sunucuya bağlanılamadı (${cfg.host}:${cfg.port}): ${e.cause?.message ?: e.message}"
        } catch (e: Exception) {
            "Bağlantı hatası: ${e.message}"
        }
    }

    fun send(c: Contact, text: String, files: List<Uri>, labels: List<String>, subject: String): SendResult {
        val ses = session ?: return SendResult(false, "E-posta bağlantısı yok")
        val msg = try {
            build(ses, c, text, files, labels, subject)
        } catch (e: Exception) {
            return SendResult(false, e.message ?: "E-posta hazırlanamadı")
        }
        for (attempt in 0..1) {
            try {
                val t = transport
                if (t == null || !t.isConnected) connect()?.let { return SendResult(false, it) }
                transport!!.sendMessage(msg, msg.allRecipients)
                return SendResult(true, if (files.isEmpty()) "e-posta" else "e-posta + ${files.size} ek")
            } catch (e: javax.mail.SendFailedException) {
                return SendResult(false, "Adres reddedildi: ${c.email}")
            } catch (e: MessagingException) {
                if (attempt == 1) return SendResult(false, "Gönderilemedi: ${e.message}")
                Thread.sleep(3000)
                connect()?.let { return SendResult(false, it) }
            }
        }
        return SendResult(false, "Gönderilemedi")
    }

    private fun build(ses: Session, c: Contact, text: String, files: List<Uri>, labels: List<String>,
                      subject: String): MimeMessage {
        val m = MimeMessage(ses)
        m.setFrom(InternetAddress(cfg.user, cfg.name.ifBlank { cfg.user }, "UTF-8"))
        m.setRecipient(Message.RecipientType.TO, InternetAddress(c.email.trim(), c.name, "UTF-8"))
        m.setSubject(subject, "UTF-8")
        m.sentDate = Date()
        if (files.isEmpty()) {
            m.setText(text, "UTF-8")
        } else {
            val mp = MimeMultipart()
            mp.addBodyPart(MimeBodyPart().apply { setText(text, "UTF-8") })
            var total = 0L
            for ((i, u) in files.withIndex()) {
                val bytes = ctx.contentResolver.openInputStream(u)?.use { it.readBytes() }
                    ?: throw IllegalStateException("Dosya açılamadı: ${labels.getOrNull(i) ?: u}")
                total += bytes.size
                if (total > 24L * 1024 * 1024) throw IllegalStateException("Ekler 24 MB'ı geçiyor")
                val name = labels.getOrNull(i) ?: displayName(ctx, u) ?: "ek$i"
                val type = ctx.contentResolver.getType(u) ?: "application/octet-stream"
                mp.addBodyPart(MimeBodyPart().apply {
                    dataHandler = DataHandler(ByteArrayDataSource(bytes, type))
                    fileName = MimeUtility.encodeText(name, "UTF-8", null)
                    disposition = MimeBodyPart.ATTACHMENT
                })
            }
            m.setContent(mp)
        }
        m.saveChanges()
        return m
    }

    fun close() {
        try { transport?.close() } catch (_: Exception) {}
        transport = null
    }
}
