/**
 * BookingStudio ·
 * web/src/time.ts
 *
 * Dates, times and time zones. The server stores every appointment in UTC; screens show them
 * in whichever zone fits (the customer's on the booking page, the viewer's own in the app).
 * Everything here is plain Intl, so no date library is needed.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

export type Hours = '24h' | '12h';

/** Every IANA zone the browser knows, for pickers. */
export function zones(): string[] {
  const intl = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
  const list = intl.supportedValuesOf?.('timeZone') ?? [];
  return list.includes('UTC') ? list : ['UTC', ...list];
}

/** The browser's own zone (the customer's best guess). */
export function browserZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  } catch {
    return 'UTC';
  }
}

/** The parts of an instant as seen in `zone`. */
export function partsIn(iso: string | Date, zone: string): { date: string; time: string; weekday: number; hour: number; minute: number } {
  const moment = typeof iso === 'string' ? new Date(iso) : iso;
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23', weekday: 'short',
  }).formatToParts(moment);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  return {
    date: `${get('year')}-${get('month')}-${get('day')}`,
    time: `${get('hour')}:${get('minute')}`,
    weekday: weekdays.indexOf(get('weekday')) + 1,
    hour: Number(get('hour')),
    minute: Number(get('minute')),
  };
}

/** The local date (YYYY-MM-DD) of an instant in `zone`. */
export function dateIn(iso: string | Date, zone: string): string {
  return partsIn(iso, zone).date;
}

export function formatTime(iso: string, zone: string, hours: Hours = '24h'): string {
  return new Intl.DateTimeFormat(undefined, {
    timeZone: zone, hour: 'numeric', minute: '2-digit', hourCycle: hours === '12h' ? 'h12' : 'h23',
  }).format(new Date(iso));
}

export function formatDay(date: string, style: 'long' | 'short' = 'long'): string {
  // A calendar date, not an instant: read it at noon UTC so no zone can move it to another day.
  const moment = new Date(`${date}T12:00:00Z`);
  return new Intl.DateTimeFormat(undefined, style === 'long'
    ? { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }
    : { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short' }).format(moment);
}

export function formatWhen(iso: string, zone: string, hours: Hours = '24h'): string {
  return `${formatDay(dateIn(iso, zone), 'short')}, ${formatTime(iso, zone, hours)}`;
}

/** Calendar arithmetic on YYYY-MM-DD strings. */
export function addDays(date: string, days: number): string {
  const d = new Date(`${date}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** ISO weekday: 1 Monday ... 7 Sunday. */
export function weekday(date: string): number {
  const day = new Date(`${date}T12:00:00Z`).getUTCDay();
  return day === 0 ? 7 : day;
}

/** The first day of the week containing `date`, weeks starting on `starts` (1 Monday ... 7 Sunday). */
export function startOfWeek(date: string, starts = 1): string {
  return addDays(date, -((weekday(date) - starts + 7) % 7));
}

export function startOfMonth(date: string): string {
  return `${date.slice(0, 8)}01`;
}

export function monthLabel(date: string): string {
  return new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', month: 'long', year: 'numeric' })
    .format(new Date(`${date.slice(0, 8)}15T12:00:00Z`));
}

/** Minutes after midnight → "09:30". */
export function minutesToText(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

/** "09:30" → 570; "24:00" → 1440; null if it isn't a time. */
export function textToMinutes(text: string): number | null {
  const found = /^(\d{1,2}):(\d{2})$/.exec(text.trim());
  if (!found) return null;
  const minutes = Number(found[1]) * 60 + Number(found[2]);
  return Number(found[2]) < 60 && minutes <= 1440 ? minutes : null;
}

export function duration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
