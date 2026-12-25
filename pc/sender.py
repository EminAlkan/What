"""
WA Toplu Gönderim - WhatsApp Web üzerinden gönderim (Selenium).
Chrome yoksa Microsoft Edge kullanılır. Oturum (QR) bir kez okutulur, sonra hatırlanır.
"""
from __future__ import annotations

import random
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from selenium import webdriver
from selenium.common.exceptions import (
    NoAlertPresentException,
    WebDriverException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from core import Contact, Settings, StopRequested, Store, append_report, app_dir, plan_for, sent_key

MEDIA_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".3gp", ".mov", ".m4v"}


# ----------------------------------------------------------------- sayfa içi JS yardımcıları
# WhatsApp Web arayüzü zaman zaman değişir; her öğe için birkaç seçici denenir.

JS_HELPERS = r"""
window.__wa = window.__wa || {};
const q = (s, root) => (root || document).querySelector(s);
const visible = el => !!el && el.offsetParent !== null;
__wa.box = () => q('footer div[contenteditable="true"]') ||
                 q('div[contenteditable="true"][data-tab="10"]') ||
                 q('[contenteditable="true"][aria-label="Bir mesaj yazın"]') ||
                 q('[contenteditable="true"][aria-label="Type a message"]');
__wa.invalid = () => {
  const ds = [...document.querySelectorAll('[role="dialog"], [data-animate-modal-popup="true"]')];
  const d = ds.find(x => /geçersiz|invalid|bulunamad|isn't on|not on whatsapp/i.test(x.innerText || ''));
  return d ? (d.innerText || '').trim().slice(0, 160) : null;
};
__wa.loggedIn = () => !!(q('#pane-side') || q('[aria-label="Sohbet listesi"]') ||
                         q('[aria-label="Chat list"]') || __wa.box());
__wa.sendBtn = () => {
  const sels = ['[aria-label="Gönder"]', '[aria-label="Send"]', 'span[data-icon="send"]',
                'span[data-icon="wds-ic-send-filled"]', 'span[data-icon="send-light"]'];
  for (const s of sels) {
    for (const el of document.querySelectorAll(s)) {
      if (visible(el)) return el.closest('button,[role="button"]') || el;
    }
  }
  return null;
};
__wa.clickSend = () => { const b = __wa.sendBtn(); if (b) { b.click(); return true; } return false; };
__wa.clickAttach = () => {
  const sels = ['button[title="Ekle"]', 'button[title="Attach"]', 'div[title="Ekle"]', 'div[title="Attach"]',
                '[aria-label="Ekle"]', '[aria-label="Attach"]', 'span[data-icon="plus-rounded"]',
                'span[data-icon="plus"]', 'span[data-icon="attach-menu-plus"]', 'span[data-icon="clip"]',
                'span[data-icon="wds-ic-plus"]'];
  const footer = q('footer');
  for (const s of sels) {
    const el = (footer && q(s, footer)) || q(s);
    if (el) { (el.closest('button,[role="button"]') || el).click(); return true; }
  }
  return false;
};
__wa.captionBox = () => {
  const els = [...document.querySelectorAll('[contenteditable="true"]')]
    .filter(e => visible(e) && !e.closest('footer') && !e.closest('#side'));
  return els.length ? els[els.length - 1] : null;
};
__wa.lastOut = () => {
  const els = document.querySelectorAll('#main [data-id^="true_"], #main .message-out');
  if (!els.length) return '0:';
  const last = els[els.length - 1];
  const withId = last.closest('[data-id]') || last;
  return els.length + ':' + (withId.getAttribute('data-id') || '');
};
__wa.pending = () => document.querySelectorAll('#main [data-icon="msg-time"], #main [data-icon="status-time"]').length;
__wa.closeDialog = () => {
  const d = document.querySelector('[role="dialog"], [data-animate-modal-popup="true"]');
  const b = d && d.querySelector('button, [role="button"]');
  if (b) b.click();
};
return true;
"""


