"""
Timekeeper ·
server/studioapps/timekeeper/engine.py

The scheduling engine: from someone's hours, their exceptions and what's already booked, work
out which appointment times are free.

Pure functions with no database or web code, so it can be tested on its own and reused by
other Studio apps. Every time going in and out is a timezone-aware datetime; working hours are
wall-clock times in the person's own time zone, which is what keeps "9am every Monday" at 9am
across daylight saving changes.

How slots are laid out follows Cal.diy's scheduling library (packages/features/schedules/lib:
date-ranges.ts and slots.ts), ported to Python with its test cases (tests/test_engine.py):

1. Working hours (or that day's override) become date ranges in UTC, and touching ranges merge,
   so hours can run past midnight.
2. Busy times (bookings with their buffers, blocked periods, calendar events) are cut out.
3. Each remaining range is walked in steps of the slot interval. A start that isn't on a tidy
   boundary moves up to the next one (on the hour for 60-minute steps, the quarter hour for 45,
   and so on), judged in the person's time zone so half-hour zones line up too.

Portions derived from Cal.diy: Copyright (c) 2020-present Cal.com, Inc. (MIT License).
See NOTICE.md.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

MINUTE = timedelta(minutes=1)
SECOND = timedelta(seconds=1)
DAY_MINUTES = 24 * 60

Interval = tuple[int, int]
"""Minutes after local midnight: (540, 1020) is 09:00 to 17:00. 1440 is the next midnight."""


@dataclass(frozen=True, slots=True)
class Range:
    start: datetime
    end: datetime

    def overlaps(self, other: Range) -> bool:
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True)
class Rules:
    """When someone works."""

    time_zone: str
    weekly: dict[int, list[Interval]]
    """ISO weekday (1 Monday ... 7 Sunday) → working intervals."""
    overrides: dict[date, list[Interval]] = field(default_factory=dict)
    """A date listed here replaces that day's weekly hours. An empty list: not working that day."""


@dataclass(frozen=True, slots=True)
class Busy:
    """Something already taking up time."""

    start: datetime
    end: datetime
    before: int = 0
    """Its own buffer beforehand, in minutes (a booking's type's 'buffer before')."""
    after: int = 0
    type_id: str | None = None
    counts: bool = False
    """A booking that counts towards daily limits (not a block or a calendar event)."""


@dataclass(frozen=True, slots=True)
class Limits:
    """The booking type's rules."""

    duration: int
    """Minutes."""
    interval: int | None = None
    """Minutes between possible start times. None: the duration."""
    before: int = 0
    """Buffer kept free before the appointment, minutes."""
    after: int = 0
    min_notice: int = 0
    """Minutes: nothing can be booked sooner than this from now."""
    max_days_ahead: int | None = 60
    """Days: nothing can be booked further ahead than this (counted in the person's dates)."""
    daily_cap: int | None = None
    """At most this many bookings of this type a day."""
    user_daily_cap: int | None = None
    """At most this many bookings of any type a day for this person."""
    type_id: str | None = None


# ---------------------------------------------------------------------------
# Date ranges


