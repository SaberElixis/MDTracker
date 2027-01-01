import csv, sqlite3, os, sys, queue, threading, time, traceback, ctypes, math
from pathlib import Path
from datetime import date, timedelta
import calendar
from periods import Period, month_shift
import tempfile
from contextlib import closing
import shutil
from version import VERSION
import storage
from display import Surface, enable_dpi, dpi_scale, fit_scale, rounded
import i18n as ui
from i18n import tr
from ledger import PENDING, SessionStats, MODE_SQL
from modes import MODES, ModeProbe, classify
from overlay import Overlay, rate_counts
import logging
from logging.handlers import RotatingFileHandler

enable_dpi()
ROOT = Path(__file__).resolve().parent
SELFTEST = sys.argv[1:] == ["--self-test"]
if SELFTEST:
    _tmp = tempfile.TemporaryDirectory(prefix="MDTracker-check-")
    DATA = Path(_tmp.name)
else:
    DATA = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        / "MDTracker"
    )
DATA.mkdir(parents=True, exist_ok=True)
ui.load(DATA)

import tkinter as tk
from tkinter import filedialog, messagebox
from engine import game_window, GameClick, Scan, rss, user

TITLE = "游戏王大师决斗统计助手"


def single_instance():
    # Prevent accidental duplicate capture loops when the launcher is opened twice.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, r"Local\MDTracker_F92987B3_Desktop")
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        hwnd = user.FindWindowW(None, TITLE) or user.FindWindowW(None, ui.TITLE_EN)
        if hwnd:
            if user.IsIconic(hwnd):
                user.ShowWindow(hwnd, 9)
            user.SetForegroundWindow(hwnd)
        sys.exit(0)
    return mutex


if not SELFTEST:
    instance = single_instance()
    if not (DATA / "licenses" / VERSION).exists():
        shutil.copytree(
            ROOT / "licenses", DATA / "licenses" / VERSION, dirs_exist_ok=True
        )


events = queue.Queue(maxsize=32)
tests = queue.Queue(maxsize=4)
pause = threading.Event()
pause.set()
panel = None
session = SessionStats()
logger = logging.getLogger("monitor")
handler = RotatingFileHandler(
    DATA / "识别诊断.log", maxBytes=180000, backupCount=1, encoding="utf-8", delay=True
)
handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
logger.addHandler(handler)
logger.setLevel(logging.INFO)
stop = threading.Event()
wake = threading.Event()
live = {
    "status": "等待游戏启动",
    "phase": "待机",
    "duel_mode": "",
    "coin": "",
    "turn": "",
    "shots": 0,
    "reads": 0,
}


def rest(seconds):
    wake.wait(max(0.025, seconds))
    wake.clear()


clicks = GameClick()


def watch_menu():
    if stop.is_set():
        return
    active = clicks.target is not None and not pause.is_set()
    if active and clicks.check(time.monotonic()):
        wake.set()
    root.after(32 if active else 200, watch_menu)


def monitor():
    v = state = None
    hwnd = None
    unloaded_at = None
    shot_base = read_base = 0
    scan = Scan()
    prior = None
    logged = 0
    trace_at = 0
    unavailable = 0
    while not stop.is_set():
        try:
            if (
                unloaded_at is not None
                and time.monotonic() - unloaded_at >= 30
                and v is not None
            ):
                # Release the native OCR session and retained capture when the game is gone.
                shot_base, read_base = live["shots"], live["reads"]
                old = v
                v = None
                old.release()
                del old
                import gc

                gc.collect()
                unloaded_at = None
            req = None
            try:
                req = tests.get_nowait()
            except queue.Empty:
                pass
            if req == "reset":
                clicks.target = None
                if state:
                    state.clear()
                scan = Scan()
                prior = None
                logger.info("reset")
                live.update(coin="", turn="", duel_mode="", phase="等待匹配")
                continue
            if not req:
                if pause.is_set():
                    clicks.target = None
                    if state and state.started is None:
                        state.queue = ModeProbe()
                        live["duel_mode"] = ""
                    if v:
                        v.live = None
                        if unloaded_at is None:
                            unloaded_at = time.monotonic()
                    rest(5)
                    continue
                if not hwnd or not user.IsWindow(hwnd):
                    clicks.target = None
                    if hwnd and state is not None:
                        state.clear()
                        live.update(coin="", turn="", duel_mode="")
                        scan = Scan()
                    hwnd = game_window()
                if not hwnd or user.IsIconic(hwnd) or not user.IsWindowVisible(hwnd):
                    clicks.target = None
                    if state and state.started is None:
                        state.queue = ModeProbe()
                        live["duel_mode"] = ""
                    if v:
                        v.live = None
                        if unloaded_at is None:
                            unloaded_at = time.monotonic()
                    live.update(
                        status="游戏已最小化" if hwnd else "等待游戏启动", phase="待机"
                    )
                    rest(2)
                    continue
                if user.IsHungAppWindow(hwnd):
                    clicks.target = None
                    if state and state.started is not None and not state.flow.played:
                        state.flow.error = True
                        state.flow.last_probe = -100
                    live.update(status="等待游戏响应", phase="等待重连")
                    rest(0.7)
                    continue
            unloaded_at = None
            if v is None:
                live.update(status="加载识别模型", phase="准备中")
                from vision import Vision, Round, cv2, np

                v = Vision()
                if state is None:
                    state = Round()
                v.ocr(np.zeros((720, 1280, 3), np.uint8))
                v.calls = 0
                if not req:
                    continue
            if req:
                image = cv2.imdecode(np.fromfile(req, np.uint8), cv2.IMREAD_COLOR)
                if image is None:
                    events.put(("test", "图片无法读取"))
                else:
                    (coin, order, result, face), items = v.detect(image, scene=True)
                    events.put(
                        (
                            "test",
                            f"{tr('模式')}  {tr(classify(items) or '未分类')}\n"
                            + ui.image_summary(coin or face, order, result)
                            + "  ".join(i[-1] for i in items),
                        )
                    )
                    del image
                continue
            if stop.is_set() or pause.is_set():
                continue
            if hwnd != v.hwnd:
                v.hwnd = hwnd
                v.live = None
                v.foreground = False
            start = time.monotonic()
            clicks.consume(state.flow, start)
            im, mode = v.capture()
            live.update(shots=shot_base + v.shots, status=mode)
            if im is None:
                unavailable += 1
                if start - logged >= 8:
                    logged = start
                    logger.info("capture unavailable %s", mode)
                live.update(phase="等待画面")
                rest(0.28 if mode == "等待有效画面" and unavailable <= 3 else 2.5)
                continue
            unavailable = 0
            if pause.is_set():
                del im
                continue
            serial = state.serial
            try:
                row = scan.step(v, im, state, start)
            finally:
                del im
            clicks.target = (hwnd, state.flow) if state.started is not None else None
            if scan.gap > 1.6 or (scan.trace and start - trace_at >= 1.0):
                trace_at = start
                logger.info("probe key=%s gap=%.2f title=%.2f ocr=%s %s",
                            serial, scan.gap, scan.score, scan.checked, scan.trace)
            if scan.cancelled:
                events.put(("cancel", (serial, scan.cancelled)))
                logger.info("cancelled key=%s reason=%s", serial, scan.cancelled)
                prior = None
            elif prior and state.serial != serial and not row:
                logger.warning("unsettled key=%s next=%s gap=%.2f", prior[0], state.serial, scan.gap)
                prior = None
            if row:
                events.put(("match", (serial, *row, state.last_mode)))
                prior = None
                logger.info(
                    "settled key=%s result=%s via=%s score=%.2f",
                    serial,
                    row[2],
                    scan.method,
                    scan.score,
                )
            elif state.started is not None:
                snapshot = (state.serial, state.coin, state.order, PENDING, state.mode)
                if snapshot != prior:
                    events.put(("match", snapshot))
                    prior = snapshot
                    logger.info("opening key=%s coin=%s turn=%s mode=%s", *snapshot[:3], state.mode)
            if start - logged >= 30 or (
                scan.score >= 0.45 and scan.checked and start - logged >= 3
            ):
                logged = start
                logger.info(
                    "capture=%s phase=%s shots=%d ocr=%d title=%.2f",
                    mode,
                    scan.phase,
                    v.shots,
                    v.calls,
                    scan.score,
                )
            live.update(
                phase=scan.phase,
                coin=state.coin,
                turn=state.order,
                duel_mode=state.mode if state.started is not None else state.queue.current(start),
                reads=read_base + v.calls,
            )
            # Minimum start-to-start interval plus mandatory idle time after expensive frames.
            elapsed = time.monotonic() - start
            # Back off further if a slow machine cannot keep up with the target.
            delay = (max(0.05, scan.interval(start) - elapsed) if start < scan.quick_until
                     else max(0.15, min(1.5, elapsed * 0.65), scan.interval(start) - elapsed))
            rest(delay)
        except Exception:
            live.update(status="识别异常，正在重试", phase="异常")
            events.put(("error", traceback.format_exc()))
            rest(5)


