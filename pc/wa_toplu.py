"""
WA Toplu Gönderim - Windows masaüstü programı.
Excel listesindeki kişilere WhatsApp Web üzerinden kişiye özel ya da ortak mesaj/dosya gönderir.

Kaynak koddan çalıştırma:
    pip install selenium openpyxl customtkinter pillow
    python wa_toplu.py
"""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from PIL import Image

from core import Contact, Settings, Store, load_contacts, plan_for, report_path, resource_path

TITLE = "WA Toplu Gönderim"
APP_VERSION = "1.5"

GREEN = "#128C7E"
GREEN_DARK = "#0C6B60"
GREEN_LIGHT = "#E7F5F2"
RED = "#E5484D"
RED_DARK = "#C4393E"
BG = "#F0F2F5"
CARD = "#FFFFFF"
TEXT = "#1F2328"
MUTED = "#667781"
BORDER = "#E3E6EA"
BUBBLE = "#D9FDD3"
ORANGE = "#D9822B"
BLUE = "#2F6FDE"

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
CHECK_ON, CHECK_OFF = "☑", "☐"


def fix_text(s: str) -> str:
    """Tk'nin emoji için verdiği bölünmüş karakterleri birleştirir."""
    try:
        return s.encode("utf-16", "surrogatepass").decode("utf-16")
    except Exception:
        return s


def tk_safe(s: str) -> str:
    """Tk'nin gösteremeyeceği karakterleri (bazı emojiler) ekranda gizler. Gönderimi etkilemez."""
    return "".join(ch for ch in s if ord(ch) < 0x10000)


def font(size=13, bold=False):
    return ctk.CTkFont(family="Segoe UI", size=size, weight="bold" if bold else "normal")


class QueueUI:
    """Arka plandaki gönderim işinden arayüze güvenli mesaj taşır."""
    def __init__(self, q: queue.Queue):
        self.q = q
    def log(self, msg): self.q.put(("log", msg))
    def progress(self, msg, frac=None): self.q.put(("progress", (msg, frac)))
    def countdown(self, msg): self.q.put(("countdown", msg))
    def status(self, c, kind, text): self.q.put(("status", (c.row, kind, text)))
    def login(self, state): self.q.put(("login", state))
    def hint(self, text, level="info"): self.q.put(("hint", (text, level)))
    def summary(self, stats): self.q.put(("summary", stats))


def set_icon(win):
    """Pencere ikonunu ayarlar (customtkinter kendi ikonunu koymadan önce/sonra)."""
    try:
        win.iconbitmap(resource_path("app.ico"))
    except Exception:
        pass


# =====================================================================================

