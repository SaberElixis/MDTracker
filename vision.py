import re, ctypes
from result import read_title
from modes import ModeProbe
from transitions import Transition, surrender_result
from pathlib import Path
import numpy as np
import cv2
from maa.toolkit import Toolkit
from maa.tasker import Tasker
from maa.resource import Resource
from maa.controller import CustomController, Win32Controller
from maa.define import MaaWin32ScreencapMethodEnum as Method
from maa.pipeline import JOCR


class Offline(CustomController):
    def connect(self):
        return True

    def request_uuid(self):
        return "MD-offline"

    def screencap(self):
        return np.zeros((720, 1280, 3), np.uint8)


def parse(items):
    coin = order = result = ""
    lines = []
    for x, y, w, h, s in items:
        s = (
            re.sub(r"[^A-Z0-9一-鿿]", "", s.upper())
            .replace("後", "后")
            .replace("對", "对")
            .replace("選", "选")
            .replace("擇", "择")
        )
        if not s:
            continue
        if 180 < y + h / 2 < 600 and x + w > 285 and x < 995 and h >= 13:
            lines.append((y + h / 2, x, h, s))
    result = read_title(items)
    # Join only boxes sharing a baseline. A split "对手" changes who won the toss.
    grouped = []
    for y, x, h, word in sorted(lines):
        if not grouped or abs(y - grouped[-1][0]) > 0.52 * h:
            grouped.append((y, []))
        grouped[-1][1].append((x, word))
    lines = ["".join(s for _, s in sorted(row)) for _, row in grouped]
    text = "".join(lines)
    f = r"先[攻手]|FIRST"
    b = r"后[攻手]|SECOND"
    opp = r"对[方手]|OPPONENT|相手"
    choosing = re.search(r"正在选|正在决|选择|SELECTING|CHOOSING|DECIDING|CHOOSE", text)
    # One option may be clipped during the fade. Require explicit attribution.
    if choosing and re.search(opp, text) and re.search(f + "|" + b, text):
        return "输", "", result
    if re.search(f, text) and re.search(b, text):
        if re.search(opp, text):
            coin = "输"
        elif re.search("选择|SELECT|CHOOSE|GOFIRST|先攻后攻|先手后手", text):
            coin = "赢"
    else:
        for token, own, other in [(f, "先手", "后手"), (b, "后手", "先手")]:
            for s in lines:
                if not re.search(token, s) or len(s) > 36:
                    continue
                if re.search(
                    "请选择|正在选择|SELECTING|CHOOSING|CHOOSE|GOFIRSTOR|是否|决定权|WHETHER|FIRSTTURN|SECONDTURN",
                    s,
                ):
                    continue
                if re.search(opp, s) and not re.search("你|您|YOU(?!R)", s):
                    order = other
                elif re.search(
                    "你|您|我方|自己|YOU|GOING|本局|本次|本场|由我|自分", s
                ) or re.fullmatch(token, s):
                    order = own
    return coin, order, result


