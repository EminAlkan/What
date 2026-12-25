"""
WA Toplu Gönderim - çekirdek: Excel/CSV okuma, mesaj şablonu, kayıtlar.
Bu dosya arayüzden ve tarayıcıdan bağımsızdır (test edilebilir).
"""
from __future__ import annotations

import csv
import io
import json
import os
import random
import re
import sys
from dataclasses import dataclass, asdict, field
from datetime import datetime, date
from pathlib import Path

APP_NAME = "WaToplu"


# ----------------------------------------------------------------- veri yapıları

class StopRequested(Exception):
    """Kullanıcı 'Durdur'a bastı."""


@dataclass
class Contact:
    row: int              # Excel satır numarası
    name: str
    phone: str            # 905321234567
    personal_msg: bool
    message: str
    personal_file: bool
    file_ref: str         # Excel'deki belge yolu / adı
    valid: bool = True    # numara geçerli mi
    raw_phone: str = ""
    email: str = ""       # e-posta adresi (e-posta kanalı için)
    subject: str = ""     # kişiye özel e-posta konusu


@dataclass
class Settings:
    excel_path: str = ""
    folder: str = ""
    common_message: str = ""
    common_file: str = ""
    min_delay: int = 45
    max_delay: int = 120
    break_every: int = 20
    break_min: int = 10
    break_max: int = 20
    daily_limit: int = 100
    use_hours: bool = True
    hour_start: str = "09:00"
    hour_end: str = "21:00"
    send_common: bool = True      # özel mesajı olmayanlara ortak mesaj gitsin
    mode: str = "file"            # "text" = sadece mesaj, "file" = mesaj + dosya
    caption: bool = False         # mesajı dosyanın açıklaması olarak ekle
    method: str = "desktop"       # "desktop" = WhatsApp Masaüstü, "web" = WhatsApp Web
    country_code: str = "90"      # ülke kodu yazılmamış numaralara eklenir
    hide_browser: bool = True     # Web: tarayıcı gizli, arka planda çalışsın
    open_wait: float = 4.0        # Masaüstü: sohbetin açılması için beklenen süre (sn)
    theme: str = "light"          # "light" / "dark" / "system"
    recent: list = field(default_factory=list)   # son açılan Excel dosyaları
    match_by_name: bool = False   # dosyayı kişinin adından bul ("Ahmet Yılmaz.pdf")
    channel: str = "whatsapp"     # "whatsapp" / "email"
    email_subject: str = ""       # ortak e-posta konusu
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_security: str = "ssl"    # "ssl" / "starttls"
    smtp_user: str = ""
    smtp_pass: str = ""           # Windows'ta şifreli saklanır
    smtp_name: str = ""           # gönderen adı


# ----------------------------------------------------------------- metin yardımcıları

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def normalize(s: str) -> str:
    """'Özel Mesaj (E/H)' -> 'ozelmesajeh'"""
    s = tr_lower(str(s).strip()).translate(_TR_MAP)
    return re.sub(r"[^a-z0-9]", "", s)


def classify(header: str) -> str | None:
    """Başlık türü: name, phone, msg (mesaj ya da mesaj işareti), file (dosya ya da dosya işareti)."""
    h = normalize(header)
    if not h:
        return None
    if "eposta" in h or "email" in h or h in ("mail", "mailadresi") or h.endswith("mail"):
        return "email"
    if h.startswith("konu") or h == "baslik":
        return "subject"
    if (any(w in h for w in ("belge", "resim", "dosya", "gorsel", "foto")) or h.startswith("ek")) and "mesaj" not in h:
        return "file"
    if "mesaj" in h or h.startswith("not") or h == "aciklama":
        return "msg"
    if h.startswith("tel") or "telefon" in h or "gsm" in h or "numara" in h or h in ("no", "cep"):
        return "phone"
    if h == "ad" or h.startswith("adsoyad") or h.startswith("adi") or "isim" in h or h in ("musteri", "kisi"):
        return "name"
    return None


_FLAG_WORDS = {"e", "h", "evet", "hayir", "x", "1", "0", "true", "false", "dogru", "yanlis",
               "yes", "no", "y", "n", "var", "yok", "ok"}