def add(data, serial=None):
    global page
    ledger.update(serial, *data)
    page = 0
    refresh()


def send(req):
    if tests.full():
        return
    tests.put_nowait(req)
    wake.set()


def test():
    name = filedialog.askopenfilename(
        filetypes=[(tr("截图"), "*.png *.jpg *.jpeg *.bmp *.webp")]
    )
    if name:
        send(name)


def export():
    name = filedialog.asksaveasfilename(
        defaultextension=".csv", initialfile=tr("大师决斗战绩.csv")
    )
    if name:
        try:
            with open(name, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(map(tr, ["时间", "硬币", "顺序", "结果", "模式"]))
                w.writerows(
                    map(tr, (*row[:4], row[4] or "未分类")) for row in db.execute(
                        f"select stamp,coin,turn,outcome,{MODE_SQL} from matches order by id"
                    )
                )
        except OSError as e:
            messagebox.showerror(tr("导出失败"), str(e))


BG = "#edf4fc"
PANEL = "#ffffff"
DEEP = "#f4f8ff"
EDGE = "#d5e3f4"
TEXT = "#102746"
MUTED = "#455f80"
DIM = "#566c89"
MINT = "#007563"
GOLD = "#975100"
BLUE = "#145be0"
VIOLET = "#7043cb"
ROSE = "#bc304d"
BAR = "#eaf1fc"
LINK = "#213f64"
ACCENT = "#1261eb"
SOFT = "#e6f0ff"
WIN_BG = "#d9f8ef"
LOSS_BG = "#ffe6ea"


def create_window():
    icon = ROOT / "assets" / "icon.ico"
    try:
        window = tk.Tk()
    except tk.TclError as exc:
        # On restricted Windows profiles Tcl can fail to traverse %TEMP%
        # although Python can read the extracted files. Use a fresh private
        # subdirectory next to the executable only if initialization failed.
        if not getattr(sys, "frozen", False) or "init.tcl" not in str(exc):
            raise
        global _tk_fallback
        _tk_fallback = tempfile.TemporaryDirectory(
            prefix="MDTracker-ui-",
            dir=Path(sys.executable).parent,
            ignore_cleanup_errors=True,
        )
        folder = Path(_tk_fallback.name)
        for var, sub in [("TCL_LIBRARY", "_tcl_data"), ("TK_LIBRARY", "_tk_data")]:
            target = folder / sub
            shutil.copytree(ROOT / sub, target)
            os.environ[var] = str(target)
        icon = Path(shutil.copy2(icon, folder))
        window = tk.Tk()
    window.title(tr(TITLE))
    window.iconbitmap(str(icon))
    return window


def load_records():
    recovery = None
    while True:
        try:
            if recovery is None:
                return storage.startup(DATA)
            return storage.recover(DATA, recovery)
        except (OSError, sqlite3.Error, ValueError) as exc:
            if SELFTEST:
                raise
            choice = messagebox.askyesnocancel(
                tr("无法打开战绩库"),
                (f"{ui.error(exc)}\n\nYes: Locate your existing database.\n"
                 "No: Reconnect the drive and retry.\nCancel: Exit MDTracker." if ui.english else
                 f"{exc}\n\n是：选择已有「战绩.db」所在的文件夹。\n"
                "否：重新连接磁盘后重试。\n取消：退出助手。"), parent=root
            )
            if choice is None:
                root.destroy()
                sys.exit(0)
            recovery = None
            if choice:
                path = filedialog.askdirectory(parent=root, title=tr("选择已有战绩.db 所在的文件夹"),
                                               initialdir=DATA, mustexist=True)
                if path:
                    recovery = Path(path).resolve()


root = create_window()
root.withdraw()
records, ledger = load_records()
db = ledger.db
if not SELFTEST:
    root.deiconify()

root.configure(bg=BG)
sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
def screen_scale():
    return fit_scale(dpi_scale(root.winfo_id()), sw, sh)


scale = screen_scale()


def px(value):
    return round(value * scale)


W, H = min(1136, int((sw - 30) / scale)), min(794, int((sh - 98) / scale))
root.geometry(f"{px(W)}x{px(H)}+{max(0, (sw - px(W)) // 2)}+{max(0, (sh - px(H)) // 2 - px(20))}")
root.minsize(min(px(930), sw - 24), min(px(620), sh - 88))
root.option_add("*Font", "{Microsoft YaHei UI} 10")


def center_dialog(t, width, height):
    x = root.winfo_rootx() + px((W - width) / 2)
    y = root.winfo_rooty() + px((H - height) / 2)
    t.geometry(f"{px(width)}x{px(height)}+{x}+{y}")


def canvas(parent, bg=BG):
    return Surface(parent, scale, bg=bg, bd=0, highlightthickness=0)


def box(c, x, y, w, h, bg=PANEL, r=13, border=""):
    if h <= 60 and w <= 470:
        return c.tile(x, y, w, h, bg, r, border)
    # Rounded panels without retaining bitmap backing images.
    r = min(w / 2, h / 2, r)
    return c.create_polygon(
        x + r,
        y,
        x + w - r,
        y,
        x + w,
        y,
        x + w,
        y + r,
        x + w,
        y + h - r,
        x + w,
        y + h,
        x + w - r,
        y + h,
        x + r,
        y + h,
        x,
        y + h,
        x,
        y + h - r,
        x,
        y + r,
        x,
        y,
        fill=bg,
        outline=border,
        smooth=True,
        splinesteps=12,
    )


def text(c, x, y, s, size=14, color=TEXT, bold=False, anchor="w", latin=False):
    return c.create_text(
        x,
        y,
        text=tr(s),
        font=(
            ("Segoe UI Semibold" if bold and size < 18 else "Segoe UI")
            if latin or ui.english and s != "简体中文" else "Microsoft YaHei UI",
            -max(13, size),
            "bold" if bold and (size >= 18 or not (latin or ui.english)) else "normal",
        ),
        fill=color,
        anchor=anchor,
    )


def line(c, x, y, x2, y2, color=EDGE, width=1):
    c.create_line(x, y, x2, y2, fill=color, width=width)


def dot(c, x, y, r, color):
    c.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="")


