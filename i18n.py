"""Presentation only. Database keys, OCR and the scanner always use native values."""

from pathlib import Path
from tempfile import NamedTemporaryFile

english = False
TITLE_EN = "Master Duel Tracker"
PREFERENCE = "language.txt"


def load(home):
    global english
    try:
        english = (home / PREFERENCE).read_text(encoding="utf-8-sig").strip() == "en"
    except (OSError, UnicodeError):
        english = False


def select(home, use_english):
    global english
    with NamedTemporaryFile(dir=home, delete=False) as temp:
        path = Path(temp.name)
        temp.write(b"en" if use_english else b"zh")
    try:
        path.replace(home / PREFERENCE)
    finally:
        path.unlink(missing_ok=True)
    english = use_english


def tr(value):
    return EN.get(value, value) if english else value


def caption(period, today):
    value = period.caption(today)
    if not english:
        return value
    return tr(value).replace(period.mode, tr(period.mode)).replace("  至  ", "  to  ")


def error(exc):
    return "\n".join(map(tr, str(exc).split("\n")))


def image_summary(coin, order, result):
    a, b, c = [tr(v or "未知") for v in (coin, order, result)]
    if english:
        return f"Coin toss: {a}    Turn: {b}    Result: {c}\n\nRecognized text\n"
    return f"硬币　{a}    顺序　{b}    结果　{c}\n\n识别文本\n"


