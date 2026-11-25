/**
 * BookingStudio ·
 * web/src/pages/Bookings.tsx
 *
 * The home screen: bookings as a week calendar or a list, with anything waiting for approval
 * at the top. Times are in your own time zone. Owners can show one person or everyone.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useMemo, useState } from 'preact/hooks';
import { api, type Booking, type TeamMember } from '../api';
import { STATUS } from '../labels';
import { oneOf, usePref } from '../prefs';
import { Link, navigate } from '../router';
import { useIsOwner, useSession } from '../session';
import { addDays, dateIn, formatDay, formatTime, partsIn, startOfWeek, type Hours } from '../time';
import { Button, describe, EmptyState, Loading, Notice, PageHeader, useLoad } from '../ui';

const validView = oneOf<'week' | 'list'>('week', 'list');

/** UTC instant of local midnight at the start of `date` in `zone` (searches the offset). */
export function zoneMidnight(date: string, zone: string): Date {
  let guess = new Date(`${date}T00:00:00Z`);
  for (let i = 0; i < 3; i++) {
    const seen = partsIn(guess, zone);
    const diff = (Date.parse(`${seen.date}T${seen.time}:00Z`) - Date.parse(`${date}T00:00:00Z`)) / 60000;
    if (diff === 0) break;
    guess = new Date(guess.getTime() - diff * 60000);
  }
  return guess;
}

