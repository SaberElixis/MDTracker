import re, ctypes
from result import read_title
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
            lines.append(s)
    result = read_title(items)
    text = "".join(lines)
    f = r"先[攻手]|FIRST"
    b = r"后[攻手]|SECOND"
    opp = r"对[方手]|OPPONENT|相手"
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
                    "请选择|正在选择|SELECTING|CHOOSE|GOFIRSTOR|是否|决定权|WHETHER|FIRSTTURN|SECONDTURN",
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
            for size in (140, 150, 160, 170, 180, 190, 200, 210, 220, 230, 240):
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

    def detect(self, im, coin_check=True):
        if im.shape[:2] != (720, 1280):
            im = cv2.resize(im, (1280, 720))
        face = self.coin_face(im) if coin_check else ""
        items = self.ocr(im)
        coin, order, result = parse(items)
        return (coin, order, result, face), items

    def retry_title(self, im):
        # Retry on a contrast-normalized crop only when a title seems present.
        if im.shape[:2] != (720, 1280):
            im = cv2.resize(im, (1280, 720))
        gray = cv2.cvtColor(im[170:510, 60:1220], cv2.COLOR_BGR2GRAY)
        normal = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
        roi = cv2.cvtColor(normal, cv2.COLOR_GRAY2BGR)
        return read_title(self.ocr_region(roi, 60, 170, 1.0))

    def coin_face(self, im):
        center = cv2.cvtColor(im[210:510, 490:790], cv2.COLOR_BGR2GRAY)
        scores = {}
        for tmp, label in self.templates:
            val = cv2.matchTemplate(center, tmp, cv2.TM_CCOEFF_NORMED).max()
            scores[label] = max(val, scores.get(label, 0))
        face = max(scores, key=scores.get)
        if scores[face] < 0.61:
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
        if abs(scores["赢"] - scores["输"]) < 0.07:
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
        self.clear()
        self.last_end = -100
        self.latched = False
        self.absent_since = None

    def clear(self):
        self.serial += 1
        self.coin = self.order = self.face = ""
        self.count = 0
        self.started = None
        self.last_order = -100
        self.coin_from_text = False

    def feed(self, event, now):
        coin, order, result, face = event
        if result:
            self.last_end = now
            self.absent_since = None
            if self.latched:
                return
            row = (self.coin or "未知", self.order or "未知", result)
            self.clear()
            self.latched = True
            return row
        self.count = self.count + 1 if face and face == self.face else int(bool(face))
        self.face = face
        confirmed = bool(coin)
        if not coin and self.count >= 2 and not self.coin_from_text:
            coin = face
        if coin:
            if (self.order and now - self.last_order > 12) or (
                not self.order and self.started is not None and now - self.started > 35
            ):
                self.clear()
            if not self.order:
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