def _local(day: date, minutes: int, zone: ZoneInfo) -> datetime:
    """A wall-clock time on a date in a zone, as UTC. 1440 is the following midnight.

    A time that doesn't exist (skipped when clocks go forward) is read with the offset from
    before the change, as Python and Cal.diy both do; one that happens twice (clocks going back)
    is the first of the two.
    """
    extra, minutes = divmod(minutes, DAY_MINUTES)
    moment = datetime.combine(day + timedelta(days=extra), time(minutes // 60, minutes % 60), zone)
    return moment.astimezone(UTC)


def merge(ranges: Iterable[Range]) -> list[Range]:
    """Sort, and join ranges that overlap or touch."""
    merged: list[Range] = []
    for item in sorted(ranges, key=lambda r: (r.start, r.end)):
        if item.end <= item.start:
            continue
        if merged and item.start <= merged[-1].end:
            if item.end > merged[-1].end:
                merged[-1] = Range(merged[-1].start, item.end)
        else:
            merged.append(item)
    return merged


def working_ranges(rules: Rules, start: datetime, end: datetime) -> list[Range]:
    """The working time between `start` and `end`, as merged UTC ranges."""
    zone = ZoneInfo(rules.time_zone)
    first = start.astimezone(zone).date() - timedelta(days=1)
    last = end.astimezone(zone).date() + timedelta(days=1)
    found: list[Range] = []
    day = first
    while day <= last:
        intervals = rules.overrides[day] if day in rules.overrides else rules.weekly.get(day.isoweekday(), [])
        for begin, finish in intervals:
            # Cal.diy: hours ending at 23:59 mean "until midnight".
            if finish == DAY_MINUTES - 1:
                finish = DAY_MINUTES
            if finish <= begin:
                continue
            a, b = _local(day, begin, zone), _local(day, finish, zone)
            a, b = max(a, start), min(b, end)
            if a < b:
                found.append(Range(a, b))
        day += timedelta(days=1)
    return merge(found)


def subtract(ranges: Sequence[Range], busy: Iterable[Range]) -> list[Range]:
    """`ranges` with every busy range cut out."""
    result = list(ranges)
    for cut in merge(busy):
        nxt: list[Range] = []
        for item in result:
            if not item.overlaps(cut):
                nxt.append(item)
                continue
            if item.start < cut.start:
                nxt.append(Range(item.start, cut.start))
            if cut.end < item.end:
                nxt.append(Range(cut.end, item.end))
        result = nxt
    return result


# ---------------------------------------------------------------------------
# Slots


def boundary(frequency: int) -> int:
    """The tidy step slot starts snap to: the largest of 60, 30, 20, 15, 10, 5 that divides the
    frequency, else 1 (Cal.diy's intervalsWithDefinedStartTimes)."""
    for step in (60, 30, 20, 15, 10, 5):
        if frequency % step == 0:
            return step
    return 1


def _snap(moment: datetime, step: int, zone: ZoneInfo) -> datetime:
    """Move up to the next `step`-minute boundary within the hour, judged in local time."""
    local = moment.astimezone(zone).replace(second=0, microsecond=0)
    if moment.second or moment.microsecond:
        local += MINUTE
    if local.minute % step == 0:
        return local.astimezone(UTC)
    top_of_hour = local.replace(minute=0)
    return (top_of_hour + timedelta(minutes=-(-local.minute // step) * step)).astimezone(UTC)


def slots_in(
    ranges: Sequence[Range], *, length: int, frequency: int, time_zone: str, earliest: datetime | None = None
) -> list[datetime]:
    """Start times of `length`-minute appointments that fit in `ranges`, every `frequency`
    minutes (Cal.diy's buildSlotsWithDateRanges, without its multi-host extras)."""
    length = max(length, 1)
    frequency = max(frequency, 1)
    step = boundary(frequency)
    zone = ZoneInfo(time_zone)
    found: dict[datetime, None] = {}
    # One person's availability: overlapping ranges are the same free time, so join them first
    # (Cal.diy reaches the same slots through its slot-boundary bookkeeping).
    for item in merge(ranges):
        begin = max(item.start, earliest) if earliest else item.start
        start = _snap(begin, step, zone)
        # Cal.diy: the slot may end at the range's last second (start + length - 1s ≤ end).
        while start + timedelta(minutes=length) - SECOND <= item.end:
            found.setdefault(start, None)
            start += timedelta(minutes=frequency)
    return sorted(found)


def blocking(busy: Busy, limits: Limits) -> Range:
    """The time `busy` rules out for a new appointment of this type: it can't overlap the
    appointment itself, its buffers, or the new appointment's buffers."""
    return Range(
        busy.start - timedelta(minutes=max(limits.after, busy.before)),
        busy.end + timedelta(minutes=max(limits.before, busy.after)),
    )


def available(
    rules: Rules,
    busy: Sequence[Busy],
    limits: Limits,
    start: datetime,
    end: datetime,
    now: datetime,
) -> list[datetime]:
    """Free start times between `start` and `end` (UTC datetimes), as of `now`."""
    zone = ZoneInfo(rules.time_zone)
    earliest = now + timedelta(minutes=limits.min_notice)
    if limits.max_days_ahead is not None:
        last_day = now.astimezone(zone).date() + timedelta(days=limits.max_days_ahead)
        end = min(end, _local(last_day, DAY_MINUTES, zone))
    if end <= start:
        return []
    # Look a little either side, so buffers and appointments crossing the edges count.
    margin = timedelta(minutes=limits.duration + limits.before + limits.after) + timedelta(days=1)
    working = working_ranges(rules, start - margin, end + margin)
    # Buffers only need to stay clear of other appointments, not inside working hours (as in
    # Cal.diy): a 09:00 start with a 15-minute buffer before is fine at the start of the day.
    free = subtract(working, (blocking(b, limits) for b in busy))
    frequency = limits.interval or limits.duration
    starts = [
        s
        for s in slots_in(
            free, length=limits.duration, frequency=frequency, time_zone=rules.time_zone, earliest=earliest
        )
        if start <= s < end
    ]
    return _apply_caps(starts, busy, limits, zone)


def _apply_caps(starts: list[datetime], busy: Sequence[Busy], limits: Limits, zone: ZoneInfo) -> list[datetime]:
    if not limits.daily_cap and not limits.user_daily_cap:
        return starts
    per_day: dict[date, int] = {}
    per_day_type: dict[date, int] = {}
    for item in busy:
        if not item.counts:
            continue
        day = item.start.astimezone(zone).date()
        per_day[day] = per_day.get(day, 0) + 1
        if item.type_id is not None and item.type_id == limits.type_id:
            per_day_type[day] = per_day_type.get(day, 0) + 1
    kept = []
    for moment in starts:
        day = moment.astimezone(zone).date()
        if limits.user_daily_cap and per_day.get(day, 0) >= limits.user_daily_cap:
            continue
        if limits.daily_cap and per_day_type.get(day, 0) >= limits.daily_cap:
            continue
        kept.append(moment)
    return kept


def is_available(rules: Rules, busy: Sequence[Busy], limits: Limits, moment: datetime, now: datetime) -> bool:
    """Whether `moment` is one of the free start times. Used to check a booking again when it's
    submitted: what a customer saw may have been taken since."""
    zone = ZoneInfo(rules.time_zone)
    day = moment.astimezone(zone).date()
    starts = available(rules, busy, limits, _local(day, 0, zone), _local(day, DAY_MINUTES, zone), now)
    return moment.astimezone(UTC) in starts


def group_by_date(starts: Iterable[datetime], time_zone: str) -> dict[str, list[datetime]]:
    """Start times grouped by their date in `time_zone` (the customer's), in order."""
    zone = ZoneInfo(time_zone)
    days: dict[str, list[datetime]] = {}
    for moment in sorted(starts):
        days.setdefault(moment.astimezone(zone).date().isoformat(), []).append(moment)
    return days
