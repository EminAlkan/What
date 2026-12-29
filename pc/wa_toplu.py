"""
WA Toplu Gönderim - Windows masaüstü programı (sürüm 3).
Excel listesindeki kişilere WhatsApp Masaüstü ya da WhatsApp Web üzerinden
kişiye özel / ortak mesaj ve dosya gönderir.

Kaynak koddan çalıştırma:
    pip install selenium openpyxl customtkinter pillow tkinterdnd2
    python wa_toplu.py
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from core import (CampaignStore, Contact, Settings, Store, TemplateStore, load_contacts, ok_for,
                  resource_path, sent_key)
from ui_theme import C, SIDE, F, Toast, style_tree

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_BASE = TkinterDnD.DnDWrapper
    DND_OK = True
except Exception:  # sürükle-bırak isteğe bağlı
    DND_BASE = object
    DND_OK = False

TITLE = "WA Toplu Gönderim"
from surum import SURUM as APP_VERSION
EXCEL_EXT = {".xlsx", ".xlsm", ".csv"}


def tk_safe(s: str) -> str:
    """Tk'nin gösteremeyeceği karakterleri (bazı emojiler) ekranda gizler. Gönderimi etkilemez."""
    return "".join(ch for ch in s if ord(ch) < 0x10000)


def fix_text(s: str) -> str:
    """Tk'nin emoji için verdiği bölünmüş karakterleri birleştirir."""
    try:
        return s.encode("utf-16", "surrogatepass").decode("utf-16")
    except Exception:
        return s


def set_icon(win):
    try:
        win.iconbitmap(resource_path("app.ico"))
    except Exception:
        pass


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


# =====================================================================================

