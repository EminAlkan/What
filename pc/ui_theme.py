"""
WA Toplu Gönderim - tasarım sistemi: renkler (açık/koyu), yazı tipleri ve ortak bileşenler.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

# (açık tema, koyu tema)
C = {
    "bg": ("#F4F6F8", "#0E1418"),
    "card": ("#FFFFFF", "#172027"),
    "card2": ("#F6F8FA", "#1D2830"),
    "border": ("#E4E8EC", "#26323B"),
    "text": ("#111B21", "#E9EDEF"),
    "muted": ("#667781", "#8696A0"),
    "accent": ("#00A884", "#00A884"),
    "accent_hover": ("#008F72", "#06CF9C"),
    "accent_soft": ("#E3F6F0", "#12352F"),
    "accent_text": ("#007A61", "#3DDAB0"),
    "danger": ("#E5484D", "#F15C6D"),
    "danger_hover": ("#C93A3F", "#D94A5B"),
    "danger_soft": ("#FDECEC", "#3A1E22"),
    "warn": ("#D97706", "#F5A524"),
    "warn_soft": ("#FEF3DC", "#3A2E15"),
    "info": ("#2563EB", "#60A5FA"),
    "info_soft": ("#E8F0FE", "#1B2A44"),
    "chat": ("#EFEAE2", "#0B141A"),
    "bubble": ("#D9FDD3", "#005C4B"),
    "bubble_text": ("#111B21", "#E9EDEF"),
    "phone_head": ("#008069", "#202C33"),
}
SIDE = {"bg": "#0B141A", "hover": "#16232B", "sel": "#103B33", "text": "#AEBAC1", "title": "#E9EDEF"}

FONT = "Segoe UI"


def F(size=13, bold=False, semibold=False):
    w = "bold" if (bold or semibold) else "normal"
    return ctk.CTkFont(family=FONT, size=size, weight=w)


def is_dark() -> bool:
    return ctk.get_appearance_mode() == "Dark"


def cur(name: str) -> str:
    """Tk / ttk bileşenleri için şu anki temanın rengi."""
    v = C[name]
    return v[1] if is_dark() else v[0]


def style_tree(root: tk.Misc, row_h: int = 34):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    card, text, muted, border = cur("card"), cur("text"), cur("muted"), cur("border")
    st.configure("WA.Treeview", background=card, fieldbackground=card, foreground=text,
                 rowheight=row_h, font=(FONT, 10), borderwidth=0, relief="flat")
    st.configure("WA.Treeview.Heading", background=cur("card2"), foreground=muted,
                 font=(FONT, 9, "bold"), relief="flat", borderwidth=0, padding=(8, 8))
    st.map("WA.Treeview.Heading", background=[("active", border)])
    st.map("WA.Treeview", background=[("selected", cur("accent_soft"))], foreground=[("selected", text)])
    st.layout("WA.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


def tree_tags(tree: ttk.Treeview):
    tree.tag_configure("odd", background=cur("card2"))
    tree.tag_configure("off", foreground="#9AA4AC" if not is_dark() else "#55626B")
    tree.tag_configure("ok", foreground=cur("accent_text"))
    tree.tag_configure("error", foreground=cur("danger"))
    tree.tag_configure("skip", foreground=cur("warn"))
    tree.tag_configure("sending", foreground=cur("info"), font=(FONT, 10, "bold"))


# ----------------------------------------------------------------- bileşenler

class Card(ctk.CTkFrame):
    def __init__(self, master, **kw):
        kw.setdefault("fg_color", C["card"])
        kw.setdefault("corner_radius", 14)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", C["border"])
        super().__init__(master, **kw)


def section_title(master, num: str, title: str, sub: str = ""):
    row = ctk.CTkFrame(master, fg_color="transparent")
    badge = ctk.CTkLabel(row, text=num, width=26, height=26, corner_radius=13, fg_color=C["accent_soft"],
                         text_color=C["accent_text"], font=F(12, True))
    badge.pack(side="left")
    ctk.CTkLabel(row, text=title, font=F(15, True), text_color=C["text"]).pack(side="left", padx=(10, 0))
    if sub:
        ctk.CTkLabel(row, text=sub, font=F(12), text_color=C["muted"]).pack(side="left", padx=(10, 0))
    return row


class Chip(ctk.CTkLabel):
    KINDS = {
        "neutral": (C["card2"], C["muted"]),
        "accent": (C["accent_soft"], C["accent_text"]),
        "danger": (C["danger_soft"], C["danger"]),
        "warn": (C["warn_soft"], C["warn"]),
        "info": (C["info_soft"], C["info"]),
    }

    def __init__(self, master, text="", kind="neutral", **kw):
        bg, fg = self.KINDS[kind]
        super().__init__(master, text=text, fg_color=bg, text_color=fg, corner_radius=11, height=24,
                         font=F(12, True), padx=10, **kw)

    def set(self, text: str, kind: str | None = None):
        if kind:
            bg, fg = self.KINDS[kind]
            self.configure(fg_color=bg, text_color=fg)
        self.configure(text=text)


class StatTile(Card):
    def __init__(self, master, title: str, color_key: str = "text", **kw):
        super().__init__(master, **kw)
        ctk.CTkLabel(self, text=title, font=F(12), text_color=C["muted"]).pack(anchor="w", padx=16, pady=(12, 0))
        self.value = ctk.CTkLabel(self, text="0", font=F(26, True), text_color=C[color_key])
        self.value.pack(anchor="w", padx=16, pady=(0, 12))

    def set(self, v):
        self.value.configure(text=str(v))


class Ring(tk.Canvas):
    """Yuvarlak ilerleme göstergesi."""

    def __init__(self, master, size=170, width=14):
        super().__init__(master, width=size, height=size, highlightthickness=0, bd=0)
        self.size, self.w = size, width
        self.frac = 0.0
        self.big, self.small = "0%", ""
        self.redraw()

    def set(self, frac: float, big: str, small: str):
        self.frac, self.big, self.small = max(0.0, min(1.0, frac)), big, small
        self.redraw()

    def redraw(self):
        self.delete("all")
        self.configure(bg=cur("card"))
        p = self.w / 2 + 4
        s = self.size - p
        self.create_oval(p, p, s, s, outline=cur("border"), width=self.w)
        if self.frac > 0:
            ext = -359.9 * self.frac
            self.create_arc(p, p, s, s, start=90, extent=ext, style="arc", outline=cur("accent"), width=self.w)
        c = self.size / 2
        self.create_text(c, c - 10, text=self.big, fill=cur("text"), font=(FONT, 26, "bold"))
        self.create_text(c, c + 22, text=self.small, fill=cur("muted"), font=(FONT, 11))


class Toast:
    """Sağ altta beliren kısa bildirim."""

    def __init__(self, root: ctk.CTk):
        self.root = root
        self.frame = None
        self.job = None

    def show(self, text: str, kind: str = "accent", ms: int = 2600):
        if self.frame is not None:
            self.frame.destroy()
        if self.job:
            self.root.after_cancel(self.job)
        bg = {"accent": "#0B141A", "danger": "#7A1F25", "warn": "#6B4A0B"}.get(kind, "#0B141A")
        dot = {"accent": "#00A884", "danger": "#F15C6D", "warn": "#F5A524"}.get(kind, "#00A884")
        f = ctk.CTkFrame(self.root, fg_color=bg, corner_radius=12)
        ctk.CTkLabel(f, text="●", text_color=dot, font=F(14)).pack(side="left", padx=(14, 6), pady=10)
        ctk.CTkLabel(f, text=text, text_color="#E9EDEF", font=F(13)).pack(side="left", padx=(0, 16), pady=10)
        f.place(relx=1.0, rely=1.0, x=-24, y=-24, anchor="se")
        f.lift()
        self.frame = f
        self.job = self.root.after(ms, self.hide)

    def hide(self):
        if self.frame is not None:
            self.frame.destroy()
            self.frame = None
        self.job = None


def pill_button(master, text, command, kind="neutral", **kw):
    colors = {
        "neutral": (C["card2"], C["text"], C["border"]),
        "accent": (C["accent_soft"], C["accent_text"], C["accent_soft"]),
    }[kind]
    kw.setdefault("height", 28)
    kw.setdefault("width", 40)
    kw.setdefault("corner_radius", 14)
    kw.setdefault("font", F(12))
    return ctk.CTkButton(master, text=text, command=command,
                         fg_color=colors[0], text_color=colors[1], hover_color=colors[2], **kw)


def ghost_button(master, text, command, **kw):
    kw.setdefault("height", 36)
    kw.setdefault("font", F(13))
    return ctk.CTkButton(master, text=text, command=command, corner_radius=10, fg_color="transparent",
                         border_width=1, border_color=C["border"], text_color=C["text"],
                         hover_color=C["card2"], **kw)


def primary_button(master, text, command, **kw):
    kw.setdefault("height", 40)
    kw.setdefault("font", F(14, True))
    return ctk.CTkButton(master, text=text, command=command, corner_radius=10, fg_color=C["accent"],
                         hover_color=C["accent_hover"], text_color="#FFFFFF", **kw)


def danger_button(master, text, command, **kw):
    kw.setdefault("height", 40)
    kw.setdefault("font", F(14, True))
    return ctk.CTkButton(master, text=text, command=command, corner_radius=10, fg_color=C["danger"],
                         hover_color=C["danger_hover"], text_color="#FFFFFF", **kw)
