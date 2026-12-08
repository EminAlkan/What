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

@dataclass
class Contact:
    row: int              # Excel satır numarası
    name: str
    phone: str            # 905321234567
    personal_msg: bool
    message: str
    personal_file: bool
    file_ref: str         # Excel'deki belge yolu / adı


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


# ----------------------------------------------------------------- metin yardımcıları

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def normalize(s: str) -> str:
    """'Özel Mesaj (E/H)' -> 'ozelmesajeh'"""
    s = tr_lower(str(s).strip()).translate(_TR_MAP)
    return re.sub(r"[^a-z0-9]", "", s)


def classify(header: str) -> str | None:
    h = normalize(header)
    if not h:
        return None
    ozel = "ozel" in h
    file_word = any(w in h for w in ("belge", "resim", "dosya", "gorsel"))
    if ozel and "mesaj" in h:
        return "flag_msg"
    if ozel and file_word:
        return "flag_file"
    if file_word:
        return "file"
    if "mesaj" in h or h.startswith("not"):
        return "message"
    if h.startswith("tel") or "telefon" in h or "gsm" in h or "numara" in h:
        return "phone"
    if h == "ad" or h.startswith("adsoyad") or h.startswith("adi") or "isim" in h or h == "musteri":
        return "name"
    return None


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


def normalize_phone(raw: str) -> str:
    d = re.sub(r"\D", "", raw)
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 11 and d.startswith("0"):
        d = "9" + d            # 05321234567 -> 905321234567
    if len(d) == 10 and d.startswith("5"):
        d = "90" + d           # 5321234567 -> 905321234567
    return d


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


def parse_contacts(rows: list[list]) -> tuple[list[Contact], list[str]]:
    warnings: list[str] = []
    if not rows:
        return [], ["Dosya boş."]
    cols: dict[str, int] = {}
    for i, h in enumerate(rows[0]):
        c = classify(cell_text(h))
        if c and c not in cols:
            cols[c] = i
    if "phone" not in cols:
        return [], ['"Telefon" sütunu bulunamadı. İlk satırda başlıklar olmalı.']
    if "name" not in cols:
        warnings.append('"Ad" sütunu bulunamadı; {ad} boş kalacak.')

    def get(r: list, key: str, raw: bool = False):
        i = cols.get(key)
        if i is None or i >= len(r):
            return None if raw else ""
        return r[i] if raw else cell_text(r[i])

    out: list[Contact] = []
    seen: set[str] = set()
    for idx, r in enumerate(rows[1:], start=2):
        raw_phone = get(r, "phone")
        if not raw_phone:
            continue
        phone = normalize_phone(raw_phone)
        if len(phone) < 10:
            warnings.append(f'Satır {idx}: geçersiz telefon "{raw_phone}" atlandı.')
            continue
        if phone in seen:
            warnings.append(f"Satır {idx}: {phone} listede tekrar ediyor, atlandı.")
            continue
        seen.add(phone)
        out.append(Contact(
            row=idx,
            name=get(r, "name"),
            phone=phone,
            personal_msg=is_checked(get(r, "flag_msg", raw=True)),
            message=get(r, "message"),
            personal_file=is_checked(get(r, "flag_file", raw=True)),
            file_ref=get(r, "file"),
        ))
    return out, warnings


def load_contacts(path: str) -> tuple[list[Contact], list[str]]:
    return parse_contacts(read_rows(path))


def resolve_file(ref: str, folder: str, excel_path: str) -> str | None:
    """Belge yolunu bulur: tam yol, ya da klasörde (alt klasörler dahil) dosya adı."""
    ref = (ref or "").strip().strip('"')
    if not ref:
        return None
    p = Path(ref)
    if p.is_absolute() and p.is_file():
        return str(p)
    name = re.split(r"[\\/]", ref)[-1].lower()
    bases = [b for b in (folder, str(Path(excel_path).parent) if excel_path else "") if b]
    for base in bases:
        cand = Path(base) / ref
        if cand.is_file():
            return str(cand)
        for root, _dirs, files in os.walk(base):
            if root[len(base):].count(os.sep) > 2:
                continue
            for f in files:
                if f.lower() == name:
                    return str(Path(root) / f)
    return None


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

    def mark_sent(self, phone: str):
        if phone not in self.state["sent"]:
            self.state["sent"].append(phone)
        today = date.today().isoformat()
        if self.state.get("day") != today:
            self.state["day"], self.state["day_count"] = today, 0
        self.state["day_count"] += 1
        self._save_state()

    def today_count(self) -> int:
        return self.state["day_count"] if self.state.get("day") == date.today().isoformat() else 0

    def reset_campaign(self):
        self.state["sent"] = []
        self._save_state()


def report_path(excel_path: str) -> Path:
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
