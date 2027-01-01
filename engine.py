"""Bounded, synchronous scheduling. No frame queue, no disk screenshots."""

import ctypes, re
from collections import deque
from ctypes import wintypes as wt
from dataclasses import dataclass

user = ctypes.windll.user32


user.GetForegroundWindow.restype = wt.HWND


class GameClick:
    """Only foreground game clicks can wake the scanner. No global input hooks."""
    def __init__(self):
        self.target = None
        self.down = False
        self.pending = deque(maxlen=4)
        self.gear_flow = None
        self.gear_at = -100

    def check(self, now):
        target = self.target
        if not target or user.GetForegroundWindow() != target[0]:
            self.down = False
            return False
        hwnd, flow = target
        pressed = bool(user.GetAsyncKeyState(1) & 0x8000)
        edge, self.down = pressed and not self.down, pressed
        if not edge:
            return False
        pt, rect = wt.POINT(), wt.RECT()
        if not (user.GetCursorPos(ctypes.byref(pt))
                and user.ScreenToClient(hwnd, ctypes.byref(pt))
                and user.GetClientRect(hwnd, ctypes.byref(rect))
                and 0 <= pt.x < rect.right and 0 <= pt.y < rect.bottom):
            return False
        x, y = pt.x * 1280 / rect.right, pt.y * 720 / rect.bottom
        if y < 116 and (x < 165 or x > 1115):
            self.gear_flow, self.gear_at = flow, now
        elif now > flow.menu_until and not (flow is self.gear_flow and now - self.gear_at < 6):
            return False
        self.pending.append((flow, x, y, now))
        return True

    def consume(self, flow, now):
        # A confirmation can be clicked while the worker is still reading its
        # text. Apply the click after that frame, and never to another match.
        while self.pending:
            owner, x, y, when = self.pending.popleft()
            if owner is flow and 0 <= now - when <= 1.5:
                flow.click(x, y, when)


def is_game_window(hwnd):
    if not hwnd or not user.IsWindowVisible(hwnd):
        return False
    cls = ctypes.create_unicode_buffer(96)
    user.GetClassNameW(hwnd, cls, len(cls))
    if "Unity" not in cls.value:
        return False
    name = ctypes.create_unicode_buffer(240)
    user.GetWindowTextW(hwnd, name, len(name))
    return bool(re.search("master.?duel|大师决斗", name.value, re.I))


def foreground_game():
    # Inspect only the foreground window. A browser with a game title is unrelated.
    hwnd = user.GetForegroundWindow()
    if is_game_window(hwnd) and not user.IsIconic(hwnd):
        return hwnd
    return None


def game_window():
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, _):
        if is_game_window(hwnd):
            found.append(hwnd)
            return False
        return True

    user.EnumWindows(visit, 0)
    return found[0] if found else None


class Mem(ctypes.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("faults", wt.DWORD),
        ("peak", ctypes.c_size_t),
        ("rss", ctypes.c_size_t),
        ("rest", ctypes.c_size_t * 7),
    ]


def rss():
    m = Mem()
    ctypes.windll.psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(-1), ctypes.byref(m), ctypes.sizeof(m)
    )
    return m.rss / 1048576


def confirm_coin_hint(small):
    """Cheap gate only. The full-size face matcher must still confirm the toss."""
    core = small[84:96, 154:166]
    b, g, r = core.mean(axis=(0, 1))
    if not ((r > 150 and r - b > 40 and g > 105)
            or (min(b, g, r) > 145 and 25 < core.std() < 66)
            or (max(b, g, r) < 80 and core.std() < 35)):
        return False
    # Bright rim on both sides, even when the surrounding vortex is faint.
    strip = small[79:101, 136:184].min(axis=2)
    return (strip[:, :16] > 142).sum() >= 25 and (strip[:, -16:] > 142).sum() >= 25