def is_flag_value(v) -> bool:
    if isinstance(v, bool):
        return True
    t = cell_text(v)
    return t in ("✓", "✔", "☑", "✅", "☐", "✗", "-") or normalize(t) in _FLAG_WORDS


def _is_flag_column(header: str, values: list) -> bool:
    """Sütun E/H işareti mi tutuyor, yoksa mesaj/dosya yolu mu?"""
    h = normalize(header)
    filled = [v for v in values if cell_text(v)]
    if filled:
        return all(is_flag_value(v) for v in filled)
    return h.endswith("eh") or "isaret" in h or "evethayir" in h


def is_checked(v) -> bool:
    if v is True:
        return True
    if v is None or v is False:
        return False
    t = str(v).strip()
    if not t:
        return False
    if t in ("✓", "✔", "☑", "✅", "x", "X"):
        return True
    return normalize(t) in {"e", "evet", "x", "1", "true", "dogru", "yes", "y", "var", "ok"}


def cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def normalize_phone(raw: str, cc: str = "90") -> str:
    """Numarayı uluslararası biçime getirir: 0532.., 532.., +90 532.. -> 90532..."""
    cc = re.sub(r"\D", "", cc or "90") or "90"
    d = re.sub(r"\D", "", raw)
    if d.startswith("00"):
        return d[2:]
    if str(raw).strip().startswith("+"):
        return d
    if d.startswith(cc) and len(d) > 10:
        return d
    if d.startswith("0"):
        d = d.lstrip("0")
    if 7 <= len(d) <= 10:
        return cc + d
    return d


EMAIL_RE = re.compile(r"^[^@\s;,]+@[^@\s;,]+\.[^@\s;,]{2,}$")


def ok_for(c: "Contact", channel: str) -> bool:
    """Kişi bu kanaldan gönderime uygun mu (geçerli numara / e-posta)?"""
    if channel == "email":
        return bool(c.email and EMAIL_RE.match(c.email))
    return c.valid


def sent_key(c: "Contact", channel: str) -> str:
    return ("mail:" + c.email.lower()) if channel == "email" else c.phone


def subject_for(c: "Contact", s: "Settings") -> str:
    return render(c.subject or s.email_subject or "", c.name)


_SPIN = re.compile(r"\{([^{}]*\|[^{}]*)\}")


def render(template: str, name: str) -> str:
    """{ad} tam ad, {ilkad} ilk ad, {Merhaba|Selam} rastgele seçim."""
    full = (name or "").strip()
    first = full.split(" ")[0] if full else ""
    s = re.sub(r"\{\s*ilk\s*ad\s*\}", lambda m: first, template, flags=re.I)
    s = re.sub(r"\{\s*(ad|isim|ad soyad|adsoyad)\s*\}", lambda m: full, s, flags=re.I)
    s = s.replace("{İsim}", full).replace("{İSİM}", full).replace("{İlkad}", first)
    for _ in range(50):
        m = _SPIN.search(s)
        if not m:
            break
        s = s[:m.start()] + random.choice(m.group(1).split("|")) + s[m.end():]
    return s.strip()


# ----------------------------------------------------------------- dosya okuma