class Vision:
    def __init__(self):
        cv2.setNumThreads(1)
        root = Path(__file__).resolve().parent
        Toolkit.init_option(root)
        Tasker.set_recording(False)
        Tasker.set_save_draw(False)
        Tasker.set_save_on_error(False)
        Tasker.set_reco_image_raw(False)
        Tasker.set_reco_image_draws(False)
        Tasker.set_reco_image_cache_limit(1)
        Tasker.set_reco_image_cache_bytes(1048576)
        self.calls = 0
        self.shots = 0
        self.retry = 0
        self.r = Resource()
        if not self.r.post_bundle(root / "resource").wait().succeeded:
            raise RuntimeError("模型目录加载失败")
        self.c = Offline()
        if not self.c.post_connection().wait().succeeded:
            raise RuntimeError("离线识别初始化失败")
        self.t = Tasker()
        if not self.t.bind(self.r, self.c):
            raise RuntimeError("Maa 绑定失败")
        self.templates = []
        for name, label in [("head", "赢"), ("tail", "输")]:
            raw = cv2.imdecode(
                np.fromfile(root / "resource" / (name + "Coin.png"), np.uint8), 0
            )
            # Half-resolution matching keeps the larger coin scales inexpensive.
            for size in range(70, 161, 5):
                self.templates.append((cv2.resize(raw, (size, size)), label))
        self.live = None
        self.hwnd = None
        self.foreground = False

    def release(self):
        self.live = None
        self.t.clear_cache()
        self.t = None
        self.r.clear()
        self.c = None

    def capture(self):
        u = ctypes.windll.user32
        if not self.hwnd or not u.IsWindow(self.hwnd) or u.IsIconic(self.hwnd):
            self.live = None
            return None, "等待游戏窗口"
        if self.foreground and u.GetForegroundWindow() != self.hwnd:
            return None, "请切回游戏前台"
        if self.live is None:
            # Only demand-driven capture. Avoid a persistent graphics capture stream.
            method = Method.ScreenDC if self.foreground else Method.PrintWindow
            self.live = Win32Controller(self.hwnd, method)
            if not self.live.post_connection().wait().succeeded:
                self.live = None
                self.foreground = not self.foreground
                return None, "正在切换截图方式"
        self.shots += 1
        im = self.live.post_screencap().wait().get()
        if im is None or im.size == 0 or im[::24, ::24].std() < 3:
            self.retry += 1
            if self.retry >= 3:
                self.foreground = not self.foreground
                self.live = None
                self.retry = 0
            return None, "等待有效画面"
        self.retry = 0
        return im, "前台截图" if self.foreground else "窗口捕获"

    def detect(self, im, coin_check=True, *, scene=False):
        if im.shape[:2] != (720, 1280):
            im = cv2.resize(im, (1280, 720))
        face = self.coin_face(im) if coin_check else ""
        # A scene read includes lobby controls and LP indicators near the edges.
        items = (self.ocr_region(cv2.resize(im, (768, 432)), 0, 0, 0.6)
                 if scene else self.ocr(im))
        coin, order, result = parse(items)
        result = result or surrender_result(items)
        return (coin, order, result, face), items

    def retry_prompt(self, im):
        # The normal overview OCR downsamples small prompt text. Re-read just
        # the original prompt band, never a fresh screenshot.
        h, w = im.shape[:2]
        band = im[round(h * 0.54):round(h * 0.79), round(w * 0.12):round(w * 0.88)]
        roi = cv2.resize(band, (972, 180))
        return parse(self.ocr_region(roi, 154, 389, 1.0))[:2]

    def retry_title(self, im):
        # Retry on a contrast-normalized crop only when a title seems present.
        if im.shape[:2] != (720, 1280):
            im = cv2.resize(im, (1280, 720))
        gray = cv2.cvtColor(im[170:510, 60:1220], cv2.COLOR_BGR2GRAY)
        normal = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
        roi = cv2.cvtColor(normal, cv2.COLOR_GRAY2BGR)
        items = self.ocr_region(roi, 60, 170, 1.0)
        return read_title(items) or surrender_result(items)

    def coin_face(self, im):
        center = cv2.resize(cv2.cvtColor(im[180:540, 460:820], cv2.COLOR_BGR2GRAY),
                            (180, 180), interpolation=cv2.INTER_AREA)
        scores = {}
        best = {}
        for tmp, label in self.templates:
            margin = max(0, (180 - len(tmp)) // 2 - 24)
            region = center[margin:180-margin, margin:180-margin]
            val = cv2.minMaxLoc(cv2.matchTemplate(region, tmp, cv2.TM_CCOEFF_NORMED))[1]
            if val > scores.get(label, -2):
                scores[label] = val
                best[label] = tmp
        face = max(scores, key=scores.get)
        if abs(scores["赢"] - scores["输"]) < 0.07:
            return ""
        if scores[face] < 0.61:
            if scores[face] <= 0.40:
                return ""
            # Ignore the animated background if the coin itself is a strong match.
            tmp = best[face]
            d = len(tmp)
            mask = cv2.circle(np.zeros_like(tmp), (d // 2, d // 2), round(d * 0.34), 255, -1)
            corr = cv2.matchTemplate(center, tmp, cv2.TM_CCOEFF_NORMED, mask=mask)
            corr[~np.isfinite(corr)] = 0
            if cv2.minMaxLoc(corr)[1] >= 0.70:
                return face
            # Different particle effects around the same coin reduce correlation.
            core = im[334:386, 614:666].astype(float)
            b, g, r = core.mean(axis=(0, 1))
            halo = im[210:510, 490:790].astype(float)
            purple = ((halo[:, :, 0] - halo[:, :, 1]) > 45).mean()
            gold = r > 160 and r - b > 50 and g > 110
            dark = core.mean() < 75 and core.std() < 35
            if not (
                scores[face] > 0.40
                and purple > 0.2
                and ((face == "赢" and gold) or (face == "输" and dark))
            ):
                face = ""
        return face

    def ocr(self, im):
        roi = cv2.resize(im[110:610, 80:1200], (672, 300))
        return self.ocr_region(roi, 80, 110, 0.6)

    def ocr_region(self, roi, x0, y0, scale):
        self.calls += 1
        job = self.t.post_recognition("OCR", JOCR(), roi).wait().get()
        if not job or not job.nodes:
            raise RuntimeError("Maa OCR 未返回节点")
        items = []
        for r in job.nodes[0].recognition.all_results:
            if r.score < 0.52:
                continue
            x, y, w, h = r.box
            items.append((x0 + x / scale, y0 + y / scale, w / scale, h / scale, r.text))
        self.t.clear_cache()
        return items


class Round:
    def __init__(self):
        self.serial = 0
        self.last_mode = ""
        self.clear()
        self.last_end = -100
        self.latched = False
        self.absent_since = None

    def clear(self):
        self.serial += 1
        self.flow = Transition()
        self.queue = ModeProbe()
        self.mode = ""
        self.coin = self.order = self.face = ""
        self.count = 0
        self.started = None
        self.last_order = -100
        self.coin_from_text = False
        self.face_time = -100

    def feed(self, event, now):
        coin, order, result, face = event
        if result:
            self.last_end = now
            self.absent_since = None
            if self.latched:
                return
            self.last_mode = self.mode if self.started is not None else self.queue.current(now)
            row = (self.coin or "未知", self.order or "未知", result)
            self.clear()
            self.latched = True
            return row
        same = face and face == self.face and now - self.face_time < 1.25
        self.count = self.count + 1 if same else int(bool(face))
        self.face_time = now
        self.face = face
        confirmed = bool(coin)
        if not coin and self.count >= 2 and not self.coin_from_text:
            coin = face
        if coin:
            if (self.order and now - self.last_order > 12) or (
                not self.order and self.started is not None and now - self.started > 35
            ):
                self.clear()
            # Complete a partial opening, or replace a face with a stronger prompt.
            late = (self.order and now - self.last_order <= 4
                    and (not self.coin or (confirmed and not self.coin_from_text)))
            if not self.order or late:
                self.coin = coin
                self.coin_from_text = confirmed
        if order and not coin and self.started is not None and now - self.started > 40:
            self.clear()
        if order and not self.order:
            self.order = order
            self.last_order = now
        if coin or order:
            self.latched = False
            self.absent_since = None
            if self.started is None:
                self.started = now
                self.mode = self.queue.current(now)