EN = {
    "模式": "Mode",
    "全部模式": "All modes",
    "标准排名": "Ranked",
    "活动比赛": "Event",
    "休闲比赛": "Casual",
    "未分类": "Unclassified",
    "游戏王大师决斗统计助手": TITLE_EN,
    "统计助手 · 本次运行": "MDTracker · Session",
    "存储设置": "Storage",
    "停用悬浮框": "Hide overlay",
    "启用悬浮框": "Show overlay",
    "数据目录  ↗": "Data folder  ↗",
    "▶  开始识别": "▶  Start",
    "Ⅱ  暂停识别": "Ⅱ  Pause",
    "等待游戏启动": "Waiting for game",
    "游戏已最小化": "Game minimized",
    "等待游戏响应": "Game busy",
    "等待游戏窗口": "Waiting for game",
    "请切回游戏前台": "Focus the game",
    "正在切换截图方式": "Switching mode",
    "等待有效画面": "Waiting for video",
    "前台截图": "Screen capture",
    "窗口捕获": "Window capture",
    "加载识别模型": "Loading models",
    "识别异常，正在重试": "Retrying scan",
    "保存失败，请检查磁盘": "Check storage",
    "正在连接": "Connecting",
    "识别已关闭": "Tracking off",
    "未开启": "Off",
    "待机": "Idle",
    "等待匹配": "Matching",
    "等待重连": "Reconnecting",
    "准备中": "Loading",
    "等待画面": "Waiting",
    "异常": "Error",
    "对局中": "In duel",
    "结算完成": "Finished",
    "开局已取消": "Canceled",
    "选择顺序": "Turn choice",
    "核对硬币": "Coin check",
    "战绩概览": "Overview",
    "今天": "Today",
    "昨天": "Yesterday",
    "近7天": "7 days",
    "本月": "Month",
    "全部": "All",
    "全部日期": "All dates",
    "选日期": "Custom",
    "筛选日期": "Date range",
    "点击一天查看单日，再点另一天选择区间。概览与记录同时更新。":
        "Select one day or two dates for a range. Both the overview and history will update.",
    "应用": "Apply",
    "取消": "Cancel",
    "总胜率": "Win rate",
    "硬币胜率": "Coin toss",
    "先手胜率": "Going first",
    "后手胜率": "Going second",
    "本局追踪": "Live duel",
    "当前阶段": "Phase",
    "硬币": "Coin toss",
    "顺序": "Turn",
    "行动顺序": "Turn order",
    "最近 10 局": "Last 10 duels",
    "所选时段 · 最近 10 局": "Last 10 in range",
    "从左到右按时间排列": "Oldest to newest",
    "结算后自动记录": "Results appear here after each duel",
    "最新": "Latest",
    "⠿  本次运行": "⠿  Session",
    "赢": "Won",
    "输": "Lost",
    "先手": "First",
    "后手": "Second",
    "未知": "Unknown",
    "胜": "Win",
    "负": "Loss",
    "平": "Draw",
    "胜利": "Win",
    "失败": "Loss",
    "平局": "Draw",
    "待结算": "Pending",
    "对局记录": "History",
    "检测截图": "Test image",
    "重置本局": "Reset duel",
    "导出 CSV": "Export CSV",
    "＋  补录": "+ Add duel",
    "对局时间": "Duel time",
    "时间": "Time",
    "结果": "Result",
    "操作": "Action",
    "补结果  ›": "Set result  ›",
    "修正   ›": "Edit  ›",
    "所选时段没有对局": "No duels in this date range",
    "还没有对局记录": "No duels yet",
    "可以更改日期范围，或点击「开始识别」记录新对局。":
        "Change the date range or click Start to track a new duel.",
    "上一页": "Previous",
    "下一页": "Next",
    "战绩保存在本机": "Saved locally",
    "截图": "Screenshots",
    "大师决斗战绩.csv": "MDTracker.csv",
    "图片无法读取": "Unable to read the image.",
    "单图检测 · 不计入战绩": "Image test · No record saved",
    "导出失败": "Export failed",
    "修正对局": "Edit duel",
    "补录对局": "Add duel",
    "请选择胜、负或平，再保存结果。": "Choose Win, Loss or Draw before saving.",
    "结算已识别": "Result detected",
    "程序已识别到结果，仍要使用手动选择吗？": "Use your selection instead of the detected result?",
    "删除记录": "Delete duel",
    "确定删除所选对局？": "Delete this duel?",
    "保存": "Save",
    "结束本局跟踪？已记录的待结算对局会保留，可在列表中修正或删除。":
        "Stop tracking this duel? Pending records will remain in History, where you can edit or delete them.",
    "无法打开战绩目录": "Cannot open data folder",
    "无法打开战绩库": "Cannot open database",
    "选择已有战绩.db 所在的文件夹": "Choose the folder containing your existing 战绩.db",
    "战绩存储位置": "Data storage",
    "选择战绩存储文件夹": "Choose a data folder",
    "目标已存在战绩库": "Database already exists",
    "未更改存储位置": "Storage unchanged",
    "战绩存储位置已更新": "Storage updated",
    "当前目录": "Current folder",
    "打开目录": "Open folder",
    "新目录": "New folder",
    "选择文件夹": "Browse",
    "保存后立即切换。全部历史战绩和待结算记录都会复制到新目录。":
        "Saving copies all duels, including pending ones, to the new folder.",
    "原库保留作备份，之后只写入新库。日志和程序文件仍在原位置。":
        "The old database stays as a backup. Logs and program files stay where they are.",
    "恢复默认位置": "Restore default location",
    "保存更改": "Save changes",
    "战绩保存失败": "Failed to save duel",
    "请检查磁盘空间和数据目录权限。": "Check free disk space and folder permissions.",
    "保存的战绩路径无效，请重新选择数据库。": "The saved path is invalid. Select your database again.",
    "战绩库完整性检查失败。": "Database integrity check failed.",
    "此文件不是助手支持的战绩库。": "Unsupported database format.",
    "找不到兼容的对局记录表。": "No compatible duel history table found.",
    "找不到战绩库，请检查磁盘是否已连接。": "Database not found. Check that the drive is connected.",
    "目标位置有链接或数据库日志。请关闭占用该库的程序，或选择空文件夹。":
        "Links or journal files found. Close other database users or choose an empty folder.",
    "数据库正在使用，请稍后重试。": "Database busy. Try again later.",
    "尚有战绩正在写入，请稍后重试。": "Saving duels. Try again later.",
    "目标和当前战绩库指向同一文件。": "The target and current database refer to the same file.",
    "目标目录已改变，请重新确认。": "The target folder changed. Confirm it again.",
    "迁移后的记录条数不一致。": "The number of duels changed during migration.",
    "本次运行统计校验失败。": "Session statistics check failed.",
}