class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("green")
        super().__init__()
        self.title(TITLE)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1320, sw - 40)}x{min(800, sh - 90)}+20+20")
        self.minsize(960, 600)
        if sw < 1400 or sh < 860:
            self.after(50, lambda: self.state("zoomed"))
        self.configure(fg_color=BG)
        set_icon(self)

        self.store = Store()
        self.s: Settings = self.store.load_settings()
        self.contacts: list[Contact] = []
        self.by_row: dict[str, Contact] = {}
        self.checked: set[str] = set()
        self.logs: list[str] = []
        self.q: queue.Queue = queue.Queue()
        self.ui = QueueUI(self.q)
        self.stop = threading.Event()
        self.worker: threading.Thread | None = None
        self.wa = None
        self._img = None
        self._blank = None
        self.log_box = None

        self.v_send_common = tk.BooleanVar(value=self.s.send_common)
        self.v_mode = tk.StringVar(value="Mesaj + dosya" if self.s.mode == "file" else "Sadece mesaj")
        self.v_caption = tk.BooleanVar(value=self.s.caption)
        self.v_all = tk.BooleanVar(value=True)
        self.v_method = tk.StringVar(value="WhatsApp Web" if self.s.method == "web" else "WhatsApp Masaüstü")
        self.desk = None
        self.panel = None

        self._blank = ctk.CTkImage(light_image=Image.new("RGBA", (1, 1), (0, 0, 0, 0)), size=(1, 1))
        try:
            self.k = float(self._get_window_scaling())
        except Exception:
            self.k = 1.0
        self._style_tree()
        self._build_header()
        self._build_body()
        self._build_footer()

        self.t_msg.insert("1.0", self.s.common_message)
        self._show_common_file()
        self._mode_changed()
        self._method_changed()
        if self.s.excel_path and Path(self.s.excel_path).exists():
            self.load_excel(self.s.excel_path, show_warnings=False)
        else:
            self._update_counts()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(150, self.poll)

    # ------------------------------------------------------------------ görünüm

    def _style_tree(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("WA.Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                     rowheight=int(32 * self.k), font=("Segoe UI", 10), borderwidth=0, relief="flat")
        st.configure("WA.Treeview.Heading", background="#F5F6F8", foreground=MUTED,
                     font=("Segoe UI", 9, "bold"), relief="flat", borderwidth=0, padding=(6, 6))
        st.map("WA.Treeview.Heading", background=[("active", "#ECEEF1")])
        st.map("WA.Treeview", background=[("selected", "#DDF3EE")], foreground=[("selected", TEXT)])
        st.layout("WA.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    def _card(self, parent, **kw):
        return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER, **kw)

    def _build_header(self):
        h = ctk.CTkFrame(self, fg_color=GREEN, corner_radius=0, height=60)
        h.pack(fill="x")
        h.pack_propagate(False)
        ctk.CTkLabel(h, text="WA Toplu Gönderim", font=font(18, True), text_color="white").pack(
            side="left", padx=(20, 4))
        ctk.CTkLabel(h, text=f"v{APP_VERSION}", font=font(11), text_color="#A8DCD5").pack(
            side="left", padx=(0, 16), pady=(6, 0))
        ctk.CTkButton(h, text="Excel Aç", width=110, height=34, corner_radius=8, font=font(13, True),
                      fg_color="white", text_color=GREEN, hover_color=GREEN_LIGHT,
                      command=self.pick_excel).pack(side="left")
        self.l_file = ctk.CTkLabel(h, text="Liste seçilmedi", font=font(12), text_color="#CFEDE8")
        self.l_file.pack(side="left", padx=12)

        ctk.CTkButton(h, text="⚙  Ayarlar", width=110, height=34, corner_radius=8, font=font(13),
                      fg_color=GREEN_DARK, hover_color="#095A51", command=self.open_settings).pack(
            side="right", padx=(8, 20))
        self.l_login = ctk.CTkButton(h, text="●  WhatsApp bağlı değil", width=170, height=30, corner_radius=15,
                                     font=font(12), fg_color="#0E7A6E", hover_color="#095A51",
                                     text_color="#FFD6D6", command=self.connect_whatsapp)
        self.l_login.pack(side="right")
        self.seg_method = ctk.CTkSegmentedButton(
            h, values=["WhatsApp Masaüstü", "WhatsApp Web"], variable=self.v_method, font=font(12),
            height=32, fg_color=GREEN_DARK, unselected_color=GREEN_DARK, unselected_hover_color="#095A51",
            selected_color="#25B864", selected_hover_color="#1FA157", text_color="white",
            command=lambda v: self._method_changed())
        self.seg_method.pack(side="right", padx=10)

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(14, 8))
        body.columnconfigure(0, weight=5, uniform="c")
        body.columnconfigure(1, weight=4, uniform="c")
        body.columnconfigure(2, weight=0, minsize=300)
        body.rowconfigure(0, weight=1)

        # --- Kişiler
        left = self._card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        top = ctk.CTkFrame(left, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkCheckBox(top, text="Tümünü Seç", variable=self.v_all, font=font(13, True), text_color=TEXT,
                        checkbox_width=20, checkbox_height=20, command=self.toggle_all).pack(side="left")
        self.l_count = ctk.CTkLabel(top, text="", font=font(12), text_color=MUTED)
        self.l_count.pack(side="right")

        tf = ctk.CTkFrame(left, fg_color=CARD)
        tf.pack(fill="both", expand=True, padx=(10, 6), pady=(0, 6))
        cols = ("sec", "ad", "tel", "msg", "file", "status")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", style="WA.Treeview", selectmode="browse")
        for c, title, w, anchor, stretch in (
            ("sec", "", 32, "center", False), ("ad", "Adı Soyadı", 110, "w", True),
            ("tel", "Numara", 110, "w", False), ("msg", "Mesaj", 50, "center", False),
            ("file", "Dosya", 50, "center", False), ("status", "Durum", 120, "w", True),
        ):
            w = int(w * self.k)
            self.tree.heading(c, text=title, anchor=anchor)
            self.tree.column(c, width=w, minwidth=w if not stretch else int(60 * self.k), anchor=anchor,
                             stretch=stretch)
        self.tree.tag_configure("odd", background="#FAFBFC")
        self.tree.tag_configure("off", foreground="#9AA4AC")
        self.tree.tag_configure("ok", foreground="#118C4F")
        self.tree.tag_configure("error", foreground=RED)
        self.tree.tag_configure("skip", foreground=ORANGE)
        self.tree.tag_configure("sending", foreground=BLUE, font=("Segoe UI", 10, "bold"))
        sb = ctk.CTkScrollbar(tf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<space>", lambda e: self._toggle_rows(self.tree.selection()))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_preview())
        ctk.CTkLabel(left, text="☐ kutusuyla seçin  •  satıra tıklayınca önizleme görünür",
                     font=font(11), text_color=MUTED, wraplength=360, justify="left").pack(
            anchor="w", padx=14, pady=(0, 10))

        # --- Mesaj
        mid = self._card(body)
        mid.grid(row=0, column=1, sticky="nsew", padx=(0, 12))
        ctk.CTkCheckBox(mid, text="Aşağıdaki Mesajı Gönder", variable=self.v_send_common, font=font(13, True),
                        text_color=TEXT, checkbox_width=20, checkbox_height=20,
                        command=self.update_preview).pack(anchor="w", padx=14, pady=(14, 0))
        ctk.CTkLabel(mid, text="Excel'de özel mesajı boş olanlara gider.", font=font(11),
                     text_color=MUTED, justify="left", anchor="w").pack(anchor="w", padx=(44, 14))
        self.t_msg = ctk.CTkTextbox(mid, wrap="word", font=font(13), fg_color="#F7F8FA", border_width=1,
                                    border_color=BORDER, corner_radius=8)
        self.t_msg.pack(fill="both", expand=True, padx=14, pady=(8, 4))
        self.t_msg.bind("<KeyRelease>", lambda e: self.update_preview())
        ctk.CTkLabel(mid, text="{ad} tam ad  •  {ilkad} ilk ad\n{Merhaba|Selam} rastgele biri seçilir",
                     font=font(11), text_color=MUTED, justify="left", anchor="w").pack(anchor="w", padx=14)

        ctk.CTkLabel(mid, text="Gönderim türü", font=font(12, True), text_color=TEXT).pack(
            anchor="w", padx=14, pady=(12, 4))
        ctk.CTkSegmentedButton(mid, values=["Sadece mesaj", "Mesaj + dosya"], variable=self.v_mode,
                               font=font(12), height=32, selected_color=GREEN, selected_hover_color=GREEN_DARK,
                               command=lambda v: self._mode_changed()).pack(fill="x", padx=14)
        self.cb_caption = ctk.CTkCheckBox(mid, text="Mesajı dosyaya açıklama olarak ekle",
                                          variable=self.v_caption, font=font(12), text_color=TEXT,
                                          checkbox_width=18, checkbox_height=18)
        self.cb_caption.pack(anchor="w", padx=14, pady=(10, 4))

        fr = ctk.CTkFrame(mid, fg_color="transparent")
        fr.pack(fill="x", padx=14, pady=(6, 14))
        self.b_common_file = ctk.CTkButton(fr, text="Ortak dosya seç…", width=140, height=32, font=font(12),
                                           fg_color=GREEN_LIGHT, text_color=GREEN, hover_color="#D3EEE8",
                                           command=self.pick_common_file)
        self.b_common_file.pack(side="left")
        self.l_common_file = ctk.CTkLabel(fr, text="", font=font(12), text_color=MUTED, anchor="w")
        self.l_common_file.pack(side="left", padx=8, fill="x", expand=True)
        self.b_clear_file = ctk.CTkButton(fr, text="✕", width=30, height=30, font=font(12), fg_color="transparent",
                                          text_color=MUTED, hover_color="#F0F0F0", command=self.clear_common_file)
        self.b_clear_file.pack(side="right")

        # --- Önizleme
        right = self._card(body, width=300)
        right.grid(row=0, column=2, sticky="nsew")
        right.pack_propagate(False)
        ctk.CTkLabel(right, text="ÖNİZLEME", font=font(12, True), text_color=MUTED).pack(
            anchor="w", padx=16, pady=(14, 2))
        self.l_to = ctk.CTkLabel(right, text="", font=font(12), text_color=TEXT, anchor="w", justify="left")
        self.l_to.pack(anchor="w", padx=16)
        self.pv_frame = ctk.CTkFrame(right, fg_color="#EFEAE2", corner_radius=10)
        self.pv_frame.pack(fill="both", expand=True, padx=14, pady=(8, 14))
        self.pv_img = ctk.CTkLabel(self.pv_frame, text="", font=font(12), text_color=MUTED)
        self.pv_img.pack(anchor="e", padx=10, pady=(12, 0))
        self.pv_bubble = ctk.CTkLabel(self.pv_frame, text="", font=font(12), text_color=TEXT, fg_color=BUBBLE,
                                      corner_radius=8, wraplength=230, justify="left", anchor="w")
        self.pv_bubble.pack(anchor="e", padx=10, pady=8, ipadx=8, ipady=6)
        self.pv_note = ctk.CTkLabel(self.pv_frame, text="", font=font(11), text_color=ORANGE,
                                    wraplength=240, justify="left")
        self.pv_note.pack(anchor="w", padx=10, pady=(0, 8))

    def _build_footer(self):
        f = self._card(self)
        f.pack(fill="x", padx=16, pady=(0, 14))
        left = ctk.CTkFrame(f, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=16, pady=12)
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x")
        self.l_progress = ctk.CTkLabel(row, text="Hazır", font=font(13, True), text_color=TEXT)
        self.l_progress.pack(side="left")
        self.l_countdown = ctk.CTkLabel(row, text="", font=font(13, True), text_color=GREEN)
        self.l_countdown.pack(side="right")
        self.pb = ctk.CTkProgressBar(left, height=8, progress_color=GREEN, fg_color="#E4E7EB")
        self.pb.set(0)
        self.pb.pack(fill="x", pady=(6, 2))
        self.l_today = ctk.CTkLabel(left, text="", font=font(11), text_color=MUTED)
        self.l_today.pack(anchor="w")

        self.b_stop = ctk.CTkButton(f, text="İşlem Durdur", width=140, height=46, corner_radius=10,
                                    font=font(14, True), fg_color=RED, hover_color=RED_DARK,
                                    command=self.stop_now, state="disabled")
        self.b_stop.pack(side="right", padx=(8, 16))
        self.b_send = ctk.CTkButton(f, text="WhatsApp ile Gönder", width=230, height=46, corner_radius=10,
                                    font=font(15, True), fg_color=GREEN, hover_color=GREEN_DARK,
                                    command=self.start)
        self.b_send.pack(side="right")
        for text, cmd in (("Günlük", self.open_log), ("Rapor", self.open_report)):
            ctk.CTkButton(f, text=text, width=80, height=34, font=font(12), fg_color="transparent",
                          border_width=1, border_color=BORDER, text_color=TEXT, hover_color="#F3F4F6",
                          command=cmd).pack(side="right", padx=(0, 8))

    # ------------------------------------------------------------------ liste

    def pick_excel(self):
        p = filedialog.askopenfilename(title="Kişi listesi", filetypes=[
            ("Excel / CSV", "*.xlsx *.xlsm *.csv"), ("Tüm dosyalar", "*.*")])
        if p:
            self.load_excel(p, show_warnings=True)

    def load_excel(self, path: str, show_warnings: bool):
        try:
            contacts, warnings = load_contacts(path, self.s.country_code)
        except PermissionError:
            messagebox.showerror(TITLE, "Dosya okunamadı. Excel'de açıksa kapatıp tekrar deneyin.")
            return
        except Exception as e:
            messagebox.showerror(TITLE, f"Dosya okunamadı:\n{e}")
            return
        self.s.excel_path = path
        self.contacts = contacts
        self.by_row = {str(c.row): c for c in contacts}
        self.checked = {str(c.row) for c in contacts if c.valid and not self.store.is_sent(c.phone)}
        self.l_file.configure(text=tk_safe(Path(path).name))
        self.tree.delete(*self.tree.get_children())
        for i, c in enumerate(contacts):
            iid = str(c.row)
            if not c.valid:
                status, tag = "Geçersiz numara", "off"
            elif self.store.is_sent(c.phone):
                status, tag = "Daha önce gönderildi", "off"
            else:
                status, tag = "", ""
            self.tree.insert("", "end", iid=iid, values=(
                CHECK_ON if iid in self.checked else CHECK_OFF,
                tk_safe(c.name), "+" + c.phone if c.valid else c.raw_phone,
                "Özel" if c.personal_msg else "Ortak",
                "Özel" if c.personal_file else "Ortak",
                status,
            ), tags=tuple(t for t in (tag, "odd" if i % 2 else "") if t))
        self.v_all.set(bool(self.checked) and len(self.checked) == sum(c.valid for c in contacts))
        self._update_counts()
        if contacts:
            first = str(contacts[0].row)
            self.tree.selection_set(first)
            self.tree.focus(first)
        self.update_preview()
        before = sum(1 for c in contacts if c.valid and self.store.is_sent(c.phone))
        if before:
            self.set_progress(f"{before} kişi daha önce gönderildiği için seçilmedi.", None)
        if show_warnings and warnings:
            messagebox.showwarning(TITLE, "Listede uyarılar var:\n\n" + "\n".join(warnings[:30]))

    def _on_tree_click(self, e):
        if self.tree.identify_region(e.x, e.y) == "cell" and self.tree.identify_column(e.x) == "#1":
            iid = self.tree.identify_row(e.y)
            if iid:
                self._toggle_rows([iid])

    def _toggle_rows(self, iids):
        if self.busy():
            return
        for iid in iids:
            c = self.by_row.get(iid)
            if not c or not c.valid:
                continue
            if iid in self.checked:
                self.checked.discard(iid)
            else:
                self.checked.add(iid)
            self.tree.set(iid, "sec", CHECK_ON if iid in self.checked else CHECK_OFF)
        self._update_counts()

    def toggle_all(self):
        if self.busy():
            self.v_all.set(not self.v_all.get())
            return
        on = self.v_all.get()
        self.checked = {str(c.row) for c in self.contacts if c.valid} if on else set()
        for c in self.contacts:
            self.tree.set(str(c.row), "sec", CHECK_ON if str(c.row) in self.checked else CHECK_OFF)
        self._update_counts()

    def _update_counts(self):
        n = len(self.contacts)
        self.l_count.configure(text=f"{n} kişi  •  {len(self.checked)} seçili" if n else "Excel listesi açın")
        self.l_today.configure(text=f"Bugün gönderilen: {self.store.today_count()} / {self._daily_limit()}")

    def _daily_limit(self):
        return self.s.daily_limit

    def selected_contact(self) -> Contact | None:
        sel = self.tree.selection()
        return self.by_row.get(sel[0]) if sel else None

    # ------------------------------------------------------------------ mesaj / dosya

    def _mode_changed(self):
        file_mode = self.v_mode.get() == "Mesaj + dosya"
        state = "normal" if file_mode else "disabled"
        for w in (self.cb_caption, self.b_common_file, self.b_clear_file):
            w.configure(state=state)
        self.update_preview()

    def pick_common_file(self):
        p = filedialog.askopenfilename(title="Herkese gidecek dosya / resim")
        if p:
            self.s.common_file = p
            self._show_common_file()
            self.update_preview()

    def clear_common_file(self):
        self.s.common_file = ""
        self._show_common_file()
        self.update_preview()

    def _show_common_file(self):
        name = Path(self.s.common_file).name if self.s.common_file else "Ortak dosya yok"
        self.l_common_file.configure(text=tk_safe(name if len(name) < 34 else name[:31] + "…"))

    def collect_settings(self) -> Settings:
        s = self.s
        s.common_message = fix_text(self.t_msg.get("1.0", "end")).strip()
        s.send_common = bool(self.v_send_common.get())
        s.mode = "file" if self.v_mode.get() == "Mesaj + dosya" else "text"
        s.caption = bool(self.v_caption.get())
        s.method = "web" if self.v_method.get() == "WhatsApp Web" else "desktop"
        return s

    def update_preview(self):
        s = self.collect_settings()
        c = self.selected_contact()
        self._img = None
        if c is None:
            self.l_to.configure(text="Kişi seçilmedi")
            self.pv_img.configure(image=self._blank, text="")
            self.pv_bubble.configure(text=tk_safe(s.common_message) or "(mesaj yok)")
            self.pv_note.configure(text="")
            return
        self.l_to.configure(text=tk_safe(f"Kime: {c.name or '-'}\n+{c.phone}" if c.valid else
                                         f"Kime: {c.name}\n{c.raw_phone} (geçersiz)"))
        text, fpath, note = plan_for(c, s)
        # dosya
        if fpath:
            p = Path(fpath)
            if p.suffix.lower() in IMAGE_EXT:
                try:
                    im = Image.open(p)
                    im.thumbnail((240, 220))
                    self._img = ctk.CTkImage(light_image=im, size=im.size)
                    self.pv_img.configure(image=self._img, text="")
                except Exception:
                    self.pv_img.configure(image=self._blank, text="Resim açılamadı:\n" + tk_safe(p.name))
            else:
                self.pv_img.configure(image=self._blank, text="▤  " + tk_safe(p.name), font=font(12, True),
                                      text_color=TEXT, fg_color="white", corner_radius=8)
        else:
            self.pv_img.configure(image=self._blank, text="", fg_color="transparent")
        if self._img is not None:
            self.pv_img.configure(fg_color="transparent")
        # mesaj
        cap = s.caption and fpath and text
        self.pv_bubble.configure(text=tk_safe(text) if text else "(mesaj yok)")
        info = []
        if note:
            info.append("⚠ " + note)
        if cap:
            info.append("Mesaj, dosyanın altına açıklama olarak eklenecek.")
        if c.valid and self.store.is_sent(c.phone):
            info.append("Bu kişiye daha önce gönderildi.")
        self.pv_note.configure(text=tk_safe("\n".join(info)))

    # ------------------------------------------------------------------ gönderim

    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def _method_changed(self):
        web = self.v_method.get() == "WhatsApp Web"
        if web:
            self.l_login.pack(side="right", before=self.seg_method)
            self.set_login("on" if (self.wa is not None and self.wa.alive()) else "off")
        else:
            self.l_login.pack_forget()
        self.collect_settings()

    def _get_sender(self):
        if self.s.method == "web":
            return self._get_wa()
        from desktop import WhatsAppDesktop
        self.desk = WhatsAppDesktop(self.ui.log, self.s.open_wait)
        return self.desk

    def _get_wa(self):
        if self.wa is None:
            from sender import WhatsAppWeb  # selenium yüklemesi uzun sürer; ilk kullanımda
            self.wa = WhatsAppWeb(self.ui.log)
        return self.wa

    def _run_bg(self, target):
        def wrapper():
            try:
                target()
            except Exception as e:
                self.ui.log(f"❌ {e}")
                self.ui.log(traceback.format_exc(limit=3))
            finally:
                self.q.put(("done", None))
        self.stop.clear()
        self.b_send.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.worker = threading.Thread(target=wrapper, daemon=True)
        self.worker.start()

    def connect_whatsapp(self):
        if self.busy():
            return
        if self.v_method.get() != "WhatsApp Web":
            try:
                os.startfile("whatsapp:")
            except Exception:
                messagebox.showwarning(TITLE, "WhatsApp masaüstü uygulaması bulunamadı.\n"
                                              "Microsoft Store'dan kurup oturum açın.")
            return
        if self.wa is not None and self.wa.alive() and self.l_login.cget("text").endswith("bağlı"):
            self.wa.show()
            return

        def job():
            self.ui.login("qr")
            ok = self._get_wa().wait_login(self.stop)
            self.ui.login("on" if ok else "off")
        self.set_progress("Tarayıcı açılıyor… QR kodu telefonla okutun.", None)
        self._run_bg(job)

    def start(self):
        if self.busy():
            return
        s = self.collect_settings()
        self.store.save_settings(s)
        chosen = [c for c in self.contacts if str(c.row) in self.checked]
        if not chosen:
            messagebox.showwarning(TITLE, "Gönderilecek kişi seçilmedi.")
            return
        if s.mode == "file" and s.common_file and not Path(s.common_file).is_file():
            messagebox.showwarning(TITLE, f"Ortak dosya bulunamadı:\n{s.common_file}")
            return
        plans = [plan_for(c, s) for c in chosen]
        problems = sum(1 for _t, _f, n in plans if n)
        n_file = sum(1 for _t, f, n in plans if f and not n)
        n_personal = sum(1 for c in chosen if c.personal_msg and c.message)
        msg = (f"{len(chosen)} kişiye gönderilecek.\n\n"
               f"•  Kişiye özel mesaj: {n_personal}\n"
               f"•  Ortak mesaj: {len(chosen) - n_personal}\n"
               f"•  Dosyalı: {n_file}\n")
        if problems:
            msg += f"\n⚠  {problems} kişide sorun var (dosya bulunamadı / içerik yok), bunlar atlanacak.\n"
        msg += f"\nYöntem: {'WhatsApp Web' if s.method == 'web' else 'WhatsApp Masaüstü'}\n"
        msg += f"Bugün gönderilen: {self.store.today_count()} / {s.daily_limit}\n\n"
        if s.method == "web":
            msg += "Gönderim sırasında açılan tarayıcı penceresine dokunmayın.\n\nBaşlasın mı?"
        else:
            msg += ("WhatsApp masaüstü uygulaması açık ve oturumu açık olmalı.\n"
                    "Gönderim sırasında KLAVYE ve FAREYE DOKUNMAYIN. Durdurmak için köşedeki\n"
                    "küçük paneldeki 'Durdur' düğmesini kullanın.\n\nBaşlasın mı?")
        if not messagebox.askyesno(TITLE, msg):
            return
        from sender import run_campaign
        self.pb.set(0)
        sender = self._get_sender()
        self._run_bg(lambda: run_campaign(s, chosen, self.store, sender, self.stop, self.ui))
        self.show_panel()

    def stop_now(self):
        self.stop.set()
        self.set_progress("Durduruluyor…", None)

    def set_progress(self, text, frac):
        self.l_progress.configure(text=tk_safe(text) or "Hazır")
        if frac is not None:
            self.pb.set(max(0.0, min(1.0, frac)))
        if self.panel is not None and self.panel.winfo_exists():
            self.panel.update_progress(tk_safe(text), frac)

    def set_countdown(self, text):
        self.l_countdown.configure(text=text)
        if self.panel is not None and self.panel.winfo_exists():
            self.panel.l_count.configure(text=text)

    def show_summary(self, st: dict):
        self.close_panel()
        if not (st.get("ok") or st.get("error") or st.get("skip") or st.get("stopped")):
            return  # hiç gönderim denenmedi (ör. WhatsApp açılamadı); ayrıntı Günlük'te
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass
        head = "Gönderim durduruldu." if st.get("stopped") else "Gönderim tamamlandı."
        text = (f"{head}\n\n"
                f"✓  Gönderildi: {st.get('ok', 0)}\n"
                f"✕  Hata: {st.get('error', 0)}\n"
                f"–  Atlandı: {st.get('skip', 0)}\n"
                f"     Toplam seçili: {st.get('total', 0)}")
        rp = report_path(self.s.excel_path) if self.s.excel_path else None
        if rp and rp.exists() and hasattr(os, "startfile"):
            if messagebox.askyesno(TITLE, text + "\n\nRapor dosyası açılsın mı?"):
                os.startfile(rp)
        else:
            messagebox.showinfo(TITLE, text)

    def show_panel(self):
        if self.panel is not None and self.panel.winfo_exists():
            self.panel.destroy()
        self.panel = MiniPanel(self)
        self.after(400, self.iconify)

    def close_panel(self):
        if self.panel is not None and self.panel.winfo_exists():
            self.panel.destroy()
        self.panel = None
        self.deiconify()
        self.lift()

    def set_login(self, state):
        if state not in ("off", "qr", "on"):
            return
        look = {"off": ("●  WhatsApp bağlı değil", "#FFD6D6"),
                "qr": ("●  QR kodu okutun", "#FFE3B3"),
                "on": ("●  WhatsApp bağlı", "#C9F7D8")}[state]
        self.l_login.configure(text=look[0], text_color=look[1])

    def set_status(self, row, kind, text):
        iid = str(row)
        if not self.tree.exists(iid):
            return
        self.tree.set(iid, "status", tk_safe(text))
        idx = self.tree.index(iid)
        tags = [t for t in (kind if kind in ("ok", "error", "skip", "sending") else "",
                            "odd" if idx % 2 else "") if t]
        self.tree.item(iid, tags=tags)
        if kind == "sending":
            self.tree.see(iid)
        if kind == "ok":
            self.checked.discard(iid)
            self.tree.set(iid, "sec", CHECK_OFF)
            self._update_counts()

    # ------------------------------------------------------------------ pencereler

    def open_report(self):
        rp = report_path(self.s.excel_path) if self.s.excel_path else None
        if not rp or not rp.exists():
            messagebox.showinfo(TITLE, "Henüz rapor yok.")
            return
        if hasattr(os, "startfile"):
            os.startfile(rp)
        else:
            messagebox.showinfo(TITLE, str(rp))

    def open_log(self):
        if self.log_box is not None and self.log_box.winfo_exists():
            self.log_box.lift()
            return
        top = ctk.CTkToplevel(self)
        top.title("Günlük")
        top.after(300, lambda: set_icon(top))
        top.geometry("640x420")
        top.configure(fg_color=BG)
        box = ctk.CTkTextbox(top, font=ctk.CTkFont(family="Consolas", size=12), wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.insert("1.0", "\n".join(reversed(self.logs)))
        box.configure(state="disabled")
        self.log_box = top
        self.log_text = box
        top.after(200, top.lift)

    def append_log(self, msg: str):
        line = f"{datetime.now():%H:%M:%S}  {tk_safe(msg)}"
        self.logs.append(line)
        self.logs = self.logs[-1000:]
        if self.log_box is not None and self.log_box.winfo_exists():
            self.log_text.configure(state="normal")
            self.log_text.insert("1.0", line + "\n")
            self.log_text.configure(state="disabled")

    def open_settings(self):
        SettingsWindow(self)

    # ------------------------------------------------------------------ döngü

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.append_log(val)
                    self._update_counts()
                    if not self.busy() or val.startswith(("■", "⛔", "⏹", "❌")):
                        self.set_progress(val.lstrip("■⛔⏹❌✅ "), None)
                elif kind == "progress":
                    self.set_progress(*val)
                elif kind == "countdown":
                    self.set_countdown(val)
                elif kind == "status":
                    self.set_status(*val)
                elif kind == "login":
                    self.set_login(val)
                elif kind == "hint":
                    if self.panel is not None and self.panel.winfo_exists():
                        self.panel.set_hint(*val)
                elif kind == "summary":
                    self.after(300, lambda st=val: self.show_summary(st))
                elif kind == "done":
                    self.b_send.configure(state="normal")
                    self.b_stop.configure(state="disabled")
                    self.set_countdown("")
                    self._update_counts()
                    if self.panel is not None:
                        self.close_panel()
        except queue.Empty:
            pass
        self.after(150, self.poll)

    def on_close(self):
        if self.busy() and not messagebox.askyesno(TITLE, "Gönderim sürüyor. Durdurup çıkılsın mı?"):
            return
        self.stop.set()
        try:
            self.store.save_settings(self.collect_settings())
        except Exception:
            pass
        if self.wa:
            self.wa.quit()
        self.destroy()


# =====================================================================================

class MiniPanel(ctk.CTkToplevel):
    """Gönderim sırasında ekranın köşesinde her zaman üstte duran küçük durum paneli."""

    def __init__(self, app: App):
        super().__init__(app)
        self.app = app
        self.title("WA Toplu Gönderim")
        self.configure(fg_color=CARD)
        self.resizable(False, False)
        w = int(380 * app.k)
        x = self.winfo_screenwidth() - w - 24
        self.geometry(f"380x196+{x}+70")
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self.show_main)

        top = ctk.CTkFrame(self, fg_color=GREEN, corner_radius=0, height=34)
        top.pack(fill="x")
        top.pack_propagate(False)
        method = "WhatsApp Web" if app.s.method == "web" else "WhatsApp Masaüstü"
        ctk.CTkLabel(top, text=f"Gönderiliyor  •  {method}", font=font(12, True),
                     text_color="white").pack(side="left", padx=12)
        body = ctk.CTkFrame(self, fg_color=CARD)
        body.pack(fill="both", expand=True, padx=14, pady=8)
        self.l_prog = ctk.CTkLabel(body, text="Hazırlanıyor…", font=font(13, True), text_color=TEXT, anchor="w")
        self.l_prog.pack(fill="x")
        self.l_count = ctk.CTkLabel(body, text="", font=font(12), text_color=GREEN, anchor="w")
        self.l_count.pack(fill="x")
        self.pb = ctk.CTkProgressBar(body, height=8, progress_color=GREEN, fg_color="#E4E7EB")
        self.pb.set(0)
        self.pb.pack(fill="x", pady=(4, 8))
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkButton(row, text="Durdur", width=110, height=32, font=font(13, True), fg_color=RED,
                      hover_color=RED_DARK, command=app.stop_now).pack(side="right")
        ctk.CTkButton(row, text="Ana pencere", width=110, height=32, font=font(12), fg_color="transparent",
                      border_width=1, border_color=BORDER, text_color=TEXT, hover_color="#F3F4F6",
                      command=self.show_main).pack(side="right", padx=8)
        self.l_hint = ctk.CTkLabel(body, text="Hazırlanıyor…", font=font(11, True), text_color=MUTED,
                                   anchor="w", corner_radius=6, fg_color="#F3F4F6")
        self.l_hint.pack(fill="x", pady=(8, 0), ipady=3)
        if app.s.method == "web":
            ctk.CTkButton(row, text="Tarayıcı", width=74, height=32, font=font(12), fg_color="transparent",
                          border_width=1, border_color=BORDER, text_color=TEXT, hover_color="#F3F4F6",
                          command=lambda: app.wa and app.wa.show()).pack(side="right")
        self.after(300, lambda: set_icon(self))

    def set_hint(self, text, level):
        colors = {"ok": ("#118C4F", "#E7F7EE"), "warn": (ORANGE, "#FFF4E5"),
                  "busy": ("#B42318", "#FDECEC"), "info": (MUTED, "#F3F4F6")}
        fg, bg = colors.get(level, colors["info"])
        self.l_hint.configure(text=("  " + text) if text else "", text_color=fg, fg_color=bg)

    def update_progress(self, text, frac):
        if text:
            self.l_prog.configure(text=text)
        if frac is not None:
            self.pb.set(max(0.0, min(1.0, frac)))

    def show_main(self):
        self.app.deiconify()
        self.app.lift()


# =====================================================================================

class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, app: App):
        super().__init__(app)
        self.app = app
        s = app.collect_settings()
        self.title("Ayarlar")
        self.geometry("580x620+120+80")
        self.after(300, lambda: set_icon(self))
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)

        self.v = {k: tk.StringVar(value=str(getattr(s, k))) for k in (
            "min_delay", "max_delay", "break_every", "break_min", "break_max", "daily_limit",
            "hour_start", "hour_end", "folder", "country_code")}
        self.v_hours = tk.BooleanVar(value=s.use_hours)
        self.v_hide = tk.BooleanVar(value=s.hide_browser)
        self.v_wait = tk.StringVar(value=str(s.open_wait).rstrip("0").rstrip("."))

        wrap = ctk.CTkScrollableFrame(self, fg_color=BG)
        wrap.pack(fill="both", expand=True, padx=8, pady=8)

        def section(title, sub=""):
            card = app._card(wrap)
            card.pack(fill="x", padx=6, pady=6)
            ctk.CTkLabel(card, text=title, font=font(14, True), text_color=TEXT).grid(
                row=0, column=0, columnspan=4, sticky="w", padx=14, pady=(12, 0))
            if sub:
                ctk.CTkLabel(card, text=sub, font=font(11), text_color=MUTED, justify="left").grid(
                    row=1, column=0, columnspan=4, sticky="w", padx=14)
            return card

        def num(card, row, col, label, key, unit):
            ctk.CTkLabel(card, text=label, font=font(12), text_color=TEXT).grid(
                row=row, column=col, sticky="w", padx=(14, 6), pady=6)
            f = ctk.CTkFrame(card, fg_color="transparent")
            f.grid(row=row, column=col + 1, sticky="w", padx=(0, 10))
            ctk.CTkEntry(f, textvariable=self.v[key], width=64, justify="center").pack(side="left")
            ctk.CTkLabel(f, text=unit, font=font(11), text_color=MUTED).pack(side="left", padx=6)

        c1 = section("Spam koruması", "Mesajlar arası rastgele bekler, belli aralıklarla mola verir.")
        pf = ctk.CTkFrame(c1, fg_color="transparent")
        pf.grid(row=7, column=0, columnspan=4, sticky="w", padx=14, pady=(2, 12))
        ctk.CTkLabel(pf, text="Hazır ayar:", font=font(12), text_color=MUTED).pack(side="left", padx=(0, 8))
        for label, a, b, every in (("Güvenli", 45, 120, 20), ("Normal", 20, 45, 25), ("Hızlı", 10, 20, 30)):
            ctk.CTkButton(pf, text=f"{label} ({a}–{b} sn)", width=120, height=28, font=font(11),
                          fg_color=GREEN_LIGHT, text_color=GREEN, hover_color="#D3EEE8",
                          command=lambda a=a, b=b, e=every: self.preset(a, b, e)).pack(side="left", padx=3)
        num(c1, 2, 0, "Mesaj arası en az", "min_delay", "sn")
        num(c1, 2, 2, "en çok", "max_delay", "sn")
        num(c1, 3, 0, "Her kaç mesajda mola", "break_every", "mesaj")
        num(c1, 4, 0, "Mola en az", "break_min", "dk")
        num(c1, 4, 2, "en çok", "break_max", "dk")
        num(c1, 5, 0, "Günlük en fazla", "daily_limit", "mesaj")
        ctk.CTkLabel(c1, text="").grid(row=6, column=0, pady=2)

        c2 = section("Gönderim saatleri", "Bu saatler dışında bekler, saati gelince kendisi devam eder.")
        ctk.CTkCheckBox(c2, text="Sadece bu saatlerde gönder", variable=self.v_hours, font=font(12),
                        text_color=TEXT).grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=6)
        hf = ctk.CTkFrame(c2, fg_color="transparent")
        hf.grid(row=3, column=0, columnspan=4, sticky="w", padx=14, pady=(0, 12))
        ctk.CTkEntry(hf, textvariable=self.v["hour_start"], width=70, justify="center").pack(side="left")
        ctk.CTkLabel(hf, text="  –  ", font=font(12)).pack(side="left")
        ctk.CTkEntry(hf, textvariable=self.v["hour_end"], width=70, justify="center").pack(side="left")

        c3 = section("Dosya klasörü", "Excel'de sadece dosya adı yazıyorsa (ör. ahmet.pdf) dosya burada\n"
                                      "ve Excel'in klasöründe aranır. Tam yol yazıyorsa gerek yok.")
        ff = ctk.CTkFrame(c3, fg_color="transparent")
        ff.grid(row=2, column=0, columnspan=4, sticky="we", padx=14, pady=(6, 12))
        ctk.CTkEntry(ff, textvariable=self.v["folder"], width=380).pack(side="left")
        ctk.CTkButton(ff, text="Seç…", width=70, command=self.pick_folder).pack(side="left", padx=8)

        c6 = section("Gönderim yöntemi")
        ctk.CTkCheckBox(c6, text="WhatsApp Web: tarayıcıyı gizle (arka planda çalışsın)", variable=self.v_hide,
                        font=font(12), text_color=TEXT).grid(row=2, column=0, columnspan=4, sticky="w",
                                                             padx=14, pady=(8, 4))
        wf = ctk.CTkFrame(c6, fg_color="transparent")
        wf.grid(row=3, column=0, columnspan=4, sticky="w", padx=14, pady=(4, 12))
        ctk.CTkLabel(wf, text="WhatsApp Masaüstü: sohbetin açılmasını bekle", font=font(12),
                     text_color=TEXT).pack(side="left")
        ctk.CTkEntry(wf, textvariable=self.v_wait, width=56, justify="center").pack(side="left", padx=8)
        ctk.CTkLabel(wf, text="sn  (yavaş bilgisayarda artırın)", font=font(11), text_color=MUTED).pack(side="left")

        c5 = section("Telefon numaraları", "Başında ülke kodu olmayan numaralara eklenir (Türkiye: 90).")
        num(c5, 2, 0, "Ülke kodu", "country_code", "")
        ctk.CTkLabel(c5, text="").grid(row=3, column=0, pady=2)

        c4 = section("WhatsApp ve kayıtlar")
        bf = ctk.CTkFrame(c4, fg_color="transparent")
        bf.grid(row=2, column=0, columnspan=4, sticky="w", padx=14, pady=(8, 14))
        ctk.CTkButton(bf, text="WhatsApp'a bağlan (QR)", width=190, fg_color=GREEN, hover_color=GREEN_DARK,
                      command=lambda: (self.save(close=False), app.connect_whatsapp())).pack(side="left")
        ctk.CTkButton(bf, text="Gönderildi kayıtlarını sıfırla", width=210, fg_color="transparent",
                      border_width=1, border_color=BORDER, text_color=TEXT, hover_color="#F3F4F6",
                      command=self.reset).pack(side="left", padx=10)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkLabel(bottom, text=f"WA Toplu Gönderim  •  sürüm {APP_VERSION}", font=font(11),
                     text_color=MUTED).pack(side="left")
        ctk.CTkButton(bottom, text="Kaydet", width=140, height=38, font=font(13, True), fg_color=GREEN,
                      hover_color=GREEN_DARK, command=self.save).pack(side="right")
        ctk.CTkButton(bottom, text="Vazgeç", width=100, height=38, fg_color="transparent", border_width=1,
                      border_color=BORDER, text_color=TEXT, hover_color="#F3F4F6",
                      command=self.destroy).pack(side="right", padx=8)
        self.after(150, self.lift)
        self.after(250, self.focus_force)

    def preset(self, a, b, every):
        self.v["min_delay"].set(str(a))
        self.v["max_delay"].set(str(b))
        self.v["break_every"].set(str(every))

    def pick_folder(self):
        p = filedialog.askdirectory(title="Dosyaların bulunduğu klasör", parent=self)
        if p:
            self.v["folder"].set(p)

    def reset(self):
        if messagebox.askyesno(TITLE, "\"Gönderildi\" kayıtları silinsin mi?\n"
                                      "Listedeki herkes yeniden seçilebilir hale gelir.", parent=self):
            self.app.store.reset_campaign()
            if self.app.s.excel_path and Path(self.app.s.excel_path).exists():
                self.app.load_excel(self.app.s.excel_path, show_warnings=False)

    def save(self, close: bool = True):
        s = self.app.s
        hm = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
        try:
            vals = {k: int(self.v[k].get()) for k in (
                "min_delay", "max_delay", "break_every", "break_min", "break_max", "daily_limit")}
        except ValueError:
            messagebox.showwarning(TITLE, "Sayı alanlarına sadece rakam yazın.", parent=self)
            return
        if vals["min_delay"] < 10:
            messagebox.showwarning(TITLE, "Mesaj arası en az 10 saniye olmalı.", parent=self)
            return
        if self.v_hours.get() and not (hm.match(self.v["hour_start"].get().strip())
                                       and hm.match(self.v["hour_end"].get().strip())):
            messagebox.showwarning(TITLE, "Saatleri 09:00 biçiminde yazın.", parent=self)
            return
        s.min_delay, s.max_delay = sorted((vals["min_delay"], vals["max_delay"]))
        s.break_min, s.break_max = sorted((max(1, vals["break_min"]), max(1, vals["break_max"])))
        s.break_every = max(0, vals["break_every"])
        s.daily_limit = max(1, vals["daily_limit"])
        s.use_hours = bool(self.v_hours.get())
        s.hour_start = self.v["hour_start"].get().strip()
        s.hour_end = self.v["hour_end"].get().strip()
        s.folder = self.v["folder"].get().strip()
        s.hide_browser = bool(self.v_hide.get())
        try:
            s.open_wait = min(20.0, max(1.5, float(self.v_wait.get().replace(",", "."))))
        except ValueError:
            pass
        cc = re.sub(r"\D", "", self.v["country_code"].get()) or "90"
        cc_changed = cc != s.country_code
        s.country_code = cc
        self.app.store.save_settings(self.app.collect_settings())
        if cc_changed and s.excel_path and Path(s.excel_path).exists():
            self.app.load_excel(s.excel_path, show_warnings=False)
        self.app._update_counts()
        self.app.update_preview()
        if close:
            self.destroy()


