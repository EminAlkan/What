"""Lisans ve güncelleme — MC Yönetim içindeki Lisans Paneli ile çalışır.

Merkez (Firebase Realtime Database, herkese açık okunan kayıtlar):
  firmalar/<KOD>             lisans: ad, uygulama, durum (aktif|kapali), bitis (YYYY-AA-GG), ozellikler, deneme
  firmalar/<KOD>/son/<cihaz> bu bilgisayarın son bağlantısı (günde bir yazılır; panelde "Cihazlar")
  duyuru/watoplu             duyuru mesajı + son sürüm: surum, pc (Windows kurulumu), apk, notlar
  uygulamalar/watoplu/tel    satıcının WhatsApp numarası ("Satıcıya yaz")

Kod: müşteriye verilen "K7P2QX@lisans-merkez-default-rtdb" (firma kodu + merkez).
Firmaya özel kurulumda (Lisans Paneli > Kurulum dosyası) kurulum, programın yanına
ayar.json yazar: {"kod": ..., "ad": ..., "merkez": "https://...firebaseio.com"}; program
ilk açılışta kodu kendisi girer (tek deneme; hata olursa kutu dolu gelir, döngüye girmez).
"""
from __future__ import annotations

import json
import os
import random
import re
import string
import sys
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from surum import SURUM

APP_ID = "watoplu"
UYARI_GUN = 15          # bitişten bu kadar gün önce uyar
TOLERANS = 7            # bitişten sonra bu kadar gün daha çalışır
CEVRIMDISI_GUN = 30     # internet yoksa son doğrulama bu kadar gün geçerli
DENETIM_ARALIK = 3 * 3600

OZ_WHATSAPP, OZ_SMS, OZ_EPOSTA, OZ_DOSYA = "whatsapp", "sms", "eposta", "dosya"
OZ_ADLARI = {OZ_WHATSAPP: "WhatsApp", OZ_EPOSTA: "E-posta", OZ_DOSYA: "Dosya gönderimi"}


def kurulum_klasoru() -> Path:
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent


def kurulum_ayari() -> dict | None:
    """Firmaya özel kurulumun yazdığı ayar.json (yoksa None)."""
    p = kurulum_klasoru() / "ayar.json"
    try:
        a = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    if not isinstance(a, dict) or len(kod_temiz(a.get("kod", ""))) < 4:
        return None
    return a


def kod_temiz(k: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(k or "").upper())


def merkez_url(h: str) -> str | None:
    h = str(h or "").strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
    if not h or not re.fullmatch(r"[a-z0-9.-]+", h):
        return None
    if h.endswith(".firebaseio.com") or h.endswith(".firebasedatabase.app"):
        return "https://" + h
    return "https://" + h + (".firebasedatabase.app" if "." in h else ".firebaseio.com")


def cozumle(girdi: str, varsayilan_merkez: str = "") -> tuple[str, str] | None:
    """'K7P2QX@lisans-merkez-default-rtdb' -> (KOD, https://...). Yalnız kod yazıldıysa kurulumdaki merkez kullanılır."""
    s = re.sub(r"\s+", "", str(girdi or ""))
    if "@" in s:
        k, h = s.split("@", 1)
        k, u = kod_temiz(k), merkez_url(h)
    else:
        k, u = kod_temiz(s), merkez_url(varsayilan_merkez) if varsayilan_merkez else None
    if len(k) < 4 or not u:
        return None
    return k, u


def kod_bul(metin: str) -> str | None:
    """Panodaki / mesajdaki metinde KOD@merkez biçimli kodu bulur."""
    for m in re.finditer(r"[A-Za-z0-9]{4,12}@[A-Za-z0-9.-]{3,}", metin or ""):
        if cozumle(m.group(0)):
            return m.group(0)
    return None


def ver_cmp(a: str, b: str) -> int:
    """2.10.0 > 2.9.3"""
    def p(v):
        out = []
        for x in str(v or "0").strip().lstrip("vV").split(".")[:3]:
            m = re.match(r"\d+", x)
            out.append(int(m.group(0)) if m else 0)
        return out + [0] * (3 - len(out))
    x, y = p(a), p(b)
    return (x > y) - (x < y)


def indirme_linki(u: str) -> str:
    """Google Drive paylaşım linkini doğrudan indirme linkine çevirir."""
    u = str(u or "").strip()
    m = re.search(r"/file/d/([\w-]{10,})|[?&]id=([\w-]{10,})", u)
    if m and "google.com" in u:
        return "https://drive.usercontent.google.com/download?id=" + (m.group(1) or m.group(2)) + "&export=download&confirm=t"
    return u


def tr_tarih(t: str) -> str:
    return f"{t[8:10]}.{t[5:7]}.{t[0:4]}" if t and len(t) >= 10 else (t or "")


