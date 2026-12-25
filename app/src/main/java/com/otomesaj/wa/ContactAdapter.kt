package com.otomesaj.wa

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageButton
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.checkbox.MaterialCheckBox

class ContactAdapter(
    private val onToggle: (Contact) -> Unit,
    private val onPreview: (Contact) -> Unit,
) : RecyclerView.Adapter<ContactAdapter.VH>() {

    var items: List<Contact> = emptyList()
    var checked: Set<Int> = emptySet()
    var statuses: Map<Int, RowStatus> = emptyMap()
    var sentBefore: Set<String> = emptySet()
    var locked = false   // gönderim sürerken seçim değiştirilemez
    var channel = SendChannel.WHATSAPP

    class VH(v: View) : RecyclerView.ViewHolder(v) {
        val cb: MaterialCheckBox = v.findViewById(R.id.cb)
        val name: TextView = v.findViewById(R.id.tvName)
        val phone: TextView = v.findViewById(R.id.tvPhone)
        val chipMsg: TextView = v.findViewById(R.id.chipMsg)
        val chipFile: TextView = v.findViewById(R.id.chipFile)
        val status: TextView = v.findViewById(R.id.tvStatus)
        val eye: ImageButton = v.findViewById(R.id.btnEye)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
        VH(LayoutInflater.from(parent.context).inflate(R.layout.item_contact, parent, false))

    override fun getItemCount() = items.size

    override fun onBindViewHolder(h: VH, position: Int) {
        val c = items[position]
        val ctx = h.itemView.context
        h.name.text = c.name.ifBlank { "(isimsiz)" }
        val usable = channel.ok(c)
        h.phone.text = if (channel == SendChannel.EMAIL) c.email.ifBlank { "e-posta yok" }
        else if (c.valid) "+${c.phone}" else c.rawPhone.ifBlank { "numara yok" }
        h.cb.isChecked = c.row in checked
        h.cb.isEnabled = usable && !locked

        h.chipMsg.text = if (c.personalMsg) "Özel mesaj" else "Ortak mesaj"
        h.chipMsg.setBackgroundResource(if (c.personalMsg) R.drawable.bg_chip else R.drawable.bg_chip_gray)
        h.chipMsg.setTextColor(ContextCompat.getColor(ctx, if (c.personalMsg) R.color.wa_green_dark else R.color.muted))
        h.chipFile.text = if (c.personalFile) "Özel dosya" else "Ortak dosya"
        h.chipFile.setBackgroundResource(if (c.personalFile) R.drawable.bg_chip else R.drawable.bg_chip_gray)
        h.chipFile.setTextColor(ContextCompat.getColor(ctx, if (c.personalFile) R.color.wa_green_dark else R.color.muted))

        val st = statuses[c.row]
        val (text, color) = when {
            !usable -> (if (channel == SendChannel.EMAIL) "E-posta yok" else "Geçersiz numara") to R.color.muted
            st != null -> st.text to when (st.kind) {
                RowKind.OK -> R.color.ok_green
                RowKind.ERROR -> R.color.red
                RowKind.SKIP -> R.color.orange
                RowKind.SENDING -> R.color.blue
                RowKind.WAIT -> R.color.muted
            }
            channel.sentKey(c) in sentBefore -> "Daha önce gönderildi" to R.color.muted
            else -> "" to R.color.muted
        }
        h.status.visibility = if (text.isEmpty()) View.GONE else View.VISIBLE
        h.status.text = text
        h.status.setTextColor(ContextCompat.getColor(ctx, color))
        h.itemView.alpha = if (usable) 1f else 0.5f

        h.itemView.setOnClickListener { if (usable && !locked) onToggle(c) }
        h.eye.setOnClickListener { onPreview(c) }
    }
}