class App(ctk.CTk, DND_BASE):
    def __init__(self):
        from core import app_dir
        from lisans import Lisans
        self.lis = Lisans(app_dir())
        self.store = Store()
        self.s: Settings = self.store.load_settings()
        ctk.set_appearance_mode({"dark": "dark", "system": "system"}.get(self.s.theme, "light"))
        ctk.set_default_color_theme("green")
        super().__init__()
        self.title(TITLE)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1380, sw - 40)}x{min(880, sh - 90)}+20+20")
        self.minsize(1100, 680)
        if sw < 1440 or sh < 900:
            self.after(50, lambda: self.state("zoomed"))
        self.configure(fg_color=C["bg"])
        set_icon(self)

        self.campaigns = CampaignStore()
        self.templates = TemplateStore()
        self.contacts: list[Contact] = []
        self.list_name = ""
        self.checked: set[int] = set()
        self.logs: list[str] = []
        self.q: queue.Queue = queue.Queue()
        self.ui = QueueUI(self.q)
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.worker: threading.Thread | None = None
        self.wa = None          # WhatsApp Web göndericisi
        self.desk = None        # WhatsApp Masaüstü göndericisi
        self.panel = None       # gönderim sırasında köşe paneli
        self.campaign_id = ""
        self.job_contacts: list[Contact] = []
        self.toast = Toast(self)
        self.k = 1.0
        try:
            self.k = float(self._get_window_scaling())
        except Exception:
            pass

        self.pages = {}
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.pack(side="left", fill="both", expand=True)

        from pages import CampaignsPage, LivePage, SendPage, SettingsPage, TemplatesPage
        self.pages = {
            "send": SendPage(self.content, self),
            "live": LivePage(self.content, self),
            "campaigns": CampaignsPage(self.content, self),
            "templates": TemplatesPage(self.content, self),
            "settings": SettingsPage(self.content, self),
        }
        self.current = ""
        from lisans_ui import Guncelleyici, UstSerit
        self.serit = UstSerit(self)
        self.guncelleyici = Guncelleyici(self)
        self.apply_tree_style()
        self.show("send")

        if self.s.excel_path and Path(self.s.excel_path).exists():
            self.load_excel(self.s.excel_path, quiet=True)

        if DND_OK:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.drop_target_register(DND_FILES)
                self.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass
        self.bind("<Control-o>", lambda e: self.pick_excel())
        self.bind("<Control-Return>", lambda e: self.pages["send"].start())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(150, self.poll)

    # ------------------------------------------------------------------ kenar çubuğu

    def _build_sidebar(self):
        side = ctk.CTkFrame(self, fg_color=SIDE["bg"], corner_radius=0, width=214)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.side = side

        logo = ctk.CTkFrame(side, fg_color="transparent")
        logo.pack(fill="x", padx=18, pady=(22, 26))
        try:
            img = Image.open(resource_path("app.ico")).convert("RGBA").resize((64, 64))
            self._logo = ctk.CTkImage(light_image=img, dark_image=img, size=(36, 36))
            ctk.CTkLabel(logo, image=self._logo, text="").pack(side="left")
        except Exception:
            pass
        box = ctk.CTkFrame(logo, fg_color="transparent")
        box.pack(side="left", padx=10)
        ctk.CTkLabel(box, text="WA Toplu", font=F(17, True), text_color=SIDE["title"]).pack(anchor="w")
        ctk.CTkLabel(box, text="Gönderim", font=F(12), text_color=SIDE["text"]).pack(anchor="w")

        self.nav = {}
        for key, label in (("send", "✉    Yeni Gönderim"), ("campaigns", "▤    Kampanyalar"),
                           ("templates", "❏    Şablonlar"), ("settings", "⚙    Ayarlar")):
            row = ctk.CTkFrame(side, fg_color="transparent", height=46)
            row.pack(fill="x", padx=10, pady=2)
            row.pack_propagate(False)
            bar = ctk.CTkFrame(row, width=4, height=24, corner_radius=2, fg_color=SIDE["bg"])
            bar.pack(side="left", pady=11)
            b = ctk.CTkButton(row, text=label, anchor="w", height=44, corner_radius=10, font=F(14),
                              fg_color="transparent", hover_color=SIDE["hover"], text_color=SIDE["text"],
                              command=lambda k=key: self.show(k))
            b.pack(side="left", fill="x", expand=True, padx=(6, 0))
            self.nav[key] = (b, bar)

        spacer = ctk.CTkFrame(side, fg_color="transparent")
        spacer.pack(fill="both", expand=True)

        bottom = ctk.CTkFrame(side, fg_color="transparent")
        bottom.pack(fill="x", padx=16, pady=(0, 18))
        ctk.CTkLabel(bottom, text="GÖNDERİM YÖNTEMİ", font=F(10, True), text_color="#6B7C85").pack(anchor="w")
        self.v_method = tk.StringVar(value="Web" if self.s.method == "web" else "Masaüstü")
        self.seg_method = ctk.CTkSegmentedButton(
            bottom, values=["Masaüstü", "Web"], variable=self.v_method, font=F(12), height=32,
            fg_color="#16232B", unselected_color="#16232B", unselected_hover_color="#1F2E37",
            selected_color="#00A884", selected_hover_color="#008F72", text_color="#E9EDEF",
            command=lambda v: self.method_changed())
        self.seg_method.pack(fill="x", pady=(6, 8))
        self.l_conn = ctk.CTkButton(bottom, text="●  WhatsApp Web bağlı değil", height=30, corner_radius=8,
                                    font=F(12), fg_color="#16232B", hover_color="#1F2E37",
                                    text_color="#F28B82", anchor="w", command=self.connect_web)
        self.l_method_hint = ctk.CTkLabel(bottom, text="", font=F(11), text_color="#6B7C85",
                                          justify="left", wraplength=190, anchor="w")
        self.l_method_hint.pack(fill="x")
        self.b_theme = ctk.CTkButton(bottom, text="", height=32, corner_radius=8, font=F(12),
                                     fg_color="transparent", hover_color=SIDE["hover"], text_color=SIDE["text"],
                                     anchor="w", command=self.toggle_theme)
        self.b_theme.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(bottom, text=f"Sürüm {APP_VERSION}", font=F(11), text_color="#55656E").pack(
            anchor="w", pady=(6, 0))
        self.method_changed(initial=True)
        self._theme_label()

    def show(self, key: str):
        if key == "send" and self.busy() and self.campaign_id:
            key = "live"
        for k, (b, bar) in self.nav.items():
            sel = (k == key) or (k == "send" and key == "live")
            b.configure(fg_color=SIDE["sel"] if sel else "transparent",
                        text_color="#FFFFFF" if sel else SIDE["text"])
            bar.configure(fg_color="#00A884" if sel else SIDE["bg"])
        if self.current and self.current in self.pages:
            on_hide = getattr(self.pages[self.current], "on_hide", None)
            if on_hide:
                on_hide()
            self.pages[self.current].pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        self.current = key
        on_show = getattr(self.pages[key], "on_show", None)
        if on_show:
            on_show()

    def method_changed(self, initial=False):
        web = self.v_method.get() == "Web"
        self.s.method = "web" if web else "desktop"
        if web:
            self.l_conn.pack(fill="x", pady=(0, 6), before=self.l_method_hint)
            self.l_method_hint.configure(text="Tamamen arka planda çalışır, her mesajı doğrular.")
        else:
            self.l_conn.pack_forget()
            self.l_method_hint.configure(text="WhatsApp uygulamasıyla hızlı gönderir. Arada bilgisayarı kullanabilirsiniz.")
        if not initial:
            self.store.save_settings(self.s)
            if "send" in self.pages:
                self.pages["send"].refresh_summary()

    def set_login(self, state):
        look = {"off": ("●  WhatsApp Web bağlı değil", "#F28B82"),
                "qr": ("●  QR kodu okutun", "#FBBC04"),
                "on": ("●  WhatsApp Web bağlı", "#5DDB9E")}.get(state)
        if look:
            self.l_conn.configure(text=look[0], text_color=look[1])

    def connect_web(self):
        if self.wa is not None and self.wa.alive() and self.l_conn.cget("text").endswith("bağlı"):
            self.wa.show()
            return
        if self.busy():
            return

        def job():
            self.ui.login("qr")
            ok = self._get_wa().wait_login(self.stop)
            self.ui.login("on" if ok else "off")
        self.toast.show("Tarayıcı açılıyor… QR kodu telefonla okutun")
        self.campaign_id = ""
        self.run_bg(job)

    # ------------------------------------------------------------------ tema

    def _theme_label(self):
        dark = ctk.get_appearance_mode() == "Dark"
        self.b_theme.configure(text="☀    Açık tema" if dark else "☾    Koyu tema")

    def toggle_theme(self):
        dark = ctk.get_appearance_mode() == "Dark"
        ctk.set_appearance_mode("light" if dark else "dark")
        self.s.theme = "light" if dark else "dark"
        self.store.save_settings(self.s)
        self._theme_label()
        self.after(80, self.apply_tree_style)

    def apply_tree_style(self):
        style_tree(self, int(34 * self.k))
        for p in self.pages.values():
            fn = getattr(p, "on_theme", None)
            if fn:
                fn()

    # ------------------------------------------------------------------ liste

    def pick_excel(self):
        p = filedialog.askopenfilename(title="Kişi listesi", filetypes=[
            ("Excel / CSV", "*.xlsx *.xlsm *.csv"), ("Tüm dosyalar", "*.*")])
        if p:
            self.load_excel(p)

    def load_excel(self, path: str, quiet: bool = False):
        try:
            contacts, warnings = load_contacts(path, self.s.country_code)
        except PermissionError:
            messagebox.showerror(TITLE, "Dosya okunamadı. Excel'de açıksa kapatıp tekrar deneyin.")
            return
        except Exception as e:
            messagebox.showerror(TITLE, f"Dosya okunamadı:\n{e}")
            return
        self.s.excel_path = path
        old = self.s.recent if isinstance(self.s.recent, list) else []
        self.s.recent = [path] + [p for p in old if p != path and Path(p).exists()][:4]
        self.store.save_settings(self.s)
        self.set_contacts(contacts, Path(path).name)
        if not quiet:
            self.toast.show(f"{len(contacts)} kişi yüklendi")
            if warnings:
                messagebox.showwarning(TITLE, "Listede uyarılar var:\n\n" + "\n".join(warnings[:30]))

    def set_contacts(self, contacts: list[Contact], name: str, check_all: bool = False):
        self.contacts = contacts
        self.list_name = name
        self.recheck(check_all)
        self.pages["send"].on_contacts()

    def recheck(self, check_all: bool = False):
        ch = self.s.channel
        self.checked = {c.row for c in self.contacts
                        if ok_for(c, ch) and (check_all or not self.store.is_sent(sent_key(c, ch)))}

    def _on_drop(self, event):
        try:
            paths = list(self.tk.splitlist(event.data))
        except Exception:
            paths = [event.data]
        for p in paths:
            if Path(p).suffix.lower() in EXCEL_EXT:
                self.show("send")
                self.load_excel(p)
                return
        if paths and Path(paths[0]).is_file():
            self.s.common_file = paths[0]
            self.s.mode = "file"
            self.pages["send"].on_common_file()
            self.toast.show(f"Ortak dosya eklendi: {Path(paths[0]).name}")

    # ------------------------------------------------------------------ gönderim

    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def _get_wa(self):
        if self.wa is None:
            from sender import WhatsAppWeb  # selenium yüklemesi uzun sürer; ilk kullanımda
            self.wa = WhatsAppWeb(self.ui.log)
        return self.wa

    def get_sender(self):
        if self.s.channel == "email":
            from mailer import EmailSender
            return EmailSender(self.ui.log, self.s)
        if self.s.method == "web":
            return self._get_wa()
        from desktop import WhatsAppDesktop
        self.desk = WhatsAppDesktop(self.ui.log, self.s.open_wait)
        return self.desk

    def run_bg(self, target):
        def wrapper():
            try:
                target()
            except Exception as e:
                self.ui.log(f"❌ {e}")
                self.ui.log(traceback.format_exc(limit=3))
            finally:
                self.q.put(("done", None))
        self.stop.clear()
        self.pause.clear()
        self.worker = threading.Thread(target=wrapper, daemon=True)
        self.worker.start()

    # ------------------------------------------------------------------ lisans

    def basla(self):
        """Normal açılış: lisans geçerliyse doğrudan, değilse önce lisans penceresi.
        Güncelleme her durumda denetlenir (süresi dolmuş müşteri de yeni sürümü kurabilsin)."""
        self.guncelleyici.baslat()
        if self.lis.izinli():
            self.lisans_tamam()
        else:
            self.lisans_iste()

    def lisans_iste(self):
        from lisans_ui import LisansPenceresi
        self.withdraw()
        LisansPenceresi(self, self.lisans_tamam)

    def lisans_tamam(self):
        self.deiconify()
        if not (self.serit.gorunur and self.guncelleyici.g):
            self.lisans_seridi()

        def bg():
            self.lis.denetle()
            self.after(0, sonra)

        def sonra():
            if not self.lis.izinli() and not (self.busy() and self.campaign_id):
                self.lisans_iste()
                return
            if not (self.serit.gorunur and self.guncelleyici.g):
                self.lisans_seridi()
        threading.Thread(target=bg, daemon=True).start()
        self.after(3 * 3600 * 1000, self._denetim_dongu)

    def _denetim_dongu(self):
        def bg():
            self.lis.denetle()
            self.after(0, lambda: self.lisans_iste() if not self.lis.izinli() and not self.busy() else None)
        threading.Thread(target=bg, daemon=True).start()
        self.after(3 * 3600 * 1000, self._denetim_dongu)

    def lisans_seridi(self, zorla_gizle=False):
        """Lisans uyarısı ya da panelden gelen duyuru (yeni sürüm şeridi yoksa)."""
        import webbrowser
        d, dy = self.lis.durum(), self.lis.duyuru()
        if d.tur == "uyari":
            l = self.lis.destek_link()
            self.serit.goster(d.metin, "danger" if d.kritik else "warn",
                              "Satıcıya yaz" if l else None, (lambda: webbrowser.open(l)) if l else None,
                              "Kapat", self.serit.gizle)
        elif dy:
            ton = {"kritik": "danger", "uyari": "warn"}.get(dy.get("ton"), "info")
            self.serit.goster(dy.get("mesaj", ""), ton, None, None, "Kapat",
                              lambda: (self.lis.duyuru_kapat(dy), self.serit.gizle()))
        else:
            self.serit.gizle()

    def lisans_uygun(self, s) -> bool:
        from lisans import OZ_EPOSTA, OZ_WHATSAPP
        if not self.lis.izinli():
            self.lisans_iste()
            return False
        oz, ad = (OZ_EPOSTA, "E-posta") if s.channel == "email" else (OZ_WHATSAPP, "WhatsApp")
        if not self.lis.oz(oz):
            messagebox.showwarning(TITLE, f"{ad} gönderimi lisansınızda yok.\nEklemek için satıcınızla görüşün.")
            return False
        return True

    def cikis_guncelleme(self):
        """Güncelleme kurulumu başladı: program kapanır, kurulum bitince yeniden açılır."""
        self.stop.set()
        try:
            self.pages["send"].collect()
            self.store.save_settings(self.s)
        except Exception:
            pass
        if self.wa:
            try:
                self.wa.quit()
            except Exception:
                pass
        self.destroy()

    def start_campaign(self, contacts: list[Contact]):
        from sender import run_campaign
        from lisans import OZ_DOSYA
        import dataclasses
        if not self.lisans_uygun(self.s):
            return
        s = self.s
        if s.mode == "file" and not self.lis.oz(OZ_DOSYA):
            s = dataclasses.replace(s, mode="text", match_by_name=False)
            self.toast.show("Dosya gönderimi lisansınızda yok; yalnız mesaj gidecek", "warn", ms=4000)
        self.store.save_settings(self.s)
        self.job_contacts = contacts
        self.campaign_id = self.campaigns.start(self.list_name or "Liste", s, contacts)
        sender = self.get_sender()
        self.pages["live"].begin(contacts, s)
        self.run_bg(lambda: run_campaign(s, contacts, self.store, sender, self.stop, self.ui, self.pause))
        self.show("live")
        if s.channel == "whatsapp" and s.method == "desktop":
            self.show_panel()

    def stop_now(self):
        self.stop.set()
        self.pause.clear()

    def toggle_pause(self) -> bool:
        if self.pause.is_set():
            self.pause.clear()
        else:
            self.pause.set()
        return self.pause.is_set()

    def retry(self, cid: str, statuses: set[str]):
        camp = self.campaigns.get(cid)
        if not camp:
            return
        contacts = self.campaigns.contacts_with(cid, statuses)
        if not contacts:
            self.toast.show("Yeniden gönderilecek kişi yok", "warn")
            return
        label = "hatalılar" if statuses == {"error"} else "tekrar"
        send = self.pages["send"]
        send.v_channel.set("E-posta" if camp.get("channel") == "email" else "WhatsApp")
        send.channel_changed()
        self.set_contacts(contacts, f"{camp['list_name']} ({label})", check_all=True)
        if camp.get("message"):
            self.pages["send"].set_message(camp["message"])
        self.show("send")
        self.toast.show(f"{len(contacts)} kişi yeniden gönderime hazır")

    # ------------------------------------------------------------------ köşe paneli

    def show_panel(self):
        from pages import MiniPanel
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

    # ------------------------------------------------------------------ döngü

    def append_log(self, msg: str):
        self.logs.append(f"{datetime.now():%H:%M:%S}  {tk_safe(msg)}")
        self.logs = self.logs[-2000:]

    def poll(self):
        live = self.pages["live"]
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.append_log(val)
                    live.on_log(val)
                elif kind == "progress":
                    live.on_progress(*val)
                    if self.panel is not None and self.panel.winfo_exists():
                        self.panel.update_progress(tk_safe(val[0]), val[1])
                elif kind == "countdown":
                    live.on_countdown(val)
                    if self.panel is not None and self.panel.winfo_exists():
                        self.panel.l_count.configure(text=val)
                elif kind == "status":
                    row, st, text = val
                    live.on_status(row, st, text)
                    if self.campaign_id:
                        self.campaigns.record(self.campaign_id, row, st, text)
                    if st == "ok":
                        self.checked.discard(row)
                elif kind == "hint":
                    live.on_hint(*val)
                    if self.panel is not None and self.panel.winfo_exists():
                        self.panel.set_hint(*val)
                elif kind == "login":
                    self.set_login(val)
                elif kind == "summary":
                    if self.campaign_id:
                        self.campaigns.finish(self.campaign_id, bool(val.get("stopped")))
                    live.on_summary(val)
                    self.after(200, self.close_panel)
                    try:
                        import winsound
                        winsound.MessageBeep(winsound.MB_ICONASTERISK)
                    except Exception:
                        pass
                elif kind == "done":
                    live.on_done()
                    self.pages["send"].on_contacts(keep_table=True)
                    if self.panel is not None:
                        self.close_panel()
        except queue.Empty:
            pass
        self.after(150, self.poll)

    def on_close(self):
        if self.busy() and self.campaign_id and not messagebox.askyesno(
                TITLE, "Gönderim sürüyor. Durdurup çıkılsın mı?"):
            return
        self.stop.set()
        try:
            self.pages["send"].collect()
            self.store.save_settings(self.s)
        except Exception:
            pass
        if self.wa:
            self.wa.quit()
        self.destroy()