def gun_kaldi(t: str) -> int | None:
    try:
        return (date.fromisoformat(str(t)[:10]) - date.today()).days
    except Exception:
        return None


class Durum:
    KOD_YOK, TAMAM, UYARI, KILIT = "kodyok", "tamam", "uyari", "kilit"

    def __init__(self, tur: str, baslik: str = "", metin: str = "", kritik: bool = False):
        self.tur, self.baslik, self.metin, self.kritik = tur, baslik, metin, kritik

    @property
    def izinli(self) -> bool:
        return self.tur in (Durum.TAMAM, Durum.UYARI)

    def __repr__(self):
        return f"Durum({self.tur}, {self.baslik!r}, {self.metin!r})"


class Lisans:
    def __init__(self, klasor: Path):
        self.dosya = Path(klasor) / "lisans.json"
        self.not_dosyasi = Path(klasor) / "guncelleme.txt"
        try:
            self.v = json.loads(self.dosya.read_text(encoding="utf-8"))
        except Exception:
            self.v = {}

    # ------------------------------------------------------------------ kayıt
    def _yaz(self):
        try:
            self.dosya.write_text(json.dumps(self.v, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass

    @property
    def kod(self) -> str: return self.v.get("kod", "")
    @property
    def merkez(self) -> str: return self.v.get("merkez", "")
    @property
    def kayit(self) -> dict | None:
        k = self.v.get("kayit")
        return None if not k or k.get("yok") else k
    @property
    def destek_tel(self) -> str: return self.v.get("tel", "")
    @property
    def son_denetim(self) -> float: return float(self.v.get("dogrulandi", 0))

    @property
    def kurulum_kodu(self) -> str:
        if not self.kod:
            return ""
        h = self.merkez.removeprefix("https://").removesuffix(".firebaseio.com").removesuffix(".firebasedatabase.app")
        return f"{self.kod}@{h}"

    def oz(self, k: str) -> bool:
        """Özellik açık mı (panelde kapatılmadıysa açıktır)."""
        oz = (self.kayit or {}).get("ozellikler") or {}
        return oz.get(k, True) is not False

    def durum(self) -> Durum:
        if not self.kod or "kayit" not in self.v:
            return Durum(Durum.KOD_YOK)
        if (self.v.get("kayit") or {}).get("yok"):
            return Durum(Durum.KILIT, "Lisans kaydı bulunamadı",
                         f"Bu bilgisayardaki firma kodunun ({self.kod}) lisans kaydı silinmiş ya da başka uygulamaya ait.")
        k = self.kayit or {}
        ad = k.get("ad") or "Firmanızın"
        if k.get("durum") == "kapali":
            return Durum(Durum.KILIT, "Lisans askıya alındı", f"{ad} kullanım lisansı askıya alınmıştır.")
        cevrimdisi = (time.time() - self.son_denetim) / 86400
        if self.son_denetim and cevrimdisi > CEVRIMDISI_GUN:
            return Durum(Durum.KILIT, "Lisans doğrulanamadı",
                         f"{int(cevrimdisi)} gündür lisans kontrol edilemedi. İnternete bağlanıp 'Tekrar dene'ye basın.")
        b = k.get("bitis") or ""
        t = gun_kaldi(b)
        if t is not None and t < -TOLERANS:
            return Durum(Durum.KILIT, "Deneme süresi bitti" if k.get("deneme") else "Lisans süresi doldu",
                         f"Kullanım süresi {tr_tarih(b)} tarihinde sona erdi.")
        if t is not None and t < 0:
            return Durum(Durum.UYARI, "", f"Lisans süresi {tr_tarih(b)} tarihinde doldu. "
                                          f"{TOLERANS + t} gün içinde program kilitlenecek.", True)
        if t is not None and t <= UYARI_GUN:
            ne = "bugün bitiyor" if t == 0 else f"{t} gün sonra bitiyor"
            return Durum(Durum.UYARI, "", ("Deneme sürümü: " if k.get("deneme") else "Lisans süresi ") +
                         f"{ne} ({tr_tarih(b)}).", t <= 3)
        return Durum(Durum.TAMAM)

    def izinli(self) -> bool:
        return self.durum().izinli

    def ozet(self) -> str:
        k = self.kayit
        if not k:
            return "Lisans yok"
        b = k.get("bitis") or ""
        t = gun_kaldi(b)
        s = "Süresiz lisans" if t is None else (f"Süresi {tr_tarih(b)} tarihinde doldu" if t < 0 else
                                               ("Deneme • " if k.get("deneme") else "") + f"Bitiş: {tr_tarih(b)} ({t} gün)")
        kapali = [ad for oz, ad in OZ_ADLARI.items() if not self.oz(oz)]
        return s + (("\nLisansta olmayan: " + ", ".join(kapali)) if kapali else "")

    # ------------------------------------------------------------------ duyuru / güncelleme
    def duyuru(self) -> dict | None:
        d = self.v.get("duyuru") or {}
        if not d.get("mesaj"):
            return None
        b = str(d.get("bitis") or "")
        if len(b) >= 10 and b[:10] < date.today().isoformat():
            return None       # bitis yalnız mesajı kapatır, sürüm bilgisi geçerli kalır
        if self.v.get("duyuruKapat") == d.get("tarih"):
            return None
        return d

    def duyuru_kapat(self, d: dict):
        self.v["duyuruKapat"] = d.get("tarih")
        self._yaz()

    def guncelleme(self, d: dict | None = None) -> dict | None:
        """Yeni sürüm varsa {'surum','link','notlar'}; yoksa None."""
        d = d if d is not None else (self.v.get("duyuru") or {})
        yeni, link = str(d.get("surum") or "").strip().lstrip("vV"), indirme_linki(d.get("pc") or "")
        if not yeni or not link or ver_cmp(yeni, SURUM) <= 0:
            return None
        return {"surum": yeni, "link": link, "notlar": d.get("notlar") or ""}

    def guncelleme_sorulsun(self, surum: str) -> bool:
        """"Sonra" denildiyse bu sürüm 20 saat, başarısız denemeden sonra 15 dakika sorulmaz."""
        try:
            v, ne, ts = self.not_dosyasi.read_text(encoding="utf-8").strip().split("|")
            t = datetime.fromisoformat(ts)
        except Exception:
            return True
        if v != surum:
            return True
        gecen = (datetime.now(timezone.utc) - t).total_seconds()
        if ne == "sonra" and gecen < 20 * 3600:
            return False
        if ne == "denendi" and gecen < 15 * 60:
            return False
        return True

    def guncelleme_not(self, surum: str, ne: str):
        try:
            self.not_dosyasi.write_text(f"{surum}|{ne}|{datetime.now(timezone.utc).isoformat()}", encoding="utf-8")
        except Exception:
            pass

    # ------------------------------------------------------------------ merkez
    def etkinlestir(self, girdi: str, varsayilan_merkez: str = "") -> dict:
        """Kodu doğrular ve bu bilgisayara kaydeder. Sorun varsa açıklamasıyla ValueError fırlatır."""
        c = cozumle(girdi, varsayilan_merkez)
        if not c:
            raise ValueError("Kod biçimi hatalı. Satıcınızın gönderdiği kodu olduğu gibi yapıştırın (ör. K7P2QX@lisans-merkez).")
        k, url = c
        try:
            x = _al(f"{url}/firmalar/{k}.json")
        except Exception:
            raise ValueError("Lisans merkezine ulaşılamadı. İnternet bağlantınızı kontrol edin.")
        if not x:
            raise ValueError("Bu firma kodu bulunamadı.")
        if (x.get("uygulama") or "kasatakip") != APP_ID:
            raise ValueError("Bu kod WA Toplu Gönderim için tanımlanmamış.")
        if x.get("durum") == "kapali":
            raise ValueError(f"{x.get('ad') or 'Firma'} lisansı askıya alınmış.")
        self.v = {k2: v for k2, v in self.v.items() if k2 in ("cihaz", "denenen")}
        self.v.update(kod=k, merkez=url)
        self._kaydet(x)
        self._ek_bilgi()
        return self.kayit

    def denetle(self, zorla: bool = False) -> Durum:
        """Merkezden güncel durumu çeker (en fazla 3 saatte bir). İnternet yoksa son kayıt geçerli."""
        if not self.kod or not self.merkez:
            return self.durum()
        if not zorla and time.time() - float(self.v.get("denendi", 0)) < DENETIM_ARALIK:
            return self.durum()
        self.v["denendi"] = time.time()
        try:
            x = _al(f"{self.merkez}/firmalar/{self.kod}.json")
            if not x or (x.get("uygulama") or "kasatakip") != APP_ID:
                self.v["kayit"] = {"yok": True}
                self.v["dogrulandi"] = time.time()
            else:
                self._kaydet(x)
                self._ek_bilgi()
        except Exception:
            pass
        self._yaz()
        return self.durum()

    def cikis(self):
        self.v = {k: v for k, v in self.v.items() if k in ("cihaz",)}
        self._yaz()

    def otomatik_dene(self) -> tuple[bool, str]:
        """Firmaya özel kurulumdaki kodu bir kez dener. (denendi mi, hata)"""
        a = kurulum_ayari()
        if not a or self.kod:
            return False, ""
        k = kod_temiz(a.get("kod"))
        if self.v.get("denenen") == k:
            return False, ""
        self.v["denenen"] = k
        self._yaz()
        try:
            self.etkinlestir(k, a.get("merkez", ""))
            return True, ""
        except ValueError as e:
            return True, str(e)

    def _kaydet(self, x: dict):
        b = x.get("bitis")
        self.v["kayit"] = {
            "ad": x.get("ad") or "", "durum": x.get("durum") or "aktif",
            "bitis": b if isinstance(b, str) else "", "deneme": bool(x.get("deneme")),
            "ozellikler": x.get("ozellikler") if isinstance(x.get("ozellikler"), dict) else {},
        }
        self.v["dogrulandi"] = time.time()
        self._yaz()

    def _ek_bilgi(self):
        url, k = self.merkez, self.kod
        bugun = date.today().isoformat()
        if self.v.get("son") != bugun:
            try:
                kim = (os.environ.get("COMPUTERNAME") or "Bilgisayar") + " / " + (os.environ.get("USERNAME") or "")
                if _yaz(f"{url}/firmalar/{k}/son/{self.cihaz()}.json",
                        {"ts": int(time.time() * 1000), "surum": SURUM, "kim": kim.strip(" /"), "plat": "windows"}):
                    self.v["son"] = bugun
            except Exception:
                pass
        try:
            d = _al(f"{url}/duyuru/{APP_ID}.json")
            self.v["duyuru"] = d or {}
        except Exception:
            pass
        try:
            u = _al(f"{url}/uygulamalar/{APP_ID}.json") or {}
            if u.get("tel"):
                self.v["tel"] = str(u["tel"])
        except Exception:
            pass
        self._yaz()

    def cihaz(self) -> str:
        c = self.v.get("cihaz")
        if not c:
            c = "W" + format(int(time.time() * 1000), "X") + "".join(random.choice("ABCDEFGHJKLMNPRSTUVYZ23456789") for _ in range(4))
            self.v["cihaz"] = c
            self._yaz()
        return c

    def destek_link(self) -> str | None:
        n = re.sub(r"\D", "", self.destek_tel)
        if len(n) == 11 and n[0] == "0":
            n = "9" + n
        elif len(n) == 10:
            n = "90" + n
        if len(n) < 11:
            return None
        ad = (self.kayit or {}).get("ad", "")
        msg = f"Merhaba, {ad} (firma kodu {self.kod}) için WA Toplu Gönderim lisansı hakkında görüşmek istiyorum."
        return "https://wa.me/" + n + "?text=" + urllib.request.quote(msg)


# ---------------------------------------------------------------------- HTTP
def _al(adres: str):
    r = urllib.request.Request(adres, headers={"User-Agent": "WaToplu/" + SURUM})
    with urllib.request.urlopen(r, timeout=15) as y:
        t = y.read().decode("utf-8").strip()
    return None if t in ("", "null") or not t.startswith("{") else json.loads(t)


def _yaz(adres: str, govde: dict) -> bool:
    r = urllib.request.Request(adres, data=json.dumps(govde).encode(), method="PUT",
                               headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "WaToplu/" + SURUM})
    with urllib.request.urlopen(r, timeout=15) as y:
        return 200 <= y.status < 300


def duyuru_al(lis: Lisans) -> dict | None:
    """Güncelleme denetimi için duyuru kaydı. Test: WT_GUNCELLEME_ADRES ortam değişkeni."""
    ozel = os.environ.get("WT_GUNCELLEME_ADRES")
    try:
        if ozel:
            return _al(ozel) or {}
        merkez = lis.merkez or merkez_url((kurulum_ayari() or {}).get("merkez", "")) or ""
        if merkez:
            d = _al(f"{merkez}/duyuru/{APP_ID}.json") or {}
            lis.v["duyuru"] = d
            lis._yaz()
            return d
    except Exception:
        pass
    return lis.v.get("duyuru") or None


def guncelleme_indir(link: str, hedef: Path, ilerleme=None) -> str | None:
    """İndirir ve gerçekten kurulum dosyası mı bakar. None: başarılı, yoksa hata metni."""
    try:
        r = urllib.request.Request(link, headers={"User-Agent": "WaToplu/" + SURUM})
        with urllib.request.urlopen(r, timeout=30) as y, open(hedef, "wb") as f:
            top = int(y.headers.get("Content-Length") or 0)
            n = 0
            while True:
                b = y.read(256 * 1024)
                if not b:
                    break
                f.write(b)
                n += len(b)
                if ilerleme:
                    ilerleme(n, top)
        with open(hedef, "rb") as f:
            if f.read(2) != b"MZ":
                return "İnen dosya bir kurulum dosyası değil (Drive linkinin paylaşımı \"Bağlantıya sahip olan herkes\" olmalı)."
        if hedef.stat().st_size < 500_000:
            return "İnen dosya eksik."
        return None
    except Exception as e:
        return str(e)