def hit(c, x, y, w, h, fn, *, hover=True):
    key = c.create_rectangle(x, y, x + w, y + h, outline="", fill="")
    c.action(key, "<Button-1>", lambda e: c.after_idle(fn))
    if hover:
        c.action(key, "<Enter>", lambda e: c.configure(cursor="hand2"))
        c.action(key, "<Leave>", lambda e: c.configure(cursor=""))
    return key


def button(c, x, y, w, label, fn, primary=False, h=36, symbol=None, accent=False):
    bg = ACCENT if primary else SOFT if accent else PANEL
    fg = PANEL if primary else BLUE if accent else LINK
    edge = "" if primary or accent else "#c5d8ef"
    b = box(c, x, y, w, h, bg, 10, edge)
    center = x + w / 2
    if symbol:
        c.glyph(symbol, x + (14 if symbol == "plus" else 18), y + h / 2, fg if primary else BLUE, 17)
    size = 15 if primary or (not ui.english and w >= 90) else 14
    if w > 200:
        size = 14
    if ui.english and symbol == "plus":
        size = 13
    text(c, center + (10 if symbol else 0), y + h / 2, label,
         size, fg, primary or ui.english, "center")
    key = hit(c, x, y, w, h, fn, hover=False)
    original = c.itemcget(b, "image")
    def hover(e):
        c.configure(cursor="hand2")
        color = "#0648bd" if primary else "#d8e9ff"
        c.hover = rounded(c._root(), c.px(w), c.px(h), c.px(10), edge, color)
        c.itemconfigure(b, image=c.hover)
    c.action(key, "<Enter>", hover)
    c.action(key, "<Leave>", lambda e: (c.configure(cursor=""), c.itemconfigure(b, image=original)))


def section(c, name, title, y=30):
    box(c, 21, y - 14, 28, 28, SOFT, 9)
    c.glyph(name, 35, y, BLUE, 20)
    text(c, 59, y, title, 18, TEXT, True)


def icon(c, x, y):
    from PIL import Image, ImageTk
    size = c.px(50)
    if getattr(c, "hero_size", None) != size:
        with Image.open(ROOT / "assets" / "icon.ico") as ico:
            art = ico.ico.getimage((256, 256)).resize((size, size), Image.Resampling.LANCZOS)
            c.hero_icon = ImageTk.PhotoImage(art)
            c.hero_size = size
    c.create_image(x, y, image=c.hero_icon)


def edit(k=None):
    data = (
        list(
            db.execute(
                f"select coin,turn,outcome,{MODE_SQL} from matches where id=?", (k,)
            ).fetchone()
        )
        if k
        else ["未知", "未知", "胜", ""]
    )
    t = tk.Toplevel(root)
    t.title(tr("修正对局" if k else "补录对局"))
    t.transient(root)
    t.configure(bg=PANEL)
    center_dialog(t, 414, 364)
    t.resizable(False, False)
    t.grab_set()
    c = canvas(t, PANEL)
    c.pack(fill="both", expand=True)

    def save():
        if k:
            if data[2] == PENDING:
                messagebox.showinfo(
                    tr("待结算"), tr("请选择胜、负或平，再保存结果。"), parent=t
                )
                return
            current = db.execute(
                "select outcome from matches where id=?", (k,)
            ).fetchone()
            if original == PENDING and current and current[0] != PENDING:
                if not messagebox.askyesno(
                    tr("结算已识别"), tr("程序已识别到结果，仍要使用手动选择吗？"), parent=t
                ):
                    t.destroy()
                    return
            ledger.change(k, data)
            refresh()
        else:
            add(data)
        t.destroy()

    original = data[2]

    def remove():
        if messagebox.askyesno(tr("删除记录"), tr("确定删除所选对局？"), parent=t):
            ledger.change(k)
            refresh()
            t.destroy()

    def choose(i, val):
        data[i] = val
        draw()

    def draw():
        c.delete("all")
        text(c, 25, 31, t.title(), 19, TEXT, True)
        for i, (name, opts) in enumerate(
            [("硬币", "赢 输 未知"), ("顺序", "先手 后手 未知"), ("结果", "胜 负 平")]
        ):
            y = 77 + 53 * i
            text(c, 26, y, name, 14, MUTED)
            for j, val in enumerate(opts.split()):
                x = 95 + j * 100
                active = data[i] == val
                box(
                    c,
                    x,
                    y - 18,
                    92,
                    36,
                    SOFT if active else DEEP,
                    8,
                    BLUE if active else EDGE,
                )
                text(c, x + 46, y, val, 14, BLUE if active else LINK, True, "center")
                hit(c, x, y - 18, 92, 36, lambda a=i, b=val: choose(a, b))
        for j, mode in enumerate((*MODES, "")):
            x = 15 + 97 * j
            active = data[3] == mode
            box(c, x, 221, 92, 34, SOFT if active else DEEP, 8, BLUE if active else EDGE)
            text(c, x + 46, 238, mode or "未分类", 13, BLUE if active else LINK, True, "center")
            hit(c, x, 221, 92, 34, lambda v=mode: choose(3, v))
        line(c, 24, 279, 390, 279)
        if k:
            text(c, 26, 321, tr("删除记录"), 13, ROSE)
            hit(c, 22, 305, 80, 32, remove)
        button(c, 193, 304, 89, "取消", t.destroy)
        button(c, 292, 304, 95, "保存", save, True)

    draw()
    t.bind("<Escape>", lambda e: t.destroy())
    t.bind("<Return>", lambda e: save())


