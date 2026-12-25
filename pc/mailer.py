"""
WA Toplu Gönderim - e-posta kanalı (SMTP). Tamamen arka planda çalışır.
Her kişiye kendi mesajı, konusu ve dosyaları ek olarak gider.
"""
from __future__ import annotations

import mimetypes
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from core import Contact, Settings, StopRequested, subject_for, unprotect

PRESETS = {
    "Gmail": ("smtp.gmail.com", 465, "ssl"),
    "Outlook": ("smtp-mail.outlook.com", 587, "starttls"),
    "Yandex": ("smtp.yandex.com.tr", 465, "ssl"),
    "Yahoo": ("smtp.mail.yahoo.com", 465, "ssl"),
}
MAX_TOTAL_MB = 24   # çoğu sağlayıcının ek sınırı ~25 MB


def guess_preset(user: str) -> tuple[str, int, str] | None:
    dom = user.split("@")[-1].lower() if "@" in user else ""
    if dom in ("gmail.com", "googlemail.com"):
        return PRESETS["Gmail"]
    if dom in ("outlook.com", "hotmail.com", "live.com", "msn.com", "outlook.com.tr", "hotmail.com.tr"):
        return PRESETS["Outlook"]
    if dom.startswith("yandex."):
        return PRESETS["Yandex"]
    if dom.startswith("yahoo."):
        return PRESETS["Yahoo"]
    return None


def build_message(s: Settings, c: Contact, text: str, files: list[str]) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((s.smtp_name or s.smtp_user, s.smtp_user))
    msg["To"] = formataddr((c.name, c.email)) if c.name else c.email
    msg["Subject"] = subject_for(c, s) or "(konu yok)"
    msg["Message-ID"] = make_msgid(domain=s.smtp_user.split("@")[-1] if "@" in s.smtp_user else None)
    msg.set_content(text or "")
    total = 0
    for f in files:
        p = Path(f)
        data = p.read_bytes()
        total += len(data)
        if total > MAX_TOTAL_MB * 1_048_576:
            raise ValueError(f"Ekler {MAX_TOTAL_MB} MB sınırını aşıyor")
        ctype, _enc = mimetypes.guess_type(p.name)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=p.name)
    return msg


class EmailSender:
    name = "E-posta"
    uses_login = False

    def __init__(self, log, s: Settings):
        self.log = log
        self.s = s
        self.smtp: smtplib.SMTP | None = None

    # ------------------------------------------------------------- bağlantı

    def connect(self):
        s = self.s
        if not (s.smtp_host and s.smtp_user and s.smtp_pass):
            raise RuntimeError("E-posta ayarları eksik (Ayarlar > E-posta).")
        ctx = ssl.create_default_context()
        if s.smtp_security == "ssl":
            smtp = smtplib.SMTP_SSL(s.smtp_host, int(s.smtp_port), context=ctx, timeout=30)
        else:
            smtp = smtplib.SMTP(s.smtp_host, int(s.smtp_port), timeout=30)
            smtp.ehlo()
            if s.smtp_security != "none":
                smtp.starttls(context=ctx)
                smtp.ehlo()
        smtp.login(s.smtp_user, unprotect(s.smtp_pass))
        self.smtp = smtp

    def prepare(self, stop) -> bool:
        try:
            self.connect()
        except smtplib.SMTPAuthenticationError:
            self.log("❌ E-posta girişi reddedildi. Gmail/Outlook için 'uygulama şifresi' gerekir (Ayarlar > E-posta).")
            return False
        except Exception as e:
            self.log(f"❌ E-posta sunucusuna bağlanılamadı: {e}")
            return False
        self.log(f"✓ E-posta sunucusuna bağlanıldı ({self.s.smtp_user}). Gönderim arka planda sürüyor.")
        return True

    def test(self) -> tuple[bool, str]:
        try:
            self.connect()
            self.quit()
            return True, "Bağlantı başarılı"
        except smtplib.SMTPAuthenticationError:
            return False, "Giriş reddedildi: kullanıcı adı / şifre yanlış ya da uygulama şifresi gerekiyor"
        except Exception as e:
            return False, f"Bağlanılamadı: {e}"

    # ------------------------------------------------------------- gönderim

    def send_to_contact(self, c: Contact, text: str, files: list[str], stop, s: Settings) -> tuple[bool, str]:
        if stop.is_set():
            raise StopRequested()
        try:
            msg = build_message(s, c, text, files)
        except Exception as e:
            return False, f"E-posta hazırlanamadı: {e}"
        for attempt in range(2):
            try:
                if self.smtp is None:
                    self.connect()
                refused = self.smtp.send_message(msg)
                if refused:
                    return False, "Adres reddedildi: " + ", ".join(refused)
                n = len(files)
                return True, ("e-posta" + (f" + {n} ek" if n else ""))
            except smtplib.SMTPRecipientsRefused:
                return False, "Alıcı adresi reddedildi"
            except (smtplib.SMTPServerDisconnected, ConnectionError, OSError) as e:
                self.smtp = None
                if attempt == 0:
                    time.sleep(3)
                    continue
                return False, f"Sunucu bağlantısı koptu: {e}"
            except smtplib.SMTPException as e:
                return False, f"Gönderilemedi: {e}"
        return False, "Gönderilemedi"

    def alive(self) -> bool:
        return True

    def quit(self):
        try:
            if self.smtp:
                self.smtp.quit()
        except Exception:
            pass
        self.smtp = None
