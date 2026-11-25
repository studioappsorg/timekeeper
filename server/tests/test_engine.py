"""
BookingStudio ·
server/tests/test_engine.py

Tests for the scheduling engine.

The first groups are Cal.diy's own cases (packages/features/schedules/lib/slots.test.ts and
date-ranges.test.ts), rewritten for Python with the same inputs and expected results, so the
port behaves the way the original does. The rest cover what BookingStudio adds: buffers, daily
limits, the booking window, and checking a time again when it's booked.

Portions derived from Cal.diy: Copyright (c) 2020-present Cal.com, Inc. (MIT License).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from bookingstudio.engine import (
    Busy,
    Limits,
    Range,
    Rules,
    available,
    is_available,
    slots_in,
    subtract,
    working_ranges,
)


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def local(text: str, zone: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(zone)).astimezone(UTC)


NEXT_DAY = utc("2023-07-14T00:00:00Z")
WHOLE_NEXT_DAY = [Range(NEXT_DAY, NEXT_DAY + timedelta(days=1))]


def hours(day: datetime, h: int, m: int = 0) -> datetime:
    return day + timedelta(hours=h, minutes=m)


# ---------------------------------------------------------------------------
# Cal.diy: slots.test.ts


def test_can_fit_24_hourly_slots_for_an_empty_day() -> None:
    assert len(slots_in(WHOLE_NEXT_DAY, length=60, frequency=60, time_zone="UTC")) == 24


def test_can_fit_24_hourly_slots_with_interval_not_equal_to_length() -> None:
    assert len(slots_in(WHOLE_NEXT_DAY, length=30, frequency=60, time_zone="UTC")) == 24


def test_only_shows_future_slots_on_the_same_day() -> None:
    # One second to midday: 12 hourly slots are left.
    today = utc("2023-07-13T00:00:00Z")
    now = utc("2023-07-13T11:59:59Z")
    found = slots_in([Range(today, today + timedelta(days=1))], length=60, frequency=60, time_zone="UTC", earliest=now)
    assert len(found) == 12


def test_adds_minimum_booking_notice_correctly() -> None:
    # 1500 minutes (25 hours) from one second to midday the day before leaves 11 hourly slots.
    now = utc("2023-07-13T11:59:59Z")
    found = slots_in(WHOLE_NEXT_DAY, length=60, frequency=60, time_zone="UTC", earliest=now + timedelta(minutes=1500))
    assert len(found) == 11


def test_20_minute_slots_fill_a_day() -> None:
    assert len(slots_in(WHOLE_NEXT_DAY, length=20, frequency=20, time_zone="UTC")) == 72


def test_multiple_time_slot_groups() -> None:
    ranges = [Range(hours(NEXT_DAY, 11), hours(NEXT_DAY, 12)), Range(hours(NEXT_DAY, 14), hours(NEXT_DAY, 15))]
    assert len(slots_in(ranges, length=20, frequency=20, time_zone="UTC")) == 6


def test_overlapping_groups_merge() -> None:
    ranges = [Range(hours(NEXT_DAY, 11), hours(NEXT_DAY, 12)), Range(hours(NEXT_DAY, 11, 20), hours(NEXT_DAY, 12, 40))]
    assert len(slots_in(ranges, length=20, frequency=20, time_zone="UTC")) == 5


def test_two_unequal_ranges_either_order() -> None:
    a = Range(hours(NEXT_DAY, 11), hours(NEXT_DAY, 13))
    b = Range(hours(NEXT_DAY, 11, 15), hours(NEXT_DAY, 13))
    assert len(slots_in([a, b], length=45, frequency=45, time_zone="UTC")) == 2
    assert len(slots_in([b, a], length=45, frequency=45, time_zone="UTC")) == 2


def test_slots_over_several_days() -> None:
    d1, d2 = NEXT_DAY, NEXT_DAY + timedelta(days=1)
    ranges = [
        Range(hours(d1, 11, 30), hours(d1, 14)),
        Range(hours(d1, 9, 15), hours(d1, 11)),
        Range(hours(d2, 11, 30), hours(d2, 14)),
        Range(hours(d2, 9, 15), hours(d2, 11)),
    ]
    # Each day: 10:00, 12:00, 13:00.
    found = slots_in(ranges, length=60, frequency=60, time_zone="UTC")
    assert [s.hour for s in found] == [10, 12, 13, 10, 12, 13]


def test_hours_that_dont_end_on_the_hour() -> None:
    day = [Range(utc("2021-06-21T00:00:00Z"), utc("2021-06-21T23:45:00Z"))]
    assert len(slots_in(day, length=20, frequency=20, time_zone="UTC")) == 71


def test_the_final_slot_of_the_day_is_included() -> None:
    ranges = [
        Range(utc("2023-07-13T07:00:00Z"), utc("2023-07-13T15:00:00Z")),
        Range(utc("2023-07-13T18:30:00Z"), utc("2023-07-13T20:59:59Z")),
    ]
    found = slots_in(ranges, length=15, frequency=15, time_zone="Europe/Brussels")
    assert found[-1].astimezone(ZoneInfo("Europe/Brussels")).isoformat() == "2023-07-13T22:45:00+02:00"


def test_half_hour_time_zones() -> None:
    zone = "Asia/Kolkata"
    ranges = [Range(local("2023-07-13T07:30", zone), local("2023-07-13T09:30", zone))]
    found = slots_in(ranges, length=60, frequency=60, time_zone=zone)
    assert len(found) == 1
    assert found[0].astimezone(ZoneInfo(zone)).isoformat() == "2023-07-13T08:00:00+05:30"


def test_5_minute_events() -> None:
    zone = "Europe/London"
    ranges = [
        Range(local("2023-07-13T07:00", zone), local("2023-07-13T07:05", zone)),  # fits 1
        Range(local("2023-07-13T07:10", zone), local("2023-07-13T07:30", zone)),  # fits 4
    ]
    assert len(slots_in(ranges, length=5, frequency=5, time_zone=zone)) == 5


def test_lengths_not_divisible_by_5() -> None:
    ranges = [Range(utc("2023-07-13T07:22:00Z"), utc("2023-07-13T08:00:00Z"))]
    found = slots_in(ranges, length=8, frequency=8, time_zone="UTC")
    assert [s.strftime("%H:%M") for s in found] == ["07:22", "07:30", "07:38", "07:46"]


def _with_busy(start: str, end: str, length: int) -> list[datetime]:
    day = utc("2024-03-05T00:00:00Z")
    working = [Range(utc(f"2024-03-05T{start}:00Z"), utc(f"2024-03-05T{end}:00Z"))]
    free = subtract(working, [Range(hours(day, 10), hours(day, 10, 10))])
    return slots_in(free, length=length, frequency=length, time_zone="UTC")


def test_cal_non_optimised_slots_around_a_short_busy_time() -> None:
    # "shows 3 60minutes slots for availability like 08:00-12:30 with 10:00-10:10 busytime"
    assert len(_with_busy("08:00", "12:30", 60)) == 3
    # "... 08:00-12:00 ..., showOptimizedSlots set to false"
    assert len(_with_busy("08:00", "12:00", 60)) == 3
    # "shows 8 30minutes slots for availability like 08:00-12:45 ..."
    assert len(_with_busy("08:00", "12:45", 30)) == 8
    # "shows 12 20minutes slots for availability like 08:00-12:30 ..."
    assert len(_with_busy("08:00", "12:30", 20)) == 12


def test_cal_start_of_the_hour_for_hourly_slots() -> None:
    # "shows 7 60minutes slots for availability like 09:30-17:30, when showOptimizedSlots set to false"
    day = [Range(utc("2024-03-05T09:30:00Z"), utc("2024-03-05T17:30:00Z"))]
    assert len(slots_in(day, length=60, frequency=60, time_zone="UTC")) == 7
    # "... 07:45-15:30 ...": 08:00 to 14:00
    day = [Range(utc("2024-03-05T07:45:00Z"), utc("2024-03-05T15:30:00Z"))]
    found = slots_in(day, length=60, frequency=60, time_zone="UTC")
    assert found[0].hour == 8 and found[-1].hour == 14


# ---------------------------------------------------------------------------
# Cal.diy: date-ranges.test.ts


def test_availability_on_the_last_day_of_the_month_dst_ends() -> None:
    rules = Rules("Europe/London", {d: [(8 * 60, 17 * 60)] for d in range(1, 8)})
    found = working_ranges(rules, utc("2023-10-24T00:00:00Z"), utc("2023-11-01T00:00:00Z"))
    assert found[-1].start.astimezone(ZoneInfo("Europe/London")).day == 31


def test_correct_hours_on_the_day_dst_changes_new_york() -> None:
    rules = Rules("America/New_York", {d: [(9 * 60, 17 * 60)] for d in range(1, 6)})
    found = working_ranges(rules, utc("2023-11-05T13:26:14Z"), utc("2023-12-01T04:59:59Z"))
    assert all(r.start.hour == 14 and r.end.hour == 22 for r in found)
    assert [r.start.date().isoformat() for r in found][:6] == [
        "2023-11-06", "2023-11-07", "2023-11-08", "2023-11-09", "2023-11-10", "2023-11-13",
    ]  # fmt: skip
    assert len(found) == 19


def test_dst_ends_in_the_month() -> None:
    # The skipped Cal.diy test: before the first Sunday in November New York is UTC-4, after UTC-5.
    rules = Rules("America/New_York", {d: [(8 * 60, 17 * 60)] for d in range(1, 8)})
    found = working_ranges(rules, utc("2023-11-01T04:00:00Z"), utc("2023-12-01T05:00:00Z"))
    change = utc("2023-11-05T06:00:00Z")
    assert all(r.start.hour == 12 for r in found if r.start < change)
    assert all(r.start.hour == 13 for r in found if r.start > change)


def test_past_midnight_through_merging_adjacent_ranges() -> None:
    rules = Rules(
        "Europe/London",
        {
            **{d: [(23 * 60, 23 * 60 + 59)] for d in (1, 2, 3, 4, 5)},
            **{d: [(0, 30)] for d in (2, 3, 4, 5, 6)},
        },
    )
    # Days 2-5 have both intervals.
    rules.weekly.update({d: [(0, 30), (23 * 60, 23 * 60 + 59)] for d in (2, 3, 4, 5)})
    found = working_ranges(rules, utc("2023-06-13T00:00:00Z"), utc("2023-06-15T00:00:00Z"))
    assert found == [
        Range(utc("2023-06-13T22:00:00Z"), utc("2023-06-13T23:30:00Z")),
        Range(utc("2023-06-14T22:00:00Z"), utc("2023-06-14T23:30:00Z")),
    ]


def test_multi_day_availability_past_midnight() -> None:
    rules = Rules("Europe/London", {1: [(0, 23 * 60 + 59)], 2: [(0, 23 * 60 + 59)]})
    found = working_ranges(rules, utc("2023-06-11T00:00:00Z"), utc("2023-06-14T00:00:00Z"))
    assert found == [Range(utc("2023-06-11T23:00:00Z"), utc("2023-06-13T23:00:00Z"))]


def test_multi_day_availability_past_midnight_with_overrides() -> None:
    rules = Rules(
        "Europe/London",
        {},
        {date(2023, 6, 12): [(0, 23 * 60 + 59)], date(2023, 6, 13): [(0, 23 * 60 + 59)]},
    )
    found = working_ranges(rules, utc("2023-06-11T00:00:00Z"), utc("2023-06-14T00:00:00Z"))
    assert found == [Range(utc("2023-06-11T23:00:00Z"), utc("2023-06-13T23:00:00Z"))]


def test_full_day_unavailable_override() -> None:
    rules = Rules("UTC", {d: [(9 * 60, 17 * 60)] for d in range(1, 8)}, {date(2023, 6, 14): []})
    found = working_ranges(rules, utc("2023-06-13T00:00:00Z"), utc("2023-06-16T00:00:00Z"))
    assert [r.start.day for r in found] == [13, 15]


def test_override_with_specific_hours() -> None:
    rules = Rules(
        "Europe/Paris", {d: [(9 * 60, 17 * 60)] for d in range(1, 8)}, {date(2023, 6, 14): [(13 * 60, 15 * 60)]}
    )
    found = working_ranges(rules, utc("2023-06-14T00:00:00Z"), utc("2023-06-15T00:00:00Z"))
    assert found == [Range(utc("2023-06-14T11:00:00Z"), utc("2023-06-14T13:00:00Z"))]


def test_subtract_in_and_out_of_order() -> None:
    day = utc("2023-06-14T00:00:00Z")
    ranges = [Range(hours(day, 9), hours(day, 17))]
    cuts = [Range(hours(day, 13), hours(day, 14)), Range(hours(day, 10), hours(day, 11))]
    expected = [
        Range(hours(day, 9), hours(day, 10)),
        Range(hours(day, 11), hours(day, 13)),
        Range(hours(day, 14), hours(day, 17)),
    ]
    assert subtract(ranges, cuts) == expected
    assert subtract(ranges, list(reversed(cuts))) == expected


# ---------------------------------------------------------------------------
# BookingStudio: buffers, limits, the booking window and checking again

PERTH = "Australia/Perth"
WEEKDAYS_9_TO_5 = Rules(PERTH, {d: [(9 * 60, 17 * 60)] for d in range(1, 6)})
MONDAY = local("2026-12-07T00:00", PERTH)  # a Monday
NOW = local("2026-12-01T08:00", PERTH)


def day_slots(limits: Limits, busy: list[Busy] | None = None, rules: Rules = WEEKDAYS_9_TO_5) -> list[str]:
    found = available(rules, busy or [], limits, MONDAY, MONDAY + timedelta(days=1), NOW)
    return [s.astimezone(ZoneInfo(PERTH)).strftime("%H:%M") for s in found]


def test_a_plain_working_day() -> None:
    assert day_slots(Limits(duration=60)) == ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"]


def test_interval_shorter_than_the_duration() -> None:
    found = day_slots(Limits(duration=60, interval=30))
    assert found[:3] == ["09:00", "09:30", "10:00"] and found[-1] == "16:00"


def test_existing_booking_and_both_sides_buffers() -> None:
    booked = Busy(local("2026-12-07T11:00", PERTH), local("2026-12-07T12:00", PERTH), counts=True)
    assert "11:00" not in day_slots(Limits(duration=60), [booked])
    # A 15-minute buffer after the new appointment rules out 10:00 (it would end at 11:00,
    # buffer to 11:15), and a 15-minute buffer before rules out 12:00.
    # Free: 09:00-10:45 and 12:15-17:00; 12:15 moves up to the hour.
    found = day_slots(Limits(duration=60, before=15, after=15), [booked])
    assert found == ["09:00", "13:00", "14:00", "15:00", "16:00"]
    # The existing booking's own buffers count too.
    own = Busy(booked.start, booked.end, before=30, after=30, counts=True)
    found = day_slots(Limits(duration=30, interval=30), [own])
    assert "10:30" not in found and "12:00" not in found and "10:00" in found and "12:30" in found


def test_minimum_notice() -> None:
    now = local("2026-12-07T10:20", PERTH)
    found = available(WEEKDAYS_9_TO_5, [], Limits(duration=60, min_notice=120), MONDAY, MONDAY + timedelta(days=1), now)
    assert found[0].astimezone(ZoneInfo(PERTH)).strftime("%H:%M") == "13:00"


def test_booking_window() -> None:
    limits = Limits(duration=60, max_days_ahead=5)
    found = available(WEEKDAYS_9_TO_5, [], limits, NOW, NOW + timedelta(days=30), NOW)
    last = max(found).astimezone(ZoneInfo(PERTH)).date()
    assert last == date(2026, 12, 4)  # Tuesday 1st + 5 days is Sunday 6th; Friday 4th is the last workday


def test_daily_caps() -> None:
    a = Busy(local("2026-12-07T09:00", PERTH), local("2026-12-07T10:00", PERTH), type_id="typ_a", counts=True)
    b = Busy(local("2026-12-07T13:00", PERTH), local("2026-12-07T14:00", PERTH), type_id="typ_b", counts=True)
    assert day_slots(Limits(duration=60, daily_cap=1, type_id="typ_a"), [a, b]) == []
    assert day_slots(Limits(duration=60, daily_cap=2, type_id="typ_a"), [a, b]) != []
    assert day_slots(Limits(duration=60, user_daily_cap=2, type_id="typ_a"), [a, b]) == []
    blocked = Busy(local("2026-12-07T15:00", PERTH), local("2026-12-07T16:00", PERTH))  # not a booking
    assert day_slots(Limits(duration=60, user_daily_cap=3, type_id="typ_a"), [a, b, blocked]) != []


def test_is_available_checks_the_exact_time() -> None:
    limits = Limits(duration=60)
    ten = local("2026-12-07T10:00", PERTH)
    assert is_available(WEEKDAYS_9_TO_5, [], limits, ten, NOW)
    assert not is_available(WEEKDAYS_9_TO_5, [], limits, ten + timedelta(minutes=10), NOW)
    taken = Busy(ten, ten + timedelta(hours=1), counts=True)
    assert not is_available(WEEKDAYS_9_TO_5, [taken], limits, ten, NOW)
    assert not is_available(WEEKDAYS_9_TO_5, [], limits, local("2026-12-12T10:00", PERTH), NOW)  # Saturday


def test_nine_am_stays_nine_am_across_daylight_saving() -> None:
    sydney = Rules("Australia/Sydney", {d: [(9 * 60, 10 * 60)] for d in range(1, 8)})
    before = available(
        sydney,
        [],
        Limits(duration=60, max_days_ahead=None),
        utc("2026-10-01T00:00:00Z"),
        utc("2026-10-02T00:00:00Z"),
        utc("2026-09-01T00:00:00Z"),
    )
    after = available(
        sydney,
        [],
        Limits(duration=60, max_days_ahead=None),
        utc("2026-10-06T00:00:00Z"),
        utc("2026-10-07T00:00:00Z"),
        utc("2026-09-01T00:00:00Z"),
    )
    assert before[0].hour == 23 and after[0].hour == 22  # 09:00 AEST is 23:00Z; 09:00 AEDT is 22:00Z
    assert all(s.astimezone(ZoneInfo("Australia/Sydney")).hour == 9 for s in before + after)


def test_hours_inside_the_spring_forward_gap() -> None:
    # Clocks in New York jump from 02:00 to 03:00 on 8 March 2026: hours of 01:00-04:00 that day
    # are two real hours long, and slots never land in the missing hour.
    rules = Rules("America/New_York", {7: [(60, 240)]})
    found = available(
        rules,
        [],
        Limits(duration=60, max_days_ahead=None),
        utc("2026-03-08T00:00:00Z"),
        utc("2026-03-09T00:00:00Z"),
        utc("2026-03-01T00:00:00Z"),
    )
    shown = [s.astimezone(ZoneInfo("America/New_York")).strftime("%H:%M") for s in found]
    assert shown == ["01:00", "03:00"]
