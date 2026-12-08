/**
 * Timekeeper ·
 * web/src/pages/Bookings.tsx
 *
 * The home screen: bookings as a week calendar or a list, with anything waiting for approval
 * at the top. Times are in your own time zone. Owners can show one person or everyone.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Modal, Pages } from '@studioapps/ui';
import { useMemo, useState } from 'preact/hooks';
import { api, type Booking, type TeamMember } from '../api';
import { STATUS } from '../labels';
import { oneOf, usePref } from '../prefs';
import { Link, navigate } from '../router';
import { useIsOwner, useSession } from '../session';
import { addDays, dateIn, formatDay, formatTime, partsIn, startOfWeek, type Hours } from '../time';
import { sidesChanged } from '../sides';
import { Button, describe, EmptyState, Loading, Notice, TextArea, useLoad } from '../ui';
import { zoneMidnight } from '../slots';
import { NewBooking } from './NewBooking';

const validView = oneOf<'week' | 'list'>('week', 'list');

export function Bookings({ adding = false }: { adding?: boolean }) {
  const { session } = useSession();
  const owner = useIsOwner();
  const zone = session.user.time_zone;
  const hours = session.organisation.time_format as Hours;
  const [view, setView] = usePref<'week' | 'list'>('bookings_view', 'week', validView);
  const [who, setWho] = usePref<string>('bookings_who', owner ? '' : session.user.id, (v): v is string => typeof v === 'string');
  const today = dateIn(new Date(), zone);
  const [anchor, setAnchor] = useState(today);
  const [approving, setApproving] = useState(false);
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
    : `${formatDay(first, 'short')} – ${formatDay(addDays(first, 27), 'short')}`;
  const waiting = pending.state === 'ready' ? pending.data.data : [];
  const changed = () => { reload(); reloadPending(); sidesChanged(); };

  return (
    <div class={`bookings bookings--${view}`}>
      <div class="toolbar calendar-toolbar">
        <div class="segmented" role="group" aria-label="View">
          <button type="button" class={view === 'week' ? 'is-active' : ''} aria-pressed={view === 'week'} onClick={() => setView('week')}>Week</button>
          <button type="button" class={view === 'list' ? 'is-active' : ''} aria-pressed={view === 'list'} onClick={() => setView('list')}>List</button>
        </div>
        <div class="calendar-nav">
          <button type="button" class="icon-button" aria-label="Earlier" onClick={() => setAnchor(addDays(first, -days))}>‹</button>
          <Button onClick={() => setAnchor(today)}>Today</Button>
          <button type="button" class="icon-button" aria-label="Later" onClick={() => setAnchor(addDays(first, days))}>›</button>
          <strong title={`Times are in ${zone.replace(/_/g, ' ')}`}>{label}</strong>
        </div>
        {owner && team.state === 'ready' && team.data.data.length > 1 && (
          <select class="calendar-who" value={who} onChange={(e) => setWho(e.currentTarget.value)} aria-label="Whose bookings">
            <option value="">Everyone</option>
            {team.data.data.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        )}
        <span class="calendar-toolbar__end">
          {waiting.length > 0 && <Button onClick={() => setApproving(true)}>{waiting.length} to approve</Button>}
          <Link href="/bookings/new" class="btn btn--primary">New booking</Link>
        </span>
      </div>
      {approving && waiting.length > 0 && (
        <Approvals items={waiting} zone={zone} hours={hours} onChanged={changed} onClose={() => setApproving(false)} />
      )}
      {adding && <NewBooking onClose={() => navigate('/')} />}
      <Loading result={list}>
        {() => list.state === 'ready' && (view === 'week'
          ? <Week first={first} zone={zone} hours={hours} bookings={list.data.data} showWho={owner && !who} />
          : <List key={start} bookings={list.data.data} zone={zone} hours={hours} showWho={owner && !who} />)}
      </Loading>
    </div>
  );
}

function Approvals({ items, zone, hours, onChanged, onClose }: {
  items: Booking[]; zone: string; hours: Hours; onChanged: () => void; onClose: () => void;
}) {
  const [problem, setProblem] = useState<string | null>(null);
  const [declining, setDeclining] = useState<Booking | null>(null);
  const [reason, setReason] = useState('');
  const act = (b: Booking, approve: boolean) => {
    setProblem(null);
    api(`/bookings/${b.id}/${approve ? 'approve' : 'decline'}`, 'POST', approve ? undefined : { reason })
      .then(() => { setDeclining(null); setReason(''); onChanged(); }).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <Modal title="Waiting for your approval" onClose={onClose}>
      <div class="ui-modal__body">
        {problem && <Notice tone="error">{problem}</Notice>}
        <ul class="plain-list">
          {items.map((b) => (
            <li key={b.id} class="approval">
              <span>
                <strong>{b.customer_name}</strong>{' '}
                <span class="muted">{b.title} · {formatDay(dateIn(b.start_utc, zone), 'short')}, {formatTime(b.start_utc, zone, hours)}</span>
              </span>
              {declining?.id !== b.id ? (
                <span class="row-actions">
                  <Button variant="primary" onClick={() => act(b, true)}>Approve</Button>
                  <Button onClick={() => { setDeclining(b); setReason(''); }}>Decline</Button>
                </span>
              ) : (
                <div class="approval__why">
                  <TextArea label="Tell them why (if you like)" value={reason} onValue={setReason} rows={2} />
                  <span class="row-actions">
                    <Button variant="danger" onClick={() => act(b, false)}>Decline it</Button>
                    <Button onClick={() => setDeclining(null)}>Go back</Button>
                  </span>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </Modal>
  );
}

const DAY_START = 8 * 60;
const DAY_END = 18 * 60;

interface Placed { b: Booking; day: string; top: number; minutes: number }

/** Bookings at the same time (two people's, say) sit side by side. */
function spread(day: Placed[]): Array<Placed & { column: number; columns: number }> {
  const out: Array<Placed & { column: number; columns: number }> = [];
  let group: typeof out = [];
  let ends: number[] = [];
  const close = () => {
    group.forEach((g) => { g.columns = ends.length; });
    group = [];
    ends = [];
  };
  for (const item of [...day].sort((x, y) => x.top - y.top)) {
    if (group.length && ends.every((e) => e <= item.top)) close();
    let column = ends.findIndex((e) => e <= item.top);
    if (column === -1) column = ends.length;
    ends[column] = item.top + item.minutes;
    const at = { ...item, column, columns: 1 };
    group.push(at);
    out.push(at);
  }
  close();
  return out;
}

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
            <div key={m} class="week-view__hour">
              {formatTime(new Date(Date.UTC(2000, 0, 1, m / 60)).toISOString(), 'UTC', hours)}
            </div>
          ))}
        </div>
        {days.map((d) => (
          <div key={d} class="week-view__day" onDblClick={() => navigate(`/bookings/new?date=${d}`)}>
            {spread(placed.filter((p) => p.day === d)).map(({ b, top, minutes, column, columns }) => (
              <Link
                key={b.id}
                href={`/bookings/${b.id}`}
                class={`event event--${b.status}${minutes < 45 ? ' event--short' : ''}`}
                style={{
                  top: `${((top - lo) / (hi - lo)) * 100}%`,
                  height: `max(20px, ${(minutes / (hi - lo)) * 100}%)`,
                  left: `calc(${(column / columns) * 100}% + 2px)`,
                  right: `calc(${((columns - column - 1) / columns) * 100}% + 2px)`,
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
  return (
    <Pages items={bookings} row={56}>
      {(shown) => (
        <table class="table">
          <thead><tr><th>When</th><th>Who</th><th>What</th><th aria-label="Status" /></tr></thead>
          <tbody>
            {shown.map((b) => (
              <tr key={b.id} class={`row--${b.status}`}>
                <td class="booking-list__time">
                  {formatDay(dateIn(b.start_utc, zone), 'short')}
                  <div class="muted small">{formatTime(b.start_utc, zone, hours)}–{formatTime(b.end_utc, zone, hours)}</div>
                </td>
                <td><Link href={`/bookings/${b.id}`}><strong>{b.customer_name}</strong></Link></td>
                <td>{b.title}{showWho ? <div class="muted small">{b.user_name}</div> : null}</td>
                <td>{b.status !== 'confirmed' && <span class={`badge badge--${b.status}`}>{STATUS[b.status]}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Pages>
  );
}