@dataclass
class Scan:
    phase: str = "等待匹配"
    fast_until: float = 0
    last_read: float = -100
    last_small: object = None
    last_prompt: object = None
    last_banner: float = -100
    trigger: bool = False
    burst_ready: float = -100
    banner_on: bool = False
    retry_until: float = 0
    last_retry: float = -100
    candidate: str = ""
    candidate_time: float = -100
    method: str = ""
    score: float = 0.0
    checked: bool = False
    last_prompt_retry: float = -100
    last_title_retry: float = -100
    title_on: bool = False
    trace: str = ""
    last_step: float = -100
    gap: float = 0
    quick_until: float = -100
    cancelled: str = ""

    def interval(self, now):
        if now < self.quick_until:
            return 0.135
        if now < self.retry_until:
            return 0.24
        if now < self.fast_until:
            return 0.26
        if self.phase == "对局中":
            return 0.64
        return 0.58

    def step(self, v, frame, state, now):
        from vision import cv2, np

        if state.started is not None and now - state.started > 5400:
            state.clear()
            self.phase = "等待匹配"
        from result import shape, title_band, title_plane

        self.gap = now - self.last_step if self.last_step >= 0 else 0
        self.last_step = now
        self.trace = ""
        self.cancelled = ""
        flow = state.flow
        self.quick_until = flow.quick_until
        active = state.started is not None
        duration = now - state.started if active else 0
        probe = active and flow.needs_read(now, duration)
        quick = now < self.quick_until
        self.method = ""
        self.checked = False
        small = cv2.resize(frame, (320, 180))
        # This runs independently of both the white-pixel gate and OCR cooldown.
        mono = title_plane(small)
        glyph, self.score = shape(mono)
        if glyph and self.score >= 0.48:
            repeated = glyph == self.candidate and now - self.candidate_time < 1.3
            self.candidate, self.candidate_time = glyph, now
            if self.score >= 0.63 or (repeated and self.score >= 0.53):
                self.phase = "结算完成"
                self.fast_until = self.retry_until = self.quick_until = 0
                if state.latched:
                    state.absent_since = None
                    return
                self.method = "图形"
                return state.feed(("", "", glyph, ""), now)
        tiny = small[::2, ::2]
        b, g, r = tiny[22:60, 30:130].astype(np.int16).transpose(2, 0, 1)
        white = (np.minimum(np.minimum(b, g), r) > 185).mean()
        purple = ((b - g > 34) & (b - r > 4)).mean()
        dark = (np.maximum(np.maximum(b, g), r) < 110).mean()
        vortex = purple > 0.15 and dark > 0.16
        coin_hint = not state.coin and confirm_coin_hint(small)
        # Bright effects can keep the old white-pixel gate high for minutes.
        # Track title geometry separately so its leading edge skips OCR cooldown.
        plausible = self.score >= 0.44 or title_band(mono)
        title_edge = plausible and not self.title_on
        self.title_on = plausible
        banner = white > 0.036 or plausible
        banner_started = banner and not self.banner_on
        self.banner_on = banner
        gray = cv2.cvtColor(small[98:145, 49:271], cv2.COLOR_BGR2GRAY)
        prompt = gray > 147
        center = gray[9:37, 60:162]
        text_hint = (center < 90).mean() > 0.60 and (center > 105).sum() > 10
        changed = (
            self.last_small is None or cv2.absdiff(self.last_small, tiny).mean() > 4
        )
        new_text = self.last_prompt is None or (prompt != self.last_prompt).sum() >= 16
        intro = vortex and not self.trigger
        self.trigger = vortex
        if (
            intro
            and now >= self.burst_ready
            and (not state.order or now - state.last_order > 12)
        ):
            self.fast_until = now + 4
            self.burst_ready = now + 14
        if self.phase in ("选择顺序", "核对硬币") and now >= self.fast_until:
            self.phase = "对局中" if state.started is not None else "等待匹配"
        if self.phase in ("结算完成", "开局已取消") and not banner and now - state.last_end > 3:
            self.phase = "等待匹配"
        # Read the edge labels from the same frame, before the toss. Reuse this
        # OCR pass below. Never delay an opening or a result for mode detection.
        menu_read = None
        if (not active and not coin_hint and not plausible and not state.count
                and state.queue.due(small, now)):
            menu_read = v.detect(frame, coin_check=False, scene=True)
            state.queue.observe(menu_read[1], now)
            self.checked = True
        # A held result stays latched, even when its background is animated.
        if state.latched and not vortex:
            if banner:
                state.absent_since = None
                if not text_hint and not coin_hint:
                    return
            elif state.absent_since is None:
                state.absent_since = now
            elif now - state.absent_since >= 35:
                state.latched = False
        fast = now < self.fast_until
        age = now - self.last_read
        confirm_face = state.count == 1 and not state.coin
        opening = fast or intro or coin_hint or (vortex and (age > 1.4 or (new_text and text_hint)))
        # A brief prompt or newly visible title bypasses the periodic OCR timer.
        if (
            (title_edge or self.score >= 0.45)
            and now - self.last_retry >= 3
            and not vortex
        ):
            self.retry_until = now + 0.67
            self.last_retry = now
        retry = now < self.retry_until
        title = banner and (title_edge or banner_started or now - self.last_banner > 1.2 or retry)
        late_coin = state.order and not state.coin_from_text and now - state.last_order <= 4
        prompt_changed = new_text and text_hint and (not state.order or vortex or late_coin)
        fallback = age >= 14 and changed
        if not (probe or opening or title or prompt_changed or fallback or confirm_face):
            return
        # The fast path prioritizes title shape. Don't queue consecutive OCR jobs.
        if quick and not probe and not title_edge and age < 0.4:
            return
        if not (
            probe or retry or changed or new_text or confirm_face or banner_started or title_edge or age >= 14
        ):
            return
        if banner:
            self.last_banner = now
        self.last_small = tiny.copy()
        self.last_prompt = prompt
        self.last_read = now
        check_coin = bool(
            (vortex or coin_hint or confirm_face or (purple > 0.07 and dark > 0.24))
            and (not state.coin or (intro and now - state.last_order > 12))
        )
        # The second coin check needs no text inference on identical frames.
        items = []
        if not probe and ((confirm_face and not changed and not new_text and not plausible)
                or (coin_hint and not vortex and not text_hint and not title and not fallback)):
            im = (
                frame
                if frame.shape[:2] == (720, 1280)
                else cv2.resize(frame, (1280, 720))
            )
            ev = ("", "", "", v.coin_face(im))
        else:
            self.checked = True
            if menu_read is None:
                ev, items = v.detect(frame, coin_check=check_coin, scene=probe)
            else:
                ev, items = menu_read
                if check_coin:
                    im = frame if frame.shape[:2] == (720, 1280) else cv2.resize(frame, (1280, 720))
                    ev = (*ev[:3], v.coin_face(im))
            if probe:
                flow.last_probe = now
        coin, order, result, face = ev
        scene = flow.observe(items, now, duration) if active and items and not result else ""
        if probe and not items:
            flow.lobby_at = None
        self.quick_until = flow.quick_until
        if scene in ("cancel", "surrender", "lobby", "error", "menu"):
            self.trace = "scene=" + scene
            if scene == "surrender":
                self.method = "确认投降后返回"
                self.phase = "结算完成"
                self.fast_until = self.retry_until = self.quick_until = 0
                return state.feed(("", "", "负", ""), now)
            if scene == "cancel":
                self.cancelled = "加载失败后返回" if flow.error else "开局退回"
                state.clear()
                state.latched = True
                state.last_end = now
                state.absent_since = None
                self.phase = "开局已取消"
                self.fast_until = self.retry_until = self.quick_until = 0
                return
            if scene == "error":
                self.phase = "等待重连"
            return
        if result:
            self.method = "OCR"
        elif title and self.checked and (
            title_edge or (plausible and now - self.last_title_retry >= 0.6)
            or (banner_started and active and not vortex and not quick
                and now - self.last_title_retry >= 2)
        ):
            # The user may dismiss the result before the next capture.
            self.last_title_retry = now
            result = v.retry_title(frame)
            self.trace = "title-retry"
            if result:
                self.method = "局部OCR"
        if not result and not quick and self.checked and not coin and not order and not face and text_hint and (
            opening or prompt_changed
        ) and (not state.order or late_coin or intro) and now - self.last_prompt_retry >= (0.55 if fast else 1.6):
            self.last_prompt_retry = now
            coin, order = v.retry_prompt(frame)
            self.trace = "prompt-retry"
        if not (opening or text_hint or confirm_face or late_coin or (fallback and coin)):
            coin = order = ""
        if not check_coin:
            face = ""
        if face or coin or order:
            self.trace = f"{self.trace} face={face} coin={coin} order={order}"
        if state.order and not coin and not vortex:
            order = ""
        row = state.feed((coin, order, result, face), now)
        if result:
            self.phase = "结算完成"
            self.fast_until = self.retry_until = self.quick_until = 0
        elif state.order and not state.coin and now - state.last_order <= 4:
            self.phase = "核对硬币"
            self.fast_until = state.last_order + 4
        elif state.order:
            self.phase = "对局中"
            self.fast_until = 0
        elif coin or face:
            if self.phase != "选择顺序":
                self.fast_until = now + (14 if state.coin else 2)
            elif state.coin and state.started == now:
                self.fast_until = now + 14
            self.phase = "选择顺序"
        return row
