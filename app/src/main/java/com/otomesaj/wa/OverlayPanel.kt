package com.otomesaj.wa

import android.accessibilityservice.AccessibilityService
import android.annotation.SuppressLint
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.view.ContextThemeWrapper
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.progressindicator.LinearProgressIndicator
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/**
 * Gönderim sırasında diğer uygulamaların üstünde duran küçük durum paneli.
 * Erişilebilirlik servisine ait olduğu için ek izin gerektirmez; dokunmaları engellemez,
 * başlığından sürüklenebilir, "—" ile küçültülebilir.
 */
class OverlayPanel(
    private val service: AccessibilityService,
    private val scope: CoroutineScope,
    private val onStop: () -> Unit,
    private val onOpenApp: () -> Unit,
) {
    private val wm = service.getSystemService(WindowManager::class.java)
    private var root: View? = null
    private var params: WindowManager.LayoutParams? = null
    private val jobs = ArrayList<Job>()
    private var collapsed = false

    @SuppressLint("ClickableViewAccessibility", "InflateParams")
    fun show(methodTitle: String) {
        if (root != null) return
        val ctx = ContextThemeWrapper(service, R.style.Theme_WaToplu)
        val v = LayoutInflater.from(ctx).inflate(R.layout.overlay_panel, null)
        val dm = service.resources.displayMetrics
        val p = WindowManager.LayoutParams(
            (minOf(dm.widthPixels, dm.heightPixels) * 0.92f).toInt(),
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
            y = (dm.density * 56).toInt()
        }

        v.findViewById<TextView>(R.id.opTitle).text = "Gönderiliyor  •  $methodTitle"
        v.findViewById<MaterialButton>(R.id.opStop).setOnClickListener { onStop() }
        v.findViewById<MaterialButton>(R.id.opApp).setOnClickListener { onOpenApp() }
        v.findViewById<MaterialButton>(R.id.opPause).setOnClickListener {
            SendState.paused.value = !SendState.paused.value
        }
        val body = v.findViewById<View>(R.id.opBody)
        val min = v.findViewById<TextView>(R.id.opMin)
        min.setOnClickListener {
            collapsed = !collapsed
            body.visibility = if (collapsed) View.GONE else View.VISIBLE
            min.text = if (collapsed) "+" else "—"
        }

        // Başlıktan sürükleme
        val header = v.findViewById<View>(R.id.opHeader)
        var startY = 0
        var touchY = 0f
        header.setOnTouchListener { _, e ->
            when (e.action) {
                MotionEvent.ACTION_DOWN -> { startY = p.y; touchY = e.rawY; true }
                MotionEvent.ACTION_MOVE -> {
                    p.y = (startY + (e.rawY - touchY)).toInt().coerceAtLeast(0)
                    try { wm.updateViewLayout(v, p) } catch (_: Exception) {}
                    true
                }
                else -> false
            }
        }

        try {
            wm.addView(v, p)
        } catch (e: Exception) {
            SendState.addLog("Panel gösterilemedi: ${e.message}")
            return
        }
        root = v
        params = p
        bind(v)
    }

    private fun bind(v: View) {
        val name = v.findViewById<TextView>(R.id.opName)
        val count = v.findViewById<TextView>(R.id.opCount)
        val cd = v.findViewById<TextView>(R.id.opCountdown)
        val pb = v.findViewById<LinearProgressIndicator>(R.id.opProgress)
        val hint = v.findViewById<TextView>(R.id.opHint)
        jobs += scope.launch {
            SendState.progress.collect { t ->
                val parts = t.split("  •  ", limit = 2)
                if (parts.size == 2) { count.text = parts[0]; name.text = parts[1] } else if (t.isNotBlank()) name.text = t
            }
        }
        jobs += scope.launch { SendState.countdown.collect { cd.text = it } }
        val pause = v.findViewById<MaterialButton>(R.id.opPause)
        jobs += scope.launch { SendState.paused.collect { pause.text = if (it) "Devam" else "Duraklat" } }
        jobs += scope.launch { SendState.fraction.collect { pb.setProgressCompat((it * 1000).toInt(), true) } }
        jobs += scope.launch {
            SendState.hint.collect { h ->
                hint.visibility = if (h.text.isBlank()) View.GONE else View.VISIBLE
                hint.text = h.text
                // Panel her zaman koyu: sabit renkler
                val (fg, bg) = when (h.level) {
                    HintLevel.OK -> 0xFF5DDB9E.toInt() to 0xFF12352F.toInt()
                    HintLevel.WARN -> 0xFFF5A524.toInt() to 0xFF3A2E15.toInt()
                    HintLevel.BUSY -> 0xFFF28B82.toInt() to 0xFF3A1E22.toInt()
                    HintLevel.INFO -> 0xFF8696A0.toInt() to 0xFF1D2830.toInt()
                }
                hint.setTextColor(fg)
                (hint.background?.mutate() as? GradientDrawable)?.setColor(bg)
            }
        }
    }

    fun hide() {
        jobs.forEach { it.cancel() }
        jobs.clear()
        root?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        root = null
        params = null
        collapsed = false
    }
}