class WhatsAppWeb:
    name = "WhatsApp Web"
    uses_login = True

    def __init__(self, log):
        self.log = log
        self.driver = None
        self.browser = ""
        self.hidden = False

    # ------------------------------------------------------------- tarayıcı

    def alive(self) -> bool:
        if not self.driver:
            return False
        try:
            _ = self.driver.window_handles
            return True
        except Exception:
            return False

    def open(self):
        if self.alive():
            return
        profile = app_dir() / "tarayici"
        errors = []
        for name in ("Chrome", "Edge"):
            try:
                if name == "Chrome":
                    o = webdriver.ChromeOptions()
                    self._options(o, profile / "chrome")
                    self.driver = webdriver.Chrome(options=o)
                else:
                    o = webdriver.EdgeOptions()
                    self._options(o, profile / "edge")
                    self.driver = webdriver.Edge(options=o)
                self.browser = name
                break
            except Exception as e:  # tarayıcı yok / sürücü indirilemedi
                errors.append(f"{name}: {str(e).splitlines()[0][:150]}")
        if not self.driver:
            raise RuntimeError("Chrome veya Edge açılamadı.\n" + "\n".join(errors))
        self.log(f"🌐 {self.browser} açıldı.")
        self.driver.get("https://web.whatsapp.com")

    @staticmethod
    def _options(o, profile_dir: Path):
        profile_dir.mkdir(parents=True, exist_ok=True)
        o.add_argument(f"--user-data-dir={profile_dir}")
        o.add_argument("--no-first-run")
        o.add_argument("--no-default-browser-check")
        o.add_argument("--start-maximized")
        o.add_argument("--lang=tr-TR")
        o.add_argument("--disable-blink-features=AutomationControlled")
        # Pencere gizliyken / arka plandayken de tam hızda çalışsın
        o.add_argument("--disable-backgrounding-occluded-windows")
        o.add_argument("--disable-renderer-backgrounding")
        o.add_argument("--disable-background-timer-throttling")
        o.add_experimental_option("excludeSwitches", ["enable-automation"])
        o.add_experimental_option("useAutomationExtension", False)

    def hide(self):
        """Tarayıcıyı ekran dışına alır; gönderim arka planda sürer."""
        try:
            self.driver.set_window_rect(x=-12000, y=0, width=1280, height=900)
            self.hidden = True
        except Exception:
            pass

    def show(self):
        try:
            self.driver.set_window_rect(x=40, y=40, width=1280, height=900)
            self.driver.maximize_window()
            self.driver.execute_script("window.focus();")
            self.hidden = False
        except Exception:
            pass

    def quit(self):
        try:
            if self.driver:
                self.driver.quit()
        except Exception:
            pass
        self.driver = None

    def js(self, expr: str):
        """__wa yardımcılarını gerekirse yükleyip ifadeyi çalıştırır."""
        self._dismiss_alert()
        return self.driver.execute_script(
            "if (!window.__wa || !window.__wa.box) { (function(){" + JS_HELPERS + "})(); }"
            " return (function(){ return " + expr + "; })();"
        )

    def _dismiss_alert(self):
        try:
            self.driver.switch_to.alert.accept()
        except NoAlertPresentException:
            pass
        except Exception:
            pass

    # ------------------------------------------------------------- bekleme

    def _wait(self, cond, timeout: float, stop, step: float = 0.5):
        end = time.time() + timeout
        while time.time() < end:
            if stop.is_set():
                raise StopRequested()
            try:
                v = cond()
                if v:
                    return v
            except StopRequested:
                raise
            except WebDriverException:
                if not self.alive():
                    raise
            time.sleep(step)
        return None

    def prepare(self, stop) -> bool:
        return self.wait_login(stop)

    def wait_login(self, stop, timeout: float = 600) -> bool:
        self.open()
        if self._wait(lambda: self.js("__wa.loggedIn()"), 8, stop):
            return True
        self.log("📱 Tarayıcıdaki QR kodu telefonunuzdan okutun: WhatsApp > Bağlı cihazlar > Cihaz bağla")
        ok = self._wait(lambda: self.js("__wa.loggedIn()"), timeout, stop, step=1.5)
        if ok:
            self.log("✅ WhatsApp Web oturumu açık.")
        return bool(ok)

    @staticmethod
    def _human(stop, a: float = 0.8, b: float = 2.5):
        if stop.wait(random.uniform(a, b)):
            raise StopRequested()

    # ------------------------------------------------------------- gönderim

    def _insert_text(self, el, text: str):
        """Emoji ve satır sonlarıyla birlikte metni bir yazı kutusuna ekler."""
        d = self.driver
        d.execute_script("arguments[0].focus();", el)
        for i, line in enumerate(text.split("\n")):
            if i:
                ActionChains(d).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
            if line:
                d.execute_script("document.execCommand('insertText', false, arguments[0]);", line)

    def send(self, phone: str, text: str, files, stop,
             caption: bool = False) -> tuple[bool, str]:
        """Sıra: önce dosya(lar), sonra mesaj. 'caption' seçiliyse mesaj ilk dosyanın altına yazılır."""
        d = self.driver
        if isinstance(files, str):
            files = [files]
        files = [f for f in (files or []) if f]
        file_path = files[0] if files else None
        as_caption = bool(caption and text and file_path)
        url = f"https://web.whatsapp.com/send?phone={phone}"
        if text and not file_path:
            url += "&text=" + quote(text)   # sadece mesaj: kutuya hazır gelsin
        self._dismiss_alert()
        d.get(url)
        self._dismiss_alert()

        # Sohbetin açılmasını ya da "numara geçersiz" uyarısını bekle
        def chat_state():
            inv = self.js("__wa.invalid()")
            if inv:
                return ("invalid", inv)
            if self.js("!!__wa.box()"):
                return ("chat", "")
            return None

        st = self._wait(chat_state, 60, stop)
        if not st:
            return False, "Sohbet açılamadı (zaman aşımı)"
        if st[0] == "invalid":
            self.js("__wa.closeDialog()")
            return False, "Numara WhatsApp'ta yok veya geçersiz"

        # 1) Dosya(lar)
        if file_path:
            caption_done = False
            n = len(files)
            what = "dosya" if n == 1 else f"{n} dosya"
            for i, fp in enumerate(files):
                self._human(stop) if i == 0 else self._human(stop, 1.5, 3.0)
                ok, note, cap = self._send_file(fp, text if (as_caption and i == 0) else None, stop)
                if not ok:
                    prefix = f"{i} dosya gitti, " if i else ""
                    return False, prefix + note
                if i == 0:
                    caption_done = cap
            if as_caption and caption_done:
                return True, f"{what} + açıklama"
            if not text:
                return True, what
            self._human(stop, 1.5, 3.0)
            # 2) Mesaj (dosyadan sonra)
            try:
                box = d.find_element(By.CSS_SELECTOR, 'footer div[contenteditable="true"]')
                self._insert_text(box, text)
            except Exception as e:
                return False, f"Dosya gitti, mesaj yazılamadı: {str(e)[:80]}"
            ok, note = self._press_send_in_chat(stop)
            if not ok:
                return False, "Dosya gitti, mesaj gitmedi: " + note
            return True, f"{what} + mesaj"

        # Sadece mesaj
        if text:
            if not self._wait(lambda: self.js("(__wa.box().innerText || '').trim().length > 0"), 15, stop):
                return False, "Mesaj kutusuna metin gelmedi"
            ok, note = self._press_send_in_chat(stop)
            if not ok:
                return False, note
            return True, "mesaj"
        return False, "Gönderilecek içerik yok"

    def _press_send_in_chat(self, stop) -> tuple[bool, str]:
        d = self.driver
        before = self.js("__wa.lastOut()")
        self._human(stop)
        try:
            d.find_element(By.CSS_SELECTOR, 'footer div[contenteditable="true"]').send_keys(Keys.ENTER)
        except Exception:
            ActionChains(d).send_keys(Keys.ENTER).perform()
        done = "(__wa.lastOut() !== arguments_before) || (__wa.box().innerText || '').trim().length === 0"
        check = lambda: self.js(done.replace("arguments_before", repr(before)))
        sent = self._wait(check, 6, stop)
        if not sent:
            self._real_click_send()
            sent = self._wait(check, 8, stop)
        if not sent:
            return False, "Gönder tuşuna basılamadı"
        self._wait(lambda: self.js("__wa.pending() === 0"), 30, stop)
        return True, ""

    def _real_click_send(self):
        """JS tıklaması yetmezse gerçek fare tıklaması."""
        try:
            el = self.js("__wa.sendBtn()")
            if el is not None:
                ActionChains(self.driver).move_to_element(el).pause(0.2).click().perform()
                return True
        except Exception:
            pass
        return False

    def _send_file(self, path: str, caption: str | None, stop) -> tuple[bool, str, bool]:
        d = self.driver
        path = str(Path(path).resolve())
        media = Path(path).suffix.lower() in MEDIA_EXT

        def pick_input():
            inputs = d.find_elements(By.CSS_SELECTOR, 'input[type="file"]')
            if not inputs:
                return None
            def acc(i):
                return (i.get_attribute("accept") or "").lower()
            if media:
                for i in inputs:
                    if "image" in acc(i) and "video" in acc(i):
                        return i
            for i in inputs:
                a = acc(i)
                if a in ("", "*") or ("image" not in a and "video" not in a):
                    return i
            return inputs[0]

        before_id = self.js("__wa.lastOut()")
        if not self.js("__wa.clickAttach()"):
            return False, "Ek (ataç / +) düğmesi bulunamadı", False
        inp = self._wait(pick_input, 8, stop)
        if not inp:
            ActionChains(d).send_keys(Keys.ESCAPE).perform()
            return False, "Dosya seçme alanı bulunamadı", False
        inp.send_keys(path)

        # Önizleme ekranı: açıklama kutusu ya da gönder düğmesi görünür
        if not self._wait(lambda: self.js("!!__wa.captionBox() || !!__wa.sendBtn()"), 30, stop):
            ActionChains(d).send_keys(Keys.ESCAPE).perform()
            return False, "Dosya önizlemesi açılmadı", False
        self._human(stop, 1.0, 2.0)
        caption_done = False
        box = self.js("__wa.captionBox()")
        if caption and box is not None:
            try:
                self._insert_text(box, caption)
                first = caption.strip().split("\n")[0][:15]
                caption_done = first in (box.text or "")
            except Exception:
                caption_done = False
        self._human(stop)

        # Gönder: önce açıklama kutusunda Enter (en güvenilir), olmazsa gerçek tıklama
        def sent():
            return self.js("__wa.lastOut()") != before_id

        try:
            if box is not None:
                box.send_keys(Keys.ENTER)
            else:
                ActionChains(d).send_keys(Keys.ENTER).perform()
        except Exception:
            ActionChains(d).send_keys(Keys.ENTER).perform()
        ok = self._wait(sent, 10, stop)
        if not ok:
            self._real_click_send()
            ok = self._wait(sent, 10, stop)
        if not ok:
            ActionChains(d).send_keys(Keys.ENTER).perform()
            ok = self._wait(sent, 8, stop)
        if not ok:
            return False, "Dosya eklendi ama gönderilemedi", False
        # Yükleme bitmeden sayfadan çıkılırsa belge gitmez
        done = self._wait(lambda: self.js("__wa.pending() === 0"), 180, stop, step=1)
        if not done:
            return False, "Belge yüklemesi 3 dakikada bitmedi", False
        return True, "", caption_done