def toggle():
    if pause.is_set():
        pause.clear()
        live.update(status="正在连接")
    else:
        pause.set()
    logger.info("monitor %s", "off" if pause.is_set() else "on")
    wake.set()
    header()
    telemetry()
    paint_panel()


def paint_panel():
    if panel:
        panel.draw(session, pause.is_set(), live["phase"], live["coin"], live["turn"], live["duel_mode"])


def switch_panel():
    if panel:
        panel.show_or_hide()
        header()


def follow_game():
    if not stop.is_set() and panel:
        try:
            panel.sync()
        except (tk.TclError, OSError):
            logger.exception("Window tracking failed")
        finally:
            root.after(100 if panel.shown else 200, follow_game)


def reset():
    if messagebox.askyesno(
        tr("重置本局"), tr("结束本局跟踪？已记录的待结算对局会保留，可在列表中修正或删除。")
    ):
        send("reset")


top = canvas(root)
main = canvas(root)
side = canvas(root)
log = canvas(root)
bot = canvas(root)
page = 0
limit = 6
recent = []
last_view = None
scope = Period()


def open_records():
    try:
        os.startfile(records)
    except OSError as exc:
        messagebox.showerror(tr("无法打开战绩目录"), str(exc), parent=root)


def change_storage():
    t = tk.Toplevel(root)
    t.title(tr("战绩存储位置"))
    t.transient(root)
    t.configure(bg=PANEL)
    t.resizable(False, False)
    center_dialog(t, 610, 362)
    t.grab_set()
    c = canvas(t, PANEL)
    c.pack(fill="both", expand=True)
    target = tk.StringVar(t, str(records))

    def path_view(y, var):
        box(c, 24, y, 450, 38, DEEP, 7, EDGE)
        entry = tk.Entry(t, textvariable=var, readonlybackground=DEEP, fg=LINK,
                         selectbackground="#29516a", bd=0, highlightthickness=0,
                         state="readonly", font=("Microsoft YaHei UI", -px(14)))
        entry.place(x=px(34), y=px(y + 6), width=px(430), height=px(26))
        entry.xview_moveto(1)
        return entry

    def choose(value=None):
        if value is None:
            value = filedialog.askdirectory(parent=t, title=tr("选择战绩存储文件夹"),
                                             initialdir=target.get(), mustexist=True)
        if value:
            target.set(str(Path(value).resolve()))
            dest_view.xview_moveto(1)

    def save():
        global db, ledger, records
        try:
            folder = Path(target.get()).resolve(strict=True)
            if records.samefile(folder):
                t.destroy()
                return
            path = folder / storage.DATABASE
            identity, count = storage.check_target(path)
            if identity is not None and not messagebox.askyesno(
                tr("目标已存在战绩库"),
                (f"{path}\n\nThis database contains {count} duels. Save a timestamped backup "
                "and replace it with your current history? The two databases will stay separate."
                if ui.english else f"{path}\n\n该库有 {count} 条战绩。继续将把它另存为带时间戳的备份，"
                "再将当前全部记录复制到这里。两份记录不会合并。\n\n确认继续吗？"),
                parent=t, default="no",
            ):
                return
            # The worker only queues events. No Tk callbacks can write during the snapshot.
            new, archive = storage.migrate(DATA, records, ledger, folder, identity)
        except (sqlite3.Error, OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror(tr("未更改存储位置"),
                (f"{ui.error(exc)}\n\nStill using the original database. Check folder permissions "
                 "and free disk space." if ui.english else f"{exc}\n\n将继续使用原战绩库。请检查目标文件夹的写入权限和可用空间。"),
                parent=t)
            return
        records, ledger, db = folder, new, new.db
        t.destroy()
        refresh()
        count = db.execute("select count(*) from matches").fetchone()[0]
        msg = (f"Now using {records / storage.DATABASE}\n\nCopied {count} duels. "
               "The original database remains in place." if ui.english else f"已切换到 {records / storage.DATABASE}\n\n共 {count} 条战绩。原位置保留一份副本。")
        if archive:
            msg += f"\n\nPrevious destination backed up to\n{archive}" if ui.english else f"\n\n目标位置原有的战绩已备份至\n{archive}"
        messagebox.showinfo(tr("战绩存储位置已更新"), msg, parent=root)

    text(c, 24, 32, tr("战绩存储位置"), 18, TEXT, True)
    text(c, 584, 32, "SQLite  ·  战绩.db", 13, MINT, True, "e")
    line(c, 24, 58, 586, 58)
    text(c, 24, 83, "当前目录", 13, MUTED, True)
    path_view(100, tk.StringVar(t, str(records)))
    button(c, 486, 100, 100, "打开目录", open_records, h=38)
    text(c, 24, 163, "新目录", 13, MUTED, True)
    dest_view = path_view(180, target)
    button(c, 486, 180, 100, "选择文件夹", choose, h=38)
    text(c, 24, 246, "保存后立即切换。全部历史战绩和待结算记录都会复制到新目录。", 13, LINK)
    text(c, 24, 270, "原库保留作备份，之后只写入新库。日志和程序文件仍在原位置。", 13, MUTED)
    text(c, 24, 321, "恢复默认位置", 13, MINT, True)
    hit(c, 22, 301, 170 if ui.english else 105, 40, lambda: choose(DATA))
    button(c, 366, 302, 95, "取消", t.destroy, h=38)
    button(c, 473, 302, 113, "保存更改", save, True, h=38)
    t.bind("<Escape>", lambda e: t.destroy())
    return t


def switch_language():
    try:
        ui.select(DATA, not ui.english)
    except OSError as exc:
        messagebox.showerror("Language / 语言", str(exc), parent=root)
        return
    root.title(tr(TITLE))
    layout()


def header():
    c = top
    c.delete("all")
    icon(c, 26, 40)
    text(c, 65, 30, TITLE, 22, TEXT, True)
    text(c, 66, 55, "D U E L   S T A T I S T I C S" if ui.english else "M A S T E R   D U E L",
         13, BLUE, True, latin=True)
    right = W - 48
    button(c, right - 558, 21, 79, "简体中文" if ui.english else "English", switch_language)
    button(c, right - 471, 21, 102, "存储设置", change_storage, symbol="storage")
    button(c, right - 361, 21, 124, "停用悬浮框" if panel and panel.enabled else "启用悬浮框",
           switch_panel, symbol="screen")
    button(c, right - 229, 21, 103, "Data folder" if ui.english else "数据目录",
           open_records, symbol="folder" if not ui.english else None)
    off = pause.is_set()
    label = ("Start" if off else "Pause") if ui.english else ("开始识别" if off else "暂停识别")
    button(c, right - 116, 19, 116, label, toggle, True, 40, "play" if off else "pause")


def change_scope(value):
    global scope, page
    scope = value
    page = 0
    refresh()


def pick_dates():
    # Local selection stays provisional until Apply. One click selects one day.
    t = tk.Toplevel(root)
    t.title(tr("筛选日期"))
    t.transient(root)
    t.resizable(False, False)
    t.configure(bg=PANEL)
    center_dialog(t, 650, 444)
    c = canvas(t, PANEL)
    c.pack(fill="both", expand=True)
    t.grab_set()
    current = date.today()
    selected = scope
    first, last = selected.bounds(current)
    right = (last or current).replace(day=1)
    picking_end = False

    def apply():
        t.destroy()
        change_scope(selected)

    def preset(name):
        nonlocal first, last, right, selected, picking_end
        selected = Period(name)
        first, last = selected.bounds(current)
        right = (last or current).replace(day=1)
        picking_end = False
        draw()

    def select(day):
        nonlocal first, last, selected, picking_end
        if picking_end:
            first, last = sorted((first, day))
        else:
            first = last = day
        picking_end = not picking_end
        selected = Period("选日期", first, last)
        draw()

    def navigate(step):
        nonlocal right
        right = month_shift(right, step)
        draw()

    def draw():
        c.delete("all")
        c.configure(cursor="")
        text(c, 23, 29, tr("筛选日期"), 17, TEXT, True)
        for i, name in enumerate(("今天", "昨天", "近7天", "本月", "全部")):
            button(c, 227 + 82 * i, 14, 72, name, lambda v=name: preset(v),
                   selected.mode == name, h=30)
        line(c, 23, 59, 627, 59)
        line(c, 325, 82, 325, 316)
        for x, arrow, step in ((24, "‹", -1), (596, "›", 1)):
            active = right < current.replace(day=1) if step > 0 else right > date(1, 2, 1)
            text(c, x + 15, 86, arrow, 25, LINK if active else DIM, True, "center")
            if active:
                hit(c, x, 70, 30, 32, lambda v=step: navigate(v))
        for origin, month in ((24, month_shift(right, -1)), (340, right)):
            text(c, origin + 143, 86, month.strftime("%B %Y") if ui.english else f"{month.year} 年  {month.month} 月",
                 15, TEXT, True, "center")
            for j, label in enumerate("Mo Tu We Th Fr Sa Su".split() if ui.english else "一二三四五六日"):
                text(c, origin + 20 + 41 * j, 119, label, 12, MUTED, False, "center")
            for i in range(calendar.monthrange(month.year, month.month)[1]):
                day = month + timedelta(days=i)
                row, col = divmod(month.weekday() + i, 7)
                cx, cy = origin + 20 + col * 41, 149 + row * 31
                edge = day in (first, last)
                inside = first and first < day < last
                if edge or inside:
                    box(c, cx - 19, cy - 14, 38, 28, ACCENT if edge else SOFT, 7)
                tint = PANEL if edge else "#8498b0" if day > current else BLUE if inside or day == current else LINK
                text(c, cx, cy, str(day.day), 14, tint, edge or day == current, "center", True)
                if day <= current:
                    hit(c, cx - 19, cy - 14, 38, 28, lambda v=day: select(v))
        line(c, 23, 333, 627, 333)
        text(c, 24, 356, "点击一天查看单日，再点另一天选择区间。概览与记录同时更新。", 13, MUTED)
        text(c, 24, 403, ui.caption(selected, current), 14, MINT, True)
        button(c, 432, 385, 85, "取消", t.destroy, h=36)
        button(c, 529, 385, 98, "应用", apply, True, h=36)

    t.bind("<Escape>", lambda e: t.destroy())
    t.bind("<Return>", lambda e: apply())
    draw()
    return t




def dial(c, x, y, r, n, w, l, d):
    from PIL import Image, ImageTk, ImageDraw

    key = (r, n, w, l, d, c.factor)
    if getattr(c, "meterkey", None) != key:
        z = 4
        mid = r + 13
        size = 2 * mid
        im = Image.new("RGB", (size * z, size * z), PANEL)
        g = ImageDraw.Draw(im)

        def bounds(radius):
            return (
                (mid - radius) * z,
                (mid - radius) * z,
                (mid + radius) * z,
                (mid + radius) * z,
            )

        g.ellipse(bounds(r + 4), outline="#e2ecfa", width=10 * z)
        g.ellipse(bounds(r - 10), outline="#e5effb", width=z)
        for idx in range(60):
            a = idx * math.pi / 30
            start = r + 7
            end = r + (11 if idx % 5 == 0 else 9)
            g.line(
                [
                    ((mid + t * math.cos(a)) * z, (mid + t * math.sin(a)) * z)
                    for t in (start, end)
                ],
                fill="#71a1ec" if idx % 5 == 0 else "#bfd7f5",
                width=z,
            )
        if n:
            angle = -90
            for val, col in [(w, "#00b59a"), (l, "#ff7086"), (d, "#8ea4c3")]:
                if not val:
                    continue
                arc = 360 * val / n
                gap = min(1.3, arc * 0.12) if val < n else 0
                g.arc(
                    bounds(r + 4), angle + gap, angle + arc - gap, fill=col, width=10 * z
                )
                angle += arc
        c.meter = ImageTk.PhotoImage(im.resize((c.px(size), c.px(size)), Image.Resampling.LANCZOS))
        c.meterkey = key
    c.create_image(x, y, image=c.meter)


def overview():
    c = main
    c.delete("all")
    box(c, 1, 1, mw - 3, ph - 3, PANEL, 23, EDGE)
    section(c, "chart", "战绩概览")
    box(c, mw - 349, 13, 329, 34, DEEP, 11)
    for i, name in enumerate(("今天", "近7天", "本月", "全部", "选日期")):
        x = mw - 346 + i * 62
        selected = name == scope.mode
        width = 76 if name == "选日期" else 60
        if selected:
            box(c, x, 15, width, 30, ACCENT, 9)
        text(c, x + width / 2, 30, tr(name) + (" ▾" if i == 4 else ""),
             14, PANEL if selected else MUTED, selected or ui.english, "center")
        hit(c, x, 15, width, 30, pick_dates if i == 4 else lambda v=name: change_scope(Period(v)))
    _, w, l, d, coins, heads, _, fw, _, lw, fd, ld = summary
    n = w + l + d
    x = int(mw * 0.207)
    y = (ph + 20) // 2
    r = min(67, (ph - 113) // 2)
    # Cache a supersampled vector dial. It is only redrawn when data or size changes.
    dial(c, x, y, r, n, w, l, d)
    text(
        c,
        x,
        y - 10,
        f"{100 * w / n:.1f}%" if n else "—",
        29 if r > 58 else 20,
        TEXT,
        True,
        "center",
        True,
    )
    text(c, x, y + 16, "总胜率", 14, MUTED, anchor="center")
    text(c, x, ph - 24, f"{w} W   {l} L   {d} D" if ui.english else f"{w} 胜   {l} 负   {d} 平", 14, LINK, True, "center")
    left = int(mw * 0.415)
    line(c, left - 18, 62, left - 18, ph - 27)
    for i, (title, num, den, unit, col) in enumerate(
        [
            ("硬币胜率", heads, coins, "次", GOLD),
            ("先手胜率", fw, fd, "局", BLUE),
            ("后手胜率", lw, ld, "局", VIOLET),
        ]
    ):
        y = 75 + i * ((ph - 133) // 2)
        ink = ("#efa51a", "#2475ff", "#9060fa")[i]
        c.glyph(("toss", "first", "second")[i], left + 10, y, ink, 20)
        compact = mw < 560 and den >= 1000
        text(c, left + 26, y, title, 13 if compact else 15 if mw >= 560 else 14, TEXT, True)
        amount = rate_counts(num, den, unit, compact=den >= 100 or mw < 545)
        text(c, (left + mw + (32 if ui.english else 4)) // 2, y, amount, 14 if mw > 575 and den < 1000 else 13, MUTED, anchor="center")
        text(
            c, mw - 25, y, f"{num / den:.1%}" if den else "—", 21 if mw > 555 else 18, col, True, "e", True
        )
        length = mw - 30 - left
        box(c, left + 4, y + 19, length, 7, BAR, 4)
        if num:
            box(c, left + 4, y + 19, max(4, length * num / den), 7, ink, 4)


def telemetry():
    c = side
    c.delete("all")
    box(c, 1, 1, rw - 3, ph - 3, PANEL, 23, EDGE)
    paused = pause.is_set()
    tag = "未开启" if paused else live["phase"]
    msg = "识别已关闭" if paused else live["status"]
    col = (
        MUTED
        if paused or tag == "待机"
        else GOLD
        if tag in ["异常", "等待画面"]
        else MINT
    )
    section(c, "pulse", "本局追踪")
    chip = 148 if ui.english else 140
    box(c, rw - chip - 20, 16, chip, 28, WIN_BG if col == MINT else DEEP, 14)
    dot(c, rw - chip - 5, 30, 4, col)
    text(c, rw - chip + 6, 30, msg, 13, col)
    area = int(ph * 0.53)
    box(c, 18, 55, rw - 36, area - 55, DEEP, 14)
    for i, (title, val, tint) in enumerate(
        [
            (live["duel_mode"] or "当前阶段", tag, col),
            ("硬币", live["coin"] or "—", GOLD),
            ("行动顺序", live["turn"] or "—", BLUE),
        ]
    ):
        step = (rw - 36) / 3
        x = 18 + (i + 0.5) * step
        y = (area + 55) / 2
        if i:
            line(c, x - step / 2, y - 19, x - step / 2, y + 19)
        text(c, x, y - 12, title, 14, MUTED, anchor="center")
        text(c, x, y + 12, val, 15 if ui.english and len(tr(val)) <= 11 else 13 if ui.english else 17, tint, True, "center")
    y = area
    text(c, 21, y + 25, "最近 10 局" if scope.mode == "全部" else "所选时段 · 最近 10 局", 14, LINK, True)
    if recent:
        totals = "   ".join(f"{recent.count(ch)} {tr(ch)[0]}" for ch in "胜负平")
        text(c, rw - 23, y + 25, totals, 13, MUTED, anchor="e")
    w = (rw - 42) / 10
    h = min(36, ph - y - 59)
    for i in range(10):
        val = recent[i] if i < len(recent) else ""
        x = 22 + i * w
        tint = {"胜": MINT, "负": ROSE, "平": LINK, PENDING: GOLD}.get(val, DIM)
        box(
            c,
            x,
            y + 46,
            w - 5,
            h,
            {"胜": WIN_BG, "负": LOSS_BG, "平": BAR, PENDING: "#fff3d6"}.get(val, DEEP),
            9,
        )
        text(
            c,
            x + (w - 5) / 2,
            y + 46 + h / 2,
            ("?" if ui.english else "待") if val == PENDING else (tr(val) or "·")[0],
            15,
            tint,
            True,
            "center",
        )
    if ph > 236:
        text(
            c,
            22,
            ph - 18,
            "从左到右按时间排列" if recent else "结算后自动记录",
            11,
            DIM,
        )
        if len(recent) > 5:
            text(
                c,
                22 + (len(recent) - 0.5) * w - 2,
                ph - 18,
                "最新",
                11,
                MUTED,
                anchor="center",
            )


def turn_page(d):
    global page
    page = max(0, min(page + d, (max(1, summary[0]) - 1) // limit))
    history()


def row_edit(event, rows, step, width):
    i = math.floor((event.y / scale - 91) / step)
    if 0 <= i < len(rows) and event.x / scale < width * 0.845:
        edit(rows[i][0])


mode_filter = None


def filter_modes():
    def select(mode):
        global mode_filter, page
        mode_filter, page = mode, 0
        refresh()

    if hasattr(root, "mode_menu"):
        root.mode_menu.destroy()
    menu = root.mode_menu = tk.Menu(root, tearoff=False, font=("Microsoft YaHei UI", -px(14)))
    for mode in (None, *MODES, ""):
        label = "全部模式" if mode is None else mode or "未分类"
        menu.add_command(label=("✓ " if mode == mode_filter else "   ") + tr(label),
                         command=lambda m=mode: select(m))
    try:
        menu.tk_popup(*root.winfo_pointerxy())
    finally:
        menu.grab_release()


def history():
    c = log
    c.delete("all")
    width = W - 48
    n = summary[0]
    box(c, 1, 1, width - 3, lh - 3, PANEL, 23, EDGE)
    section(c, "list", "对局记录", 31)
    text(c, 141, 31, str(n) if ui.english else str(n) + " 局", 14, MUTED)
    caption = ui.caption(scope, today)
    button(c, 204, 14, 236, caption, pick_dates, h=34,
           symbol="calendar" if len(caption) < 22 else None)
    for i, (label, fn) in enumerate(
        [("检测截图", test), ("重置本局", reset), ("导出 CSV", export), ("Add duel" if ui.english else "补录", edit)]
    ):
        button(c, width - 421 + i * 101, 14, 94, label, fn, h=34,
               symbol="plus" if i == 3 else None, accent=i == 3)
    anchors = [0.025, 0.245, 0.415, 0.548, 0.695, 0.845]
    box(c, 14, 59, width - 28, 32, "#edf4ff", 9)
    mode_label = "模式" if mode_filter is None else mode_filter or "未分类"
    for f, s in zip(anchors, ["对局时间", tr(mode_label) + " ▾", "硬币", "行动顺序", "结果", "操作"]):
        text(c, width * f + 6, 75, s, 14, BLUE if f == anchors[1] else MUTED, True)
    hit(c, width * anchors[1], 59, width * 0.16, 32, filter_modes)
    rows = db.execute(
        f"select matches.*,{MODE_SQL} from matches " + where + " order by stamp desc, id desc limit ? offset ?",
        (*args, limit, page * limit),
    ).fetchall()
    step = (lh - 139) / limit
    c.rows, c.step, c.width = rows, step, width
    if not hasattr(c, "row_bind"):
        c.row_bind = c.bind(
            "<Double-Button-1>", lambda event: row_edit(event, c.rows, c.step, c.width)
        )
    for i, (k, stamp, coin, order, result, mode) in enumerate(rows):
        y = 91 + step * (i + 0.5)
        if i:
            line(c, 22, y - step / 2, width - 22, y - step / 2, "#e6eef8")
        text(c, width * 0.025 + 6, y, stamp, 15, LINK, latin=True)
        text(c, width * anchors[1] + 6, y, mode or "—", 14, LINK if mode else DIM)
        dot(c, width * anchors[2] + 10, y, 4, GOLD if coin == "赢" else DIM)
        text(c, width * anchors[2] + 24, y, coin, 15, LINK)
        text(
            c,
            width * anchors[3] + 6,
            y,
            order,
            15,
            BLUE if order == "先手" else VIOLET if order == "后手" else DIM,
        )
        x = width * anchors[4] + 6
        box(
            c, x, y - 12, 76, 24, {"胜": WIN_BG, "负": LOSS_BG, PENDING: "#fff2d3"}.get(result, BAR), 12
        )
        text(
            c,
            x + 38,
            y,
            {"胜": "胜利", "负": "失败", "平": "平局"}.get(result, tr("待结算")),
            14,
            {"胜": MINT, "负": ROSE, PENDING: GOLD}.get(result, LINK),
            True,
            "center",
        )
        text(
            c,
            width * 0.845 + 6,
            y,
            "补结果  ›" if result == PENDING else "修正   ›",
            14,
            GOLD if result == PENDING else BLUE,
        )
        hit(c, width * 0.845, y - 14, 84, 28, lambda key=k: edit(key))
    if not rows:
        y = 91 + (lh - 139) / 2
        for dx, dy in [(-8, -5), (0, 0)]:
            x = width / 2 + dx
            box(c, x - 12, y - 48 + dy, 26, 34, DEEP, 4, DIM)
            line(c, x - 6, y - 39 + dy, x + 7, y - 39 + dy, GOLD, 2)
            line(c, x - 6, y - 32 + dy, x + 3, y - 32 + dy, DIM, 2)
        text(
            c,
            width / 2,
            y + 10,
            "所选时段没有对局" if scope.mode != "全部" else "还没有对局记录",
            15,
            LINK,
            True,
            "center",
        )
        text(
            c,
            width / 2,
            y + 36,
            "可以更改日期范围，或点击「开始识别」记录新对局。",
            12,
            MUTED,
            anchor="center",
        )
    line(c, 20, lh - 47, width - 20, lh - 47)
    text(
        c,
        24,
        lh - 24,
        (f"Pending  {n - sum(summary[1:4])}    ·    Unknown toss  {n - summary[4]}"
         f"    ·    Unknown turn  {n - summary[6] - summary[8]}" if ui.english else
         f"待结算  {n - sum(summary[1:4])}    ·    硬币未知  {n - summary[4]}    ·    顺序未知  {n - summary[6] - summary[8]}"),
        12,
        MUTED,
    )
    pages = max(1, math.ceil(n / limit))
    text(
        c,
        width - 112,
        lh - 24,
        f"{page + 1}  /  {pages}",
        13,
        LINK,
        True,
        "center",
        True,
    )
    for x, a, d, enabled in [
        (width - 184, "上一页", -1, page > 0),
        (width - 44, "下一页", 1, page + 1 < pages),
    ]:
        text(c, x, lh - 24, a, 12, LINK if enabled else DIM, anchor="center")
        if enabled:
            hit(c, x - 28, lh - 40, 56, 32, lambda j=d: turn_page(j))


def refresh():
    global summary, where, args, page, today, recent
    today = date.today()
    where, args = scope.sql(today)
    if mode_filter is not None:
        where += (" and " if where else "where ") + MODE_SQL + "=?"
        args = (*args, mode_filter)
    global session
    session = ledger.session()
    paint_panel()
    summary = ledger.summary(where, args)
    page = min(page, (max(1, summary[0]) - 1) // limit)
    recent = [
        r[0]
        for r in db.execute(
            "select outcome from matches " + where + " order by stamp desc, id desc limit 10", args
        )
    ][::-1]
    overview()
    telemetry()
    history()


def layout():
    global W, H, mw, rw, ph, lh, limit, scale
    scale = screen_scale()
    W, H = round(root.winfo_width() / scale), round(root.winfo_height() / scale)
    if W < 800:
        W, H = 1000, 690
    mw = int((W - 64) * 0.6)
    rw = W - 64 - mw
    ph = max(211, min(274, int(H * 0.353)))
    lh = H - 128 - ph
    limit = max(1, int((lh - 139) / 39))
    for c, x, y, w, h in [
        (top, 24, 0, W - 48, 77),
        (main, 24, 77, mw, ph),
        (side, mw + 40, 77, rw, ph),
        (log, 24, 93 + ph, W - 48, lh),
        (bot, 24, H - 34, W - 48, 34),
    ]:
        c.factor = scale
        c.place(x=px(x), y=px(y), width=px(w), height=px(h))
        c.configure(cursor="")
    bot.delete("all")
    text(
        bot,
        3,
        16,
        "v"
        + VERSION
        + ("    ·    MaaFramework     /     Game only   ·   Hold Alt for overlay"
           if ui.english else "    ·    MaaFramework     /     仅识别游戏窗口   ·   按住 Alt 展开悬浮框"),
        12,
        DIM,
    )
    bot.perf = text(bot, W - 51, 16, "战绩保存在本机", 12, DIM, anchor="e")
    header()
    refresh()


resize_id = None


def resize(e):
    global resize_id
    if e.widget != root or (round(e.width / scale), round(e.height / scale), screen_scale()) == (W, H, scale):
        return
    if resize_id:
        root.after_cancel(resize_id)
    resize_id = root.after(110, layout)


root.bind("<Configure>", resize)
root.update_idletasks()
layout()
prev = time.monotonic(), time.process_time()


def drain():
    while not events.empty():
        kind, value = events.get()
        if kind in ("match", "cancel"):
            try:
                if kind == "cancel":
                    if ledger.cancel_opening(*value):
                        refresh()
                else:
                    add(value[1:], value[0])
            except sqlite3.Error:
                logger.exception("SQLite write error")
                live.update(status="保存失败，请检查磁盘", phase="异常")
                messagebox.showerror(tr("战绩保存失败"), tr("请检查磁盘空间和数据目录权限。"))
        elif kind == "test" and not stop.is_set():
            messagebox.showinfo(tr("单图检测 · 不计入战绩"), tr(value))
        elif kind == "error":
            (DATA / "错误日志.txt").write_text(value, encoding="utf-8")


def poll():
    global prev, last_view
    drain()
    paint_panel()
    tm, cpu = time.monotonic(), time.process_time()
    if root.state() != "iconic":
        view = (
            live["status"],
            live["duel_mode"],
            live["phase"],
            live["coin"],
            live["turn"],
            pause.is_set(),
        )
        if view != last_view:
            telemetry()
            last_view = view
        if tm - prev[0] >= 3:
            cpup = 100 * (cpu - prev[1]) / (tm - prev[0]) / (os.cpu_count() or 1)
            prev = tm, cpu
            bot.itemconfigure(
                bot.perf,
                text=(f"CPU  {cpup:.1f}%     ·     RAM  {rss():.0f} MiB     ·     Saved locally"
                      if ui.english else f"CPU  {cpup:.1f}%     ·     内存  {rss():.0f} MiB     ·     本地保存"),
            )
            if date.today() != today:
                refresh()
    root.after(350, poll)


def close():
    stop.set()
    wake.set()
    root.withdraw()
    if panel:
        panel.win.withdraw()
    if worker.is_alive():
        root.after(100, close)
    else:
        drain()
        db.close()
        root.destroy()


if SELFTEST:
    # Exercise the frozen GUI, local SQL, bundled model, and native libraries.
    # Never open a real user database or connect to a game in this mode.
    try:
        from vision import Vision, cv2, np

        vision = Vision()
        frame = np.zeros((720, 1280, 3), np.uint8)
        cv2.putText(
            frame,
            "VICTORY",
            (365, 375),
            cv2.FONT_HERSHEY_SIMPLEX,
            4,
            (255, 255, 255),
            8,
        )
        result = vision.detect(frame, False)[0]
        if result[2] != "胜":
            raise RuntimeError(f"OCR self-test failed: {result}")
        vision.release()
        if not pause.is_set():
            raise RuntimeError("must be paused initially")
        add(("赢", "", PENDING, MODES[0]), 1)
        add(("赢", "后手"), 1)
        if session != SessionStats(total=1, second=1, pending=1, coin_wins=1, coin_total=1):
            raise RuntimeError("pending mismatch")
        add(("赢", "后手", "胜"), 1)
        if session != SessionStats(total=1, second=1, wins=1, coin_wins=1, coin_total=1, second_wins=1, second_settled=1):
            raise RuntimeError("session mismatch")
        floating = Overlay(root, toggle, switch_panel, compact=False)
        if floating.shown or floating.win.winfo_viewable():
            raise RuntimeError("unexpected overlay at startup")
        floating.draw(session, True, "待机", "", "")
        labels = {floating.cv.itemcget(i, "text") for i in floating.cv.find_all()
                  if floating.cv.type(i) == "text"}
        expected = {"100.0%", "赢 1 / 共 1 次", "先手胜率", "后手胜率", "赢 0 / 共 0 局", "赢 1 / 共 1 局"}
        overview_labels = {main.itemcget(i, "text") for i in main.find_all() if main.type(i) == "text"}
        if not expected <= overview_labels:
            raise RuntimeError("overview counters missing")
        if not (expected | {"胜", "负"}) <= labels:
            raise RuntimeError("overlay counters missing")
        switch_language()
        floating.draw(session, True, "待机", "", "")
        for view in (main, floating.cv):
            strings = {view.itemcget(i, "text") for i in view.find_all() if view.type(i) == "text"}
            turns = {"First", "Second"} if view is floating.cv else {"Going first", "Going second"}
            if not (turns | {"1 / 1", "100.0%"}) <= strings:
                raise RuntimeError("English session counters missing")
        switch_language()
        floating.win.destroy()
        strip = Overlay(root, toggle, switch_panel)
        strip.draw(session, False, "对局中", "赢", "先手", MODES[0])
        if not strip.compact or strip.size != strip.STRIP:
            raise RuntimeError("Compact overlay check failed")
        strip.win.destroy()
        change_scope(Period("昨天"))
        if summary[0] or log.rows or session.second_rate != "100.0%":
            raise RuntimeError("date filter leaked into session")
        change_scope(Period())
        if summary[0] != 1 or len(log.rows) != 1:
            raise RuntimeError("weekly records missing")
        dest = DATA / "自检 战绩"
        dest.mkdir()
        moved, _ = storage.migrate(DATA, records, ledger, dest)
        with closing(moved.db):
            if moved.session() != session:
                raise RuntimeError("migration changed session statistics")
            # Windows TEMP may use an 8.3 alias, while migrate() saves the resolved path.
            saved, initial = storage.configured(DATA)
            if initial or not saved.samefile(dest):
                raise RuntimeError(f"migration path mismatch: {saved!s} vs {dest!s}")
        with closing(sqlite3.connect(dest / "战绩.db")) as check:
            if check.execute("select coin,turn,outcome from matches").fetchall() != [
                ("赢", "后手", "胜")
            ]:
                raise RuntimeError("SQLite check failed")
            if check.execute(f"select {MODE_SQL} from matches").fetchone() != (MODES[0],):
                raise RuntimeError("Mode missing after settlement or migration")
        root.destroy()
    except Exception:
        log_file = os.environ.get("MDTRACKER_SELFTEST_LOG")
        report = Path(log_file) if log_file else Path(tempfile.gettempdir()) / "MDTracker-self-test.log"
        report.write_text(traceback.format_exc(), encoding="utf-8")
        sys.exit(1)
    sys.exit(0)
panel = Overlay(root, toggle, switch_panel, scale)
header()
paint_panel()
follow_game()
root.protocol("WM_DELETE_WINDOW", close)
worker = threading.Thread(target=monitor, daemon=True)
worker.start()
watch_menu()
poll()
root.mainloop()
