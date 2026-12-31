"""Compact floating session panel. Shown only over the active game, without activating the panel."""

import tkinter as tk
import i18n as ui
from ctypes import wintypes as wt, byref
from engine import user, foreground_game


def rate_counts(wins, total, unit, *, compact=False):
    if ui.english:
        return f"{wins}/{total}" if total >= 1000 else f"{wins} / {total}"
    if compact:
        if total >= 1000:
            return f"{wins}/{total}"
        if total >= 100:
            return f"赢{wins}/{total}{unit}"
        if total >= 10:
            return f"赢{wins}/共{total}{unit}"
    return f"赢 {wins} / 共 {total} {unit}"


class Overlay:
    WIDTH = 252
    HEIGHT = 210

    def __init__(self, root, toggle, hide):
        self.root = root
        self.toggle = toggle
        self.hide = hide
        self.enabled = True
        self.shown = False
        self.win = tk.Toplevel(root)
        w = self.win
        w.withdraw()
        w.title(ui.tr("统计助手 · 本次运行"))
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.attributes("-alpha", 0.95)
        w.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.cv = tk.Canvas(
            w,
            width=self.WIDTH,
            height=self.HEIGHT,
            bg="#101b2b",
            highlightthickness=1,
            highlightbackground="#34516a",
            bd=0,
            cursor="fleur",
        )
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.dragging = False
        self.manual = False
        self.prev = None
        self.anchor = None
        # Tk wraps the canvas toplevel in a native window. Prevent the wrapper
        # from taking the foreground from the game when shown or clicked.
        w.update_idletasks()
        user.GetAncestor.restype = wt.HWND
        self.hwnd = user.GetAncestor(w.winfo_id(), 2)  # GA_ROOT
        style = user.GetWindowLongW(self.hwnd, -20)  # GWL_EXSTYLE
        user.SetWindowLongW(self.hwnd, -20, style | 0x08000000)  # WS_EX_NOACTIVATE

    def sync(self):
        hwnd = foreground_game() if self.enabled else None
        rect = wt.RECT()
        if not hwnd or not user.GetWindowRect(hwnd, byref(rect)):
            if self.shown:
                self.win.withdraw()
                self.shown = False
                self.dragging = False
            return
        if not self.manual:
            pos = (
                rect.right - self.WIDTH - 25,
                rect.top + max(55, int((rect.bottom - rect.top) * 0.18)),
            )
            if pos != self.anchor:
                self.anchor = pos
                self.move(*pos)
        if not self.shown:
            self.win.state("normal")
            self.shown = True

    def move(self, x, y):
        x0, y0 = user.GetSystemMetrics(76), user.GetSystemMetrics(77)
        x = max(x0, min(x, x0 + user.GetSystemMetrics(78) - self.WIDTH))
        y = max(y0, min(y, y0 + user.GetSystemMetrics(79) - self.HEIGHT))
        self.win.geometry(f"+{x}+{y}")

    def press(self, e):
        self.start = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())
        self.dragging = False

    def drag(self, e):
        a, b, x, y = self.start
        if abs(e.x_root - a) + abs(e.y_root - b) < 5 and not self.dragging:
            return
        self.dragging = self.manual = True
        self.move(x + e.x_root - a, y + e.y_root - b)

    def release(self, e):
        if self.dragging:
            return
        if e.y <= 36 and e.x >= 218:
            self.hide()
        elif e.y <= 36 and 131 <= e.x < 218:
            self.toggle()

    def show_or_hide(self):
        self.enabled = not self.enabled
        self.sync()

    def draw(self, counts, paused, phase, coin, turn):
        stamp = (ui.english, counts, paused, phase, coin, turn)
        if self.prev == stamp:
            return
        self.prev = stamp
        self.win.title(ui.tr("统计助手 · 本次运行"))
        c = self.cv
        c.delete("all")

        def txt(x, y, v, size=12, color="#d8e6fa", bold=False, anchor="w"):
            c.create_text(
                x,
                y,
                text=ui.tr(v),
                fill=color,
                anchor=anchor,
                font=("Segoe UI" if ui.english else "Microsoft YaHei UI", -size, "bold" if bold else "normal"),
            )

        mint = "#63e6c3"
        gray = "#9aafc6"
        c.create_rectangle(0, 0, self.WIDTH, 35, outline="", fill="#182b40")
        txt(11, 17, "⠿  本次运行", 13, "#eef6ff", True)
        txt(109, 17, str(counts.total) if ui.english else f"{counts.total} 局", 12 if counts.total < 1000 else 10, gray, False, "center")
        txt(
            175,
            17,
            "▶  开始识别" if paused else "Ⅱ  暂停识别",
            12,
            mint,
            True,
            "center",
        )
        txt(233, 17, "×", 19, gray, False, "center")
        # The opening and the outcome are independent, including during a game.
        def card(top, bottom, fill, edge):
            left, right, r = 8, self.WIDTH - 8, 8
            c.create_polygon(
                left+r, top, right-r, top, right, top, right, top+r,
                right, bottom-r, right, bottom, right-r, bottom,
                left+r, bottom, left, bottom, left, bottom-r,
                left, top+r, left, top, smooth=True, fill=fill, outline=edge,
            )

        def metric(x, y, title, value, color):
            txt(x, y, title, 12, "#b6cade", False, "center")
            txt(x, y + 25, str(value), 21 if value < 1000 else 16, color, True, "center")

        card(42, 115, "#192b42", "#2b4561")
        for x, title, rate, wins, total, unit, tint in [
            (48, "硬币胜率", counts.coin_rate, counts.coin_wins, counts.coin_total, "次", "#ffce79"),
            (126, "先手胜率", counts.first_rate, counts.first_wins, counts.first_settled, "局", "#8dc6ff"),
            (204, "后手胜率", counts.second_rate, counts.second_wins, counts.second_settled, "局", "#c7b0ff"),
        ]:
            short = {"先手胜率": "First", "后手胜率": "Second"}
            txt(x, 56, short.get(title, title) if ui.english else title, 12, "#c2d3e8", False, "center")
            txt(x, 78, rate, 16 if len(rate) > 5 else 18, tint, True, "center")
            amount = rate_counts(wins, total, unit, compact=True)
            txt(x, 101, amount, 11 if total < 10000 else 10, "#b6cade", False, "center")
        for x in (87, 165):
            c.create_line(x, 54, x, 103, fill="#344b65")

        card(122, 180, "#142b35", "#264551")
        metric(37, 138, "胜", counts.wins, mint)
        metric(94, 138, "负", counts.losses, "#ff96a3")
        metric(151, 138, "平", counts.draws, "#bfd1e3")
        metric(210, 138, "待结算", counts.pending, "#efc37c")
        label = "识别已关闭" if paused else phase
        color = gray if paused else mint
        c.create_oval(13, 192, 19, 198, fill=color, outline="")
        txt(25, 195, label, 12, color, True)
        toss = ("Coin " + ui.tr(coin).lower() if ui.english else "硬币" + coin) if coin else ""
        status = " · ".join(x for x in (toss, ui.tr(turn)) if x)
        txt(239, 195, status, 12, "#efc37c", False, "e")