# =====================================================================================
# Derleme kontrolleri (GitHub'da exe derlendikten sonra çalışır)

def selftest(args: list[str]) -> int:
    out = Path(args[1]) if len(args) > 1 else Path("selftest.txt")
    try:
        import selenium.webdriver  # noqa: F401
        import sender  # noqa: F401
        contacts, _w = load_contacts(args[0])
        assert len(contacts) == 4, f"4 kişi bekleniyordu, {len(contacts)} bulundu"
        assert contacts[0].phone == "905321234567" and contacts[0].personal_msg and contacts[0].personal_file
        assert contacts[1].phone == "905339876543" and not contacts[1].personal_msg
        assert contacts[2].phone == "905441112233" and contacts[2].personal_file and not contacts[2].personal_msg
        text, _f, _n = plan_for(contacts[1], Settings(common_message="Selam {ilkad}", mode="text"))
        assert text == "Selam Ayşe", text
        # Masaüstü modu: pano ve pencere fonksiyonları gerçekten çalışıyor mu?
        import desktop
        desktop.set_clipboard_text("Merhaba 😀\nikinci satır")
        got = desktop.get_clipboard_text()
        assert got == "Merhaba 😀\r\nikinci satır", repr(got)
        desktop.set_clipboard_files([args[0]])
        files = desktop.get_clipboard_files()
        assert files == [str(Path(args[0]).resolve())], files
        idle = desktop.idle_seconds()
        assert idle >= 0, idle
        wins = desktop.list_windows()
        desktop.find_whatsapp_window()
        out.write_text("OK\n" + "\n".join(str(c) for c in contacts) +
                       f"\npano: {got!r}\ndosya: {files}\npencere sayısı: {len(wins)}", encoding="utf-8")
        return 0
    except Exception:
        out.write_text("HATA\n" + traceback.format_exc(), encoding="utf-8")
        return 1