# =====================================================================================
# Derleme kontrolleri (GitHub'da exe derlendikten sonra çalışır)

def selftest(args: list[str]) -> int:
    out = Path(args[1]) if len(args) > 1 else Path("selftest.txt")
    try:
        import selenium.webdriver  # noqa: F401
        import sender  # noqa: F401
        import pages  # noqa: F401
        from core import plan_for
        contacts, _w = load_contacts(args[0])
        assert len(contacts) == 4, f"4 kişi bekleniyordu, {len(contacts)} bulundu"
        assert contacts[0].phone == "905321234567" and contacts[0].personal_msg and contacts[0].personal_file
        assert contacts[1].phone == "905339876543" and not contacts[1].personal_msg
        assert contacts[2].phone == "905441112233" and contacts[2].personal_file and not contacts[2].personal_msg
        text, _f, _n = plan_for(contacts[1], Settings(common_message="Selam {ilkad}", mode="text"))
        assert text == "Selam Ayşe", text
        # dosya eşleştirme: uzantısız ad, çoklu dosya, kişi adından bulma
        import tempfile
        import core
        d = Path(tempfile.mkdtemp())
        for n in ("Ahmet Yılmaz.pdf", "karne.pdf", "resim.JPG", "ayse_demir.png"):
            (d / n).write_text("x")
        fs, miss = core.resolve_files("resim; karne", str(d), "")
        assert len(fs) == 2 and not miss, (fs, miss)
        fs, miss = core.resolve_files(str(d / "karne"), "", "")
        assert fs and not miss, (fs, miss)
        core._IDX["key"] = None
        assert core.files_by_name(contacts[0], str(d), ""), "isimden bulunamadı"
        assert core.files_by_name(contacts[1], str(d), ""), "Ayşe Demir -> ayse_demir bulunamadı"
        # lisans: kod çözme, sürüm karşılaştırma, Drive linki, durumlar
        import lisans as L
        assert L.cozumle("k7p2qx@lisans-merkez-default-rtdb") == ("K7P2QX", "https://lisans-merkez-default-rtdb.firebaseio.com")
        assert L.ver_cmp("3.10.0", "3.9.9") == 1 and L.ver_cmp("v3.3.0", L.SURUM) <= 1
        assert "usercontent" in L.indirme_linki("https://drive.google.com/file/d/ABCDEFGHIJKL/view")
        lis = L.Lisans(Path(tempfile.mkdtemp()))
        assert lis.durum().tur == "kodyok" and not lis.izinli()
        lis.v.update(kod="K7P2QX", merkez="https://x.firebaseio.com", dogrulandi=__import__("time").time(),
                     kayit={"ad": "Test", "durum": "aktif", "bitis": "2099-01-01", "ozellikler": {"eposta": False}})
        assert lis.izinli() and not lis.oz("eposta") and lis.oz("whatsapp")
        lis.v["kayit"]["durum"] = "kapali"
        assert lis.durum().tur == "kilit"
        g = lis.guncelleme({"surum": "99.0.0", "pc": "https://github.com/x/y/releases/download/v99/WaToplu-Kurulum.exe"})
        assert g and g["surum"] == "99.0.0"
        assert lis.guncelleme({"surum": L.SURUM, "pc": "https://x"}) is None
        # e-posta: mesaj oluşturma, şifre koruma (DPAPI)
        import mailer
        assert core.unprotect(core.protect("şifre 123")) == "şifre 123"
        assert core.protect("x").startswith("dpapi:"), core.protect("x")[:8]
        assert contacts[0].email == "ahmet@ornek.com", contacts[0].email
        es = Settings(channel="email", smtp_user="okul@ornek.com", smtp_name="Okul", email_subject="Sonuç {ad}")
        m = mailer.build_message(es, contacts[0], "Merhaba", [str(d / "karne.pdf")])
        assert m["To"].addresses[0].addr_spec == "ahmet@ornek.com" and "Ahmet" in str(m["Subject"])
        assert [p.get_filename() for p in m.iter_attachments()] == ["karne.pdf"]
        assert not core.ok_for(contacts[3], "email") or contacts[3].email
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
        out.write_text(f"OK\ndnd={DND_OK}\npano: {got!r}\ndosya: {files}\npencere sayısı: {len(wins)}",
                       encoding="utf-8")
        return 0
    except Exception:
        out.write_text("HATA\n" + traceback.format_exc(), encoding="utf-8")
        return 1