# ----------------------------------------------------------------- kampanya döngüsü

def _parse_hm(s: str) -> tuple[int, int]:
    h, m = (s or "0:0").strip().split(":")
    return int(h), int(m)


def seconds_until_allowed(s: Settings) -> int:
    """Gönderim saatleri dışındaysa izin verilen saate kadar kalan saniye, içindeyse 0."""
    if not s.use_hours:
        return 0
    now = datetime.now()
    sh, sm = _parse_hm(s.hour_start)
    eh, em = _parse_hm(s.hour_end)
    start = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
    end = now.replace(hour=eh, minute=em, second=0, microsecond=0)
    if start <= end:
        inside = start <= now < end
    else:  # gece yarısını geçen aralık (ör. 22:00 - 02:00)
        inside = now >= start or now < end
    if inside:
        return 0
    nxt = start if now < start else start + timedelta(days=1)
    return int((nxt - now).total_seconds()) + 1


class UI:
    """Arayüze bildirim arabirimi (arayüz bunu kendi sınıfıyla doldurur)."""
    def log(self, msg: str): print(msg)
    def progress(self, msg: str, frac: float | None = None): pass
    def countdown(self, msg: str): pass
    def status(self, c: Contact, kind: str, text: str): pass   # kind: wait|sending|ok|error|skip
    def login(self, state: str): pass                           # off|qr|on
    def hint(self, text: str, level: str = "info"): pass        # panel bilgi satırı
    def summary(self, stats: dict): pass                        # bitiş özeti


