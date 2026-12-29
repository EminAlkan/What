"""Lisans penceresi, üst şerit (lisans uyarısı / duyuru / yeni sürüm) ve güncelleme kurulumu."""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import tkinter as tk
import webbrowser
from pathlib import Path

import customtkinter as ctk

import lisans as L
from surum import SURUM
from ui_theme import C, F, ghost_button, primary_button

TITLE = "WA Toplu Gönderim"


def pano(win) -> str:
    try:
        return win.clipboard_get()
    except Exception:
        return ""


class LisansPenceresi(ctk.CTkToplevel):
    """İlk açılışta kod girişi; lisans geçersizse kilit ekranı. Pencere kapatılırsa program kapanır."""

    def __init__(self, app, on_ok):
        super().__init__(app)
        self.app, self.on_ok, self.lis = app, on_ok, app.lis
        self.title(TITLE + " — Lisans")
        self.geometry("520x600")
        self.resizable(False, False)
        self.configure(fg_color=C["bg"])
        self.protocol("WM_DELETE_WINDOW", self.kapat)
        try:
            from wa_toplu import set_icon
            set_icon(self)
        except Exception:
            pass

        w = ctk.CTkFrame(self, fg_color="transparent")
        w.pack(fill="both", expand=True, padx=28, pady=22)
        ctk.CTkLabel(w, text="WA Toplu Gönderim", font=F(22, True), text_color=C["text"]).pack(pady=(8, 2))
        self.l_sub = ctk.CTkLabel(w, text="Kullanmaya başlamak için lisans kodunuzu girin", font=F(13),
                                  text_color=C["muted"])
        self.l_sub.pack()

        self.lock = ctk.CTkFrame(w, fg_color=C["danger_soft"], corner_radius=14)
        self.l_lt = ctk.CTkLabel(self.lock, text="", font=F(16, True), text_color=C["danger"], anchor="w")
        self.l_lt.pack(fill="x", padx=16, pady=(14, 2))
        self.l_lm = ctk.CTkLabel(self.lock, text="", font=F(13), text_color=C["text"], justify="left",
                                 wraplength=420, anchor="w")
        self.l_lm.pack(fill="x", padx=16)
        self.b_retry = primary_button(self.lock, "Tekrar dene", self.tekrar)
        self.b_retry.pack(fill="x", padx=16, pady=(10, 14))

        card = ctk.CTkFrame(w, fg_color=C["card"], corner_radius=14, border_width=1, border_color=C["border"])
        card.pack(fill="x", pady=(18, 0))
        self.card = card
        self.l_ct = ctk.CTkLabel(card, text="Lisans kodu", font=F(14, True), text_color=C["text"], anchor="w")
        self.l_ct.pack(fill="x", padx=16, pady=(14, 6))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16)
        self.e = ctk.CTkEntry(row, height=42, corner_radius=10, font=("Consolas", 15),
                              placeholder_text="ör. K7P2QX@lisans-merkez-default-rtdb",
                              fg_color=C["card2"], border_color=C["border"], text_color=C["text"])
        self.e.pack(side="left", fill="x", expand=True)
        self.e.bind("<Return>", lambda ev: self.etkinlestir())
        ghost_button(row, "Yapıştır", lambda: self.yapistir(True), width=90, height=42).pack(side="left", padx=(8, 0))
        self.l_err = ctk.CTkLabel(card, text="", font=F(12), text_color=C["danger"], justify="left",
                                  wraplength=430, anchor="w")
        self.l_err.pack(fill="x", padx=16, pady=(6, 0))
        self.b_ok = primary_button(card, "Etkinleştir", self.etkinlestir, height=46)
        self.b_ok.pack(fill="x", padx=16, pady=(8, 8))
        ctk.CTkLabel(card, text="Kodu satıcınız WhatsApp ile gönderir. Mesajdaki kodu kopyalayın; pencere açılınca "
                                "kutu kendiliğinden dolar. Kod bir kez girilir; internet olmadan da 30 gün çalışır.",
                     font=F(12), text_color=C["muted"], justify="left", wraplength=440).pack(fill="x", padx=16, pady=(0, 14))

        self.b_contact = ghost_button(w, "Satıcıyla iletişim (WhatsApp)", self.iletisim)
        self.l_ver = ctk.CTkLabel(w, text="", font=F(11), text_color=C["muted"])
        self.l_ver.pack(side="bottom", pady=(8, 0))

        self.goster()
        self.after(200, self.ilk)
        self.lift()
        self.focus_force()
        self.grab_set()

    # ------------------------------------------------------------------
    def goster(self):
        d = self.lis.durum()
        if d.tur == L.Durum.KILIT:
            self.lock.pack(fill="x", pady=(18, 0), before=self.card)
            self.l_lt.configure(text=d.baslik)
            self.l_lm.configure(text=d.metin + "\n\nKişi listeleriniz ve geçmişiniz silinmedi; lisans yenilenince "
                                               "kaldığınız yerden devam edersiniz.")
            self.l_ct.configure(text="Farklı bir kod girin")
            self.l_sub.configure(text=(self.lis.kayit or {}).get("ad") or "Lisans kontrolü")
        else:
            self.lock.pack_forget()
        if self.lis.destek_link():
            self.b_contact.pack(pady=(12, 0))
        else:
            self.b_contact.pack_forget()
        self.l_ver.configure(text=f"Sürüm {SURUM}" + (f"  •  Firma kodu {self.lis.kod}" if self.lis.kod else ""))

    def ilk(self):
        a = L.kurulum_ayari()
        if a and not self.lis.kod:
            k = L.kod_temiz(a.get("kod"))
            h = str(a.get("merkez", "")).removeprefix("https://").removesuffix(".firebaseio.com").removesuffix(".firebasedatabase.app")
            self.e.insert(0, f"{k}@{h}" if h else k)
            if a.get("ad"):
                self.l_sub.configure(text=f"Bu kurulum {a['ad']} için hazırlandı")
            if self.lis.v.get("denenen") != k:          # kurulumdaki kod: bir kez kendiliğinden dene
                self.calis(lambda: self.lis.otomatik_dene(), otomatik=True)
                return
        self.yapistir(False)

    def yapistir(self, elle: bool):
        m = L.kod_bul(pano(self))
        if m:
            self.e.delete(0, "end")
            self.e.insert(0, m)
            self.l_err.configure(text="")
        elif elle:
            self.l_err.configure(text="Panoda lisans kodu bulunamadı. Satıcınızın mesajındaki kodu kopyalayın.")

    def etkinlestir(self):
        g = self.e.get().strip()
        if not g:
            self.l_err.configure(text="Lisans kodunu girin.")
            return
        a = L.kurulum_ayari() or {}
        self.calis(lambda: (True, self._dene(g, a.get("merkez", ""))))

    def _dene(self, g, merkez):
        try:
            self.lis.etkinlestir(g, merkez)
            return ""
        except ValueError as e:
            return str(e)

    def calis(self, is_, otomatik=False):
        self.b_ok.configure(state="disabled", text="Kontrol ediliyor…")
        self.l_err.configure(text="")

        def bg():
            denendi, hata = is_()
            self.after(0, lambda: self.bitti(denendi, hata))
        threading.Thread(target=bg, daemon=True).start()

    def bitti(self, denendi, hata):
        self.b_ok.configure(state="normal", text="Etkinleştir")
        if hata:
            self.l_err.configure(text=hata)
            self.goster()
            return
        if self.lis.izinli():
            k = self.lis.kayit or {}
            self.app.toast.show(f"Lisans etkinleşti: {k.get('ad', '')}", "accent", ms=3500)
            self.kapat(tamam=True)
        else:
            self.goster()

    def tekrar(self):
        self.b_retry.configure(state="disabled", text="Kontrol ediliyor…")

        def bg():
            self.lis.denetle(zorla=True)
            self.after(0, son)

        def son():
            self.b_retry.configure(state="normal", text="Tekrar dene")
            if self.lis.izinli():
                self.kapat(tamam=True)
            else:
                self.goster()
                self.l_err.configure(text="Lisans hâlâ geçerli değil.")
        threading.Thread(target=bg, daemon=True).start()

    def iletisim(self):
        l = self.lis.destek_link()
        if l:
            webbrowser.open(l)

    def kapat(self, tamam=False):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
        if tamam:
            self.on_ok()
        else:
            self.app.destroy()