def screenshot(args: list[str]) -> int:
    """Arayüzün ekran görüntüsünü alır (görsel kontrol için)."""
    from PIL import ImageGrab
    out_dir, excel = Path(args[0]), args[1]
    out_dir.mkdir(parents=True, exist_ok=True)
    app = App()
    app.t_msg.delete("1.0", "end")
    app.t_msg.insert("1.0", "{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı! Detaylar için bize yazabilirsiniz.")
    app.load_excel(excel, show_warnings=False)
    items = app.tree.get_children()
    if len(items) > 2:
        app.tree.selection_set(items[2])
    app.set_status(app.contacts[0].row, "ok", "Gönderildi (mesaj + dosya)")
    app.set_status(app.contacts[1].row, "sending", "Gönderiliyor…")
    app.set_progress("2 / 4  •  Ayşe Demir", 0.4)
    app.l_countdown.configure(text="Sonraki mesaj: 1:12")
    app.set_login("on")

    def shot(name):
        app.update()
        ImageGrab.grab().save(out_dir / name)

    def step2():
        shot("1_ana_ekran.png")
        app.open_settings()
        app.after(1500, step3)

    def step3():
        shot("2_ayarlar.png")
        for w in app.winfo_children():
            if isinstance(w, SettingsWindow):
                w.destroy()
        app.show_panel()
        app.set_progress("3 / 4  •  Mehmet Kaya", 0.6)
        app.set_countdown("Sonraki mesaj: 0:48")
        app.panel.set_hint("Arada bilgisayarı kullanabilirsiniz", "ok")
        app.after(2000, step4)

    def step4():
        shot("3_gonderim_paneli.png")
        app.destroy()

    app.after(2500, step2)
    app.mainloop()
    return 0


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2:]))
    if len(sys.argv) >= 4 and sys.argv[1] == "--screenshot":
        sys.exit(screenshot(sys.argv[2:]))
    App().mainloop()


if __name__ == "__main__":
    main()