def wait_if_paused(pause, stop, ui: UI):
    """'Duraklat'a basıldıysa 'Devam'a basılana kadar bekler."""
    if pause is None or not pause.is_set():
        return
    ui.log("⏸ Duraklatıldı.")
    ui.hint("Duraklatıldı: devam etmek için 'Devam' düğmesine basın", "warn")
    while pause.is_set():
        ui.countdown("Duraklatıldı")
        if stop.wait(0.5):
            raise StopRequested()
    ui.log("▶ Devam ediliyor.")
    ui.hint("", "info")
    ui.countdown("")


def sleep_countdown(sec: int, label: str, stop, ui: UI, pause=None):
    left = sec
    while left > 0:
        wait_if_paused(pause, stop, ui)
        h, rem = divmod(left, 3600)
        m, s = divmod(rem, 60)
        ui.countdown(f"{label}: " + (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"))
        if stop.wait(1):
            ui.countdown("")
            raise StopRequested()
        left -= 1
    ui.countdown("")


def run_campaign(s: Settings, contacts: list[Contact], store: Store, wa, stop, ui: UI, pause=None):
    """Verilen (işaretli) kişilere sırayla gönderir."""
    total = len(contacts)
    ui.log(f"▶ Başladı: {total} kişi  •  {wa.name}")
    fails = attempts = 0
    stats = {"ok": 0, "error": 0, "skip": 0, "total": total, "stopped": False}
    if hasattr(wa, "on_state"):
        wa.on_state = ui.hint
    try:
        web = getattr(wa, "uses_login", False)
        if web:
            ui.login("qr")
        if not wa.prepare(stop):
            if web:
                ui.login("off")
                ui.log("❌ WhatsApp Web oturumu açılmadı.")
            return
        if web:
            ui.login("on")
            if s.hide_browser:
                wa.hide()
                ui.log("Tarayıcı arka plana alındı. Gönderim sürerken bilgisayarı kullanabilirsiniz.")
            ui.hint("Arka planda çalışıyor: bilgisayarı kullanabilirsiniz", "ok")
        elif s.channel == "email":
            ui.hint("Arka planda gönderiliyor: bilgisayarı kullanabilirsiniz", "ok")
        else:
            ui.hint("Arada bilgisayarı kullanabilirsiniz", "ok")
        for c in contacts:
            ui.status(c, "wait", "Sırada")
        for i, c in enumerate(contacts):
            wait_if_paused(pause, stop, ui)
            wait = seconds_until_allowed(s)
            if wait:
                ui.log(f"🌙 Gönderim saati dışında. {s.hour_start}'e kadar bekleniyor.")
                sleep_countdown(wait, "Gönderim saati bekleniyor", stop, ui, pause)
            if s.channel != "email" and store.today_count() >= s.daily_limit:
                ui.log(f"⛔ Günlük limit ({s.daily_limit}) doldu. Yarın kalanlar seçili olarak devam edebilirsiniz.")
                break

            addr = c.email if s.channel == "email" else c.phone
            label = c.name or addr
            ui.progress(f"{i + 1} / {total}  •  {label}", i / max(total, 1))

            text, files, note = plan_for(c, s)
            if note:  # WhatsApp'a gidilmeden atlanır
                append_report(s.excel_path, c, False, note)
                stats["skip"] += 1
                ui.status(c, "skip", note)
                ui.log(f"⚠ {label} ({addr}) atlandı — {note}")
                continue

            ui.status(c, "sending", "Gönderiliyor…")
            if hasattr(wa, "send_to_contact"):
                ok, info = wa.send_to_contact(c, text, files, stop, s)
            else:
                ok, info = wa.send(c.phone, text, files, stop, caption=s.caption)
            append_report(s.excel_path, c, ok, info)
            if ok:
                store.mark_sent(sent_key(c, s.channel), count_daily=s.channel != "email")
                stats["ok"] += 1
                fails = 0
                ui.status(c, "ok", "Gönderildi" + (f" ({info})" if info else ""))
                ui.log(f"✅ {label} ({addr})" + (f" — {info}" if info else ""))
            else:
                fails += 1
                stats["error"] += 1
                ui.status(c, "error", info)
                ui.log(f"❌ {label} ({addr}) — {info}")
                if fails >= 3:
                    ui.log(f"⛔ Art arda 3 hata. Güvenlik için durduruldu. {wa.name} penceresini kontrol edin.")
                    break
            attempts += 1
            ui.progress(f"{i + 1} / {total}  •  {label}", (i + 1) / max(total, 1))

            if i == total - 1:
                break
            if s.channel == "email":
                sleep_countdown(random.randint(2, 6), "Sonraki e-posta", stop, ui, pause)
                continue
            if s.break_every > 0 and attempts % s.break_every == 0:
                sec = random.randint(min(s.break_min, s.break_max) * 60, max(s.break_min, s.break_max) * 60)
                ui.log(f"☕ Mola: {sec // 60} dk")
                sleep_countdown(sec, "Mola", stop, ui, pause)
            else:
                sec = random.randint(min(s.min_delay, s.max_delay), max(s.min_delay, s.max_delay))
                sleep_countdown(sec, "Sonraki mesaj", stop, ui, pause)
        ui.log(f"■ Bitti. Bugün gönderilen: {store.today_count()}")
    except StopRequested:
        stats["stopped"] = True
        ui.log("⏹ Durduruldu.")
    except WebDriverException as e:
        if not wa.alive():
            ui.login("off")
            ui.log("❌ Tarayıcı kapandı. Kalanları seçip tekrar gönderebilirsiniz.")
        else:
            ui.log(f"❌ Tarayıcı hatası: {str(e).splitlines()[0][:200]}")
    finally:
        ui.countdown("")
        ui.hint("", "info")
        if hasattr(wa, "send_to_contact"):
            wa.quit()   # e-posta bağlantısını kapat
        ui.summary(stats)
