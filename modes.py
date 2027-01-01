"""Recognize the selected queue, never a list of available modes."""
from dataclasses import dataclass
import re

from transitions import clean, lines

RANKED, EVENT, CASUAL = MODES = ("标准排名", "活动比赛", "休闲比赛")

_RANK = re.compile(r"标准(?:模式|排名(?:决斗)?|排位赛)?|排名决斗|排位赛|阶级决斗|"
                   r"段位决斗|(?:STANDARD)?RANK(?:ED)?(?:DUEL|MATCH|DUELS)|STANDARD")
_EVENT = re.compile(r"活动(?:比赛|决斗|赛事|对战)?|赛事决斗|决斗者杯|决斗者杯赛|决斗三角|"
                    r"决斗试炼|试炼决斗|主题编年史|(?:融合|同调|超量|连接|仪式|传说|经典|怪兽).*杯|"
                    r".{1,16}(?:杯赛|嘉年华|庆典|锦标赛|大赛|竞技场)|"
                    r"E[VY]ENT(?:DUEL|MATCH)?|DUELISTCUP|DUELTRIAL|TRYOUTDUEL|"
                    r"(?:FUSION|SYNCHRO|XYZ|LINK|RITUAL|LEGEND|N[RO]?R|LIMIT1|THEME|MONSTER).*FESTIVAL|"
                    r"DUELTRIANGLE|THEMECHRONICLE|DUELISTS?KINGDOM|WCS\d*QUALIFIERS|WORLDCHAMPIONSHIP.*QUALIFIERS")
_CASUAL = re.compile(r"休闲(?:比赛|决斗|模式|对战|赛)?|自由决斗|非排名决斗|FREEMATCH|CASUAL(?:MATCH|DUEL|MODE)?")
_OTHER = re.compile(r"决斗菜单|模式选择|决斗房间|单人模式|观战|回放|决斗直播|"
                    r"DUELMENU|DUELROOM|SOLO(?:MODE)?|DUELLIVE|REPLAY|SPECTATE|"
                    r"TEAM(?:BATTLE|DUEL)|团队战|好友对战|MATCHHISTORY|对战记录|决斗记录")
_CONTROL = re.compile(r"(?:MATCH|DUEL)HISTORY|(?:MY|SELECT|EDIT)DECK|开始决斗|"
                      r"对战记录|决斗记录|比赛记录|我的卡组|选择卡组|匹配中|正在匹配|寻找对手|"
                      r"SEARCHINGFORANOPPONENT|MATCHING|MATCHMAKING|[DO]UEL|决斗")
_TRADITIONAL = str.maketrans("標準閒盃試煉詳動歷錄賽", "标准闲杯试炼详动历录赛")


def classify(items):
    """Return None for no signal, '' for explicit departure and a mode for a queue."""
    words = [(x, y, clean(raw).translate(_TRADITIONAL))
             for x, y, w, h, raw in items if h >= 11]
    headers = [s for x, y, s in words if x < 660 and y < 92]
    headers.extend(s.translate(_TRADITIONAL) for y, s in lines(items) if y < 95)
    # The mode selection grid can show all three names at once.
    choices = sum(any(pattern.fullmatch(s) for x, y, s in words if y >= 95)
                  for pattern in (_CASUAL, _RANK, _EVENT))
    if choices >= 2 or any(_OTHER.fullmatch(s) or s.endswith(("MATCHDETAILS", "比赛详情")) for s in headers):
        return ""
    if any(s in ("SHOP", "商店") for _, _, s in words) and any(
            s in ("SOLO", "单人模式", "单人") for _, _, s in words):
        return ""
    # Restrict "standard" to page headings. It is also a deck regulation.
    kinds = set()
    for s in headers:
        if _CASUAL.fullmatch(s):
            kinds.add(CASUAL)
        elif _RANK.fullmatch(s):
            kinds.add(RANKED)
        elif _EVENT.fullmatch(s) or re.match(r"^(?:E[VY]ENTDUEL|活动决斗|DUELISTCUP|决斗者杯)", s):
            kinds.add(EVENT)
    if len(kinds) > 1:
        return ""
    controls = any(y >= 95 and _CONTROL.fullmatch(s) for _, y, s in words)
    body = [s for x, y, s in words if 90 <= y <= 660]
    event_hint = any(re.fullmatch(r"(?:活动|赛事)(?:详情|资讯|信息|奖励)|EVENT(?:INFO|DETAILS)|"
                                  r"DL[VY](?:MAX|UP奖励|UPREWARDS|\d+)|DUELISTCUP", s)
                     for s in body)
    season = any(re.fullmatch(r"SEASON\d+|第?\d+赛季|赛季\d+", s) for s in body)
    tier = any(re.search(r"(?:ROOKIE|BRONZE|SILVER|GOLD|PLATINUM|DIAMOND|MASTER)TIER|"
                         r"当前段位|连胜数|段位奖励|晋级至", s) for s in body)
    cup_stage = "DUELISTCUP" in body and any(re.fullmatch(r"[12IZ](?:ST|ND)STAGE", s) for s in body)
    if cup_stage or (event_hint and (controls or EVENT in kinds or sum(s == "DUELISTCUP" for s in body) > 1)):
        return EVENT
    if kinds:
        mode = next(iter(kinds))
        if controls or (mode == RANKED and (season or tier)):
            return mode
        # Unambiguous titles are also visible by themselves on matching screens.
        if any(_CASUAL.fullmatch(s) or _EVENT.fullmatch(s) or _RANK.fullmatch(s)
               for s in headers if s not in ("标准", "STANDARD", "活动", "EVENT", "休闲")):
            return mode
    if season and tier:
        return RANKED
    return None


@dataclass
class ModeProbe:
    """Short-lived pre-duel evidence. No screenshot queue and no disk capture."""
    mode: str = ""
    seen: float = -1000
    checked: float = -1000
    previous: object = None

    def observe(self, items, now):
        result = classify(items)
        if result is not None:
            self.mode, self.seen = result, now
        return result

    def current(self, now):
        return self.mode if now - self.seen <= 65 else ""

    def due(self, small, now):
        if now - self.checked < 0.5:
            return False
        import numpy as np
        # Fingerprint only the page title and deck controls, not animated backgrounds.
        region = small[:23, 12:156]
        header = region.min(axis=2) >= 146
        if np.count_nonzero(header) < 8:
            return False
        controls = small[126:161:2, 195:286:2].min(axis=2) > 155
        signature = np.concatenate((header.ravel(), controls.ravel()))
        if self.previous is not None:
            difference = np.count_nonzero(signature != self.previous)
            if difference < 28 and now - self.checked < (22 if self.mode else 9):
                return False
            if now - self.checked < 1.8 and difference < 85:
                return False
        self.checked, self.previous = now, signature
        return True