def screenshot(args: list[str]) -> int:
    """Tüm ekranların görüntüsünü alır (görsel kontrol için)."""
    import tempfile
    from PIL import ImageGrab
    out_dir, excel = Path(args[0]), args[1]
    out_dir.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = tempfile.mkdtemp()   # temiz ayarlarla
    try:
        app = App()
    except Exception:
        (out_dir / "hata.txt").write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    send = app.pages["send"]
    send.set_message("{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı! Detaylar için bize yazabilirsiniz.")

    cs, _ = load_contacts(excel)
    for k, (ok, _err) in enumerate(((4, 0), (3, 1), (2, 2))):
        cid = app.campaigns.start(f"Musteriler_{k + 1}.xlsx", app.s, cs)
        for i, c in enumerate(cs):
            app.campaigns.record(cid, c.row, "ok" if i < ok else "error", "mesaj" if i < ok else "Numara yok")
        app.campaigns.finish(cid, False)

    def shot(name):
        app.update()
        ImageGrab.grab().save(out_dir / name)

    def s_empty():
        shot("01_bos_ekran.png")
        app.load_excel(excel, quiet=True)
        send.preview_index = 2
        send.refresh_preview()

    def s_loaded():
        shot("02_yeni_gonderim.png")
        send.toggle_table()

    def s_table():
        shot("03_kisi_tablosu.png")
        send.toggle_table()
        live = app.pages["live"]
        live.begin(app.contacts, app.s)
        app.show("live")
        live.on_status(cs[0].row, "ok", "Gönderildi (dosya + mesaj)")
        live.on_status(cs[1].row, "sending", "Gönderiliyor…")
        live.on_progress(f"2 / 4  •  {cs[1].name}", 0.25)
        live.on_countdown("Sonraki mesaj: 1:12")
        live.on_hint("Arada bilgisayarı kullanabilirsiniz", "ok")

    def s_live():
        shot("04_gonderim_ekrani.png")
        app.show("campaigns")

    def s_camps():
        shot("05_kampanyalar.png")
        app.show("templates")

    def s_tpl():
        shot("06_sablonlar.png")
        app.show("settings")

    def s_set():
        shot("07_ayarlar.png")
        app.show("send")
        app.toggle_theme()

    def s_dark():
        shot("08_koyu_tema.png")
        app.toggle_theme()
        app.show_panel()
        app.panel.update_progress("3 / 4  •  Mehmet Kaya", 0.6)
        app.panel.l_count.configure(text="Sonraki mesaj: 0:48")
        app.panel.set_hint("Arada bilgisayarı kullanabilirsiniz", "ok")

    def s_panel():
        shot("09_gonderim_paneli.png")
        app.close_panel()
        app.deiconify()
        app.lift()
        app.focus_force()
        app.show("send")
        send.v_channel.set("E-posta")
        send.e_subject.delete(0, "end")
        send.e_subject.insert(0, "Sınav sonucunuz – {ad}")
        send.channel_changed()
        send.set_message("Sayın {ad},\n\nSınav sonuç belgeniz ektedir.\n\nOkul Müdürlüğü")

    def s_mail():
        shot("10_eposta.png")
        st = app.pages["settings"]
        app.show("settings")
        st.v["smtp_user"].set("okul@gmail.com")
        st.smtp_preset("smtp.gmail.com", 465, "ssl")
        st.v["smtp_name"].set("Okul Müdürlüğü")
        app.update()
        try:
            card = st.e_pass.master.master
            st.wrap._parent_canvas.yview_moveto(max(0.0, (card.winfo_y() - 10) / max(1, st.wrap.winfo_height())))
        except Exception:
            pass

    def s_mailset():
        shot("11_eposta_ayarlari.png")
        app.show("send")
        app.serit.goster("Yeni sürüm var: 3.4.0   (bu bilgisayarda " + APP_VERSION + ")\nE-postada şablon desteği, daha hızlı gönderim",
                         "accent", "Güncelle", lambda: None, "Sonra", lambda: None)

    def s_guncel():
        shot("12_guncelleme_seridi.png")
        from lisans_ui import LisansPenceresi
        app.serit.gizle()
        w = LisansPenceresi(app, lambda: None)
        w.geometry("520x600+300+120")
        w.after(400, lambda: (w.e.delete(0, "end"), w.e.insert(0, "K7P2QX@lisans-merkez-default-rtdb")))

    def s_lisans():
        shot("13_lisans.png")
        app.destroy()

    steps = [s_empty, s_loaded, s_table, s_live, s_camps, s_tpl, s_set, s_dark, s_panel, s_mail, s_mailset, s_guncel, s_lisans]

    def run(i=0):
        try:
            steps[i]()
        except Exception:
            (out_dir / "hata.txt").write_text(traceback.format_exc(), encoding="utf-8")
            app.destroy()
            return
        if i + 1 < len(steps):
            app.after(1800, lambda: run(i + 1))

    app.after(2500, run)
    app.mainloop()
    return 0


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--kurulum-ayari":
        # Windows kurulum testi: programın yanındaki ayar.json okunabiliyor mu
        import json
        from lisans import kurulum_ayari
        Path(sys.argv[2]).write_text(json.dumps(kurulum_ayari(), ensure_ascii=False), encoding="utf-8")
        sys.exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2:]))
    if len(sys.argv) >= 4 and sys.argv[1] == "--screenshot":
        sys.exit(screenshot(sys.argv[2:]))
    app = App()
    app.basla()
    app.mainloop()


if __name__ == "__main__":
    main()
