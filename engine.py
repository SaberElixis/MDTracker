"""Bounded, synchronous scheduling. No frame queue, no disk screenshots."""

import ctypes, re
from ctypes import wintypes as wt
from dataclasses import dataclass

user = ctypes.windll.user32


user.GetForegroundWindow.restype = wt.HWND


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

    def interval(self, now):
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
        from result import shape

        self.method = ""
        self.checked = False
        small = cv2.resize(frame, (320, 180))
        # This runs independently of both the white-pixel gate and OCR cooldown.
        glyph, self.score = shape(small)
        if glyph and self.score >= 0.48:
            repeated = glyph == self.candidate and now - self.candidate_time < 1.3
            self.candidate, self.candidate_time = glyph, now
            if self.score >= 0.63 or (repeated and self.score >= 0.53):
                self.phase = "结算完成"
                self.fast_until = self.retry_until = 0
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
        banner = white > 0.036 or self.score >= 0.45
        banner_started = banner and not self.banner_on
        self.banner_on = banner
        gray = cv2.cvtColor(small[98:145, 49:271], cv2.COLOR_BGR2GRAY)
        prompt = gray > 147
        center = gray[9:37, 60:162]
        text_hint = (center < 90).mean() > 0.68 and (center > 145).sum() > 15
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
        if self.phase == "选择顺序" and now >= self.fast_until:
            self.phase = "对局中"
        if self.phase == "结算完成" and not banner and now - state.last_end > 3:
            self.phase = "等待匹配"
        # A held result stays latched, even when its background is animated.
        if state.latched and not vortex:
            if banner:
                state.absent_since = None
                if not text_hint:
                    return
            elif state.absent_since is None:
                state.absent_since = now
            elif now - state.absent_since >= 35:
                state.latched = False
        fast = now < self.fast_until
        age = now - self.last_read
        confirm_face = state.count == 1 and not state.coin
        opening = fast or intro or (vortex and age > 1.4)
        # A brief prompt or newly visible title bypasses the periodic OCR timer.
        if (
            (banner_started or self.score >= 0.45)
            and now - self.last_retry >= 3
            and not vortex
        ):
            self.retry_until = now + 0.67
            self.last_retry = now
        retry = now < self.retry_until
        title = banner and (banner_started or now - self.last_banner > 1.2 or retry)
        prompt_changed = new_text and text_hint and (not state.order or vortex)
        fallback = age >= 14 and changed
        if not (opening or title or prompt_changed or fallback or confirm_face):
            return
        if not (
            retry or changed or new_text or confirm_face or banner_started or age >= 14
        ):
            return
        if banner:
            self.last_banner = now
        self.last_small = tiny.copy()
        self.last_prompt = prompt
        self.last_read = now
        check_coin = bool(
            vortex and (not state.coin or (intro and now - state.last_order > 12))
        )
        # The second coin check needs no text inference on identical frames.
        if confirm_face and not changed and not new_text:
            im = (
                frame
                if frame.shape[:2] == (720, 1280)
                else cv2.resize(frame, (1280, 720))
            )
            ev = ("", "", "", v.coin_face(im))
        else:
            self.checked = True
            ev, _ = v.detect(frame, coin_check=check_coin)
        coin, order, result, face = ev
        if result:
            self.method = "OCR"
        elif retry and title and not banner_started and not vortex and self.checked:
            result = v.retry_title(frame)
            if result:
                self.method = "局部OCR"
            self.retry_until = 0
        if not (opening or text_hint or confirm_face):
            coin = order = face = ""
        if state.order and not coin and not vortex:
            order = ""
        row = state.feed((coin, order, result, face), now)
        if result:
            self.phase = "结算完成"
            self.fast_until = self.retry_until = 0
        elif state.order:
            self.phase = "对局中"
            self.fast_until = 0
        elif coin or face:
            if self.phase != "选择顺序":
                self.fast_until = now + 14
            self.phase = "选择顺序"
        return row
