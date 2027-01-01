"""Compact floating session panel. Shown only over the active game, without activating the panel."""

import tkinter as tk
import i18n as ui
from ctypes import wintypes as wt, byref, sizeof, Structure
from engine import user, foreground_game
from display import Surface

NO_ACTIVATE = 0x08000000
TOPMOST = 0x00000008
TRANSPARENT = 0x20
LAYERED = 0x80000
SET_POSITION = 0x0010 | 0x0001  # SWP_NOACTIVATE | SWP_NOSIZE


def position(bounds, size, offset=None):
    """Keep a dragged HUD inside the current game, including left-hand monitors."""
    left, top, right, bottom = bounds
    width, height = size
    xspace, yspace = max(0, right - left - width), max(0, bottom - top - height)
    dx, dy = offset or (xspace - round(width / 10), max(55, round((bottom - top) * 0.18)))
    return left + min(xspace, max(0, dx)), top + min(yspace, max(0, dy))


class MonitorInfo(Structure):
    _fields_ = [("size", wt.DWORD), ("screen", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def workspace(hwnd):
    user.MonitorFromWindow.restype = wt.HANDLE
    info = MonitorInfo()
    info.size = sizeof(info)
    handle = user.MonitorFromWindow(hwnd, 2)
    if handle and user.GetMonitorInfoW(wt.HANDLE(handle), byref(info)):
        r = info.work
        return r.left, r.top, r.right, r.bottom
    return None


def strip_position(bounds, size, work=None, offset=None):
    """Prefer free desktop space. Fall back to the top edge of the game."""
    left, top, right, bottom = bounds
    width, height = size
    if offset is not None:
        return position(bounds, size, offset)
    if work:
        a, b, c, d = work
        x = max(a, min(c - width, right - width))
        y = max(b, min(d - height, top))
        if top - b >= height + 5:
            return x, top - height - 5
        if d - bottom >= height + 5:
            return x, bottom + 5
        if c - right >= width + 5:
            return right + 5, y
        if left - a >= width + 5:
            return left - width - 5, y
    return position(bounds, size, ((right - left - width) // 2, 4))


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

    STRIP = (216, 27)

    def __init__(self, root, toggle, hide, scale=1, *, compact=True):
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
        self.scale = scale
        self.auto = self.compact = compact
        self.near = False
        self.last_draw = None
        self.work = self.monitor_key = None
        self.size = self.dimensions()
        if compact:
            w.attributes("-alpha", 0.84)
        w.geometry("%dx%d" % self.size)
        self.cv = Surface(
            w, scale, width=self.size[0], height=self.size[1],
            bg="#f8fbff", highlightthickness=1, highlightbackground="#a9c4ed",
            bd=0, cursor="fleur",
        )
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.dragging = False
        self.manual = False
        self.prev = None
        self.anchor = self.offset = self.bounds = None
        w.update_idletasks()
        user.GetAncestor.restype = wt.HWND
        self.hwnd = self.native_window()

    def dimensions(self):
        size = self.STRIP if self.compact else (self.WIDTH, self.HEIGHT)
        return tuple(round(v * self.scale) for v in size)

    def resize(self, compact):
        if self.compact == compact:
            return
        self.compact = compact
        self.size = self.dimensions()
        self.near = False
        self.win.attributes("-alpha", 0.84 if compact else 1.0)
        self.win.geometry("%dx%d" % self.size)
        self.win.update_idletasks()
        self.hwnd = self.native_window()
        self.anchor = self.prev = None
        if self.last_draw:
            self.draw(*self.last_draw)

    def native_window(self):
        # Tk can replace its native wrapper on the first map.
        handle = user.GetAncestor(self.win.winfo_id(), 2)
        if handle:
            style = user.GetWindowLongW(handle, -20)
            flags = style | NO_ACTIVATE
            flags = flags | LAYERED | TRANSPARENT if self.compact else flags & ~TRANSPARENT
            if style != flags:
                user.SetWindowLongW(handle, -20, flags)
        return handle

    def sync(self):
        game = foreground_game() if self.enabled else None
        rect = wt.RECT()
        if (not game or not user.GetWindowRect(game, byref(rect))
                or rect.right <= rect.left or rect.bottom <= rect.top):
            if self.shown:
                self.win.withdraw()
            self.shown = self.dragging = False
            self.anchor = self.bounds = self.monitor_key = None
            return
        self.bounds = (rect.left, rect.top, rect.right, rect.bottom)
        if self.auto:
            # Alt is read only while the game is foreground. No global hotkey or hook.
            self.resize(not (self.dragging or user.GetAsyncKeyState(0x12) & 0x8000))
        if self.monitor_key != (game, self.bounds):
            self.monitor_key = (game, self.bounds)
            self.work = workspace(game)
        restore = not self.shown or not user.IsWindowVisible(self.hwnd)
        if restore:
            self.win.deiconify()
            self.win.update_idletasks()
            self.hwnd = self.native_window()
            self.shown = True
        if self.compact:
            target = strip_position(self.bounds, self.size, self.work, self.offset)
            cursor = wt.POINT()
            near = bool(user.GetCursorPos(byref(cursor)) and
                        -18 <= cursor.x - target[0] <= self.size[0] + 18 and
                        -18 <= cursor.y - target[1] <= self.size[1] + 18)
            if self.near != near:
                self.near = near
                self.win.attributes("-alpha", 0.0 if near else 0.84)
                self.hwnd = self.native_window()
        else:
            target = position(self.bounds, self.size, self.offset)
        actual = wt.RECT()
        if (restore or self.anchor != (game, target)
                or not user.GetWindowRect(self.hwnd, byref(actual))
                or (actual.left, actual.top) != target
                or not user.GetWindowLongW(self.hwnd, -20) & TOPMOST):
            self.move(*target)
            self.anchor = (game, target)

    def move(self, x, y):
        # Native absolute coordinates are unambiguous even for negative origins.
        if not user.SetWindowPos(self.hwnd, -1, x, y, 0, 0, SET_POSITION):
            self.anchor = None
            self.win.geometry(f"+{x}+{y}")

    def press(self, e):
        if self.compact:
            return
        self.start = (e.x_root, e.y_root, self.win.winfo_rootx(), self.win.winfo_rooty())
        self.dragging = False

    def drag(self, e):
        if self.compact or not hasattr(self, "start"):
            return
        a, b, x, y = self.start
        if not self.bounds or abs(e.x_root - a) + abs(e.y_root - b) < 5:
            return
        self.dragging = self.manual = True
        left, top = self.bounds[:2]
        target = position(self.bounds, self.size, (x + e.x_root - a - left, y + e.y_root - b - top))
        self.offset = target[0] - left, target[1] - top
        self.move(*target)

    def release(self, e):
        if self.compact or self.dragging:
            self.dragging = False
            return
        x, y = e.x / self.scale, e.y / self.scale
        if y <= 36 and x >= 218:
            self.hide()
        elif y <= 36 and 131 <= x < 218:
            self.toggle()

    def show_or_hide(self):
        self.enabled = not self.enabled
        self.sync()

    def draw(self, counts, paused, phase, coin, turn, mode=""):
        self.last_draw = (counts, paused, phase, coin, turn, mode)
        stamp = (self.compact, ui.english, *self.last_draw)
        if self.prev == stamp:
            return
        self.prev = stamp
        self.win.title(ui.tr("统计助手 · 本次运行"))
        c = self.cv
        c.delete("all")

        def txt(x, y, v, size=12, color="#193554", bold=False, anchor="w"):
            c.create_text(
                x,
                y,
                text=ui.tr(v),
                fill=color,
                anchor=anchor,
                font=("Segoe UI" if ui.english else "Microsoft YaHei UI", -size, "bold" if bold else "normal"),
            )

        if self.compact:
            c.create_rectangle(0, 0, *self.STRIP, fill="#102e51", outline="")
            c.create_oval(9, 11, 15, 17, fill="#93afcc" if paused else "#53f1c7", outline="")
            label = ui.tr(mode) if mode else ("Off" if ui.english else "已暂停") if paused else ui.tr(turn) or "MD"
            txt(21, 13, label, 12, "#e3efff", True)
            w, l = ("W", "L") if ui.english else ("胜", "负")
            size = 11 if max(counts.wins, counts.losses) > 99 else 13
            txt(96, 13, f"{counts.wins} {w}", size, "#63ffda", True, "center")
            txt(141, 13, f"{counts.losses} {l}", size, "#ffb7bf", True, "center")
            c.create_line(167, 6, 167, 21, fill="#6687ab")
            txt(191, 13, "Alt", 12, "#ffffff", True, "center")
            return

        mint = "#007460"
        gray = "#4f6784"
        c.create_rectangle(0, 0, self.WIDTH, 35, outline="", fill="#1259d2")
        txt(11, 17, "⠿  本次运行", 13, "#ffffff", True)
        txt(109, 17, str(counts.total) if ui.english else f"{counts.total} 局", 12 if counts.total < 1000 else 10, "#ffffff", False, "center")
        txt(
            175,
            17,
            "▶  开始识别" if paused else "Ⅱ  暂停识别",
            12,
            "#ffffff",
            True,
            "center",
        )
        txt(233, 17, "×", 19, "#ffffff", False, "center")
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
            txt(x, y, title, 12, "#334f74", False, "center")
            txt(x, y + 25, str(value), 21 if value < 1000 else 16, color, True, "center")

        card(42, 115, "#ffffff", "#c6d9f5")
        for x, title, rate, wins, total, unit, tint in [
            (48, "硬币胜率", counts.coin_rate, counts.coin_wins, counts.coin_total, "次", "#995200"),
            (126, "先手胜率", counts.first_rate, counts.first_wins, counts.first_settled, "局", "#145be0"),
            (204, "后手胜率", counts.second_rate, counts.second_wins, counts.second_settled, "局", "#6940c5"),
        ]:
            short = {"先手胜率": "First", "后手胜率": "Second"}
            txt(x, 56, short.get(title, title) if ui.english else title, 12, "#344f71", False, "center")
            txt(x, 78, rate, 16 if len(rate) > 5 else 18, tint, True, "center")
            amount = rate_counts(wins, total, unit, compact=True)
            txt(x, 101, amount, 11 if total < 10000 else 10, "#334f74", False, "center")
        for x in (87, 165):
            c.create_line(x, 54, x, 103, fill="#dbe7f9")

        card(122, 180, "#eef5ff", "#c8dcfa")
        metric(37, 138, "胜", counts.wins, mint)
        metric(94, 138, "负", counts.losses, "#bf3855")
        metric(151, 138, "平", counts.draws, "#39587e")
        metric(210, 138, "待结算", counts.pending, "#925100")
        label = "识别已关闭" if paused else (mode or phase)
        color = gray if paused else mint
        c.create_oval(13, 192, 19, 198, fill=color, outline="")
        txt(25, 195, label, 12, color, True)
        toss = ("Coin " + ui.tr(coin).lower() if ui.english else "硬币" + coin) if coin else ""
        status = " · ".join(x for x in (toss, ui.tr(turn)) if x)
        txt(239, 195, status, 12, "#925100", False, "e")
