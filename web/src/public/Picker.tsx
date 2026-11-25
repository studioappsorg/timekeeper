/**
 * BookingStudio ·
 * web/src/public/Picker.tsx
 *
 * Choosing a time: a month calendar (days with free times stand out) and the free times on the
 * chosen day, in the customer's own time zone. Used for booking and for rescheduling.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useEffect, useMemo, useState } from 'preact/hooks';
import { api, type Slots } from '../api';
import { ZonePicker } from '../pickers';
import {
  addDays,
  dateIn,
  formatDay,
  formatTime,
  type Hours,
  monthLabel,
  startOfMonth,
  startOfWeek,
  weekday,
} from '../time';
import { describe, Notice } from '../ui';

interface PickerProps {
  /** The slots address without start, end or tz (it may already have ?duration=…). */
  source: string;
  zone: string;
  onZone: (zone: string) => void;
  hours: Hours;
  onHours: (hours: Hours) => void;
  weekStarts: number;
  onPick: (start: string) => void;
  /** Days ahead customers may book. */
  maxDays?: number;
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function TimePicker({ source, zone, onZone, hours, onHours, weekStarts, onPick, maxDays = 60 }: PickerProps) {
  const today = dateIn(new Date(), zone);
  const [month, setMonth] = useState(startOfMonth(today));
  const [chosen, setChosen] = useState<string | null>(null);
  const [slots, setSlots] = useState<Slots | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const lastDay = addDays(today, maxDays + 1);
  const monthEnd = addDays(startOfMonth(addDays(month, 32)), -1);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    const start = month < today ? today : month;
    const join = source.includes('?') ? '&' : '?';
    api<Slots>(`${source}${join}start=${start}&end=${monthEnd}&tz=${encodeURIComponent(zone)}`)
      .then((found) => {
        if (!current) return;
        setSlots(found);
        // Choose the first day with free times, so there's always something to pick from.
        if (!chosen || !found.days[chosen]) {
          const first = Object.keys(found.days).sort()[0] ?? null;
          setChosen(first);
        }
      })
      .catch((e: unknown) => current && setError(describe(e)))
      .finally(() => current && setLoading(false));
    return () => { current = false; };
  }, [source, month, zone]);

  const grid = useMemo(() => {
    const first = startOfWeek(month, weekStarts);
    const cells: string[] = [];
    for (let d = first; d <= monthEnd || weekday(d) !== weekStarts; d = addDays(d, 1)) cells.push(d);
    return cells;
  }, [month, weekStarts]);
  const names = [...DAY_NAMES.slice(weekStarts - 1), ...DAY_NAMES.slice(0, weekStarts - 1)];
  const free = slots?.days ?? {};
  const times = chosen ? free[chosen] ?? [] : [];
  const canGoBack = month > startOfMonth(today);
  const canGoOn = addDays(monthEnd, 1) < lastDay;
  const nothingThisMonth = !loading && Object.keys(free).length === 0;

  return (
    <div class="picker">
      <div class="picker__calendar">
        <div class="picker__month">
          <button type="button" class="icon-button" aria-label="Previous month" disabled={!canGoBack}
                  onClick={() => setMonth(startOfMonth(addDays(month, -1)))}>‹</button>
          <strong>{monthLabel(month)}</strong>
          <button type="button" class="icon-button" aria-label="Next month" disabled={!canGoOn}
                  onClick={() => setMonth(startOfMonth(addDays(month, 32)))}>›</button>
        </div>
        <div class="picker__grid" role="grid" aria-busy={loading}>
          {names.map((n) => <span key={n} class="picker__dayname">{n}</span>)}
          {grid.map((day) => {
            const inMonth = day.slice(0, 7) === month.slice(0, 7);
            const has = Boolean(free[day]?.length);
            return (
              <button
                type="button"
                key={day}
                class={`picker__day${has ? ' has-times' : ''}${day === chosen ? ' is-chosen' : ''}${day === today ? ' is-today' : ''}`}
                disabled={!has || !inMonth}
                aria-label={`${formatDay(day)}${has ? `, ${free[day]!.length} times` : ', nothing free'}`}
                aria-pressed={day === chosen}
                onClick={() => setChosen(day)}
              >
                {inMonth ? Number(day.slice(8)) : ''}
              </button>
            );
          })}
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {nothingThisMonth && !error && (
          <p class="muted small picker__empty">
            Nothing free in {monthLabel(month)}.{' '}
            {canGoOn && <button type="button" class="link-button" onClick={() => setMonth(startOfMonth(addDays(month, 32)))}>Try next month</button>}
          </p>
        )}
        <div class="picker__zone">
          <ZonePicker label="Times are in" value={zone} onValue={onZone} />
          <div class="picker__hours" role="group" aria-label="Clock">
            <button type="button" class={hours === '12h' ? 'is-active' : ''} onClick={() => onHours('12h')}>12h</button>
            <button type="button" class={hours === '24h' ? 'is-active' : ''} onClick={() => onHours('24h')}>24h</button>
          </div>
        </div>
      </div>
      <div class="picker__times">
        {chosen ? (
          <>
            <h3>{formatDay(chosen)}</h3>
            <div class="picker__list">
              {times.map((iso) => (
                <button type="button" key={iso} class="time-button" onClick={() => onPick(iso)}>
                  {formatTime(iso, zone, hours)}
                </button>
              ))}
            </div>
          </>
        ) : (
          !loading && <p class="muted">Choose a day.</p>
        )}
      </div>
    </div>
  );
}