def read_rows(path: str) -> list[list]:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(p, read_only=True, data_only=True)
        try:
            ws = wb.worksheets[0]
            return [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    if ext == ".xls":
        raise ValueError("Eski .xls biçimi desteklenmiyor. Excel'de 'Farklı Kaydet > .xlsx' yapın.")
    raw = p.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1254")
    first = text.splitlines()[0] if text else ""
    delim = max([";", ",", "\t"], key=first.count)
    return [r for r in csv.reader(io.StringIO(text), delimiter=delim)]


def parse_contacts(rows: list[list], cc: str = "90") -> tuple[list[Contact], list[str]]:
    """
    İki Excel düzeni desteklenir:
      Basit:  Ad | Telefon | Kişiye Özel Mesaj | Kişiye Özel Resim
              (hücre doluysa kişiye özel, boşsa ortak mesaj/dosya gider)
      İşaretli: ... | Özel Mesaj (E/H) | Mesaj | Özel Belge (E/H) | Belge Yolu
    """
    warnings: list[str] = []
    rows = [r for r in rows if r and any(cell_text(v) for v in r)]
    if not rows:
        return [], ["Dosya boş."]
    header = [cell_text(h) for h in rows[0]]
    data = rows[1:]

    def column(i):
        return [r[i] if i < len(r) else None for r in data]

    kinds: dict[str, list[int]] = {}
    for i, h in enumerate(header):
        k = classify(h)
        if k:
            kinds.setdefault(k, []).append(i)

    cols: dict[str, int] = {}
    for k in ("name", "phone", "email", "subject"):
        if kinds.get(k):
            cols[k] = kinds[k][0]
    for k, content_key, flag_key in (("msg", "message", "flag_msg"), ("file", "file", "flag_file")):
        for i in kinds.get(k, []):
            key = flag_key if _is_flag_column(header[i], column(i)) else content_key
            cols.setdefault(key, i)

    if "phone" not in cols and "email" not in cols:
        return [], ['"Telefon" ya da "E-posta" sütunu bulunamadı. İlk satırda başlıklar olmalı.']
    if "name" not in cols:
        warnings.append('"Ad" sütunu bulunamadı; {ad} boş kalacak.')

    def get(r: list, key: str, raw: bool = False):
        i = cols.get(key)
        if i is None or i >= len(r):
            return None if raw else ""
        return r[i] if raw else cell_text(r[i])

    out: list[Contact] = []
    seen: set[str] = set()
    for idx, r in enumerate(data, start=2):
        raw_phone = get(r, "phone")
        email = get(r, "email").strip()
        if not raw_phone and not email:
            continue
        phone = normalize_phone(raw_phone, cc) if raw_phone else ""
        valid = len(phone) >= 11 and (not phone.startswith("90") or len(phone) == 12)
        if valid and phone in seen:
            warnings.append(f"Satır {idx}: {phone} listede tekrar ediyor, atlandı.")
            continue
        if valid:
            seen.add(phone)
        elif raw_phone:
            warnings.append(f'Satır {idx}: geçersiz numara "{raw_phone}".')
        if email and not EMAIL_RE.match(email):
            warnings.append(f'Satır {idx}: geçersiz e-posta "{email}".')
        message = get(r, "message")
        file_ref = get(r, "file")
        personal_msg = is_checked(get(r, "flag_msg", raw=True)) if "flag_msg" in cols else bool(message)
        personal_file = is_checked(get(r, "flag_file", raw=True)) if "flag_file" in cols else bool(file_ref)
        out.append(Contact(
            row=idx, name=get(r, "name"), phone=phone,
            personal_msg=personal_msg, message=message,
            personal_file=personal_file, file_ref=file_ref,
            valid=valid, raw_phone=raw_phone, email=email, subject=get(r, "subject"),
        ))
    return out, warnings


def load_contacts(path: str, cc: str = "90") -> tuple[list[Contact], list[str]]:
    return parse_contacts(read_rows(path), cc)


_IDX: dict = {"key": None, "time": 0.0, "exact": {}, "stem": {}}


def _split_ext(name: str) -> tuple[str, str]:
    """'resim.jpg' -> ('resim', '.jpg'); 'Ahmet Yılmaz' -> ('Ahmet Yılmaz', '')."""
    m = re.match(r"^(.*)(\.[A-Za-z0-9]{1,5})$", name)
    return (m.group(1), m.group(2)) if m and m.group(1).strip() else (name, "")


def file_index(bases: list[str]) -> tuple[dict, dict]:
    """Klasörlerdeki dosyaları dizinler: tam ad -> yol, uzantısız sade ad -> [yollar].
    Aynı klasörler için 10 saniye boyunca tekrar taranmaz."""
    import time
    key = tuple(bases)
    if _IDX["key"] == key and time.time() - _IDX["time"] < 10:
        return _IDX["exact"], _IDX["stem"]
    exact: dict[str, str] = {}
    stem: dict[str, list[str]] = {}
    for base in bases:
        if not base or not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            if root[len(base):].count(os.sep) >= 2:
                dirs[:] = []
            for f in sorted(files):
                if f.startswith("~$") or f.lower().endswith(("_rapor.csv",)):
                    continue
                full = str(Path(root) / f)
                exact.setdefault(f.lower(), full)
                key2 = normalize(_split_ext(f)[0])
                if key2:
                    stem.setdefault(key2, []).append(full)
    _IDX.update(key=key, time=time.time(), exact=exact, stem=stem)
    return exact, stem


def _bases(folder: str, excel_path: str) -> list[str]:
    out = []
    for b in (folder, str(Path(excel_path).parent) if excel_path else ""):
        if b and b not in out:
            out.append(b)
    return out


def resolve_files(ref: str, folder: str, excel_path: str) -> tuple[list[str], list[str]]:
    """Excel hücresindeki dosya(lar)ı bulur. Uzantı yazmak gerekmez ('resim' -> resim.jpg).
    Birden fazla dosya ';' ile ayrılabilir. Dönüş: (bulunan yollar, bulunamayan adlar)."""
    refs = [r.strip().strip('"') for r in re.split(r"[;\n]", ref or "") if r.strip().strip('"')]
    found: list[str] = []
    missing: list[str] = []
    exact, stem = file_index(_bases(folder, excel_path))
    for r in refs:
        p = Path(r)
        hits: list[str] = []
        if p.is_absolute() or re.match(r"^[A-Za-z]:[\\/]", r):
            if p.is_file():
                hits = [str(p)]
            elif p.parent.is_dir():   # tam yol ama uzantısız
                want = normalize(_split_ext(p.name)[0])
                hits = sorted(str(x) for x in p.parent.iterdir()
                              if x.is_file() and normalize(_split_ext(x.name)[0]) == want)
        if not hits:
            name = re.split(r"[\\/]", r)[-1]
            if name.lower() in exact:
                hits = [exact[name.lower()]]
            else:
                hits = list(stem.get(normalize(_split_ext(name)[0]), []))
        if hits:
            found.extend(h for h in hits if h not in found)
        else:
            missing.append(r)
    return found, missing


def files_by_name(c: Contact, folder: str, excel_path: str) -> list[str]:
    """Kişinin adıyla (ya da numarasıyla) aynı adlı dosyaları bulur: 'Ahmet Yılmaz.pdf'."""
    _exact, stem = file_index(_bases(folder, excel_path))
    for key in (normalize(c.name), c.phone, c.phone[2:] if c.phone.startswith("90") else "",
                "0" + c.phone[2:] if c.phone.startswith("90") else ""):
        if key and key in stem:
            return list(stem[key])
    return []


def resolve_file(ref: str, folder: str, excel_path: str) -> str | None:
    found, _m = resolve_files(ref, folder, excel_path)
    return found[0] if found else None


# ----------------------------------------------------------------- gönderim planı

def plan_for(c: Contact, s: Settings) -> tuple[str, list[str], str]:
    """Bir kişiye ne gidecek: (mesaj, dosya yolları, hata notu)."""
    if c.personal_msg and c.message:
        template = c.message
    else:
        template = s.common_message if s.send_common else ""
    text = render(template, c.name)
    files: list[str] = []
    note = ""
    if s.channel == "email" and not ok_for(c, "email"):
        return text, [], "E-posta adresi yok ya da geçersiz"
    if s.mode == "file":
        if c.personal_file and c.file_ref:
            files, missing = resolve_files(c.file_ref, s.folder, s.excel_path)
            if missing:
                note = "Dosya bulunamadı: " + ", ".join(missing)
        elif c.personal_file:
            note = "Özel dosya işaretli ama dosya adı boş"
        else:
            if s.match_by_name:
                files = files_by_name(c, s.folder, s.excel_path)
            if not files and s.common_file.strip():
                files = [s.common_file.strip()]
            if not files and s.match_by_name:
                note = f"Adına dosya bulunamadı ({c.name or c.phone})"
    if not note and not text and not files:
        note = "Gönderilecek mesaj/dosya yok"
    return text, files, note



# ----------------------------------------------------------------- kayıtlar

def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


class Store:
    def __init__(self, root: Path | None = None):
        self.root = root or app_dir()
        self.state_file = self.root / "durum.json"
        self.settings_file = self.root / "ayarlar.json"
        self.state = self._read(self.state_file, {"sent": [], "day": "", "day_count": 0})

    @staticmethod
    def _read(f: Path, default):
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return default

    def _save_state(self):
        self.state_file.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")

    # ayarlar
    def load_settings(self) -> Settings:
        data = self._read(self.settings_file, {})
        s = Settings()
        for k, v in data.items():
            if hasattr(s, k):
                setattr(s, k, v)
        return s

    def save_settings(self, s: Settings):
        self.settings_file.write_text(json.dumps(asdict(s), ensure_ascii=False, indent=1), encoding="utf-8")

    # gönderilenler
    def is_sent(self, phone: str) -> bool:
        return phone in self.state["sent"]

    def mark_sent(self, phone: str, count_daily: bool = True):
        if phone not in self.state["sent"]:
            self.state["sent"].append(phone)
        today = date.today().isoformat()
        if self.state.get("day") != today:
            self.state["day"], self.state["day_count"] = today, 0
        if count_daily:
            self.state["day_count"] += 1
        self._save_state()

    def today_count(self) -> int:
        return self.state["day_count"] if self.state.get("day") == date.today().isoformat() else 0

    def reset_campaign(self):
        self.state["sent"] = []
        self._save_state()


def report_path(excel_path: str) -> Path:
    if not excel_path:
        return app_dir() / "rapor.csv"
    p = Path(excel_path)
    return p.with_name(p.stem + "_rapor.csv")


def append_report(excel_path: str, c: Contact, ok: bool, note: str):
    f = report_path(excel_path)
    new = not f.exists()
    try:
        with open(f, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            if new:
                w.writerow(["Tarih", "Satır", "Ad", "Telefon", "Durum", "Açıklama"])
            w.writerow([datetime.now().strftime("%d.%m.%Y %H:%M"), c.row, c.name, c.phone,
                        "Gönderildi" if ok else "HATA", note])
    except PermissionError:
        pass  # rapor Excel'de açıksa yazılamaz; gönderime engel olmasın


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


# ----------------------------------------------------------------- süre tahmini

def estimate_seconds(n: int, s: Settings) -> int:
    """n kişilik gönderimin yaklaşık süresi (bekleme + gönderim + molalar)."""
    if n <= 0:
        return 0
    if s.channel == "email":
        return n * 7
    per_send = 14 if s.method == "web" else 10
    avg_wait = (s.min_delay + s.max_delay) / 2
    total = n * per_send + max(0, n - 1) * avg_wait
    if s.break_every > 0:
        total += ((n - 1) // s.break_every) * (s.break_min + s.break_max) / 2 * 60
    return int(total)


def fmt_duration(sec: int) -> str:
    sec = int(sec)
    if sec < 60:
        return f"{sec} sn"
    m = sec // 60
    h, m = divmod(m, 60)
    if h:
        return f"{h} sa {m} dk" if m else f"{h} sa"
    return f"{m} dk"


# ----------------------------------------------------------------- kampanya geçmişi

class CampaignStore:
    """Her gönderim bir kampanya olarak kaydedilir: kime, ne zaman, sonuç."""

    def __init__(self, root: Path | None = None):
        self.file = (root or app_dir()) / "kampanyalar.json"
        try:
            self.items: list[dict] = json.loads(self.file.read_text(encoding="utf-8"))
        except Exception:
            self.items = []

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)

    def start(self, list_name: str, s: Settings, contacts: list[Contact]) -> str:
        cid = datetime.now().strftime("%Y%m%d%H%M%S%f")
        self.items.insert(0, {
            "id": cid,
            "started": datetime.now().isoformat(timespec="seconds"),
            "finished": "",
            "list_name": list_name,
            "excel_path": s.excel_path,
            "message": s.common_message,
            "file": s.common_file if s.mode == "file" else "",
            "method": s.method,
            "channel": s.channel,
            "total": len(contacts),
            "ok": 0, "error": 0, "skip": 0,
            "stopped": False,
            "results": [dict(asdict(c), status="wait", note="", time="") for c in contacts],
        })
        self.save()
        return cid

    def get(self, cid: str) -> dict | None:
        return next((x for x in self.items if x["id"] == cid), None)

    def record(self, cid: str, row: int, status: str, note: str):
        camp = self.get(cid)
        if not camp:
            return
        for r in camp["results"]:
            if r["row"] == row:
                old = r["status"]
                if old in ("ok", "error", "skip"):
                    camp[old] = max(0, camp[old] - 1)
                r["status"], r["note"] = status, note
                r["time"] = datetime.now().strftime("%H:%M:%S")
                if status in ("ok", "error", "skip"):
                    camp[status] += 1
                break
        if status in ("ok", "error", "skip"):
            self.save()

    def finish(self, cid: str, stopped: bool):
        camp = self.get(cid)
        if camp:
            camp["finished"] = datetime.now().isoformat(timespec="seconds")
            camp["stopped"] = stopped
            self.save()

    def delete(self, cid: str):
        self.items = [x for x in self.items if x["id"] != cid]
        self.save()

    def contacts_with(self, cid: str, statuses: set[str]) -> list[Contact]:
        """Kampanyadaki belirli durumdaki kişileri (ör. hatalılar) yeniden gönderim için verir."""
        camp = self.get(cid)
        if not camp:
            return []
        fields = {f for f in Contact.__dataclass_fields__}
        return [Contact(**{k: v for k, v in r.items() if k in fields})
                for r in camp["results"] if r["status"] in statuses]

    def stats(self) -> dict:
        today = date.today()
        week_start = today.toordinal() - today.weekday()
        out = {"today": 0, "week": 0, "total": 0, "error": 0, "campaigns": len(self.items)}
        for camp in self.items:
            try:
                d = datetime.fromisoformat(camp["started"]).date()
            except Exception:
                continue
            out["total"] += camp.get("ok", 0)
            out["error"] += camp.get("error", 0)
            if d == today:
                out["today"] += camp.get("ok", 0)
            if d.toordinal() >= week_start:
                out["week"] += camp.get("ok", 0)
        tried = out["total"] + out["error"]
        out["rate"] = round(100 * out["total"] / tried) if tried else 0
        return out


# ----------------------------------------------------------------- mesaj şablonları

class TemplateStore:
    def __init__(self, root: Path | None = None):
        self.file = (root or app_dir()) / "sablonlar.json"
        try:
            self.items: list[dict] = json.loads(self.file.read_text(encoding="utf-8"))
        except Exception:
            self.items = [
                {"id": "1", "name": "Kampanya duyurusu",
                 "text": "{Merhaba|Selam} {ilkad}, yeni kampanyamız başladı! Detaylar için bize yazabilirsiniz.",
                 "file": ""},
                {"id": "2", "name": "Randevu hatırlatma",
                 "text": "Sayın {ad}, yarınki randevunuzu hatırlatmak isteriz. Görüşmek üzere.", "file": ""},
                {"id": "3", "name": "Teşekkür",
                 "text": "{Merhaba|Selam} {ilkad}, bizi tercih ettiğiniz için teşekkür ederiz.", "file": ""},
            ]

    def save(self):
        self.file.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def upsert(self, name: str, text: str, file: str = "", tid: str | None = None) -> str:
        if tid:
            for t in self.items:
                if t["id"] == tid:
                    t.update(name=name, text=text, file=file)
                    self.save()
                    return tid
        tid = datetime.now().strftime("%Y%m%d%H%M%S%f")
        self.items.insert(0, {"id": tid, "name": name, "text": text, "file": file})
        self.save()
        return tid

    def delete(self, tid: str):
        self.items = [t for t in self.items if t["id"] != tid]
        self.save()


# ----------------------------------------------------------------- şifre saklama

def protect(secret: str) -> str:
    """Şifreyi Windows kullanıcı hesabına bağlı olarak şifreler (DPAPI)."""
    import base64
    if not secret:
        return ""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
            data = secret.encode("utf-8")
            inp = BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
            out = BLOB()
            if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
                raw = ctypes.string_at(out.pbData, out.cbData)
                ctypes.windll.kernel32.LocalFree(out.pbData)
                return "dpapi:" + base64.b64encode(raw).decode()
        except Exception:
            pass
    return "b64:" + base64.b64encode(secret.encode("utf-8")).decode()


def unprotect(stored: str) -> str:
    import base64
    if not stored:
        return ""
    try:
        if stored.startswith("b64:"):
            return base64.b64decode(stored[4:]).decode("utf-8")
        if stored.startswith("dpapi:") and sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
            raw = base64.b64decode(stored[6:])
            inp = BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))
            out = BLOB()
            if ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
                val = ctypes.string_at(out.pbData, out.cbData).decode("utf-8")
                ctypes.windll.kernel32.LocalFree(out.pbData)
                return val
    except Exception:
        pass
    return ""
