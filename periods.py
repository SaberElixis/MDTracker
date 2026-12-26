"""Local calendar filters. SQL uses an exclusive upper bound on ISO stamps."""

from dataclasses import dataclass
from datetime import date, timedelta


def month_shift(month, offset):
    year, index = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, index + 1, 1)


@dataclass(frozen=True)
class Period:
    mode: str = "近7天"
    start: date | None = None
    end: date | None = None

    def bounds(self, today):
        if self.mode == "全部":
            return None, None
        if self.mode == "今天":
            return today, today
        if self.mode == "昨天":
            yesterday = today - timedelta(days=1)
            return yesterday, yesterday
        if self.mode == "本月":
            return today.replace(day=1), today
        if self.mode == "近7天":
            return today - timedelta(days=6), today
        if self.mode == "选日期" and self.start and self.end and self.start <= self.end:
            return self.start, self.end
        raise ValueError("Invalid date range")

    def caption(self, today):
        first, last = self.bounds(today)
        if not first:
            return "全部日期"
        if self.mode == "选日期":
            return str(first) if first == last else f"{first}  至  {last}"
        span = first.strftime("%m/%d")
        if first != last:
            span += last.strftime(" – %m/%d")
        return f"{self.mode}   ·   {span}"

    def sql(self, today):
        first, last = self.bounds(today)
        if not first:
            return "", ()
        return "where stamp >= ? and stamp < ?", (
            first.isoformat(), (last + timedelta(days=1)).isoformat()
        )
