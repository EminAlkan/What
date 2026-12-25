"""
WA Toplu Gönderim - WhatsApp Masaüstü (Windows uygulaması) ile gönderim.

Yöntem (kullanıcının eski VBA çözümündeki gibi, daha güvenli hali):
  1) whatsapp://send?phone=... ile sohbet açılır (imleç mesaj kutusunda gelir)
  2) WhatsApp penceresi bulunur, öne getirilir ve önde olduğu doğrulanır
  3) Metin ya da dosya panoya konur, Ctrl+V ile yapıştırılır, Enter ile gönderilir
Her tuştan önce WhatsApp'ın hâlâ önde olduğu kontrol edilir; değilse işlem durur,
böylece yanlışlıkla başka bir pencereye yazılmaz.
"""
from __future__ import annotations

import os
import random
import struct
import sys
import time
from pathlib import Path

from core import StopRequested

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes as wt

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    GMEM_MOVEABLE = 0x0002
    CF_UNICODETEXT = 13
    CF_HDROP = 15
    KEYEVENTF_KEYUP = 0x0002
    VK_CONTROL, VK_RETURN, VK_V, VK_F24 = 0x11, 0x0D, 0x56, 0x87
    SW_RESTORE = 9
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wt.HGLOBAL
    kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
    kernel32.GlobalUnlock.restype = wt.BOOL
    kernel32.GlobalFree.argtypes = [wt.HGLOBAL]
    kernel32.GlobalFree.restype = wt.HGLOBAL
    kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    kernel32.QueryFullProcessImageNameW.restype = wt.BOOL

    user32.OpenClipboard.argtypes = [wt.HWND]
    user32.OpenClipboard.restype = wt.BOOL
    user32.EmptyClipboard.restype = wt.BOOL
    user32.CloseClipboard.restype = wt.BOOL
    user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
    user32.SetClipboardData.restype = wt.HANDLE
    user32.GetClipboardData.argtypes = [wt.UINT]
    user32.GetClipboardData.restype = wt.HANDLE
    user32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wt.UINT
    user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_size_t]
    user32.GetForegroundWindow.restype = wt.HWND
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.SetForegroundWindow.restype = wt.BOOL
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.IsIconic.argtypes = [wt.HWND]
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]
    user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowThreadProcessId.restype = wt.DWORD
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.BringWindowToTop.argtypes = [wt.HWND]
    user32.IsWindow.argtypes = [wt.HWND]
    user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
    user32.AttachThreadInput.restype = wt.BOOL
    kernel32.GetCurrentThreadId.restype = wt.DWORD
    kernel32.GetTickCount.restype = wt.DWORD

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]

    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.GetLastInputInfo.restype = wt.BOOL
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
    shell32.DragQueryFileW.argtypes = [wt.HANDLE, wt.UINT, wt.LPWSTR, wt.UINT]
    shell32.DragQueryFileW.restype = wt.UINT


# ----------------------------------------------------------------- pano

def _open_clipboard():
    for _ in range(20):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.05)
    raise RuntimeError("Pano (clipboard) açılamadı. Başka bir program kullanıyor olabilir.")


def _global(data: bytes):
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not h:
        raise MemoryError("Bellek ayrılamadı")
    p = kernel32.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    kernel32.GlobalUnlock(h)
    return h


def set_clipboard_text(text: str):
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\x00\x00"
    h = _global(data)
    _open_clipboard()
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            raise RuntimeError("Metin panoya konamadı")
    finally:
        user32.CloseClipboard()


def set_clipboard_files(paths: list[str]):
    """Dosyaları Gezgin'de 'Kopyala' yapılmış gibi panoya koyar (CF_HDROP)."""
    files = ("\0".join(str(Path(p).resolve()) for p in paths) + "\0\0").encode("utf-16-le")
    dropfiles = struct.pack("<IiiII", 20, 0, 0, 0, 1)  # pFiles=20, pt=(0,0), fNC=0, fWide=1
    h_drop = _global(dropfiles + files)
    h_effect = _global(struct.pack("<I", 1))           # DROPEFFECT_COPY
    fmt_effect = user32.RegisterClipboardFormatW("Preferred DropEffect")
    _open_clipboard()
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_HDROP, h_drop):
            kernel32.GlobalFree(h_drop)
            raise RuntimeError("Dosya panoya konamadı")
        if not user32.SetClipboardData(fmt_effect, h_effect):
            kernel32.GlobalFree(h_effect)
    finally:
        user32.CloseClipboard()


