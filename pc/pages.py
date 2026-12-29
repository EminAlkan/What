"""
WA Toplu Gönderim - ekranlar: Yeni Gönderim, Canlı Gönderim, Kampanyalar, Şablonlar, Ayarlar,
gönderim sırasında köşe paneli.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

import customtkinter as ctk
from PIL import Image

from core import (Contact, app_dir, estimate_seconds, fmt_duration, ok_for, plan_for, report_path,
                  resource_path, sent_key, subject_for, unprotect, protect)
from ui_theme import (C, F, Card, Chip, Ring, StatTile, cur, danger_button, ghost_button, pill_button,
                      primary_button, section_title, tree_tags)

TITLE = "WA Toplu Gönderim"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
CHECK_ON, CHECK_OFF = "☑", "☐"
PRESETS = {"Güvenli": (45, 120, 20), "Normal": (20, 45, 25), "Hızlı": (10, 20, 30)}


def tk_safe(s: str) -> str:
    return "".join(ch for ch in (s or "") if ord(ch) < 0x10000)


def fix_text(s: str) -> str:
    try:
        return s.encode("utf-16", "surrogatepass").decode("utf-16")
    except Exception:
        return s


def short(s: str, n: int) -> str:
    s = (s or "").replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


def blank_image():
    return ctk.CTkImage(light_image=Image.new("RGBA", (1, 1), (0, 0, 0, 0)), size=(1, 1))


def page_header(master, title: str, sub: str = ""):
    h = ctk.CTkFrame(master, fg_color="transparent")
    h.pack(fill="x", padx=28, pady=(24, 14))
    left = ctk.CTkFrame(h, fg_color="transparent")
    left.pack(side="left")
    t = ctk.CTkLabel(left, text=title, font=F(24, True), text_color=C["text"])
    t.pack(anchor="w")
    st = ctk.CTkLabel(left, text=sub, font=F(13), text_color=C["muted"])
    st.pack(anchor="w")
    right = ctk.CTkFrame(h, fg_color="transparent", width=1, height=1)
    right.pack(side="right")
    return t, st, right


def make_tree(master, cols, heights=8):
    frame = ctk.CTkFrame(master, fg_color="transparent")
    tree = ttk.Treeview(frame, columns=[c[0] for c in cols], show="headings", style="WA.Treeview",
                        selectmode="browse", height=heights)
    for key, title, w, anchor, stretch in cols:
        tree.heading(key, text=title, anchor=anchor)
        tree.column(key, width=w, minwidth=40, anchor=anchor, stretch=stretch)
    sb = ctk.CTkScrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tree


# =====================================================================================
# YENİ GÖNDERİM

class SendPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.preview_index = 0
        self.table_open = False
        self._img = None
        self._blank = blank_image()
        s = app.s

        _t, _s, right = page_header(self, "Yeni Gönderim", "Excel listesini seçin, mesajı yazın ve başlatın.")
        chrow = ctk.CTkFrame(right, fg_color="transparent")
        chrow.pack(anchor="e")
        ctk.CTkLabel(chrow, text="Kanal", font=F(12, True), text_color=C["muted"]).pack(side="left", padx=(0, 8))
        self.v_channel = tk.StringVar(value="E-posta" if s.channel == "email" else "WhatsApp")
        ctk.CTkSegmentedButton(chrow, values=["WhatsApp", "E-posta"], variable=self.v_channel, font=F(13, True),
                               height=34, selected_color=C["accent"], selected_hover_color=C["accent_hover"],
                               command=lambda v: self.channel_changed()).pack(side="left")
        self.l_drop_hint = ctk.CTkLabel(right, text="İpucu: Excel'i pencereye sürükleyip bırakabilirsiniz",
                                        font=F(11), text_color=C["muted"])
        self.l_drop_hint.pack(anchor="e", pady=(4, 0))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=0, minsize=340)
        body.rowconfigure(0, weight=1)

        left = ctk.CTkScrollableFrame(body, fg_color="transparent", scrollbar_button_color=C["border"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        self.left = left
        right_wrap = ctk.CTkFrame(body, fg_color="transparent", width=340)
        right_wrap.grid(row=0, column=1, sticky="nsew")
        right_wrap.rowconfigure(0, weight=1)
        right_wrap.columnconfigure(0, weight=1)
        right_col = ctk.CTkScrollableFrame(right_wrap, fg_color="transparent", width=316,
                                           scrollbar_button_color=C["bg"], scrollbar_button_hover_color=C["border"])
        right_col.grid(row=0, column=0, sticky="nsew")
        self.start_box = Card(right_wrap)
        self.start_box.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        # ---------------------------------------------------------------- 1. Liste
        c1 = Card(left)
        c1.pack(fill="x", pady=(0, 14), padx=(8, 4))
        section_title(c1, "1", "Kişi listesi").pack(fill="x", padx=20, pady=(18, 12))

        self.empty = ctk.CTkFrame(c1, fg_color=C["card2"], corner_radius=12, border_width=2,
                                  border_color=C["border"])
        ctk.CTkLabel(self.empty, text="⇪", font=F(34), text_color=C["accent"]).pack(pady=(22, 0))
        ctk.CTkLabel(self.empty, text="Excel dosyasını buraya sürükleyip bırakın", font=F(15, True),
                     text_color=C["text"]).pack()
        ctk.CTkLabel(self.empty, text="Sütunlar: Adı Soyadı • Telefon • Özel Mesaj • Özel Resim",
                     font=F(12), text_color=C["muted"], wraplength=360).pack(pady=(2, 12), padx=12)
        primary_button(self.empty, "Dosya seç", app.pick_excel, width=150).pack()
        self.recent_box = ctk.CTkFrame(self.empty, fg_color="transparent", height=1)
        self.recent_box.pack(pady=(10, 18))

        self.loaded = ctk.CTkFrame(c1, fg_color="transparent")
        top = ctk.CTkFrame(self.loaded, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="▦", width=46, height=46, corner_radius=12, fg_color=C["accent_soft"],
                     text_color=C["accent_text"], font=F(20, True)).pack(side="left")
        info = ctk.CTkFrame(top, fg_color="transparent")
        info.pack(side="left", padx=12, fill="x", expand=True)
        self.l_file = ctk.CTkLabel(info, text="", font=F(15, True), text_color=C["text"], anchor="w")
        self.l_file.pack(anchor="w")
        self.l_path = ctk.CTkLabel(info, text="", font=F(12), text_color=C["muted"], anchor="w")
        self.l_path.pack(anchor="w")
        ghost_button(top, "Değiştir", app.pick_excel, width=90, height=34).pack(side="right")
        chips = ctk.CTkFrame(self.loaded, fg_color="transparent")
        chips.pack(fill="x", pady=(12, 0))
        self.ch_total = Chip(chips, "0 kişi")
        self.ch_sel = Chip(chips, "0 seçili", "accent")
        self.ch_total.pack_forget()
        self.ch_pm = Chip(chips, "0 özel mesaj", "info")
        self.ch_pf = Chip(chips, "0 özel dosya", "info")
        self.ch_bad = Chip(chips, "0 geçersiz", "danger")
        self.ch_sent = Chip(chips, "0 gönderildi")
        for ch in (self.ch_sel, self.ch_pm, self.ch_pf, self.ch_bad, self.ch_sent):
            ch.pack(side="left", padx=(0, 6))
        self.b_table = ctk.CTkButton(self.loaded, text="▾  Kişileri gör ve seç", height=34, corner_radius=10,
                                     font=F(13), fg_color=C["card2"], hover_color=C["border"],
                                     text_color=C["text"], command=self.toggle_table)
        self.b_table.pack(fill="x", pady=(12, 0))

        # tablo (gerektiğinde açılır)
        self.table = ctk.CTkFrame(self.loaded, fg_color="transparent")
        tb = ctk.CTkFrame(self.table, fg_color="transparent")
        tb.pack(fill="x", pady=(14, 6))
        self.v_all = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(tb, text="Tümünü seç", variable=self.v_all, font=F(13, True), text_color=C["text"],
                        checkbox_width=20, checkbox_height=20, fg_color=C["accent"], hover_color=C["accent_hover"],
                        command=self.toggle_all).pack(side="left")
        self.e_search = ctk.CTkEntry(tb, placeholder_text="Ara: isim veya numara", width=200,
                                     height=32, corner_radius=8, fg_color=C["card2"], border_color=C["border"],
                                     text_color=C["text"])
        self.e_search.pack(side="right")
        self.e_search.bind("<KeyRelease>", lambda e: self.fill_table())
        tf, self.tree = make_tree(self.table, (
            ("sec", "", 34, "center", False), ("ad", "Adı Soyadı", 170, "w", True),
            ("tel", "Numara", 130, "w", False), ("msg", "Mesaj", 80, "center", False),
            ("file", "Dosya", 80, "center", False), ("note", "Not", 150, "w", True)), heights=9)
        tf.pack(fill="x")
        self.tree.bind("<Button-1>", self._tree_click)
        self.tree.bind("<<TreeviewSelect>>", self._tree_select)
        ctk.CTkLabel(self.table, text="☐ ile seçin • satıra tıklayınca önizlemede görünür",
                     font=F(11), text_color=C["muted"]).pack(anchor="w", pady=(6, 0))

        # ---------------------------------------------------------------- 2. Mesaj
        c2 = Card(left)
        c2.pack(fill="x", pady=(0, 14), padx=(8, 4))
        head2 = ctk.CTkFrame(c2, fg_color="transparent")
        head2.pack(fill="x", padx=20, pady=(18, 10))
        section_title(head2, "2", "Mesaj").pack(side="left")
        self.v_tpl = tk.StringVar(value="Şablon seç…")
        self.om_tpl = ctk.CTkOptionMenu(head2, variable=self.v_tpl, values=["Şablon seç…"], width=170, height=32,
                                        font=F(12), dropdown_font=F(12), fg_color=C["card2"],
                                        button_color=C["card2"], button_hover_color=C["border"],
                                        text_color=C["text"], dropdown_fg_color=C["card"],
                                        dropdown_text_color=C["text"], dropdown_hover_color=C["accent_soft"],
                                        command=self.use_template, dynamic_resizing=False)
        self.om_tpl.pack(side="right")
        ctk.CTkButton(head2, text="☆ Kaydet", width=78, height=32, corner_radius=8, font=F(12),
                      fg_color="transparent", hover_color=C["card2"], text_color=C["accent_text"],
                      command=self.save_template).pack(side="right", padx=(0, 6))

        self.e_subject = ctk.CTkEntry(c2, placeholder_text="E-posta konusu (ör. Sınav sonucunuz, {ad})", height=36,
                                      corner_radius=10, fg_color=C["card2"], border_color=C["border"],
                                      text_color=C["text"], font=F(13))
        if s.email_subject:
            self.e_subject.insert(0, s.email_subject)
        self.e_subject.bind("<KeyRelease>", lambda e: self.refresh_all())
        self.subject_anchor = ctk.CTkFrame(c2, fg_color="transparent", height=1)
        self.subject_anchor.pack(fill="x")
        self.t_msg = ctk.CTkTextbox(c2, height=150, wrap="word", font=F(14), fg_color=C["card2"],
                                    border_width=1, border_color=C["border"], text_color=C["text"],
                                    corner_radius=10)
        self.t_msg.pack(fill="x", padx=20)
        self.t_msg.insert("1.0", s.common_message)
        self.t_msg.bind("<KeyRelease>", lambda e: self._msg_changed())
        tools = ctk.CTkFrame(c2, fg_color="transparent")
        tools.pack(fill="x", padx=20, pady=(8, 4))
        ctk.CTkLabel(tools, text="Ekle:", font=F(12), text_color=C["muted"]).pack(side="left", padx=(0, 6))
        for token in ("{ad}", "{ilkad}", "{Merhaba|Selam}"):
            pill_button(tools, token, lambda t=token: self.insert_token(t), "accent").pack(side="left", padx=(0, 6))

        self.v_common = tk.BooleanVar(value=s.send_common)
        ctk.CTkSwitch(c2, text="Özel mesajı boş olanlara bu mesajı gönder", variable=self.v_common,
                      font=F(13), text_color=C["text"], progress_color=C["accent"],
                      command=self.refresh_all).pack(anchor="w", padx=20, pady=(8, 18))

        # ---------------------------------------------------------------- 3. Dosya
        c3 = Card(left)
        c3.pack(fill="x", pady=(0, 14), padx=(8, 4))
        head3 = ctk.CTkFrame(c3, fg_color="transparent")
        head3.pack(fill="x", padx=20, pady=(18, 10))
        section_title(head3, "3", "Dosya").pack(side="left")
        self.v_files = tk.BooleanVar(value=s.mode == "file")
        ctk.CTkSwitch(head3, text="Dosya gönder", variable=self.v_files, font=F(13, True),
                      text_color=C["text"], progress_color=C["accent"], command=self._files_changed).pack(side="right")
        self.files_body = ctk.CTkFrame(c3, fg_color="transparent")
        fr = ctk.CTkFrame(self.files_body, fg_color="transparent")
        fr.pack(fill="x")
        self.b_file = pill_button(fr, "＋  Ortak dosya ekle", self.pick_common_file, "accent", height=34)
        self.b_file.pack(side="left")
        self.l_cfile = ctk.CTkLabel(fr, text="", font=F(13), text_color=C["text"])
        self.l_cfile.pack(side="left", padx=10)
        self.b_cfile_x = ctk.CTkButton(fr, text="✕", width=30, height=30, corner_radius=15, font=F(12),
                                       fg_color="transparent", hover_color=C["card2"], text_color=C["muted"],
                                       command=self.clear_common_file)
        fold = ctk.CTkFrame(self.files_body, fg_color=C["card2"], corner_radius=10)
        fold.pack(fill="x", pady=(12, 0))
        fi = ctk.CTkFrame(fold, fg_color="transparent")
        fi.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(fi, text="Dosya klasörü", font=F(12, True), text_color=C["text"]).pack(side="left")
        self.l_folder = ctk.CTkLabel(fi, text="", font=F(12), text_color=C["muted"])
        self.l_folder.pack(side="left", padx=8)
        ctk.CTkButton(fi, text="Seç…", width=60, height=28, corner_radius=8, font=F(12), fg_color=C["card"],
                      hover_color=C["border"], text_color=C["text"], border_width=1, border_color=C["border"],
                      command=self.pick_folder).pack(side="right")
        self.v_byname = tk.BooleanVar(value=s.match_by_name)
        ctk.CTkSwitch(fold, text="Dosyayı kişinin adından bul  (ör. \"Ahmet Yılmaz.pdf\" → Ahmet)",
                      variable=self.v_byname, font=F(12), text_color=C["text"], progress_color=C["accent"],
                      command=self.refresh_all).pack(anchor="w", padx=12, pady=(4, 4))
        ctk.CTkLabel(fold, text="Excel'e uzantısız yazmanız yeterli: \"karne\" → karne.pdf.  "
                                "Birden fazla dosya için: karne; sertifika",
                     font=F(11), text_color=C["muted"], wraplength=420, justify="left").pack(anchor="w", padx=12,
                                                                                             pady=(0, 10))
        self.v_caption = tk.BooleanVar(value=s.caption)
        ctk.CTkSwitch(self.files_body, text="Mesajı dosyanın altına yaz (açıklama)", variable=self.v_caption,
                      font=F(13), text_color=C["text"], progress_color=C["accent"],
                      command=self.refresh_all).pack(anchor="w", pady=(12, 4))
        ctk.CTkLabel(self.files_body, text="Özel dosyası olanlara kendi dosyası gider. Sıra: önce dosya, sonra mesaj.",
                     font=F(12), text_color=C["muted"], wraplength=420, justify="left").pack(anchor="w")
        self.files_pad = ctk.CTkFrame(c3, fg_color="transparent", height=8)
        self.files_pad.pack(fill="x")

        # ---------------------------------------------------------------- Önizleme
        pv = Card(right_col)
        pv.pack(fill="x")
        ph = ctk.CTkFrame(pv, fg_color="transparent")
        ph.pack(fill="x", padx=18, pady=(16, 10))
        ctk.CTkLabel(ph, text="Önizleme", font=F(15, True), text_color=C["text"]).pack(side="left")
        for txt, d in (("›", 1), ("‹", -1)):
            ctk.CTkButton(ph, text=txt, width=32, height=30, corner_radius=8, font=F(16, True),
                          fg_color=C["card2"], hover_color=C["border"], text_color=C["text"],
                          command=lambda d=d: self.move_preview(d)).pack(side="right", padx=(4, 0))
        phone = ctk.CTkFrame(pv, fg_color=C["chat"], corner_radius=14)
        phone.pack(fill="x", padx=16, pady=(0, 12))
        bar = ctk.CTkFrame(phone, fg_color=C["phone_head"], corner_radius=14, height=58)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        self.l_avatar = ctk.CTkLabel(bar, text="?", width=36, height=36, corner_radius=18,
                                     fg_color="#DFE5E7", text_color="#54656F", font=F(15, True))
        self.l_avatar.pack(side="left", padx=(12, 10), pady=11)
        who = ctk.CTkFrame(bar, fg_color="transparent")
        who.pack(side="left", fill="x", expand=True)
        self.l_to = ctk.CTkLabel(who, text="Kişi yok", font=F(14, True), text_color="#FFFFFF", anchor="w")
        self.l_to.pack(anchor="w", pady=(9, 0))
        self.l_to2 = ctk.CTkLabel(who, text="", font=F(11), text_color="#D1F4EA", anchor="w")
        self.l_to2.pack(anchor="w")
        self.chat = ctk.CTkFrame(phone, fg_color="transparent", height=1)
        self.chat.pack(fill="x", padx=10, pady=10)
        self.pv_img = ctk.CTkLabel(self.chat, text="", image=self._blank)
        self.pv_img.pack(anchor="e")
        self.pv_doc = ctk.CTkLabel(self.chat, text="", font=F(13, True), text_color=C["bubble_text"],
                                   fg_color=C["bubble"], corner_radius=10, padx=12, pady=10)
        self.pv_bubble = ctk.CTkLabel(self.chat, text="", font=F(13), text_color=C["bubble_text"],
                                      fg_color=C["bubble"], corner_radius=10, wraplength=240, justify="left",
                                      anchor="w", padx=12, pady=8)
        self.pv_bubble.pack(anchor="e", pady=(6, 0))
        self.pv_time = ctk.CTkLabel(self.chat, text="", font=F(10), text_color=C["muted"])
        self.pv_time.pack(anchor="e")
        self.pv_note = ctk.CTkLabel(pv, text="", font=F(12), text_color=C["warn"], wraplength=290, justify="left")
        self.pv_note.pack(anchor="w", padx=18, pady=(0, 14))

        # ---------------------------------------------------------------- Özet
        sm = Card(right_col)
        sm.pack(fill="x", pady=(14, 0))
        ctk.CTkLabel(sm, text="Özet", font=F(15, True), text_color=C["text"]).pack(anchor="w", padx=18, pady=(16, 6))
        self.sum_rows = {}
        for key, label in (("to", "Alıcı"), ("pm", "Kişiye özel mesaj"), ("file", "Dosyalı"),
                           ("eta", "Tahmini süre"), ("method", "Yöntem")):
            r = ctk.CTkFrame(sm, fg_color="transparent")
            r.pack(fill="x", padx=18, pady=2)
            ctk.CTkLabel(r, text=label, font=F(13), text_color=C["muted"]).pack(side="left")
            v = ctk.CTkLabel(r, text="—", font=F(13, True), text_color=C["text"])
            v.pack(side="right")
            self.sum_rows[key] = v
        sp = ctk.CTkFrame(sm, fg_color="transparent")
        sp.pack(fill="x", padx=18, pady=(10, 0))
        ctk.CTkLabel(sp, text="Hız", font=F(13), text_color=C["muted"]).pack(side="left")
        self.v_speed = tk.StringVar(value=self._speed_name())
        self.seg_speed = ctk.CTkSegmentedButton(sp, values=["Güvenli", "Normal", "Hızlı"], variable=self.v_speed,
                                                font=F(12), height=30, selected_color=C["accent"],
                                                selected_hover_color=C["accent_hover"],
                                                command=self.speed_changed)
        self.seg_speed.pack(side="right")
        ctk.CTkFrame(sm, fg_color="transparent", height=14).pack()
        self.l_problem = ctk.CTkLabel(self.start_box, text="", font=F(12, True), text_color=C["warn"],
                                      fg_color=C["warn_soft"], corner_radius=8, wraplength=290, justify="left")
        self.b_start = primary_button(self.start_box, "▶   Gönderimi Başlat", self.start, height=52, font=F(16, True))
        self.b_start.pack(fill="x", padx=14, pady=(14, 4))
        ctk.CTkLabel(self.start_box, text="Kısayol: Ctrl+Enter", font=F(11), text_color=C["muted"]).pack(pady=(0, 10))

        self._files_changed(initial=True)
        if s.channel == "email":
            self.e_subject.pack(fill="x", padx=20, pady=(0, 8), after=self.subject_anchor)
        self.on_common_file()
        self.refresh_templates()
        self.on_contacts()

    # ------------------------------------------------------------------ yardımcılar

    def _speed_name(self):
        s = self.app.s
        for k, (a, b, e) in PRESETS.items():
            if (s.min_delay, s.max_delay) == (a, b):
                return k
        return ""

    def speed_changed(self, name):
        a, b, e = PRESETS[name]
        s = self.app.s
        s.min_delay, s.max_delay, s.break_every = a, b, e
        self.app.store.save_settings(s)
        self.refresh_summary()

    def channel_changed(self):
        self.collect()
        self.app.store.save_settings(self.app.s)
        email = self.app.s.channel == "email"
        if email:
            self.e_subject.pack(fill="x", padx=20, pady=(0, 8), after=self.subject_anchor)
        else:
            self.e_subject.pack_forget()
        self.app.recheck()
        self.fill_table()
        self.refresh_counts()
        self.refresh_all()
        if email and not (self.app.s.smtp_user and self.app.s.smtp_pass):
            self.app.toast.show("E-posta için önce Ayarlar > E-posta bölümünü doldurun", "warn", ms=4000)

    def collect(self):
        s = self.app.s
        s.common_message = fix_text(self.t_msg.get("1.0", "end")).strip()
        s.send_common = bool(self.v_common.get())
        s.mode = "file" if self.v_files.get() else "text"
        s.caption = bool(self.v_caption.get())
        s.match_by_name = bool(self.v_byname.get())
        s.channel = "email" if self.v_channel.get() == "E-posta" else "whatsapp"
        s.email_subject = fix_text(self.e_subject.get()).strip()
        return s

    def on_show(self):
        self.show_folder()
        self.v_speed.set(self._speed_name())
        self.refresh_templates()
        self.refresh_all()

    def on_hide(self):
        self.collect()
        self.app.store.save_settings(self.app.s)

    def on_theme(self):
        tree_tags(self.tree)
        self.fill_table()

    def refresh_all(self):
        self.collect()
        self.refresh_preview()
        self.refresh_summary()

    def _msg_changed(self):
        self.refresh_all()

    def set_message(self, text: str):
        self.t_msg.delete("1.0", "end")
        self.t_msg.insert("1.0", text)
        self._msg_changed()

    def insert_token(self, token):
        self.t_msg.insert("insert", token)
        self.t_msg.focus_set()
        self._msg_changed()

    # ------------------------------------------------------------------ liste

    def on_contacts(self, keep_table=False):
        app = self.app
        self.show_folder()
        cs = app.contacts
        if not cs:
            self.loaded.pack_forget()
            self.empty.pack(fill="x", padx=20, pady=(0, 20))
            self._fill_recent()
        else:
            self.empty.pack_forget()
            self.loaded.pack(fill="x", padx=20, pady=(0, 20))
            self.l_file.configure(text=tk_safe(app.list_name))
            self.l_path.configure(text=tk_safe(short(str(Path(app.s.excel_path).parent), 46)) if app.s.excel_path else "")
            if not keep_table:
                self.preview_index = 0
        self.fill_table()
        self.refresh_counts()
        self.refresh_all()

    def _fill_recent(self):
        for w in self.recent_box.winfo_children():
            w.destroy()
        rec = [p for p in (self.app.s.recent or []) if Path(p).exists()][:3]
        if not rec:
            return
        ctk.CTkLabel(self.recent_box, text="Son kullanılanlar", font=F(11, True), text_color=C["muted"]).pack()
        for p in rec:
            ctk.CTkButton(self.recent_box, text="▦  " + tk_safe(Path(p).name), height=28, font=F(12),
                          fg_color="transparent", hover_color=C["border"], text_color=C["accent_text"],
                          command=lambda p=p: self.app.load_excel(p)).pack()

    def refresh_counts(self):
        app = self.app
        cs = app.contacts
        self.ch_total.set(f"{len(cs)} kişi")
        self.ch_sel.set(f"{len(app.checked)} / {len(cs)} seçili")
        self.ch_pm.set(f"{sum(c.personal_msg for c in cs)} özel mesaj")
        self.ch_pf.set(f"{sum(c.personal_file for c in cs)} özel dosya")
        chan = app.s.channel
        bad = sum(not ok_for(c, chan) for c in cs)
        sent = sum(1 for c in cs if ok_for(c, chan) and app.store.is_sent(sent_key(c, chan)))
        pm = sum(c.personal_msg for c in cs)
        pf = sum(c.personal_file for c in cs)
        for ch in (self.ch_pm, self.ch_pf, self.ch_bad, self.ch_sent):
            ch.pack_forget()
        for ch, n in ((self.ch_pm, pm), (self.ch_pf, pf), (self.ch_bad, bad), (self.ch_sent, sent)):
            if n:
                ch.pack(side="left", padx=(0, 6))
            else:
                ch.pack_forget()
        self.ch_bad.set(f"{bad} e-postasız" if chan == "email" else f"{bad} geçersiz")
        self.ch_sent.set(f"{sent} gönderilmiş")
        self.b_table.configure(text=("▴  Tabloyu gizle" if self.table_open else f"▾  Kişileri gör ve seç ({len(cs)})"))
        valid = sum(ok_for(c, app.s.channel) for c in cs)
        self.v_all.set(valid > 0 and len(app.checked) == valid)

    def toggle_table(self):
        self.table_open = not self.table_open
        if self.table_open:
            self.table.pack(fill="x")
            self.fill_table()
        else:
            self.table.pack_forget()
        self.refresh_counts()

    def fill_table(self):
        if not self.table_open:
            return
        app = self.app
        q = self.e_search.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        tree_tags(self.tree)
        for i, c in enumerate(app.contacts):
            if q and q not in c.name.lower() and q not in c.phone and q not in c.email.lower():
                continue
            note, tag = "", ""
            ch = app.s.channel
            if not ok_for(c, ch):
                note, tag = ("E-posta yok" if ch == "email" else "Geçersiz numara"), "off"
            elif app.store.is_sent(sent_key(c, ch)):
                note, tag = "Daha önce gönderildi", "off"
            elif c.personal_file and c.file_ref:
                note = tk_safe(Path(c.file_ref.replace("\\", "/")).name)
            self.tree.insert("", "end", iid=str(c.row), values=(
                CHECK_ON if c.row in app.checked else CHECK_OFF, tk_safe(c.name),
                (c.email or "-") if ch == "email" else ("+" + c.phone if c.valid else c.raw_phone),
                "Özel" if c.personal_msg else "Ortak", "Özel" if c.personal_file else "Ortak", note,
            ), tags=tuple(t for t in (tag, "odd" if i % 2 else "") if t))

    def _tree_click(self, e):
        if self.tree.identify_region(e.x, e.y) == "cell" and self.tree.identify_column(e.x) == "#1":
            iid = self.tree.identify_row(e.y)
            if iid:
                self.toggle_row(int(iid))

    def _tree_select(self, _e=None):
        sel = self.tree.selection()
        if sel:
            row = int(sel[0])
            for i, c in enumerate(self.app.contacts):
                if c.row == row:
                    self.preview_index = i
            self.refresh_preview()

    def toggle_row(self, row: int):
        app = self.app
        c = next((x for x in app.contacts if x.row == row), None)
        if not c or not ok_for(c, app.s.channel) or app.busy():
            return
        if row in app.checked:
            app.checked.discard(row)
        else:
            app.checked.add(row)
        self.tree.set(str(row), "sec", CHECK_ON if row in app.checked else CHECK_OFF)
        self.refresh_counts()
        self.refresh_summary()

    def toggle_all(self):
        app = self.app
        app.checked = {c.row for c in app.contacts if ok_for(c, app.s.channel)} if self.v_all.get() else set()
        self.fill_table()
        self.refresh_counts()
        self.refresh_summary()

    # ------------------------------------------------------------------ şablonlar

    def refresh_templates(self):
        names = [t["name"] for t in self.app.templates.items] or ["(şablon yok)"]
        self.om_tpl.configure(values=names)
        self.v_tpl.set("Şablon seç…")

    def use_template(self, name):
        t = next((x for x in self.app.templates.items if x["name"] == name), None)
        if not t:
            return
        self.set_message(t["text"])
        if t.get("file") and Path(t["file"]).is_file():
            self.app.s.common_file = t["file"]
            self.v_files.set(True)
            self._files_changed()
            self.on_common_file()
        self.v_tpl.set("Şablon seç…")
        self.app.toast.show(f"Şablon uygulandı: {name}")

    def save_template(self):
        text = fix_text(self.t_msg.get("1.0", "end")).strip()
        if not text:
            self.app.toast.show("Önce bir mesaj yazın", "warn")
            return
        d = ctk.CTkInputDialog(title="Şablon olarak kaydet", text="Şablon adı:")
        name = (d.get_input() or "").strip()
        if not name:
            return
        f = self.app.s.common_file if self.v_files.get() else ""
        existing = next((t for t in self.app.templates.items if t["name"] == name), None)
        self.app.templates.upsert(name, text, f, existing["id"] if existing else None)
        self.refresh_templates()
        self.app.toast.show(f"Şablon kaydedildi: {name}")

    # ------------------------------------------------------------------ dosya

    def _files_changed(self, initial=False):
        if self.v_files.get():
            self.files_body.pack(fill="x", padx=20, pady=(0, 6), before=self.files_pad)
        else:
            self.files_body.pack_forget()
        if not initial:
            self.refresh_all()

    def pick_folder(self):
        p = filedialog.askdirectory(title="Kişiye özel dosyaların (ör. öğrenci sonuçları) klasörü")
        if p:
            self.app.s.folder = p
            self.app.store.save_settings(self.app.s)
            self.show_folder()
            self.refresh_all()

    def show_folder(self):
        s = self.app.s
        if s.folder:
            txt = short(s.folder, 42)
        elif s.excel_path:
            txt = "Excel'in klasörü"
        else:
            txt = "seçilmedi"
        self.l_folder.configure(text=tk_safe(txt))

    def pick_common_file(self):
        p = filedialog.askopenfilename(title="Herkese gidecek dosya / resim")
        if p:
            self.app.s.common_file = p
            self.on_common_file()

    def clear_common_file(self):
        self.app.s.common_file = ""
        self.on_common_file()

    def on_common_file(self):
        f = self.app.s.common_file
        if self.app.s.mode == "file" and not self.v_files.get():
            self.v_files.set(True)
            self._files_changed(initial=True)
        if f:
            self.b_file.configure(text="↻  Değiştir")
            self.l_cfile.configure(text="▤  " + tk_safe(short(Path(f).name, 40)))
            self.b_cfile_x.pack(side="left")
        else:
            self.b_file.configure(text="＋  Ortak dosya ekle")
            self.l_cfile.configure(text="Ortak dosya yok", text_color=C["muted"])
            self.b_cfile_x.pack_forget()
        if f:
            self.l_cfile.configure(text_color=C["text"])
        self.refresh_all()

    # ------------------------------------------------------------------ önizleme ve özet

    def move_preview(self, d):
        n = len(self.app.contacts)
        if n:
            self.preview_index = (self.preview_index + d) % n
            self.refresh_preview()

    def refresh_preview(self):
        app = self.app
        s = app.s
        cs = app.contacts
        c = cs[self.preview_index] if cs and 0 <= self.preview_index < len(cs) else None
        self._img = None
        self.pv_img.configure(image=self._blank, text="")
        self.pv_doc.pack_forget()
        if c is None:
            self.l_avatar.configure(text="?")
            self.l_to.configure(text="Kişi seçilmedi")
            self.l_to2.configure(text="Örnek görünüm")
            txt = tk_safe(s.common_message) or "Mesajınız burada görünecek."
            self.pv_bubble.configure(text=txt)
            self.pv_time.configure(text=datetime.now().strftime("%H:%M") + "  ✓✓")
            self.pv_note.configure(text="")
            return
        initial = (c.name.strip()[:1] or "?").upper()
        self.l_avatar.configure(text=tk_safe(initial))
        self.l_to.configure(text=tk_safe(c.name or "-"))
        addr = (c.email or "e-posta yok") if s.channel == "email" else \
            (f"+{c.phone}" if c.valid else f"{c.raw_phone} (geçersiz)")
        self.l_to2.configure(text=addr +
                             f"    •    {self.preview_index + 1} / {len(cs)}")
        text, files, note = plan_for(c, s)
        if files:
            p = Path(files[0])
            if p.suffix.lower() in IMAGE_EXT:
                try:
                    im = Image.open(p)
                    im.thumbnail((250, 150))
                    self._img = ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
                    self.pv_img.configure(image=self._img)
                except Exception:
                    self.pv_doc.configure(text="▤  " + tk_safe(p.name))
                    self.pv_doc.pack(anchor="e", before=self.pv_bubble)
            else:
                self.pv_doc.configure(text="▤  " + tk_safe(short(p.name, 34)))
                self.pv_doc.pack(anchor="e", before=self.pv_bubble)
            if len(files) > 1:
                extra = ", ".join(short(Path(x).name, 22) for x in files[1:3])
                more = f" +{len(files) - 3}" if len(files) > 3 else ""
                self.pv_doc.configure(text=("▤  " + tk_safe(short(p.name, 30)) + "\n" if self._img is None else "") +
                                      "＋ " + tk_safe(extra) + more)
                self.pv_doc.pack(anchor="e", before=self.pv_bubble)
        fpath = files[0] if files else None
        cap = s.mode == "file" and s.caption and fpath and text
        self.pv_bubble.configure(text=tk_safe(text) if text else "(mesaj yok)")
        self.pv_time.configure(text=datetime.now().strftime("%H:%M") + "  ✓✓")
        notes = []
        if note:
            notes.append("⚠  " + note)
        if cap:
            notes.append("Mesaj, dosyanın altına açıklama olarak eklenecek.")
        if s.channel == "email":
            notes.insert(0, "Konu: " + (subject_for(c, s) or "(konu yok)"))
        if ok_for(c, s.channel) and app.store.is_sent(sent_key(c, s.channel)):
            notes.append("Bu kişiye daha önce gönderildi.")
        self.pv_note.configure(text=tk_safe("\n".join(notes)))

    def chosen(self) -> list[Contact]:
        return [c for c in self.app.contacts if c.row in self.app.checked]

    def refresh_summary(self):
        app = self.app
        s = app.s
        ch = self.chosen()
        plans = [plan_for(c, s) for c in ch]
        problems = sum(1 for p in plans if p[2])
        ok_n = len(ch) - problems
        self.sum_rows["to"].configure(text=f"{len(ch)} kişi")
        self.sum_rows["pm"].configure(text=str(sum(1 for c in ch if c.personal_msg and c.message)))
        self.sum_rows["file"].configure(text=str(sum(1 for p in plans if p[1] and not p[2])))
        self.sum_rows["eta"].configure(text=("~ " + fmt_duration(estimate_seconds(ok_n, s))) if ok_n else "—")
        self.sum_rows["method"].configure(text=("E-posta" if s.channel == "email" else
                                                "WhatsApp Web" if s.method == "web" else "WhatsApp Masaüstü"))
        if problems:
            self.l_problem.configure(text=f"⚠  {problems} kişide sorun var, atlanacak (önizlemeden bakın)")
            self.l_problem.pack(fill="x", padx=14, pady=(12, 0), ipady=6, before=self.b_start)
        else:
            self.l_problem.pack_forget()
        self.b_start.configure(state="normal" if ch and not app.busy() else "disabled")

    # ------------------------------------------------------------------ başlat

    def start(self):
        app = self.app
        if app.busy():
            return
        s = self.collect()
        ch = self.chosen()
        if not ch:
            app.toast.show("Önce kişi listesini açın ve kişi seçin", "warn")
            return
        if s.mode == "file" and s.common_file and not Path(s.common_file).is_file():
            messagebox.showwarning(TITLE, f"Ortak dosya bulunamadı:\n{s.common_file}")
            return
        if s.channel == "email" and not (s.smtp_host and s.smtp_user and s.smtp_pass):
            messagebox.showwarning(TITLE, "E-posta göndermek için Ayarlar > E-posta bölümünde gönderen hesabı girin.")
            app.show("settings")
            return
        plans = [plan_for(c, s) for c in ch]
        problems = sum(1 for p in plans if p[2])
        msg = (f"{len(ch)} kişiye gönderilecek  (tahmini {fmt_duration(estimate_seconds(len(ch) - problems, s))}).\n")
        if problems:
            msg += f"\n⚠  {problems} kişide sorun var (dosya bulunamadı / içerik yok), bunlar atlanacak.\n"
        if s.channel == "email":
            msg += (f"\nGönderen: {s.smtp_user}\nKonu: {s.email_subject or '(kişiye özel / boş)'}\n\n"
                    "E-postalar tamamen arka planda gönderilir; bilgisayarı kullanabilirsiniz.")
            if not messagebox.askyesno(TITLE, msg + "\n\nBaşlasın mı?"):
                return
            app.start_campaign(ch)
            return
        msg += f"\nBugün gönderilen: {app.store.today_count()} / {s.daily_limit}\n\n"
        if s.method == "web":
            msg += "WhatsApp Web arka planda çalışır; bilgisayarı kullanabilirsiniz."
        else:
            msg += ("WhatsApp masaüstü uygulaması açık olmalı. Arada bilgisayarı kullanabilirsiniz; "
                    "köşedeki panel kırmızıyken birkaç saniye klavyeye dokunmayın.")
        if not messagebox.askyesno(TITLE, msg + "\n\nBaşlasın mı?"):
            return
        app.start_campaign(ch)


# =====================================================================================
# CANLI GÖNDERİM

class LivePage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.total = 0
        self.counts = {"ok": 0, "error": 0, "skip": 0}
        self.s = None
        self.finished = False
        self.show_log = False

        self.l_title, self.l_sub, right = page_header(self, "Gönderim sürüyor", "")
        self.b_log = ghost_button(right, "Günlük", self.toggle_log, width=90, height=34)
        self.b_log.pack(side="right")

        top = Card(self)
        top.pack(fill="x", padx=28, pady=(0, 14))
        self.ring = Ring(top, size=176, width=14)
        self.ring.pack(side="left", padx=24, pady=18)
        mid = ctk.CTkFrame(top, fg_color="transparent")
        mid.pack(side="left", fill="both", expand=True, pady=18)
        ctk.CTkLabel(mid, text="ŞU AN", font=F(11, True), text_color=C["muted"]).pack(anchor="w", pady=(14, 0))
        self.l_now = ctk.CTkLabel(mid, text="Hazırlanıyor…", font=F(22, True), text_color=C["text"], anchor="w")
        self.l_now.pack(anchor="w")
        self.l_count = ctk.CTkLabel(mid, text="", font=F(15, True), text_color=C["accent_text"], anchor="w")
        self.l_count.pack(anchor="w", pady=(4, 8))
        self.hint = Chip(mid, "", "accent")
        self.hint.pack(anchor="w")
        btns = ctk.CTkFrame(top, fg_color="transparent")
        btns.pack(side="right", padx=24)
        self.b_pause = ghost_button(btns, "❚❚   Duraklat", self.toggle_pause, width=170, height=44, font=F(14, True))
        self.b_stop = danger_button(btns, "■   Durdur", self.stop, width=170, height=44)
        self.b_report = ghost_button(btns, "Raporu aç", self.open_report, width=200, height=40)
        self.b_retry = primary_button(btns, "Hatalıları yeniden gönder", self.retry_failed, width=200, height=40)
        self.b_new = ghost_button(btns, "Yeni gönderim", self.new_send, width=200, height=40)

        tiles = ctk.CTkFrame(self, fg_color="transparent")
        tiles.pack(fill="x", padx=28, pady=(0, 14))
        self.t_ok = StatTile(tiles, "Gönderildi", "accent_text")
        self.t_err = StatTile(tiles, "Hata", "danger")
        self.t_skip = StatTile(tiles, "Atlandı", "warn")
        self.t_left = StatTile(tiles, "Kalan", "text")
        self.t_eta = StatTile(tiles, "Kalan süre", "info")
        for i, t in enumerate((self.t_ok, self.t_err, self.t_skip, self.t_left, self.t_eta)):
            tiles.columnconfigure(i, weight=1, uniform="t")
            t.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 7, 0 if i == 4 else 7))

        self.list_card = Card(self)
        self.list_card.pack(fill="both", expand=True, padx=28, pady=(0, 24))
        tf, self.tree = make_tree(self.list_card, (
            ("ad", "Adı Soyadı", 220, "w", True), ("tel", "Numara / E-posta", 190, "w", False),
            ("durum", "Durum", 320, "w", True), ("saat", "Saat", 90, "center", False)), heights=10)
        self.tree_frame = tf
        tf.pack(fill="both", expand=True, padx=12, pady=12)
        self.t_log = ctk.CTkTextbox(self.list_card, font=ctk.CTkFont(family="Consolas", size=12), wrap="word",
                                    fg_color=C["card2"], text_color=C["text"], corner_radius=10)

    def on_theme(self):
        self.ring.redraw()
        tree_tags(self.tree)

    def begin(self, contacts: list[Contact], s):
        self.s = s
        self.total = len(contacts)
        self.counts = {"ok": 0, "error": 0, "skip": 0}
        self.finished = False
        self.l_title.configure(text="Gönderim sürüyor")
        method = "E-posta" if s.channel == "email" else ("WhatsApp Web" if s.method == "web" else "WhatsApp Masaüstü")
        self.l_sub.configure(text=f"{tk_safe(self.app.list_name)}  •  {method}  •  başlangıç "
                                  f"{datetime.now():%H:%M}")
        self.tree.delete(*self.tree.get_children())
        tree_tags(self.tree)
        for i, c in enumerate(contacts):
            addr = c.email if s.channel == "email" else "+" + c.phone
            self.tree.insert("", "end", iid=str(c.row), values=(tk_safe(c.name), addr, "Sırada", ""),
                             tags=("odd",) if i % 2 else ())
        self.t_log.configure(state="normal")
        self.t_log.delete("1.0", "end")
        self.t_log.configure(state="disabled")
        for b in (self.b_report, self.b_retry, self.b_new):
            b.pack_forget()
        self.b_pause.configure(text="❚❚   Duraklat")
        self.b_pause.pack(pady=(0, 8))
        self.b_stop.pack()
        self.l_now.configure(text="Hazırlanıyor…")
        self.l_count.configure(text="")
        self.hint.set("", "accent")
        self.ring.set(0, "0%", f"0 / {self.total}")
        self._tiles()

    def _tiles(self):
        done = sum(self.counts.values())
        left = max(0, self.total - done)
        self.t_ok.set(self.counts["ok"])
        self.t_err.set(self.counts["error"])
        self.t_skip.set(self.counts["skip"])
        self.t_left.set(left)
        self.t_eta.set(("~ " + fmt_duration(estimate_seconds(left, self.s))) if (left and self.s) else "—")
        frac = done / self.total if self.total else 0
        self.ring.set(frac, f"{int(frac * 100)}%", f"{done} / {self.total}")

    def on_progress(self, text, frac):
        parts = text.split("  •  ", 1)
        if len(parts) == 2:
            self.l_now.configure(text=tk_safe(parts[1]))
        elif text:
            self.l_now.configure(text=tk_safe(text))

    def on_countdown(self, text):
        self.l_count.configure(text=text)

    def on_hint(self, text, level):
        kind = {"ok": "accent", "warn": "warn", "busy": "danger", "info": "neutral"}.get(level, "neutral")
        if text:
            self.hint.set("  " + tk_safe(text), kind)
            self.hint.pack(anchor="w")
        else:
            self.hint.pack_forget()

    def on_status(self, row, kind, text):
        iid = str(row)
        if not self.tree.exists(iid):
            return
        self.tree.set(iid, "durum", tk_safe(text))
        if kind in ("ok", "error", "skip"):
            self.tree.set(iid, "saat", datetime.now().strftime("%H:%M:%S"))
            self.counts[kind] += 1
            self._tiles()
        idx = self.tree.index(iid)
        tags = [t for t in (kind if kind in ("ok", "error", "skip", "sending") else "",
                            "odd" if idx % 2 else "") if t]
        self.tree.item(iid, tags=tags)
        if kind == "sending":
            self.tree.see(iid)

    def on_log(self, msg):
        self.t_log.configure(state="normal")
        self.t_log.insert("1.0", f"{datetime.now():%H:%M:%S}  {tk_safe(msg)}\n")
        self.t_log.configure(state="disabled")

    def toggle_log(self):
        self.show_log = not self.show_log
        if self.show_log:
            self.tree_frame.pack_forget()
            self.t_log.pack(fill="both", expand=True, padx=12, pady=12)
            self.b_log.configure(text="Liste")
        else:
            self.t_log.pack_forget()
            self.tree_frame.pack(fill="both", expand=True, padx=12, pady=12)
            self.b_log.configure(text="Günlük")

    def toggle_pause(self):
        paused = self.app.toggle_pause()
        self.b_pause.configure(text="▶   Devam et" if paused else "❚❚   Duraklat")
        self.app.toast.show("Duraklatıldı" if paused else "Devam ediliyor", "warn" if paused else "accent")

    def stop(self):
        self.app.stop_now()
        self.app.toast.show("Durduruluyor…", "warn")

    def on_summary(self, st):
        self.finished = True
        self.l_title.configure(text="Gönderim durduruldu" if st.get("stopped") else "Gönderim tamamlandı")
        self.l_now.configure(text=f"{st.get('ok', 0)} gönderildi, {st.get('error', 0)} hata, "
                                  f"{st.get('skip', 0)} atlandı")
        self.l_count.configure(text="")
        self.hint.pack_forget()
        self.on_done()

    def on_done(self):
        if not self.app.campaign_id:
            return
        self.b_pause.pack_forget()
        self.b_stop.pack_forget()
        self.b_report.pack(pady=(0, 8))
        if self.counts["error"]:
            self.b_retry.pack(pady=(0, 8))
        else:
            self.b_retry.pack_forget()
        self.b_new.pack()

    def open_report(self):
        rp = report_path(self.app.s.excel_path) if self.app.s.excel_path else None
        if rp and rp.exists() and hasattr(os, "startfile"):
            os.startfile(rp)
        else:
            self.app.toast.show("Rapor dosyası bulunamadı", "warn")

    def retry_failed(self):
        self.app.retry(self.app.campaign_id, {"error"})

    def new_send(self):
        self.app.campaign_id = ""
        self.app.show("send")


# =====================================================================================
# KAMPANYALAR

class CampaignsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.sel = ""
        page_header(self, "Kampanyalar", "Geçmiş gönderimler, sonuçları ve tekrar gönderim.")

        tiles = ctk.CTkFrame(self, fg_color="transparent")
        tiles.pack(fill="x", padx=28, pady=(0, 14))
        self.t_today = StatTile(tiles, "Bugün gönderilen", "accent_text")
        self.t_week = StatTile(tiles, "Bu hafta", "text")
        self.t_total = StatTile(tiles, "Toplam gönderilen", "text")
        self.t_rate = StatTile(tiles, "Başarı oranı", "info")
        for i, t in enumerate((self.t_today, self.t_week, self.t_total, self.t_rate)):
            tiles.columnconfigure(i, weight=1, uniform="t")
            t.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 7, 0 if i == 3 else 7))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=(0, 24))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        lc = Card(body)
        lc.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tf, self.tree = make_tree(lc, (
            ("tarih", "Tarih", 128, "w", False), ("liste", "Liste", 150, "w", True),
            ("ok", "Gönderildi", 82, "center", False), ("err", "Hata", 52, "center", False),
            ("skip", "Atlanan", 66, "center", False)), heights=12)
        tf.pack(fill="both", expand=True, padx=12, pady=12)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.select())
        self.l_empty = ctk.CTkLabel(lc, text="Henüz kampanya yok.\nİlk gönderiminiz burada listelenecek.",
                                    font=F(14), text_color=C["muted"])

        self.dc = Card(body)
        self.dc.grid(row=0, column=1, sticky="nsew")
        self.d_title = ctk.CTkLabel(self.dc, text="Bir kampanya seçin", font=F(17, True), text_color=C["text"],
                                    anchor="w", wraplength=330, justify="left")
        self.d_title.pack(anchor="w", padx=20, pady=(18, 2))
        self.d_sub = ctk.CTkLabel(self.dc, text="", font=F(12), text_color=C["muted"], anchor="w",
                                  wraplength=330, justify="left")
        self.d_sub.pack(anchor="w", padx=20)
        chips = ctk.CTkFrame(self.dc, fg_color="transparent")
        chips.pack(fill="x", padx=20, pady=(12, 8))
        self.c_ok = Chip(chips, "", "accent")
        self.c_err = Chip(chips, "", "danger")
        self.c_skip = Chip(chips, "", "warn")
        for ch in (self.c_ok, self.c_err):
            ch.pack(side="left", padx=(0, 6))
        self.d_msg = ctk.CTkLabel(self.dc, text="", font=F(13), text_color=C["text"], fg_color=C["card2"],
                                  corner_radius=10, wraplength=320, justify="left", anchor="w", padx=12, pady=10)
        self.d_msg.pack(fill="x", padx=20, pady=(4, 12))
        bf = ctk.CTkFrame(self.dc, fg_color="transparent")
        bf.pack(fill="x", padx=20)
        self.b_retry = primary_button(bf, "Hatalıları yeniden gönder", lambda: self.app.retry(self.sel, {"error"}),
                                      height=38, font=F(13, True))
        self.b_retry.pack(fill="x", pady=(0, 6))
        row = ctk.CTkFrame(bf, fg_color="transparent")
        row.pack(fill="x")
        ghost_button(row, "Hepsini tekrar gönder", lambda: self.app.retry(self.sel, {"ok", "error", "skip", "wait"}),
                     height=34).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ghost_button(row, "Rapor", self.open_report, width=70, height=34).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="Sil", width=60, height=34, corner_radius=10, fg_color="transparent",
                      border_width=1, border_color=C["danger_soft"], text_color=C["danger"],
                      hover_color=C["danger_soft"], font=F(13), command=self.delete).pack(side="left")
        rf, self.rtree = make_tree(self.dc, (
            ("ad", "Ad", 140, "w", True), ("durum", "Durum", 90, "w", False),
            ("not", "Not", 140, "w", True)), heights=6)
        rf.pack(fill="both", expand=True, padx=12, pady=12)

    def on_theme(self):
        tree_tags(self.tree)
        tree_tags(self.rtree)

    def on_show(self):
        st = self.app.campaigns.stats()
        self.t_today.set(st["today"])
        self.t_week.set(st["week"])
        self.t_total.set(st["total"])
        self.t_rate.set(f"%{st['rate']}")
        self.tree.delete(*self.tree.get_children())
        tree_tags(self.tree)
        items = self.app.campaigns.items
        if not items:
            self.l_empty.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.l_empty.place_forget()
        for i, c in enumerate(items):
            try:
                d = datetime.fromisoformat(c["started"]).strftime("%d.%m.%Y %H:%M")
            except Exception:
                d = c.get("started", "")
            self.tree.insert("", "end", iid=c["id"], values=(d, tk_safe(c["list_name"]), c["ok"], c["error"],
                                                             c["skip"]), tags=("odd",) if i % 2 else ())
        if items:
            first = self.sel if self.app.campaigns.get(self.sel) else items[0]["id"]
            self.tree.selection_set(first)
            self.select()

    def select(self):
        sel = self.tree.selection()
        if not sel:
            return
        self.sel = sel[0]
        c = self.app.campaigns.get(self.sel)
        if not c:
            return
        try:
            d = datetime.fromisoformat(c["started"]).strftime("%d.%m.%Y %H:%M")
        except Exception:
            d = ""
        method = "E-posta" if c.get("channel") == "email" else \
            ("WhatsApp Web" if c.get("method") == "web" else "WhatsApp Masaüstü")
        state = "durduruldu" if c.get("stopped") else ("tamamlandı" if c.get("finished") else "yarım kaldı")
        self.d_title.configure(text=tk_safe(c["list_name"]))
        self.d_sub.configure(text=f"{d}  •  {method}  •  {c['total']} kişi  •  {state}")
        self.c_ok.set(f"✓ {c['ok']} gönderildi")
        self.c_err.set(f"✕ {c['error']} hata")
        self.c_skip.set(f"– {c['skip']} atlandı")
        if c["skip"]:
            self.c_skip.pack(side="left", padx=(0, 6))
        else:
            self.c_skip.pack_forget()
        msg = c.get("message") or "(ortak mesaj yok)"
        if c.get("file"):
            msg += f"\n▤ {Path(c['file']).name}"
        self.d_msg.configure(text=tk_safe(short(msg, 300)))
        self.b_retry.configure(state="normal" if c["error"] else "disabled")
        self.rtree.delete(*self.rtree.get_children())
        tree_tags(self.rtree)
        names = {"ok": "Gönderildi", "error": "Hata", "skip": "Atlandı", "wait": "Gönderilmedi", "sending": "Yarım"}
        for i, r in enumerate(c["results"]):
            tag = {"ok": "ok", "error": "error", "skip": "skip"}.get(r["status"], "off")
            self.rtree.insert("", "end", values=(tk_safe(r["name"]), names.get(r["status"], r["status"]),
                                                 tk_safe(r.get("note", ""))),
                              tags=(tag, "odd") if i % 2 else (tag,))

    def open_report(self):
        c = self.app.campaigns.get(self.sel)
        if not c or not c.get("excel_path"):
            self.app.toast.show("Bu kampanyanın raporu yok", "warn")
            return
        rp = report_path(c["excel_path"])
        if rp.exists() and hasattr(os, "startfile"):
            os.startfile(rp)
        else:
            self.app.toast.show("Rapor dosyası bulunamadı", "warn")

    def delete(self):
        if not self.sel or not messagebox.askyesno(TITLE, "Bu kampanya geçmişten silinsin mi?"):
            return
        self.app.campaigns.delete(self.sel)
        self.sel = ""
        self.on_show()


# =====================================================================================
# ŞABLONLAR

class TemplatesPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.edit_id = None
        self.file = ""
        _t, _s, right = page_header(self, "Şablonlar", "Sık kullandığınız mesajları kaydedin, tek tıkla kullanın.")
        primary_button(right, "＋  Yeni şablon", self.new, width=150, height=38).pack()

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        self.list = ctk.CTkScrollableFrame(body, fg_color="transparent", scrollbar_button_color=C["border"])
        self.list.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.cols = 1
        self.list.columnconfigure(0, weight=1, uniform="c")
        self.bind("<Configure>", self._resize)

        ed = Card(body)
        ed.grid(row=0, column=1, sticky="nsew", padx=(0, 8))
        self.ed_title = ctk.CTkLabel(ed, text="Yeni şablon", font=F(16, True), text_color=C["text"])
        self.ed_title.pack(anchor="w", padx=20, pady=(18, 10))
        self.v_name = tk.StringVar()
        ctk.CTkEntry(ed, textvariable=self.v_name, placeholder_text="Şablon adı", height=38, corner_radius=10,
                     fg_color=C["card2"], border_color=C["border"], text_color=C["text"], font=F(13)).pack(
            fill="x", padx=20)
        self.t_text = ctk.CTkTextbox(ed, height=200, wrap="word", font=F(13), fg_color=C["card2"],
                                     border_width=1, border_color=C["border"], text_color=C["text"],
                                     corner_radius=10)
        self.t_text.pack(fill="both", expand=True, padx=20, pady=10)
        tools = ctk.CTkFrame(ed, fg_color="transparent")
        tools.pack(fill="x", padx=20)
        for token in ("{ad}", "{ilkad}", "{Merhaba|Selam}"):
            pill_button(tools, token, lambda t=token: (self.t_text.insert("insert", t), self.t_text.focus_set()),
                        "accent").pack(side="left", padx=(0, 6))
        fr = ctk.CTkFrame(ed, fg_color="transparent")
        fr.pack(fill="x", padx=20, pady=(10, 0))
        ghost_button(fr, "Dosya ekle…", self.pick_file, width=110, height=32, font=F(12)).pack(side="left")
        self.l_file = ctk.CTkLabel(fr, text="", font=F(12), text_color=C["muted"])
        self.l_file.pack(side="left", padx=8)
        bf = ctk.CTkFrame(ed, fg_color="transparent")
        bf.pack(fill="x", padx=20, pady=18)
        primary_button(bf, "Kaydet", self.save, width=120, height=38).pack(side="right")
        ghost_button(bf, "Temizle", self.new, width=90, height=38).pack(side="right", padx=8)

    def _resize(self, e):
        cols = 2 if e.width > 1250 else 1
        if cols != self.cols:
            self.cols = cols
            self.list.columnconfigure((0, 1), weight=1 if cols == 2 else 0, uniform="c")
            self.list.columnconfigure(0, weight=1, uniform="c")
            self.on_show()

    def on_show(self):
        for w in self.list.winfo_children():
            w.destroy()
        items = self.app.templates.items
        n = self.cols
        if not items:
            ctk.CTkLabel(self.list, text="Henüz şablon yok. Sağdan yeni bir şablon oluşturun.", font=F(14),
                         text_color=C["muted"]).grid(row=0, column=0, columnspan=2, pady=40)
        for i, t in enumerate(items):
            card = Card(self.list)
            card.grid(row=i // n, column=i % n, sticky="nsew", padx=6, pady=6)
            ctk.CTkLabel(card, text=tk_safe(t["name"]), font=F(15, True), text_color=C["text"],
                         anchor="w").pack(anchor="w", padx=16, pady=(14, 4))
            ctk.CTkLabel(card, text=tk_safe(short(t["text"], 160)), font=F(12), text_color=C["muted"],
                         wraplength=360, justify="left", anchor="w").pack(anchor="w", padx=16)
            if t.get("file"):
                Chip(card, "▤ " + tk_safe(short(Path(t["file"]).name, 30)), "info").pack(anchor="w", padx=16,
                                                                                         pady=(8, 0))
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=12)
            pill_button(row, "Kullan", lambda t=t: self.use(t), "accent", width=80).pack(side="left", padx=(4, 4))
            pill_button(row, "Düzenle", lambda t=t: self.edit(t), width=80).pack(side="left", padx=4)
            ctk.CTkButton(row, text="Sil", width=50, height=28, corner_radius=14, font=F(12), fg_color="transparent",
                          hover_color=C["danger_soft"], text_color=C["danger"],
                          command=lambda t=t: self.delete(t)).pack(side="right")

    def new(self):
        self.edit_id = None
        self.file = ""
        self.ed_title.configure(text="Yeni şablon")
        self.v_name.set("")
        self.t_text.delete("1.0", "end")
        self.l_file.configure(text="")

    def edit(self, t):
        self.edit_id = t["id"]
        self.file = t.get("file", "")
        self.ed_title.configure(text="Şablonu düzenle")
        self.v_name.set(t["name"])
        self.t_text.delete("1.0", "end")
        self.t_text.insert("1.0", t["text"])
        self.l_file.configure(text=tk_safe(Path(self.file).name) if self.file else "")

    def pick_file(self):
        p = filedialog.askopenfilename(title="Şablonla birlikte gidecek dosya")
        if p:
            self.file = p
            self.l_file.configure(text=tk_safe(Path(p).name))

    def save(self):
        name = self.v_name.get().strip()
        text = fix_text(self.t_text.get("1.0", "end")).strip()
        if not name or not text:
            self.app.toast.show("Şablon adı ve metni gerekli", "warn")
            return
        self.app.templates.upsert(name, text, self.file, self.edit_id)
        self.app.toast.show("Şablon kaydedildi")
        self.new()
        self.on_show()

    def use(self, t):
        send = self.app.pages["send"]
        send.set_message(t["text"])
        if t.get("file") and Path(t["file"]).is_file():
            self.app.s.common_file = t["file"]
            self.app.s.mode = "file"
            send.on_common_file()
        self.app.show("send")
        self.app.toast.show(f"Şablon uygulandı: {t['name']}")

    def delete(self, t):
        if messagebox.askyesno(TITLE, f"\"{t['name']}\" şablonu silinsin mi?"):
            self.app.templates.delete(t["id"])
            self.on_show()


# =====================================================================================
# AYARLAR

class SettingsPage(ctk.CTkFrame):
    FIELDS = (("min_delay", "Mesaj arası en az", "sn"), ("max_delay", "Mesaj arası en çok", "sn"),
              ("break_every", "Kaç mesajda bir mola", "mesaj"), ("break_min", "Mola en az", "dk"),
              ("break_max", "Mola en çok", "dk"), ("daily_limit", "Günlük en fazla", "mesaj"))

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        _t, _s, right = page_header(self, "Ayarlar", "Değişiklikler otomatik kaydedilir.")
        primary_button(right, "Kaydet", self.save, width=110, height=38).pack()
        wrap = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=C["border"])
        wrap.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        wrap.columnconfigure((0, 1), weight=1, uniform="c")
        self.v = {}
        self.wrap = wrap
        self.cards = []
        self.cols = 2
        self.bind("<Configure>", self._resize)

        def card(r, col, title, sub=""):
            c = Card(wrap)
            c.grid(row=r, column=col, sticky="nsew", padx=8, pady=8)
            self.cards.append(c)
            ctk.CTkLabel(c, text=title, font=F(15, True), text_color=C["text"]).pack(anchor="w", padx=20, pady=(16, 0))
            if sub:
                ctk.CTkLabel(c, text=sub, font=F(12), text_color=C["muted"], wraplength=400, justify="left",
                             anchor="w").pack(anchor="w", padx=20)
            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="both", expand=True, padx=20, pady=(10, 16))
            return inner

        def entry(parent, key, label, unit, row, col):
            ctk.CTkLabel(parent, text=label, font=F(13), text_color=C["text"]).grid(row=row, column=col * 2,
                                                                                    sticky="w", pady=5)
            f = ctk.CTkFrame(parent, fg_color="transparent")
            f.grid(row=row, column=col * 2 + 1, sticky="w", padx=(8, 18))
            self.v[key] = tk.StringVar()
            ctk.CTkEntry(f, textvariable=self.v[key], width=64, height=32, justify="center", corner_radius=8,
                         fg_color=C["card2"], border_color=C["border"], text_color=C["text"]).pack(side="left")
            ctk.CTkLabel(f, text=unit, font=F(12), text_color=C["muted"]).pack(side="left", padx=6)

        a = card(0, 0, "Hız ve spam koruması", "Mesajlar arası rastgele bekler, belli aralıklarla mola verir.")
        pr = ctk.CTkFrame(a, fg_color="transparent")
        pr.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        for name, (mn, mx, ev) in PRESETS.items():
            pill_button(pr, f"{name}  {mn}–{mx} sn", lambda mn=mn, mx=mx, ev=ev: self.preset(mn, mx, ev),
                        "accent").pack(side="left", padx=(0, 6))
        for i, (key, label, unit) in enumerate(self.FIELDS):
            entry(a, key, label, unit, 1 + i // 2, i % 2)

        b = card(0, 1, "Gönderim saatleri", "Bu saatler dışında bekler, saati gelince kendisi devam eder.")
        self.v_hours = tk.BooleanVar()
        ctk.CTkSwitch(b, text="Sadece bu saatlerde gönder", variable=self.v_hours, font=F(13), text_color=C["text"],
                      progress_color=C["accent"]).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        entry(b, "hour_start", "Başlangıç", "", 1, 0)
        entry(b, "hour_end", "Bitiş", "", 2, 0)

        c = card(1, 0, "WhatsApp Masaüstü", "Bilgisayardaki WhatsApp uygulamasıyla gönderir. Arada bilgisayarı "
                                            "kullanabilirsiniz; sadece gönderim anında birkaç saniye öne gelir.")
        entry(c, "open_wait", "Sohbetin açılmasını bekle", "sn (yavaş bilgisayarda artırın)", 0, 0)

        d = card(1, 1, "WhatsApp Web", "Tarayıcıda (Chrome/Edge) arka planda çalışır ve her mesajı doğrular.")
        self.v_hide = tk.BooleanVar()
        ctk.CTkSwitch(d, text="Tarayıcıyı gizle (tamamen arka planda)", variable=self.v_hide, font=F(13),
                      text_color=C["text"], progress_color=C["accent"]).grid(row=0, column=0, sticky="w")
        ghost_button(d, "WhatsApp Web'e bağlan (QR)", self.app.connect_web, width=230, height=34).grid(
            row=1, column=0, sticky="w", pady=(10, 0))

        e = card(2, 0, "Dosyalar ve numaralar", "Excel'de sadece dosya adı yazıyorsa dosya bu klasörde ve Excel'in "
                                                "klasöründe aranır. Ülke kodu, başında kod olmayan numaralara eklenir.")
        self.v["folder"] = tk.StringVar()
        ff = ctk.CTkFrame(e, fg_color="transparent")
        ff.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        ctk.CTkEntry(ff, textvariable=self.v["folder"], placeholder_text="Dosya klasörü (isteğe bağlı)", height=32,
                     corner_radius=8, fg_color=C["card2"], border_color=C["border"], text_color=C["text"],
                     width=320).pack(side="left")
        ghost_button(ff, "Seç…", self.pick_folder, width=70, height=32).pack(side="left", padx=8)
        entry(e, "country_code", "Ülke kodu", "Türkiye: 90", 1, 0)

        g = card(2, 1, "E-posta (gönderen hesap)",
                 "E-postalar bu hesaptan gider. Gmail / Outlook için normal şifre değil, 'uygulama şifresi' "
                 "gerekir: Google Hesabı > Güvenlik > 2 Adımlı Doğrulama > Uygulama şifreleri.")
        pr2 = ctk.CTkFrame(g, fg_color="transparent")
        pr2.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        from mailer import PRESETS as MAIL_PRESETS
        for name, (host, port, sec) in MAIL_PRESETS.items():
            pill_button(pr2, name, lambda h=host, p=port, sc=sec: self.smtp_preset(h, p, sc), "accent").pack(
                side="left", padx=(0, 6))

        def wide(parent, key, label, row, show=None, placeholder=""):
            ctk.CTkLabel(parent, text=label, font=F(13), text_color=C["text"]).grid(row=row, column=0, sticky="w", pady=5)
            self.v[key] = tk.StringVar()
            e = ctk.CTkEntry(parent, textvariable=self.v[key], width=300, height=32, corner_radius=8, show=show,
                             placeholder_text=placeholder, fg_color=C["card2"], border_color=C["border"],
                             text_color=C["text"])
            e.grid(row=row, column=1, columnspan=3, sticky="w", padx=(8, 0))
            return e

        e_user = wide(g, "smtp_user", "E-posta adresi", 1, placeholder="ornek@gmail.com")
        e_user.bind("<FocusOut>", lambda ev: self._auto_preset())
        self.e_pass = ctk.CTkEntry(g, width=300, height=32, corner_radius=8, show="•", fg_color=C["card2"],
                                   border_color=C["border"], text_color=C["text"])
        ctk.CTkLabel(g, text="Uygulama şifresi", font=F(13), text_color=C["text"]).grid(row=2, column=0, sticky="w", pady=5)
        self.e_pass.grid(row=2, column=1, columnspan=3, sticky="w", padx=(8, 0))
        wide(g, "smtp_name", "Gönderen adı", 3, placeholder="ör. Okul Müdürlüğü")
        wide(g, "smtp_host", "SMTP sunucusu", 4, placeholder="smtp.gmail.com")
        ctk.CTkLabel(g, text="Port / güvenlik", font=F(13), text_color=C["text"]).grid(row=5, column=0, sticky="w", pady=5)
        pf = ctk.CTkFrame(g, fg_color="transparent")
        pf.grid(row=5, column=1, columnspan=3, sticky="w", padx=(8, 0))
        self.v["smtp_port"] = tk.StringVar()
        ctk.CTkEntry(pf, textvariable=self.v["smtp_port"], width=70, height=32, justify="center", corner_radius=8,
                     fg_color=C["card2"], border_color=C["border"], text_color=C["text"]).pack(side="left")
        self.v_sec = tk.StringVar(value="SSL")
        ctk.CTkSegmentedButton(pf, values=["SSL", "STARTTLS"], variable=self.v_sec, font=F(12),
                               selected_color=C["accent"], selected_hover_color=C["accent_hover"]).pack(side="left", padx=8)
        tf = ctk.CTkFrame(g, fg_color="transparent")
        tf.grid(row=6, column=0, columnspan=4, sticky="w", pady=(10, 0))
        ghost_button(tf, "Bağlantıyı test et", self.smtp_test, width=170, height=34).pack(side="left")
        self.l_smtp = ctk.CTkLabel(tf, text="", font=F(12, True), text_color=C["muted"], wraplength=380, justify="left")
        self.l_smtp.pack(side="left", padx=10)

        f = card(3, 0, "Görünüm ve kayıtlar")
        self.v_theme = tk.StringVar()
        tr = ctk.CTkFrame(f, fg_color="transparent")
        tr.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(tr, text="Tema", font=F(13), text_color=C["text"]).pack(side="left", padx=(0, 12))
        ctk.CTkSegmentedButton(tr, values=["Açık", "Koyu", "Sistem"], variable=self.v_theme, font=F(12),
                               selected_color=C["accent"], selected_hover_color=C["accent_hover"],
                               command=self.theme_changed).pack(side="left")
        br = ctk.CTkFrame(f, fg_color="transparent")
        br.grid(row=1, column=0, sticky="w", pady=(14, 0))
        ghost_button(br, "Günlüğü göster", self.show_log, width=140, height=34).pack(side="left", padx=(0, 8))
        ghost_button(br, "Veri klasörünü aç", self.open_data, width=150, height=34).pack(side="left")
        ctk.CTkButton(f, text="\"Gönderildi\" kayıtlarını sıfırla", height=34, corner_radius=10, font=F(13),
                      fg_color="transparent", border_width=1, border_color=C["danger_soft"], text_color=C["danger"],
                      hover_color=C["danger_soft"], command=self.reset).grid(row=2, column=0, sticky="w", pady=(10, 0))

        h = card(3, 1, "Lisans", "MC Yönetim > Lisans Paneli'nden verilen lisans. Süre, kanallar ve cihazlar oradan yönetilir.")
        from lisans_ui import lisans_karti
        self.lic = lisans_karti(h, app)
        self.lic.pack(fill="x")

    def _resize(self, e):
        cols = 2 if e.width > 1280 else 1
        if cols == self.cols:
            return
        self.cols = cols
        for i, c in enumerate(self.cards):
            c.grid_configure(row=i // cols, column=i % cols)
        self.wrap.columnconfigure(1, weight=1 if cols == 2 else 0, uniform="c" if cols == 2 else "")

    def smtp_preset(self, host, port, sec):
        self.v["smtp_host"].set(host)
        self.v["smtp_port"].set(str(port))
        self.v_sec.set("SSL" if sec == "ssl" else "STARTTLS")

    def _auto_preset(self):
        from mailer import guess_preset
        if not self.v["smtp_host"].get().strip():
            p = guess_preset(self.v["smtp_user"].get().strip())
            if p:
                self.smtp_preset(*p)

    def smtp_test(self):
        self.save(quiet=True)
        self.l_smtp.configure(text="Bağlanılıyor…", text_color=C["muted"])
        import threading
        from mailer import EmailSender

        def job():
            ok, msg = EmailSender(lambda m: None, self.app.s).test()
            self.app.after(0, lambda: self.l_smtp.configure(
                text=("✓ " if ok else "✕ ") + msg, text_color=C["accent_text"] if ok else C["danger"]))
        threading.Thread(target=job, daemon=True).start()

    def on_show(self):
        s = self.app.s
        try:
            self.lic.yaz()
        except Exception:
            pass
        for key in ("smtp_user", "smtp_name", "smtp_host"):
            self.v[key].set(getattr(s, key))
        self.v["smtp_port"].set(str(s.smtp_port))
        self.v_sec.set("SSL" if s.smtp_security == "ssl" else "STARTTLS")
        self.e_pass.delete(0, "end")
        self.e_pass.configure(placeholder_text="kayıtlı (değiştirmek için yazın)" if s.smtp_pass else "")
        for key in ("min_delay", "max_delay", "break_every", "break_min", "break_max", "daily_limit",
                    "hour_start", "hour_end", "folder", "country_code"):
            self.v[key].set(str(getattr(s, key)))
        self.v["open_wait"].set(str(s.open_wait).rstrip("0").rstrip("."))
        self.v_hours.set(s.use_hours)
        self.v_hide.set(s.hide_browser)
        self.v_theme.set({"dark": "Koyu", "system": "Sistem"}.get(s.theme, "Açık"))

    def on_hide(self):
        self.save(quiet=True)

    def preset(self, mn, mx, ev):
        self.v["min_delay"].set(str(mn))
        self.v["max_delay"].set(str(mx))
        self.v["break_every"].set(str(ev))
        self.app.toast.show("Hız ayarı uygulandı")

    def pick_folder(self):
        p = filedialog.askdirectory(title="Dosyaların bulunduğu klasör")
        if p:
            self.v["folder"].set(p)

    def theme_changed(self, v):
        mode = {"Koyu": "dark", "Sistem": "system"}.get(v, "light")
        ctk.set_appearance_mode(mode)
        self.app.s.theme = mode
        self.app.store.save_settings(self.app.s)
        self.app._theme_label()
        self.app.after(80, self.app.apply_tree_style)

    def save(self, quiet=False):
        s = self.app.s
        try:
            vals = {k: int(self.v[k].get()) for k, _l, _u in self.FIELDS}
        except ValueError:
            if not quiet:
                messagebox.showwarning(TITLE, "Sayı alanlarına sadece rakam yazın.")
            return
        hm = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
        s.min_delay, s.max_delay = sorted((max(10, vals["min_delay"]), max(10, vals["max_delay"])))
        s.break_min, s.break_max = sorted((max(1, vals["break_min"]), max(1, vals["break_max"])))
        s.break_every = max(0, vals["break_every"])
        s.daily_limit = max(1, vals["daily_limit"])
        s.use_hours = bool(self.v_hours.get())
        if hm.match(self.v["hour_start"].get().strip()):
            s.hour_start = self.v["hour_start"].get().strip()
        if hm.match(self.v["hour_end"].get().strip()):
            s.hour_end = self.v["hour_end"].get().strip()
        s.folder = self.v["folder"].get().strip()
        s.hide_browser = bool(self.v_hide.get())
        try:
            s.open_wait = min(20.0, max(1.5, float(self.v["open_wait"].get().replace(",", "."))))
        except ValueError:
            pass
        s.smtp_user = self.v["smtp_user"].get().strip()
        s.smtp_name = self.v["smtp_name"].get().strip()
        s.smtp_host = self.v["smtp_host"].get().strip()
        try:
            s.smtp_port = int(self.v["smtp_port"].get().strip() or 465)
        except ValueError:
            pass
        s.smtp_security = "ssl" if self.v_sec.get() == "SSL" else "starttls"
        pw = self.e_pass.get()
        if pw:
            s.smtp_pass = protect(pw.replace(" ", ""))
            self.e_pass.delete(0, "end")
            self.e_pass.configure(placeholder_text="kayıtlı (değiştirmek için yazın)")
        cc = re.sub(r"\D", "", self.v["country_code"].get()) or "90"
        cc_changed = cc != s.country_code
        s.country_code = cc
        self.app.store.save_settings(s)
        if cc_changed and s.excel_path and Path(s.excel_path).exists():
            self.app.load_excel(s.excel_path, quiet=True)
        if not quiet:
            self.app.toast.show("Ayarlar kaydedildi")

    def reset(self):
        if messagebox.askyesno(TITLE, "\"Gönderildi\" kayıtları silinsin mi?\nListedeki herkes yeniden "
                                      "seçilebilir hale gelir. Kampanya geçmişi silinmez."):
            self.app.store.reset_campaign()
            if self.app.s.excel_path and Path(self.app.s.excel_path).exists():
                self.app.load_excel(self.app.s.excel_path, quiet=True)
            self.app.toast.show("Kayıtlar sıfırlandı")

    def open_data(self):
        if hasattr(os, "startfile"):
            os.startfile(app_dir())

    def show_log(self):
        top = ctk.CTkToplevel(self.app)
        top.title("Günlük")
        top.geometry("720x460")
        top.configure(fg_color=C["bg"])
        top.after(300, lambda: _icon(top))
        box = ctk.CTkTextbox(top, font=ctk.CTkFont(family="Consolas", size=12), wrap="word", fg_color=C["card"],
                             text_color=C["text"])
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.insert("1.0", "\n".join(reversed(self.app.logs)) or "Henüz kayıt yok.")
        box.configure(state="disabled")
        top.after(200, top.lift)


def _icon(win):
    try:
        win.iconbitmap(resource_path("app.ico"))
    except Exception:
        pass


# =====================================================================================
# KÖŞE PANELİ

class MiniPanel(ctk.CTkToplevel):
    """Gönderim sırasında ekranın köşesinde her zaman üstte duran küçük durum paneli."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("WA Toplu Gönderim")
        self.configure(fg_color="#111B21")
        self.resizable(False, False)
        w = int(390 * app.k)
        x = self.winfo_screenwidth() - w - 24
        self.geometry(f"390x206+{x}+70")
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self.show_main)
        self.after(300, lambda: _icon(self))

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 0))
        ctk.CTkLabel(head, text="●", text_color="#00A884", font=F(14)).pack(side="left")
        method = "WhatsApp Web" if app.s.method == "web" else "WhatsApp Masaüstü"
        ctk.CTkLabel(head, text=f"  Gönderiliyor  •  {method}", font=F(12, True), text_color="#E9EDEF").pack(side="left")
        self.l_frac = ctk.CTkLabel(head, text="", font=F(12), text_color="#8696A0")
        self.l_frac.pack(side="right")
        self.l_prog = ctk.CTkLabel(self, text="Hazırlanıyor…", font=F(16, True), text_color="#FFFFFF", anchor="w")
        self.l_prog.pack(fill="x", padx=16, pady=(6, 0))
        self.l_count = ctk.CTkLabel(self, text="", font=F(12), text_color="#06CF9C", anchor="w")
        self.l_count.pack(fill="x", padx=16)
        self.pb = ctk.CTkProgressBar(self, height=6, progress_color="#00A884", fg_color="#26323B")
        self.pb.set(0)
        self.pb.pack(fill="x", padx=16, pady=(6, 8))
        self.l_hint = ctk.CTkLabel(self, text="", font=F(11, True), text_color="#8696A0", anchor="w",
                                   corner_radius=6, fg_color="#1D2830")
        self.l_hint.pack(fill="x", padx=16, ipady=3)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(10, 12))
        ctk.CTkButton(row, text="Durdur", width=90, height=32, font=F(13, True), fg_color="#E5484D",
                      hover_color="#C93A3F", command=app.stop_now).pack(side="right")
        self.b_pause = ctk.CTkButton(row, text="Duraklat", width=90, height=32, font=F(12), fg_color="#1D2830",
                                     hover_color="#26323B", text_color="#E9EDEF", command=self.pause)
        self.b_pause.pack(side="right", padx=6)
        ctk.CTkButton(row, text="Ana pencere", width=100, height=32, font=F(12), fg_color="transparent",
                      border_width=1, border_color="#26323B", text_color="#E9EDEF", hover_color="#1D2830",
                      command=self.show_main).pack(side="right")

    def pause(self):
        paused = self.app.toggle_pause()
        self.b_pause.configure(text="Devam" if paused else "Duraklat")
        live = self.app.pages["live"]
        live.b_pause.configure(text="▶   Devam et" if paused else "❚❚   Duraklat")

    def update_progress(self, text, frac):
        parts = (text or "").split("  •  ", 1)
        if len(parts) == 2:
            self.l_frac.configure(text=parts[0])
            self.l_prog.configure(text=parts[1])
        elif text:
            self.l_prog.configure(text=text)
        if frac is not None:
            self.pb.set(max(0.0, min(1.0, frac)))

    def set_hint(self, text, level):
        colors = {"ok": ("#5DDB9E", "#12352F"), "warn": ("#F5A524", "#3A2E15"),
                  "busy": ("#F28B82", "#3A1E22"), "info": ("#8696A0", "#1D2830")}
        fg, bg = colors.get(level, colors["info"])
        self.l_hint.configure(text=("  " + tk_safe(text)) if text else "", text_color=fg, fg_color=bg)

    def show_main(self):
        self.app.deiconify()
        self.app.lift()