export function Bookings() {
  const { session } = useSession();
  const owner = useIsOwner();
  const zone = session.user.time_zone;
  const hours = session.organisation.time_format as Hours;
  const [view, setView] = usePref<'week' | 'list'>('bookings_view', 'week', validView);
  const [who, setWho] = usePref<string>('bookings_who', owner ? '' : session.user.id, (v): v is string => typeof v === 'string');
  const today = dateIn(new Date(), zone);
  const [anchor, setAnchor] = useState(today);
  const first = view === 'week' ? startOfWeek(anchor, session.organisation.week_starts) : anchor;
  const days = view === 'week' ? 7 : 28;
  const start = zoneMidnight(first, zone).toISOString();
  const end = zoneMidnight(addDays(first, days), zone).toISOString();
  const filter = owner && who ? `&user_id=${who}` : '';
  const [list, reload] = useLoad(
    () => api<{ data: Booking[] }>(`/bookings?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}${filter}`),
    [start, end, filter],
  );
  const [pending, reloadPending] = useLoad(() => api<{ data: Booking[] }>('/bookings/pending'));
  const [team] = useLoad(() => (owner ? api<{ data: TeamMember[] }>('/users') : Promise.resolve({ data: [] })));
  const label = view === 'week'
    ? `${formatDay(first, 'short')} – ${formatDay(addDays(first, 6), 'short')}`
    : `From ${formatDay(first, 'short')}`;

  return (
    <>
      <PageHeader
        title="Bookings"
        actions={<Link href="/bookings/new" class="btn btn--primary">New booking</Link>}
      />
      {pending.state === 'ready' && pending.data.data.length > 0 && (
        <Approvals items={pending.data.data} zone={zone} hours={hours} onChanged={() => { reload(); reloadPending(); }} />
      )}
      <div class="toolbar calendar-toolbar">
        <div class="segmented" role="group" aria-label="View">
          <button type="button" class={view === 'week' ? 'is-active' : ''} onClick={() => setView('week')}>Week</button>
          <button type="button" class={view === 'list' ? 'is-active' : ''} onClick={() => setView('list')}>List</button>
        </div>
        <div class="calendar-nav">
          <button type="button" class="icon-button" aria-label="Earlier" onClick={() => setAnchor(addDays(first, -days))}>‹</button>
          <Button onClick={() => setAnchor(today)}>Today</Button>
          <button type="button" class="icon-button" aria-label="Later" onClick={() => setAnchor(addDays(first, days))}>›</button>
          <strong>{label}</strong>
        </div>
        {owner && team.state === 'ready' && team.data.data.length > 1 && (
          <select class="calendar-who" value={who} onChange={(e) => setWho(e.currentTarget.value)} aria-label="Whose bookings">
            <option value="">Everyone</option>
            {team.data.data.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        )}
      </div>
      <Loading result={list}>
        {() => list.state === 'ready' && (view === 'week'
          ? <Week first={first} zone={zone} hours={hours} bookings={list.data.data} showWho={owner && !who} />
          : <List bookings={list.data.data} zone={zone} hours={hours} showWho={owner && !who} />)}
      </Loading>
      <p class="muted small calendar-zone">Times are in {zone.replace(/_/g, ' ')}.</p>
    </>
  );
}

function Approvals({ items, zone, hours, onChanged }: { items: Booking[]; zone: string; hours: Hours; onChanged: () => void }) {
  const [problem, setProblem] = useState<string | null>(null);
  const act = (b: Booking, approve: boolean) => {
    const reason = approve ? '' : prompt('Tell the customer why (optional)') ?? null;
    if (reason === null) return;
    setProblem(null);
    api(`/bookings/${b.id}/${approve ? 'approve' : 'decline'}`, 'POST', approve ? undefined : { reason })
      .then(onChanged).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <section class="card approvals">
      <h2 class="card__title">Waiting for your approval</h2>
      {problem && <Notice tone="error">{problem}</Notice>}
      <ul class="plain-list">
        {items.map((b) => (
          <li key={b.id}>
            <span>
              <Link href={`/bookings/${b.id}`}><strong>{b.customer_name}</strong></Link>{' '}
              <span class="muted">{b.title} · {formatDay(dateIn(b.start_utc, zone), 'short')}, {formatTime(b.start_utc, zone, hours)}</span>
            </span>
            <span class="row-actions">
              <Button variant="primary" onClick={() => act(b, true)}>Approve</Button>
              <Button onClick={() => act(b, false)}>Decline</Button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const DAY_START = 7 * 60;
const DAY_END = 20 * 60;
const PX_PER_MIN = 0.9;

function Week({ first, zone, hours, bookings, showWho }: {
  first: string; zone: string; hours: Hours; bookings: Booking[]; showWho: boolean;
}) {
  const days = Array.from({ length: 7 }, (_, i) => addDays(first, i));
  const today = dateIn(new Date(), zone);
  const placed = useMemo(() => bookings
    .filter((b) => b.status !== 'cancelled' && b.status !== 'declined')
    .map((b) => {
      const s = partsIn(b.start_utc, zone);
      const minutes = (Date.parse(b.end_utc) - Date.parse(b.start_utc)) / 60000;
      return { b, day: s.date, top: s.hour * 60 + s.minute, minutes };
    }), [bookings, zone]);
  const lo = Math.min(DAY_START, ...placed.map((p) => Math.floor(p.top / 60) * 60));
  const hi = Math.max(DAY_END, ...placed.map((p) => Math.ceil((p.top + p.minutes) / 60) * 60));
  const rows = Array.from({ length: (hi - lo) / 60 }, (_, i) => lo + i * 60);
  const cancelled = bookings.filter((b) => b.status === 'cancelled' || b.status === 'declined').length;
  return (
    <>
      <div class="week-view" style={{ '--rows': rows.length }}>
        <div class="week-view__corner" />
        {days.map((d) => (
          <div key={d} class={`week-view__head${d === today ? ' is-today' : ''}`}>{formatDay(d, 'short')}</div>
        ))}
        <div class="week-view__hours">
          {rows.map((m) => (
            <div key={m} class="week-view__hour" style={{ height: `${60 * PX_PER_MIN}px` }}>
              {formatTime(new Date(Date.UTC(2000, 0, 1, m / 60)).toISOString(), 'UTC', hours)}
            </div>
          ))}
        </div>
        {days.map((d) => (
          <div key={d} class="week-view__day" style={{ height: `${(hi - lo) * PX_PER_MIN}px` }}
               onDblClick={() => navigate(`/bookings/new?date=${d}`)}>
            {placed.filter((p) => p.day === d).map(({ b, top, minutes }) => (
              <Link
                key={b.id}
                href={`/bookings/${b.id}`}
                class={`event event--${b.status}${minutes < 45 ? ' event--short' : ''}`}
                style={{
                  top: `${(top - lo) * PX_PER_MIN}px`,
                  height: `${Math.max(minutes * PX_PER_MIN, 22)}px`,
                  '--type-colour': b.colour ?? 'var(--ui-accent)',
                } as Record<string, string>}
              >
                <strong>{formatTime(b.start_utc, zone, hours)} {b.customer_name}</strong>
                <span>{b.title}{showWho ? ` · ${b.user_name}` : ''}</span>
              </Link>
            ))}
          </div>
        ))}
      </div>
      {cancelled > 0 && <p class="muted small">{cancelled} cancelled or declined this week; see the list.</p>}
    </>
  );
}

function List({ bookings, zone, hours, showWho }: { bookings: Booking[]; zone: string; hours: Hours; showWho: boolean }) {
  if (bookings.length === 0) {
    return <EmptyState title="No bookings in these four weeks"><p>Share your booking page, or add one yourself.</p></EmptyState>;
  }
  const byDay = new Map<string, Booking[]>();
  for (const b of bookings) {
    const d = dateIn(b.start_utc, zone);
    byDay.set(d, [...(byDay.get(d) ?? []), b]);
  }
  return (
    <div class="booking-list">
      {[...byDay.entries()].map(([day, items]) => (
        <section key={day}>
          <h2 class="booking-list__day">{formatDay(day)}</h2>
          <table class="table">
            <tbody>
              {items.map((b) => (
                <tr key={b.id} class={`row--${b.status}`}>
                  <td class="booking-list__time">{formatTime(b.start_utc, zone, hours)}–{formatTime(b.end_utc, zone, hours)}</td>
                  <td>
                    <Link href={`/bookings/${b.id}`}><strong>{b.customer_name}</strong></Link>
                    <div class="muted small">{b.title}{showWho ? ` · ${b.user_name}` : ''}</div>
                  </td>
                  <td>{b.status !== 'confirmed' && <span class={`badge badge--${b.status}`}>{STATUS[b.status]}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
    </div>
  );
}