def get_clipboard_text() -> str:
    _open_clipboard()
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def get_clipboard_files() -> list[str]:
    _open_clipboard()
    try:
        h = user32.GetClipboardData(CF_HDROP)
        if not h:
            return []
        n = shell32.DragQueryFileW(h, 0xFFFFFFFF, None, 0)
        out = []
        for i in range(n):
            ln = shell32.DragQueryFileW(h, i, None, 0)
            buf = ctypes.create_unicode_buffer(ln + 1)
            shell32.DragQueryFileW(h, i, buf, ln + 1)
            out.append(buf.value)
        return out
    finally:
        user32.CloseClipboard()


# ----------------------------------------------------------------- pencereler ve klavye

def _process_name(hwnd) -> str:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():
        return "__self__"
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(h)


def _title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def list_windows() -> list[tuple]:
    out = []

    def cb(hwnd, _lp):
        if user32.IsWindowVisible(hwnd):
            t = _title(hwnd)
            if t:
                r = wt.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                out.append((hwnd, t, _process_name(hwnd), (r.right - r.left) * (r.bottom - r.top)))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def find_whatsapp_window():
    """WhatsApp masaüstü penceresini bulur (tarayıcı sekmelerini ve bu programı hariç tutar)."""
    best = None
    for hwnd, title, exe, area in list_windows():
        if exe == "__self__":
            continue
        exe_l, t = exe.lower(), title.strip()
        browser = any(b in exe_l for b in ("chrome", "msedge", "firefox", "opera", "brave"))
        if browser:
            continue
        if "whatsapp" in exe_l or t == "WhatsApp" or t.startswith("WhatsApp ") or t.endswith("- WhatsApp"):
            if best is None or area > best[1]:
                best = (hwnd, area)
    return best[0] if best else None


def _key(vk, up=False):
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, 0)


def press_ctrl_v():
    _key(VK_CONTROL); _key(VK_V); time.sleep(0.05); _key(VK_V, True); _key(VK_CONTROL, True)


def press_enter():
    _key(VK_RETURN); time.sleep(0.04); _key(VK_RETURN, True)


