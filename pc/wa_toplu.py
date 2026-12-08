"""
WA Toplu Gönderim - Windows masaüstü programı.
Excel listesindeki kişilere WhatsApp Web üzerinden kişiye özel ya da ortak mesaj/belge gönderir.

Çalıştırma (kaynak koddan):  pip install selenium openpyxl  ->  python wa_toplu.py
"""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from core import Settings, Store, load_contacts, report_path

TITLE = "WA Toplu Gönderim"


class QueueUI:
    """Arka plandaki gönderim işinden arayüze güvenli mesaj taşır."""
    def __init__(self, q: queue.Queue):
        self.q = q
    def log(self, msg): self.q.put(("log", msg))
    def progress(self, msg): self.q.put(("progress", msg))
    def countdown(self, msg): self.q.put(("countdown", msg))


class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(TITLE)
        self.root.geometry("820x860")
        self.root.minsize(700, 600)
        self.store = Store()
        self.contacts = []
        self.q: queue.Queue = queue.Queue()
        self.ui = QueueUI(self.q)
        self.stop = threading.Event()
        self.worker: threading.Thread | None = None
        self.wa = None  # sender.WhatsAppWeb (ilk kullanımda yüklenir)

        s = self.store.load_settings()
        self.v_excel = tk.StringVar(value=s.excel_path)
        self.v_folder = tk.StringVar(value=s.folder)
        self.v_common_file = tk.StringVar(value=s.common_file)
        self.v_min = tk.IntVar(value=s.min_delay)
        self.v_max = tk.IntVar(value=s.max_delay)
        self.v_break_every = tk.IntVar(value=s.break_every)
        self.v_break_min = tk.IntVar(value=s.break_min)
        self.v_break_max = tk.IntVar(value=s.break_max)
        self.v_daily = tk.IntVar(value=s.daily_limit)
        self.v_use_hours = tk.BooleanVar(value=s.use_hours)
        self.v_h_start = tk.StringVar(value=s.hour_start)
        self.v_h_end = tk.StringVar(value=s.hour_end)
        self.v_list_info = tk.StringVar(value="Liste seçilmedi")
        self.v_progress = tk.StringVar()
        self.v_countdown = tk.StringVar()
        self.v_today = tk.StringVar()

        self._build(s.common_message)
        if s.excel_path and Path(s.excel_path).exists():
            self.load_list(show_warnings=False)
        self.update_today()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(200, self.poll)

    # ------------------------------------------------------------- arayüz

    def _build(self, common_message: str):
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)

        # 1. Liste
        f1 = ttk.LabelFrame(main, text="1. Kişi listesi (Excel .xlsx veya .csv)")
        f1.grid(row=0, column=0, sticky="ew", **pad)
        f1.columnconfigure(1, weight=1)
        ttk.Label(f1, text="Excel:").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(f1, textvariable=self.v_excel).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(f1, text="Seç…", command=self.pick_excel).grid(row=0, column=2, **pad)
        ttk.Button(f1, text="Yenile", command=lambda: self.load_list(True)).grid(row=0, column=3, **pad)
        ttk.Label(f1, textvariable=self.v_list_info, foreground="#0b6b5f").grid(
            row=1, column=0, columnspan=4, sticky="w", **pad)
        ttk.Label(f1, text="Belge klasörü:").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(f1, textvariable=self.v_folder).grid(row=2, column=1, sticky="ew", **pad)
        ttk.Button(f1, text="Seç…", command=self.pick_folder).grid(row=2, column=2, **pad)
        ttk.Label(f1, text="(İsteğe bağlı. Belge Yolu sadece dosya adıysa burada ve Excel'in klasöründe aranır.)",
                  foreground="#666").grid(row=3, column=0, columnspan=4, sticky="w", padx=8)

        # 2. Ortak içerik
        f2 = ttk.LabelFrame(main, text="2. Ortak mesaj ve belge (özel işaretli olmayanlara gider)")
        f2.grid(row=1, column=0, sticky="ew", **pad)
        f2.columnconfigure(1, weight=1)
        ttk.Label(f2, text="{ad} = tam ad   {ilkad} = ilk ad   {Merhaba|Selam|İyi günler} = rastgele biri",
                  foreground="#666").grid(row=0, column=0, columnspan=4, sticky="w", padx=8)
        self.t_msg = tk.Text(f2, height=6, wrap="word", font=("Segoe UI", 10), undo=True)
        self.t_msg.grid(row=1, column=0, columnspan=4, sticky="ew", **pad)
        self.t_msg.insert("1.0", common_message)
        ttk.Label(f2, text="Ortak belge/resim:").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(f2, textvariable=self.v_common_file).grid(row=2, column=1, sticky="ew", **pad)
        ttk.Button(f2, text="Seç…", command=self.pick_common_file).grid(row=2, column=2, **pad)
        ttk.Button(f2, text="Kaldır", command=lambda: self.v_common_file.set("")).grid(row=2, column=3, **pad)

        # 3. Spam koruması
        f3 = ttk.LabelFrame(main, text="3. Spam koruması")
        f3.grid(row=2, column=0, sticky="ew", **pad)

        def spin(row, col, label, var, lo, hi):
            ttk.Label(f3, text=label).grid(row=row, column=col, sticky="w", **pad)
            ttk.Spinbox(f3, from_=lo, to=hi, textvariable=var, width=6).grid(row=row, column=col + 1, sticky="w", **pad)

        spin(0, 0, "Mesaj arası en az (sn)", self.v_min, 10, 3600)
        spin(0, 2, "en çok (sn)", self.v_max, 10, 3600)
        spin(1, 0, "Kaç mesajda bir mola", self.v_break_every, 0, 500)
        spin(1, 2, "Mola en az (dk)", self.v_break_min, 1, 240)
        spin(1, 4, "en çok (dk)", self.v_break_max, 1, 240)
        spin(2, 0, "Günlük en fazla mesaj", self.v_daily, 1, 5000)
        ttk.Checkbutton(f3, text="Sadece şu saatlerde gönder:", variable=self.v_use_hours).grid(
            row=3, column=0, sticky="w", **pad)
        hours = ttk.Frame(f3)
        hours.grid(row=3, column=1, columnspan=4, sticky="w")
        ttk.Entry(hours, textvariable=self.v_h_start, width=6).pack(side="left", padx=4)
        ttk.Label(hours, text="–").pack(side="left")
        ttk.Entry(hours, textvariable=self.v_h_end, width=6).pack(side="left", padx=4)

        # 4. Gönderim
        f4 = ttk.LabelFrame(main, text="4. Gönderim")
        f4.grid(row=3, column=0, sticky="nsew", **pad)
        main.rowconfigure(3, weight=1)
        f4.columnconfigure(0, weight=1)
        f4.rowconfigure(4, weight=1)
        bar = ttk.Frame(f4)
        bar.grid(row=0, column=0, sticky="ew", **pad)
        ttk.Button(bar, text="WhatsApp Web'i aç (QR)", command=self.open_whatsapp).pack(side="left", padx=4)
        self.b_start = ttk.Button(bar, text="▶ Başlat", command=self.start)
        self.b_start.pack(side="left", padx=4)
        self.b_stop = ttk.Button(bar, text="⏹ Durdur", command=self.stop_now, state="disabled")
        self.b_stop.pack(side="left", padx=4)
        ttk.Button(bar, text="Raporu aç", command=self.open_report).pack(side="left", padx=4)
        ttk.Button(bar, text="Yeni kampanya", command=self.reset).pack(side="left", padx=4)
        ttk.Label(f4, textvariable=self.v_today).grid(row=1, column=0, sticky="w", padx=8)
        ttk.Label(f4, textvariable=self.v_progress, font=("Segoe UI", 11, "bold")).grid(
            row=2, column=0, sticky="w", padx=8)
        ttk.Label(f4, textvariable=self.v_countdown, font=("Segoe UI", 16), foreground="#128C7E").grid(
            row=3, column=0, sticky="w", padx=8)
        self.t_log = ScrolledText(f4, height=12, font=("Consolas", 9), state="disabled")
        self.t_log.grid(row=4, column=0, sticky="nsew", **pad)

    # ------------------------------------------------------------- olaylar

    def pick_excel(self):
        p = filedialog.askopenfilename(title="Kişi listesi", filetypes=[
            ("Excel / CSV", "*.xlsx *.xlsm *.csv"), ("Tüm dosyalar", "*.*")])
        if p:
            self.v_excel.set(p)
            self.load_list(show_warnings=True)

    def pick_folder(self):
        p = filedialog.askdirectory(title="Kişiye özel belgelerin klasörü")
        if p:
            self.v_folder.set(p)

    def pick_common_file(self):
        p = filedialog.askopenfilename(title="Herkese gidecek belge/resim")
        if p:
            self.v_common_file.set(p)

    def load_list(self, show_warnings: bool):
        path = self.v_excel.get().strip()
        if not path:
            return
        try:
            self.contacts, warnings = load_contacts(path)
        except PermissionError:
            messagebox.showerror(TITLE, "Dosya okunamadı. Excel'de açıksa kapatıp 'Yenile'ye basın.")
            return
        except Exception as e:
            self.contacts = []
            self.v_list_info.set(f"❌ Okunamadı: {e}")
            return
        pm = sum(c.personal_msg for c in self.contacts)
        pf = sum(c.personal_file for c in self.contacts)
        self.v_list_info.set(f"📄 {len(self.contacts)} kişi   (özel mesaj: {pm}, özel belge: {pf})")
        if show_warnings and warnings:
            messagebox.showwarning(TITLE, "Listede uyarılar var:\n\n" + "\n".join(warnings[:30]))
        self.update_today()

    def settings(self) -> Settings:
        def num(var, default):
            try:
                return int(var.get())
            except Exception:
                return default
        return Settings(
            excel_path=self.v_excel.get().strip(),
            folder=self.v_folder.get().strip(),
            common_message=self.t_msg.get("1.0", "end").strip(),
            common_file=self.v_common_file.get().strip(),
            min_delay=num(self.v_min, 45), max_delay=num(self.v_max, 120),
            break_every=num(self.v_break_every, 20),
            break_min=num(self.v_break_min, 10), break_max=num(self.v_break_max, 20),
            daily_limit=num(self.v_daily, 100),
            use_hours=bool(self.v_use_hours.get()),
            hour_start=self.v_h_start.get().strip(), hour_end=self.v_h_end.get().strip(),
        )

    def _get_wa(self):
        if self.wa is None:
            from sender import WhatsAppWeb  # selenium yükleme süresi uzun; ilk kullanımda
            self.wa = WhatsAppWeb(self.ui.log)
        return self.wa

    def _run_in_background(self, target):
        def wrapper():
            try:
                target()
            except Exception as e:
                self.ui.log(f"❌ {e}")
                self.ui.log(traceback.format_exc(limit=2))
            finally:
                self.q.put(("done", None))
        self.stop.clear()
        self.b_start.config(state="disabled")
        self.b_stop.config(state="normal")
        self.worker = threading.Thread(target=wrapper, daemon=True)
        self.worker.start()

    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def open_whatsapp(self):
        if self.busy():
            return
        self.ui.log("Tarayıcı açılıyor…")
        self._run_in_background(lambda: self._get_wa().wait_login(self.stop))

    def start(self):
        if self.busy():
            return
        s = self.settings()
        self.store.save_settings(s)
        if not self.contacts:
            messagebox.showwarning(TITLE, "Önce kişi listesini seçin.")
            return
        if s.min_delay < 10:
            messagebox.showwarning(TITLE, "Mesaj arası en az 10 saniye olmalı.")
            return
        hm = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
        if s.use_hours and not (hm.match(s.hour_start) and hm.match(s.hour_end)):
            messagebox.showwarning(TITLE, "Saatleri 09:00 biçiminde yazın.")
            return
        if s.common_file and not Path(s.common_file).is_file():
            messagebox.showwarning(TITLE, f"Ortak belge bulunamadı:\n{s.common_file}")
            return
        remaining = sum(not self.store.is_sent(c.phone) for c in self.contacts)
        needs_common = any(not (c.personal_msg and c.message) for c in self.contacts)
        warn = ""
        if needs_common and not s.common_message and not s.common_file:
            warn = "\n\n⚠ Ortak mesaj ve ortak belge boş. Özel mesajı olmayan kişiler atlanacak."
        if not messagebox.askyesno(TITLE,
                                   f"{remaining} kişiye gönderilecek.\n"
                                   f"Bugün gönderilen: {self.store.today_count()} / {s.daily_limit}\n\n"
                                   "Gönderim sırasında açılan tarayıcı penceresine dokunmayın, "
                                   f"bilgisayarı uyku moduna almayın.{warn}\n\nBaşlasın mı?"):
            return
        from sender import run_campaign
        contacts = list(self.contacts)
        self._run_in_background(lambda: run_campaign(s, contacts, self.store, self._get_wa(), self.stop, self.ui))

    def stop_now(self):
        self.stop.set()
        self.ui.log("Durduruluyor…")

    def open_report(self):
        path = self.v_excel.get().strip()
        rp = report_path(path) if path else None
        if not rp or not rp.exists():
            messagebox.showinfo(TITLE, "Henüz rapor yok.")
            return
        if hasattr(os, "startfile"):
            os.startfile(rp)  # Windows: Excel ile açar
        else:
            messagebox.showinfo(TITLE, str(rp))

    def reset(self):
        if self.busy():
            return
        if messagebox.askyesno(TITLE, "\"Gönderildi\" kayıtları silinsin mi?\n"
                                      "Sonra aynı listedeki herkese yeniden gönderilebilir."):
            self.store.reset_campaign()
            path = self.v_excel.get().strip()
            if path and report_path(path).exists():
                if messagebox.askyesno(TITLE, "Eski rapor dosyası da silinsin mi?"):
                    try:
                        report_path(path).unlink()
                    except Exception as e:
                        messagebox.showerror(TITLE, f"Silinemedi (Excel'de açık olabilir): {e}")
            self.update_today()

    def update_today(self):
        sent = sum(self.store.is_sent(c.phone) for c in self.contacts)
        self.v_today.set(f"Bugün gönderilen: {self.store.today_count()}   •   "
                         f"Bu listede gönderilmiş: {sent} / {len(self.contacts)}")

    def append_log(self, msg: str):
        from datetime import datetime
        self.t_log.config(state="normal")
        self.t_log.insert("1.0", f"{datetime.now():%H:%M:%S}  {msg}\n")
        self.t_log.config(state="disabled")

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.append_log(val)
                    self.update_today()
                elif kind == "progress":
                    self.v_progress.set(val)
                elif kind == "countdown":
                    self.v_countdown.set(val)
                elif kind == "done":
                    self.b_start.config(state="normal")
                    self.b_stop.config(state="disabled")
                    self.update_today()
        except queue.Empty:
            pass
        self.root.after(200, self.poll)

    def on_close(self):
        if self.busy() and not messagebox.askyesno(TITLE, "Gönderim sürüyor. Durdurup çıkılsın mı?"):
            return
        self.stop.set()
        try:
            self.store.save_settings(self.settings())
        except Exception:
            pass
        if self.wa:
            self.wa.quit()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ----------------------------------------------------------------- kendi kendine test (derleme kontrolü)

def selftest(args: list[str]) -> int:
    out = Path(args[1]) if len(args) > 1 else Path("selftest.txt")
    try:
        import selenium.webdriver  # noqa: F401  (exe içine paketlendi mi?)
        import sender  # noqa: F401
        contacts, warnings = load_contacts(args[0])
        assert len(contacts) == 4, f"4 kişi bekleniyordu, {len(contacts)} bulundu"
        assert contacts[0].phone == "905321234567" and contacts[0].personal_msg and contacts[0].personal_file
        assert contacts[2].phone == "905441112233" and not contacts[2].personal_msg
        out.write_text("OK\n" + "\n".join(f"{c}" for c in contacts), encoding="utf-8")
        return 0
    except Exception:
        out.write_text("HATA\n" + traceback.format_exc(), encoding="utf-8")
        return 1


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2:]))
    App().run()


if __name__ == "__main__":
    main()