class UstSerit(ctk.CTkFrame):
    """İçerik alanının üstünde: yeni sürüm (Güncelle / Sonra), lisans uyarısı ya da duyuru."""

    def __init__(self, app):
        super().__init__(app.content, fg_color=C["info_soft"], corner_radius=12, height=1)
        self.app = app
        self.l = ctk.CTkLabel(self, text="", font=F(13, True), anchor="w", justify="left", wraplength=760)
        self.l.pack(side="left", fill="x", expand=True, padx=(16, 8), pady=10)
        self.b2 = ghost_button(self, "Sonra", self._b2, width=80, height=32)
        self.b2.pack(side="right", padx=(4, 10))
        self.b1 = primary_button(self, "Güncelle", self._b1, width=110, height=32, font=F(13, True))
        self.b1.pack(side="right")
        self.f1 = self.f2 = None
        self.gorunur = False

    def goster(self, metin, tur="info", b1=None, f1=None, b2=None, f2=None):
        self.configure(fg_color=C[{"info": "info_soft", "warn": "warn_soft", "danger": "danger_soft", "accent": "accent_soft"}[tur]])
        self.l.configure(text=metin, text_color=C[{"info": "info", "warn": "warn", "danger": "danger", "accent": "accent_text"}[tur]])
        for b, t in ((self.b1, b1), (self.b2, b2)):
            if t:
                b.configure(text=t, state="normal")
        self.b2.pack_forget()
        self.b1.pack_forget()
        if b2:
            self.b2.pack(side="right", padx=(4, 10))
        if b1:
            self.b1.pack(side="right", padx=(0, 0 if b2 else 10))
        self.f1, self.f2 = f1, f2
        if not self.gorunur:
            first = next((w for w in self.app.content.winfo_children() if w is not self and w.winfo_manager()), None)
            self.pack(fill="x", padx=28, pady=(14, 0), before=first) if first else self.pack(fill="x", padx=28, pady=(14, 0))
            self.gorunur = True

    def gizle(self):
        if self.gorunur:
            self.pack_forget()
            self.gorunur = False

    def _b1(self):
        if self.f1:
            self.f1()

    def _b2(self):
        if self.f2:
            self.f2()


