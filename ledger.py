"""Match journal. One row per opening, updated in place at settlement."""

from datetime import datetime
from typing import NamedTuple
from modes import MODES

PENDING = "待结算"
# Keep the original five-column table readable by older builds.
MODE_SQL = "coalesce((select mode from duel_modes where duel_id=matches.id),'')"


class SessionStats(NamedTuple):
    total: int = 0
    first: int = 0
    second: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0
    pending: int = 0
    coin_wins: int = 0
    coin_total: int = 0
    first_wins: int = 0
    first_settled: int = 0
    second_wins: int = 0
    second_settled: int = 0

    @property
    def first_rate(self):
        return f"{self.first_wins / self.first_settled:.1%}" if self.first_settled else "—"

    @property
    def second_rate(self):
        return f"{self.second_wins / self.second_settled:.1%}" if self.second_settled else "—"

    @property
    def coin_rate(self):
        return f"{self.coin_wins / self.coin_total:.1%}" if self.coin_total else "—"


class Ledger:
    def __init__(self, db):
        self.db = db
        db.execute(
            "create table if not exists matches(id integer primary key,stamp text,coin text,turn text,outcome text)"
        )
        db.execute("create index if not exists matches_stamp on matches(stamp)")
        db.execute("create table if not exists duel_modes(duel_id integer primary key,mode text not null)")
        db.execute("""create trigger if not exists clear_duel_mode after delete on matches
                      begin delete from duel_modes where duel_id=old.id; end""")
        db.execute("create temp table active_session(id integer primary key)")
        self.keys = {}
        self.manual = set()

    def update(self, serial, coin, turn, result=PENDING, mode=""):
        """Serial is unique per worker lifetime. Never re-attach old pending records by guessing."""
        if serial is not None and serial in self.manual:
            return
        if result not in ("胜", "负", "平", PENDING):
            raise ValueError(result)
        if mode and mode not in MODES:
            raise ValueError(mode)
        key = self.keys.get(serial)
        with self.db:
            if key is None:
                key = self.db.execute(
                    "insert into matches(stamp,coin,turn,outcome) values(?,?,?,?)",
                    (
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        coin or "未知",
                        turn or "未知",
                        result,
                    ),
                ).lastrowid
                self.db.execute("insert into active_session values(?)", (key,))
            else:
                changed = self.db.execute(
                    """update matches set
                    coin=case when ? in ('赢','输') then ? else coin end,
                    turn=case when ? in ('先手','后手') then ? else turn end,
                    outcome=? where id=? and outcome='待结算'""",
                    (coin, coin, turn, turn, result, key),
                )
                if not changed.rowcount:
                    return
            if mode:
                self.db.execute("insert or ignore into duel_modes values(?,?)", (key, mode))
        if serial is not None:
            self.keys[serial] = key
        return key

    def cancel_opening(self, serial, reason):
        """Archive only this worker's unedited provisional row, atomically."""
        key = self.keys.get(serial)
        if key is None or serial in self.manual:
            return False
        with self.db:
            self.db.execute("""create table if not exists cancelled_openings(
                stamp text, coin text, turn text, reason text)""")
            archived = self.db.execute(
                """insert into cancelled_openings
                   select stamp,coin,turn,? from matches join active_session using(id)
                   where id=? and outcome=?""", (reason, key, PENDING))
            if archived.rowcount != 1:
                return False
            self.db.execute("delete from matches where id=? and outcome=?", (key, PENDING))
            self.db.execute("delete from active_session where id=?", (key,))
        del self.keys[serial]
        self.manual.add(serial)
        return True

    def change(self, key, values=None):
        with self.db:
            if values is None:
                self.db.execute("delete from active_session where id=?", (key,))
                self.db.execute("delete from matches where id=?", (key,))
            else:
                self.db.execute(
                    "update matches set coin=?,turn=?,outcome=? where id=?",
                    (*values[:3], key),
                )
                if len(values) == 4:
                    if values[3] and values[3] not in MODES:
                        raise ValueError(values[3])
                    self.db.execute("delete from duel_modes where duel_id=?", (key,))
                    if values[3]:
                        self.db.execute("insert into duel_modes values(?,?)", (key, values[3]))
        self.manual.update(k for k, v in self.keys.items() if v == key)

    def session(self):
        # Use identical denominators for the HUD and the selected history.
        n, w, l, d, coins, heads, first, fw, second, sw, fd, sd = self.summary(
            "join active_session using(id)"
        )
        return SessionStats(n, first, second, w, l, d, n - w - l - d,
                            heads, coins, fw, fd, sw, sd)

    def summary(self, where="", args=()):
        return tuple(
            x or 0
            for x in self.db.execute(
                """select count(*),sum(outcome='胜'),sum(outcome='负'),sum(outcome='平'),
          sum(coin in ('赢','输')),sum(coin='赢'),sum(turn='先手'),sum(turn='先手' and outcome='胜'),
          sum(turn='后手'),sum(turn='后手' and outcome='胜'),
          sum(turn='先手' and outcome in ('胜','负','平')),sum(turn='后手' and outcome in ('胜','负','平'))
          from matches """
                + where,
                args,
            ).fetchone()
        )