def idle_seconds() -> float:
    """Kullanıcının klavye/fareye en son dokunmasından bu yana geçen süre."""
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 999.0
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def bring_to_front(hwnd) -> bool:
    """Pencereyi öne getirir (Windows'un odak kısıtını giriş kuyruğunu bağlayarak aşar)."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    fg = user32.GetForegroundWindow()
    me = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(other and other != me and user32.AttachThreadInput(me, other, True))
    try:
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, other, False)
    time.sleep(0.2)
    if user32.GetForegroundWindow() != hwnd:
        _key(VK_F24); _key(VK_F24, True)   # zararsız tuş: odak iznini almak için
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.25)
    return user32.GetForegroundWindow() == hwnd


# ----------------------------------------------------------------- gönderici

class WhatsAppDesktop:
    name = "WhatsApp Masaüstü"

    def __init__(self, log, open_wait: float = 4.0):
        self.log = log
        self.open_wait = (max(1.5, open_wait), max(1.5, open_wait) + 1.5)
        self.hwnd = None
        self.on_state = None   # arayüze durum bildirimi: on_state(metin, seviye)

    def _state(self, text: str, level: str = "info"):
        if self.on_state:
            try:
                self.on_state(text, level)
            except Exception:
                pass

    def _wait_idle(self, stop, need: float = 2.5, max_wait: float = 600):
        """Kullanıcı yazarken/fareyi kullanırken araya girmemek için boşta kalmasını bekler."""
        start = time.time()
        warned = False
        while idle_seconds() < need and time.time() - start < max_wait:
            if not warned:
                self._state("Sıradaki mesaj hazır: klavye ve fareyi birkaç saniye bırakın", "warn")
                warned = True
            self._sleep(stop, 0.4)

    def _sleep(self, stop, a: float, b: float | None = None):
        if stop.wait(random.uniform(a, b) if b else a):
            raise StopRequested()

    def _ensure_front(self) -> bool:
        hwnd = find_whatsapp_window()
        if not hwnd:
            return False
        self.hwnd = hwnd
        if user32.GetForegroundWindow() == hwnd:
            return True
        return bring_to_front(hwnd)

    def prepare(self, stop) -> bool:
        if not IS_WINDOWS:
            self.log("❌ Masaüstü modu sadece Windows'ta çalışır.")
            return False
        if not find_whatsapp_window():
            self.log("WhatsApp masaüstü uygulaması açılıyor…")
            try:
                os.startfile("whatsapp:")
            except OSError:
                self.log("❌ WhatsApp masaüstü uygulaması bulunamadı. Microsoft Store'dan kurup oturum açın.")
                return False
            for _ in range(20):
                self._sleep(stop, 1)
                if find_whatsapp_window():
                    break
        if not find_whatsapp_window():
            self.log("❌ WhatsApp penceresi bulunamadı. Uygulamayı açıp oturum açtığınızdan emin olun.")
            return False
        self.log("✓ WhatsApp masaüstü uygulaması hazır. Gönderim boyunca klavye ve fareye dokunmayın.")
        return True

    def _guard(self, stop):
        if stop.is_set():
            raise StopRequested()
        if not self._ensure_front():
            raise RuntimeError("WhatsApp penceresi önde değil (başka bir pencereye tıklanmış olabilir)")

    def send(self, phone: str, text: str, files, stop,
             caption: bool = False) -> tuple[bool, str]:
        if isinstance(files, str):
            files = [files]
        files = [f for f in (files or []) if f]
        as_caption = bool(caption and text and files)
        self._wait_idle(stop)
        prev = user32.GetForegroundWindow()
        self._state("Gönderiliyor: birkaç saniye klavye ve fareye dokunmayın", "busy")
        try:
            return self._send(phone, text, files, stop, as_caption)
        finally:
            self._restore(prev)
            self._state("Arada bilgisayarı kullanabilirsiniz", "ok")

    def _restore(self, prev):
        """Gönderimden sonra kullanıcının çalıştığı pencereye geri döner."""
        try:
            wa = find_whatsapp_window()
            if prev and prev != wa and user32.IsWindow(prev) and _process_name(prev) != "__self__":
                bring_to_front(prev)
        except Exception:
            pass

    def _send(self, phone, text, files, stop, as_caption) -> tuple[bool, str]:
        try:
            os.startfile(f"whatsapp://send?phone={phone}")
        except OSError as e:
            return False, f"WhatsApp açılamadı: {e}"
        self._sleep(stop, *self.open_wait)
        try:
            self._guard(stop)
            # 1) Dosya
            if files:
                set_clipboard_files(files)       # birden fazla dosya tek seferde yapıştırılır
                self._sleep(stop, 0.4, 0.8)
                self._guard(stop)
                press_ctrl_v()
                self._sleep(stop, 2.2, 3.2)          # dosya önizlemesi açılsın
                if as_caption:
                    set_clipboard_text(text)
                    self._sleep(stop, 0.3, 0.6)
                    self._guard(stop)
                    press_ctrl_v()
                    self._sleep(stop, 0.8, 1.4)
                self._guard(stop)
                press_enter()
                size_mb = sum(Path(f).stat().st_size for f in files) / 1_048_576
                self._sleep(stop, min(20.0, 2.0 + size_mb / 2))  # yükleme başlasın

            # 2) Mesaj (dosyadan sonra)
            if text and not as_caption:
                if files:
                    self._sleep(stop, 1.0, 2.0)
                set_clipboard_text(text)
                self._sleep(stop, 0.4, 0.8)
                self._guard(stop)
                press_ctrl_v()
                self._sleep(stop, 0.8, 1.6)
                self._guard(stop)
                press_enter()
                self._sleep(stop, 1.0, 1.6)
        except StopRequested:
            raise
        except Exception as e:
            return False, str(e)[:160]
        what = ("dosya + açıklama" if as_caption else
                "dosya + mesaj" if (text and files) else "dosya" if files else "mesaj")
        if len(files) > 1:
            what = what.replace("dosya", f"{len(files)} dosya", 1)
        return True, what

    def alive(self) -> bool:
        return True

    def quit(self):
        pass