class Guncelleyici:
    """Açılışta duyuru kaydına bakar; yeni sürüm varsa şeritte sorar, indirir, /SILENT /GUNCELLE ile kurar."""

    def __init__(self, app):
        self.app, self.lis = app, app.lis
        self.g = None
        self.otomatik = bool(os.environ.get("WT_GUNCELLEME_ADRES")) and os.environ.get("WT_GUNCELLEME_OTOMATIK") == "1"

    def baslat(self):
        def bg():
            d = L.duyuru_al(self.lis)
            self.app.after(0, lambda: self.sonuc(d))
        threading.Thread(target=bg, daemon=True).start()

    def sonuc(self, d):
        g = self.lis.guncelleme(d) if d else None
        if g and os.environ.get("WT_GUNCELLEME_ADRES") and not g["link"].startswith(("https://", "http://")):
            g = None
        self.g = g
        if g and self.lis.guncelleme_sorulsun(g["surum"]):
            self.app.serit.goster(f"Yeni sürüm var: {g['surum']}   (bu bilgisayarda {SURUM})"
                                  + (f"\n{g['notlar'][:160]}" if g["notlar"] else ""),
                                  "accent", "Güncelle", self.guncelle, "Sonra", self.sonra)
            if self.otomatik:
                self.app.after(500, self.guncelle)
        else:
            self.app.lisans_seridi()

    def sonra(self):
        if self.g:
            self.lis.guncelleme_not(self.g["surum"], "sonra")
        self.app.lisans_seridi(zorla_gizle=True)

    def guncelle(self):
        g = self.g
        if not g:
            return
        if self.app.busy() and self.app.campaign_id:
            self.app.toast.show("Önce gönderimi bitirin ya da durdurun", "warn")
            return
        self.lis.guncelleme_not(g["surum"], "denendi")
        s = self.app.serit
        s.goster(f"Sürüm {g['surum']} indiriliyor…", "accent")
        hedef = Path(tempfile.gettempdir()) / f"WaToplu-Guncelleme-{g['surum']}.exe"

        def ilerleme(n, top):
            t = f"Sürüm {g['surum']} indiriliyor… " + (f"%{n * 100 // top}" if top else f"{n // 1048576} MB")
            self.app.after(0, lambda: s.l.configure(text=t))

        def bg():
            hata = L.guncelleme_indir(g["link"], hedef, ilerleme)
            self.app.after(0, lambda: self.indi(hata, hedef))
        threading.Thread(target=bg, daemon=True).start()

    def indi(self, hata, hedef):
        if hata:
            self.app.serit.goster(f"Güncelleme indirilemedi: {hata}", "danger", "Tekrar dene", self.guncelle,
                                  "Kapat", lambda: self.app.serit.gizle())
            return
        self.app.serit.goster("Güncelleme kuruluyor; program birazdan yeniden açılacak…", "accent")
        try:
            subprocess.Popen([str(hedef), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/GUNCELLE"],
                             close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        except Exception as e:
            self.app.serit.goster(f"Kurulum başlatılamadı: {e}", "danger", "Kapat", lambda: self.app.serit.gizle())
            return
        self.app.after(800, self.app.cikis_guncelleme)


def lisans_karti(parent, app):
    """Ayarlar sayfasında lisans bilgisi ve düğmeleri."""
    from ui_theme import pill_button
    f = ctk.CTkFrame(parent, fg_color="transparent")
    l1 = ctk.CTkLabel(f, text="", font=F(15, True), text_color=C["text"], anchor="w")
    l1.pack(fill="x")
    l2 = ctk.CTkLabel(f, text="", font=F(12), text_color=C["muted"], anchor="w", justify="left")
    l2.pack(fill="x", pady=(2, 8))
    row = ctk.CTkFrame(f, fg_color="transparent")
    row.pack(fill="x")

    def yaz():
        lis = app.lis
        l1.configure(text=(lis.kayit or {}).get("ad") or "Lisans yok")
        son = ""
        if lis.son_denetim:
            from datetime import datetime
            son = "\nSon kontrol: " + datetime.fromtimestamp(lis.son_denetim).strftime("%d.%m.%Y %H:%M")
        l2.configure(text=f"Firma kodu: {lis.kod or '—'}\n{lis.ozet()}{son}")

    def kontrol():
        def bg():
            app.lis.denetle(zorla=True)
            app.after(0, lambda: (yaz(), app.lisans_seridi(),
                                  app.toast.show("Lisans güncel" if app.lis.izinli() else "Lisans geçerli değil",
                                                 "accent" if app.lis.izinli() else "danger")))
        threading.Thread(target=bg, daemon=True).start()

    def degistir():
        from tkinter import messagebox
        if not messagebox.askyesno(TITLE, "Bu bilgisayardaki lisans kaldırılsın ve yeni kod girilsin mi?\n"
                                          "Kişi listeleri ve geçmiş silinmez."):
            return
        app.lis.cikis()
        app.lisans_iste()

    pill_button(row, "Kontrol et", kontrol, "accent", height=32, width=100).pack(side="left")
    pill_button(row, "Satıcıya yaz", lambda: app.lis.destek_link() and webbrowser.open(app.lis.destek_link()),
                height=32, width=110).pack(side="left", padx=6)
    pill_button(row, "Kodu değiştir", degistir, height=32, width=110).pack(side="left")
    f.yaz = yaz
    yaz()
    return f
