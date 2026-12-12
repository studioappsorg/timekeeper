"""
Bookings ·
server/studioapps/bookings/api/timetable.py

/api/v1/timetable: the weekly pattern group sessions are made from. Everyone sees it; the owner
changes it. Times are in the business's time zone (Settings → Business).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import Field, model_validator

from .. import timetable
from ..deps import Db, OwnerPrincipal, UserPrincipal
from ..schemas import Strict

router = APIRouter(prefix="/timetable", tags=["Timetable"])


class EntryIn(Strict):
    type_id: str
    user_id: str
    weekdays: Annotated[list[Annotated[int, Field(ge=1, le=7)]], Field(min_length=1, max_length=7)]
    """1 Monday ... 7 Sunday. Adding with several makes one entry for each day; changing takes one."""
    start_min: Annotated[int, Field(ge=0, le=1439)]
    """Minutes after midnight, in the business's time zone."""
    room_id: str | None = None
    capacity: Annotated[int, Field(ge=1, le=1000)] | None = None
    starts_on: date
    ends_on: date | None = None

    @model_validator(mode="after")
    def _days(self) -> EntryIn:
        self.weekdays = sorted(set(self.weekdays))
        return self

    def entry(self, weekday: int) -> timetable.Entry:
        return timetable.Entry(
            type_id=self.type_id,
            user_id=self.user_id,
            weekday=weekday,
            start_min=self.start_min,
            starts_on=self.starts_on,
            room_id=self.room_id or None,
            capacity=self.capacity,
            ends_on=self.ends_on,
        )


@router.get("", summary="The timetable, and dates it couldn't make")
def read(conn: Db, _: UserPrincipal) -> dict[str, Any]:
    return timetable.listing(conn)


@router.post("", status_code=201, summary="Add a group to the timetable, on one or more days")
def add(body: EntryIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    made = skipped = 0
    ids = []
    for weekday in body.weekdays:
        row_id, counts = timetable.add(conn, body.entry(weekday), actor=person.actor)
        ids.append(row_id)
        made, skipped = made + counts["made"], skipped + counts["skipped"]
    return {**timetable.listing(conn), "ids": ids, "made": made, "not_made": skipped}


class ChangeIn(EntryIn):
    apply: timetable.Apply = "future"
    """`future`: remake sessions to come that nobody has booked (booked ones are listed in
    `to_check`); `new`: change only sessions still to be made."""


@router.put("/{entry_id}", summary="Change a timetable entry")
def change(entry_id: str, body: ChangeIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    result = timetable.change(conn, entry_id, body.entry(body.weekdays[0]), apply=body.apply, actor=person.actor)
    return {**timetable.listing(conn), **result, "not_made": result.pop("skipped", 0)}


class EndIn(Strict):
    last_day: date | None = None
    """The last date it runs; none to remove it altogether."""


@router.post("/{entry_id}/end", summary="Stop it after a date, or remove it")
def end(entry_id: str, body: EndIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    """Sessions after that which nobody has booked are removed; booked ones stay, in `to_check`."""
    result = timetable.end(conn, entry_id, body.last_day, actor=person.actor)
    return {**result, **timetable.listing(conn)}


@router.post("/{entry_id}/retry/{day}", summary="Try again to make a date it skipped")
def retry(entry_id: str, day: date, conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    counts = timetable.retry(conn, entry_id, day.isoformat())
    return {**timetable.listing(conn), "made": counts["made"], "not_made": counts["skipped"]}
