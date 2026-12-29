package com.otomesaj.wa

import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.google.android.material.button.MaterialButton
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

/** Lisans kodu girişi ve kilit ekranı. Lisans geçerli olunca ana ekrana geçer. */
class LisansActivity : AppCompatActivity() {

    private lateinit var et: TextInputEditText
    private lateinit var err: TextView
    private lateinit var btn: MaterialButton

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_lisans)
        Lisans.init(this)
        et = findViewById(R.id.etCode)
        err = findViewById(R.id.tvError)
        btn = findViewById(R.id.btnActivate)

        btn.setOnClickListener { etkinlestir() }
        et.setOnEditorActionListener { _, id, _ -> if (id == EditorInfo.IME_ACTION_DONE) { etkinlestir(); true } else false }
        findViewById<TextInputLayout>(R.id.tilCode).setEndIconOnClickListener { yapistir(true) }
        findViewById<MaterialButton>(R.id.btnRetry).setOnClickListener { tekrarDene() }
        findViewById<MaterialButton>(R.id.btnContact).setOnClickListener {
            Lisans.destekLink()?.let { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(it))) }
        }
        if (intent.getBooleanExtra("demo", false)) {
            et.setText("K7P2QX@lisans-merkez-default-rtdb")
        }
        goster()
    }

    override fun onResume() {
        super.onResume()
        if (et.text.isNullOrBlank()) yapistir(false)
    }

    private fun goster() {
        val d = Lisans.durum()
        val lock = findViewById<View>(R.id.cardLock)
        val sub = findViewById<TextView>(R.id.tvLisSub)
        if (d is Lisans.Durum.Kilit) {
            lock.visibility = View.VISIBLE
            findViewById<TextView>(R.id.tvLockTitle).text = d.baslik
            findViewById<TextView>(R.id.tvLockText).text = d.metin +
                "\n\nVerileriniz silinmedi; lisans yenilenince kaldığınız yerden devam edersiniz."
            findViewById<TextView>(R.id.tvCodeTitle).text = "Farklı bir kod girin"
            sub.text = Lisans.kayit()?.ad?.ifBlank { null } ?: "Lisans kontrolü"
        } else {
            lock.visibility = View.GONE
        }
        findViewById<View>(R.id.btnContact).visibility = if (Lisans.destekLink() != null) View.VISIBLE else View.GONE
        findViewById<TextView>(R.id.tvDevice).text = "Sürüm $APP_VERSION" +
            if (Lisans.kod.isNotEmpty()) "  •  Firma kodu ${Lisans.kod}" else ""
    }

    /** Panodaki metinde kurulum kodu varsa kutuya koyar. */
    private fun yapistir(elle: Boolean) {
        val cm = getSystemService(CLIPBOARD_SERVICE) as? ClipboardManager ?: return
        val t = try { cm.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString().orEmpty() } catch (_: Exception) { "" }
        val m = Regex("[A-Za-z0-9]{4,12}@[A-Za-z0-9.-]{3,}").find(t)?.value
        if (m != null && Lisans.cozumle(m) != null) {
            et.setText(m)
            et.setSelection(m.length)
            err.visibility = View.GONE
        } else if (elle) {
            hata("Panoda lisans kodu bulunamadı. Satıcınızın mesajındaki kodu kopyalayın.")
        }
    }

    private fun etkinlestir() {
        val girdi = et.text?.toString().orEmpty()
        if (girdi.isBlank()) { hata("Lisans kodunu girin."); return }
        if (intent.getBooleanExtra("demo", false)) { hata("Demo modunda etkinleştirme yapılmaz."); return }
        err.visibility = View.GONE
        btn.isEnabled = false
        btn.text = "Kontrol ediliyor…"
        lifecycleScope.launch {
            try {
                val k = Lisans.etkinlestir(this@LisansActivity, girdi)
                val gun = Lisans.gunKaldi(k.bitis)
                toast("Lisans etkinleşti: ${k.ad}" + when {
                    gun == null -> " (süresiz)"
                    k.deneme -> " (deneme, $gun gün)"
                    else -> " (${Lisans.tr(k.bitis)} tarihine kadar)"
                })
                if (Lisans.izinli()) ana() else goster()
            } catch (e: Exception) {
                hata(e.message ?: "Etkinleştirilemedi.")
            } finally {
                btn.isEnabled = true
                btn.text = "Etkinleştir"
            }
        }
    }

    private fun tekrarDene() {
        val b = findViewById<MaterialButton>(R.id.btnRetry)
        b.isEnabled = false
        b.text = "Kontrol ediliyor…"
        lifecycleScope.launch {
            Lisans.denetle(this@LisansActivity, zorla = true)
            b.isEnabled = true
            b.text = "Tekrar dene"
            if (Lisans.izinli()) ana() else { goster(); toast("Lisans hâlâ geçerli değil.") }
        }
    }

    private fun ana() {
        startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP))
        finish()
    }

    private fun hata(m: String) {
        err.text = m
        err.visibility = View.VISIBLE
    }

    private fun toast(m: String) = android.widget.Toast.makeText(this, m, android.widget.Toast.LENGTH_LONG).show()
}
