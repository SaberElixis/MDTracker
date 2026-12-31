"""Short-lived evidence for a single opening, including loading and surrender."""

from dataclasses import dataclass
import re


CHINESE = str.maketrans("對確認敗線連網絡戰鬥賽無應棄輸決機組選擇開始紀錄進階級",
                        "对确认败线连网络战斗赛无应弃输决机组选择开始纪录进阶级")


def clean(text):
    return re.sub(r"[^A-Z0-9一-鿿]", "", text.upper()).translate(CHINESE)


def lines(items):
    rows = []
    for x, y, w, h, raw in sorted(items, key=lambda a: a[1] + a[3] / 2):
        text = clean(raw)
        if h < 12 or not text:
            continue
        cy = y + h / 2
        if not rows or abs(rows[-1][0] - cy) > h * 0.5:
            rows.append((cy, []))
        rows[-1][1].append((x, text))
    return [(y, "".join(s for _, s in sorted(row))) for y, row in rows]


def surrender_result(items):
    # The reason below LOSE/VICTORY may outlast the animated title.
    for y, s in lines(items):
        if not 320 < y < 555:
            continue
        if re.fullmatch(r"(?:YOU(?:HAVE)?SURRENDERED|(?:你|您|我方)(?:已|已经|选择了)?(?:投降|认输)了?)", s):
            return "负"
        if re.fullmatch(r"(?:(?:YOUR|THE)?OPPONENT(?:HAS)?SURRENDERED|对[方手](?:已|已经)?(?:投降|认输)了?)", s):
            return "胜"
    return ""


def in_lobby(words):
    # Require independent controls. A network dialog containing "return to
    # title" is an instruction, not proof that the screen actually changed.
    groups = (
        r"排位[赛战]|排名决斗|阶级决斗|段位决斗|RANKEDDUEL|自由决斗|休闲决斗|CASUALDUEL",
        r"选择卡组|编辑卡组|卡组选择|DECKSELECT|SELECTDECK|EDITDECK|DECK|卡组",
        r"开始决斗|决斗开始|开始匹配|寻找对手|匹配中|DUELSTART|STARTDUEL|MATCHING|SEARCHINGFORANOPPONENT",
        r"决斗记录|对战记录|对战历史|比赛记录|MATCHHISTORY|DUELHISTORY|历史记录",
        r"商店|SHOP",
        r"单人模式|单人游戏|单人|SOLO",
        r"任务|MISSIONS?|礼物盒|GIFTBOX",
        r"决斗|DUEL|决斗菜单|DUELMENU",
        r"活动决斗|EVENTDUEL|决斗房间|DUELROOM|赛事|EVENTS?",
    )
    hits = sum(any(re.fullmatch(pattern, w) for w in words) for pattern in groups)
    return hits >= 2 or any(re.fullmatch(r"点击屏幕开始|点击屏幕|轻触屏幕|TAPTOSTART|TAPSCREEN|TOUCHSCREEN", w)
                            for w in words)


def board_visible(labels):
    # Both LP counters occupy opposite corners. OCR may lose the small LP prefix.
    life = [(x, y) for x, y, w, h, s in labels
            if h >= 17 and re.fullmatch(r"(?:LP)?[0-9]{2,5}", s)]
    if any(x < 360 and y >= 595 for x, y in life) and any(
            x > 910 and y < 110 for x, y in life):
        return True
    return any(re.fullmatch(r"(?:DRAW|STANDBY|MAIN[12]?|BATTLE|END)PHASE|"
                            r"主要阶段[12一二]?|战斗阶段|抽卡阶段|TURN[0-9]+|"
                            r"LP[0-9]{2,5}|MAIN[12]|BATT[LI]E", s)
               for _, _, _, _, s in labels) or sum(s == "LP" for _, _, _, _, s in labels) >= 2


@dataclass
class Transition:
    played: bool = False
    error: bool = False
    lobby_at: float | None = None
    last_probe: float = -100
    quick_until: float = -100
    menu_until: float = -100
    confirmed_at: float = -100
    confirm_box: tuple | None = None
    last_dialog: float = -100
    last_click: float = -100

    def click(self, x, y, now):
        """Client coordinates in the same 1280x720 space as OCR. Never log positions."""
        if now - self.last_click < 0.08:
            return False
        gear = y < 116 and (x < 165 or x > 1115)
        if not gear and now > self.menu_until:
            return False
        self.last_click = now
        if gear:
            self.menu_until = now + 6
        if self.confirm_box and now - self.last_dialog < 1.8:
            left, top, right, bottom = self.confirm_box
            if left <= x <= right and top <= y <= bottom:
                self.confirmed_at = now
            else:
                self.confirmed_at = -100
            self.confirm_box = None
        self.quick_until = now + 2.4
        self.last_probe = -100
        return True

    def needs_read(self, now, age):
        if self.lobby_at is not None and (not self.played or now - self.confirmed_at < 15):
            return now - self.last_probe >= 0.36
        if now < self.quick_until:
            return now - self.last_probe >= 0.43
        if now - self.confirmed_at < 15 or (self.error and not self.played and age < 240):
            return now - self.last_probe >= 1.25
        return not self.played and age < 120 and now - self.last_probe >= 2.5

    def observe(self, items, now, age):
        """Any real result is handled before provisional records can be retired."""
        labels = [(x, y, w, h, clean(s)) for x, y, w, h, s in items if h >= 12]
        words = {s for _, _, _, _, s in labels}
        message = "".join(s for y, s in lines(items) if 100 <= y <= 590)
        if re.search(r"投降|认输|SURRENDER", message):
            self.played = True
            if now > self.menu_until:
                self.quick_until = now + 2.4
            self.menu_until = now + 4
            self.lobby_at = None
            no = [(x+w/2, y+h/2) for x, y, w, h, s in labels
                  if 300 < y < 605 and s in ("取消", "否", "NO", "CANCEL")]
            for x, y, w, h, s in labels:
                if (300 < y < 605 and s in ("是", "确定", "确认", "YES", "OK", "投降", "认输", "SURRENDER")
                        and any(abs(x+w/2 - other) >= 145 and abs(y+h/2 - cy) < 32
                                for other, cy in no)):
                    self.confirm_box = (x-54, y-14, x+w+54, y+h+14)
                    self.last_dialog = now
                    break
            return "menu"
        board = board_visible(labels)
        if board:
            self.played = True
        if re.search(r"通信错误|通讯错误|通信异常|连接失败|连接中断|无法连接|网络错误|网络连接异常|"
                     r"加载失败|匹配失败|匹配取消|对手未响应|连接超时|失去连接|"
                     r"CONNECTION(?:FAILED|LOST|TIMEDOUT)|COMMUNICATIONERROR|"
                     r"NETWORKERROR|FAILED(?:TOCONNECT|TOLOAD)|MATCHMAKINGFAILED|DISCONNECTED", message):
            self.error = True
            self.lobby_at = None
            return "error"
        if not board and in_lobby(words):
            if self.lobby_at is None or now - self.lobby_at > 4:
                self.lobby_at = now
            elif now - self.lobby_at >= 0.35:
                if now - self.confirmed_at < 15:
                    return "surrender"
                if not self.played and (self.error or age < 120) and now > self.menu_until:
                    return "cancel"
            return "lobby"
        self.lobby_at = None
        if board:
            self.error = False
            self.confirm_box = None
            if now - self.confirmed_at > 1.5:
                self.confirmed_at = -100
            return "board"
        return ""
