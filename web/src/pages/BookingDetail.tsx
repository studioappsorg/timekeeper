/**
 * BookingStudio ·
 * web/src/pages/BookingDetail.tsx
 *
 * One booking: who, when, where, their answers, the team's notes and its history; and moving,
 * cancelling, approving or marking a no-show. Also booking on a customer's behalf.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type Booking, type BookingType, type Slots, type TeamMember } from '../api';
import { LOCATION, STATUS } from '../labels';
import { Link, navigate } from '../router';
import { useIsOwner, useSession } from '../session';
import { addDays, dateIn, formatDay, formatTime, type Hours } from '../time';
import { Button, Checkbox, describe, Field, formatDate, Loading, Notice, PageHeader, Select, TextArea, useLoad, useSubmit } from '../ui';
import { zoneMidnight } from './Bookings';

export function BookingDetail({ id }: { id: string }) {
  const [booking, reload] = useLoad(() => api<Booking>(`/bookings/${id}`), [id]);
  return (
    <Loading result={booking}>
      {() => booking.state === 'ready' && <Detail b={booking.data} reload={reload} />}
    </Loading>
  );
}

function Detail({ b, reload }: { b: Booking; reload: () => void }) {
  const { session } = useSession();
  const owner = useIsOwner();
  const zone = session.user.time_zone;
  const hours = session.organisation.time_format as Hours;
  const [mode, setMode] = useState<'view' | 'move' | 'cancel'>('view');
  const [problem, setProblem] = useState<string | null>(null);
  const [notes, setNotes] = useState(b.staff_notes);
  const active = b.status === 'confirmed' || b.status === 'pending';
  const past = Date.parse(b.start_utc) < Date.now();
  const act = (path: string, body?: unknown) => {
    setProblem(null);
    api(`/bookings/${b.id}/${path}`, 'POST', body).then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  const saveNotes = useSubmit(async () => {
    await api(`/bookings/${b.id}`, 'PATCH', { staff_notes: notes });
    reload();
  });

  return (
    <>
      <div class="crumbs"><Link href="/">← Bookings</Link></div>
      <PageHeader
        title={`${b.customer_name}: ${b.title}`}
        intro={`${formatDay(dateIn(b.start_utc, zone))}, ${formatTime(b.start_utc, zone, hours)} – ${formatTime(b.end_utc, zone, hours)}`}
        actions={<span class={`badge badge--big badge--${b.status}`}>{STATUS[b.status]}</span>}
      />
      {problem && <Notice tone="error">{problem}</Notice>}
      {mode === 'view' && active && (
        <div class="row-actions detail-actions">
          {b.status === 'pending' && <Button variant="primary" onClick={() => act('approve')}>Approve</Button>}
          {b.status === 'pending' && <Button onClick={() => { const r = prompt('Tell the customer why (optional)'); if (r !== null) act('decline', { reason: r }); }}>Decline</Button>}
          <Button onClick={() => setMode('move')}>Move</Button>
          <Button variant="danger" onClick={() => setMode('cancel')}>Cancel booking</Button>
        </div>
      )}
      {mode === 'view' && past && (b.status === 'confirmed' || b.status === 'no_show') && (
        <div class="row-actions detail-actions">
          <Button onClick={() => act('no-show', { no_show: b.status !== 'no_show' })}>
            {b.status === 'no_show' ? 'They did come' : "Mark as didn't come"}
          </Button>
        </div>
      )}
      {mode === 'move' && <MovePanel b={b} zone={zone} hours={hours} owner={owner} onDone={() => { setMode('view'); reload(); }} onBack={() => setMode('view')} />}
      {mode === 'cancel' && <CancelPanel b={b} onDone={() => { setMode('view'); reload(); }} onBack={() => setMode('view')} />}
      <div class="columns">
        <section class="card">
          <h2 class="card__title">Customer</h2>
          <dl class="facts">
            <div><dt>Name</dt><dd><Link href={`/customers/${b.customer_id}`}>{b.customer_name}</Link></dd></div>
            <div><dt>Email</dt><dd><a href={`mailto:${b.customer_email}`}>{b.customer_email}</a></dd></div>
            {b.customer_phone && <div><dt>Phone</dt><dd><a href={`tel:${b.customer_phone}`}>{b.customer_phone}</a></dd></div>}
            <div><dt>Their time</dt><dd>{formatTime(b.start_utc, b.customer_tz, hours)} ({b.customer_tz.replace(/_/g, ' ')})</dd></div>
            {b.newsletter && <div><dt>Newsletter</dt><dd>Asked to join</dd></div>}
          </dl>
          {b.answers.length > 0 && (
            <dl class="facts answers">
              {b.answers.map((a) => (
                <div key={a.id}><dt>{a.label}</dt><dd>{typeof a.answer === 'boolean' ? (a.answer ? 'Yes' : 'No') : a.answer || '—'}</dd></div>
              ))}
            </dl>
          )}
        </section>
        <section class="card">
          <h2 class="card__title">Appointment</h2>
          <dl class="facts">
            <div><dt>With</dt><dd>{b.user_name}</dd></div>
            <div><dt>How</dt><dd>{LOCATION[b.location_kind]}</dd></div>
            {b.location_value && <div><dt>Where</dt><dd>{/^https?:/.test(b.location_value) ? <a href={b.location_value} target="_blank" rel="noopener">{b.location_value}</a> : b.location_value}</dd></div>}
            <div><dt>Booked</dt><dd>{formatDate(b.created_at)}{b.created_by === 'customer' ? ' by the customer' : ' by the team'}</dd></div>
            {b.cancel_reason && <div><dt>Reason</dt><dd>{b.cancel_reason}</dd></div>}
          </dl>
          <form class="form notes" onSubmit={saveNotes.onSubmit}>
            <TextArea label="Team notes (customers never see these)" value={notes} onValue={setNotes} rows={3} />
            {notes !== b.staff_notes && <div class="actions"><Button type="submit" busy={saveNotes.busy}>Save notes</Button></div>}
          </form>
        </section>
      </div>
      {b.history && b.history.length > 0 && (
        <section class="card">
          <h2 class="card__title">History</h2>
          <ul class="plain-list small">
            {b.history.map((h) => (
              <li key={h.id}>
                <span>{h.action.replace('booking.', '').replace('_', ' ')} · {h.actor_name ?? (h.actor === 'customer' ? 'the customer' : h.actor.startsWith('api:') ? 'an API key' : h.actor)}</span>
                <span class="muted">{formatDate(h.at)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function SlotGrid({ slots, zone, hours, chosen, onChoose }: {
  slots: Slots; zone: string; hours: Hours; chosen: string | null; onChoose: (iso: string) => void;
}) {
  const days = Object.entries(slots.days);
  if (days.length === 0) return <p class="muted">Nothing free in these two weeks.</p>;
  return (
    <div class="slot-grid">
      {days.map(([day, times]) => (
        <div key={day} class="slot-grid__day">
          <strong>{formatDay(day, 'short')}</strong>
          <div class="chips">
            {times.map((iso) => (
              <button type="button" key={iso} class={`chip${iso === chosen ? ' is-active' : ''}`} onClick={() => onChoose(iso)}>
                {formatTime(iso, zone, hours)}
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function MovePanel({ b, zone, hours, owner, onDone, onBack }: {
  b: Booking; zone: string; hours: Hours; owner: boolean; onDone: () => void; onBack: () => void;
}) {
  const [from, setFrom] = useState(dateIn(new Date(), zone));
  const [userId, setUserId] = useState(b.user_id);
  const [chosen, setChosen] = useState<string | null>(null);
  const [force, setForce] = useState(false);
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [notify, setNotify] = useState(true);
  const [team] = useLoad(() => (owner ? api<{ data: TeamMember[] }>('/users') : Promise.resolve({ data: [] })));
  const [slots] = useLoad(() => api<Slots>(`/bookings/${b.id}/slots?start=${from}&days=14${userId !== b.user_id ? `&user_id=${userId}` : ''}`), [from, userId]);
  const { busy, error, onSubmit } = useSubmit(async () => {
    const start = force ? new Date(zoneMidnight(date, zone).getTime() + toMinutes(time) * 60000).toISOString() : chosen;
    if (!start) throw new Error('Choose a time.');
    await api(`/bookings/${b.id}/reschedule`, 'POST', { start, user_id: userId, force, notify });
    onDone();
  });
  return (
    <form class="card form-card" onSubmit={onSubmit}>
      <h2>Move to</h2>
      {error && <Notice tone="error">{error}</Notice>}
      {owner && team.state === 'ready' && team.data.data.length > 1 && (
        <Select label="With" value={userId} onValue={(v) => { setUserId(v); setChosen(null); }}
                options={team.data.data.filter((m) => m.active).map((m) => [m.id, m.name])} />
      )}
      <Checkbox label="Choose any time (outside the published hours)" checked={force} onChecked={setForce} />
      {force ? (
        <div class="form-grid">
          <Field label="Date" type={'date' as 'text'} value={date} onValue={setDate} required />
          <Field label={`Time (${zone.replace(/_/g, ' ')})`} type={'time' as 'text'} value={time} onValue={setTime} required />
        </div>
      ) : (
        <>
          <div class="calendar-nav">
            <button type="button" class="icon-button" aria-label="Earlier" onClick={() => setFrom(addDays(from, -14))}>‹</button>
            <strong>{formatDay(from, 'short')} – {formatDay(addDays(from, 13), 'short')}</strong>
            <button type="button" class="icon-button" aria-label="Later" onClick={() => setFrom(addDays(from, 14))}>›</button>
          </div>
          <Loading result={slots}>{() => slots.state === 'ready' && <SlotGrid slots={slots.data} zone={zone} hours={hours} chosen={chosen} onChoose={setChosen} />}</Loading>
        </>
      )}
      <Checkbox label="Email the customer" checked={notify} onChecked={setNotify} />
      <div class="actions">
        <Button type="submit" variant="primary" busy={busy}>Move booking</Button>
        <Button onClick={onBack}>Back</Button>
      </div>
    </form>
  );
}

function toMinutes(time: string): number {
  const [h, m] = time.split(':').map(Number);
  return (h ?? 0) * 60 + (m ?? 0);
}

function CancelPanel({ b, onDone, onBack }: { b: Booking; onDone: () => void; onBack: () => void }) {
  const [reason, setReason] = useState('');
  const [notify, setNotify] = useState(true);
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api(`/bookings/${b.id}/cancel`, 'POST', { reason, notify });
    onDone();
  });
  return (
    <form class="card form-card" onSubmit={onSubmit}>
      <h2>Cancel this booking</h2>
      {error && <Notice tone="error">{error}</Notice>}
      <TextArea label="Reason (included in the customer's email)" value={reason} onValue={setReason} rows={2} />
      <Checkbox label="Email the customer" checked={notify} onChecked={setNotify} />
      <div class="actions">
        <Button type="submit" variant="danger-solid" busy={busy}>Cancel booking</Button>
        <Button onClick={onBack}>Keep it</Button>
      </div>
    </form>
  );
}

/** Booking on a customer's behalf (a phone call, a walk-in). */
export function NewBooking() {
  const { session } = useSession();
  const owner = useIsOwner();
  const zone = session.user.time_zone;
  const hours = session.organisation.time_format as Hours;
  const [types] = useLoad(() => api<{ data: BookingType[] }>(`/types${owner ? '?everyone=true' : ''}`));
  const [typeId, setTypeId] = useState('');
  const [from, setFrom] = useState(new URLSearchParams(location.search).get('date') ?? dateIn(new Date(), zone));
  const [chosen, setChosen] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [notes, setNotes] = useState('');
  const [notify, setNotify] = useState(true);
  const [force, setForce] = useState(false);
  const [date, setDate] = useState(from);
  const [time, setTime] = useState('');
  const active = types.state === 'ready' ? types.data.data.filter((t) => t.active) : [];
  const kind = active.find((t) => t.id === typeId) ?? active[0];
  const [slots] = useLoad(() => (kind ? api<Slots>(`/bookings/types/${kind.id}/slots?start=${from}&days=14`) : Promise.resolve(null)), [kind?.id, from]);
  const { busy, error, onSubmit } = useSubmit(async () => {
    if (!kind) throw new Error('Make a booking type first.');
    const start = force ? new Date(zoneMidnight(date, zone).getTime() + toMinutes(time) * 60000).toISOString() : chosen;
    if (!start) throw new Error('Choose a time.');
    const made = await api<Booking>('/bookings', 'POST', {
      type_id: kind.id, start, customer: { name, email, phone }, staff_notes: notes, notify, force,
    });
    navigate(`/bookings/${made.id}`, { replace: true });
  });
  return (
    <form onSubmit={onSubmit}>
      <div class="crumbs"><Link href="/">← Bookings</Link></div>
      <PageHeader title="New booking" intro="For a customer who rang or walked in. Their answers to the booking form can be added to the notes." />
      {error && <Notice tone="error">{error}</Notice>}
      <div class="settings">
        <section class="card form-card">
          <h2>What and when</h2>
          <Loading result={types}>
            {() => active.length === 0 ? (
              <Notice>Make a <Link href="/types/new">booking type</Link> first.</Notice>
            ) : (
              <Select label="Booking type" value={kind?.id ?? ''} onValue={(v) => { setTypeId(v); setChosen(null); }}
                      options={active.map((t) => [t.id, owner && t.user_name ? `${t.name} (${t.user_name})` : t.name])} />
            )}
          </Loading>
          <Checkbox label="Choose any time (outside the published hours)" checked={force} onChecked={setForce} />
          {force ? (
            <div class="form-grid">
              <Field label="Date" type={'date' as 'text'} value={date} onValue={setDate} required />
              <Field label={`Time (${zone.replace(/_/g, ' ')})`} type={'time' as 'text'} value={time} onValue={setTime} required />
            </div>
          ) : kind && (
            <>
              <div class="calendar-nav">
                <button type="button" class="icon-button" aria-label="Earlier" onClick={() => setFrom(addDays(from, -14))}>‹</button>
                <strong>{formatDay(from, 'short')} – {formatDay(addDays(from, 13), 'short')}</strong>
                <button type="button" class="icon-button" aria-label="Later" onClick={() => setFrom(addDays(from, 14))}>›</button>
              </div>
              <Loading result={slots}>{() => slots.state === 'ready' && slots.data && <SlotGrid slots={slots.data} zone={zone} hours={hours} chosen={chosen} onChoose={setChosen} />}</Loading>
            </>
          )}
        </section>
        <section class="card form-card">
          <h2>Customer</h2>
          <div class="form-grid">
            <Field label="Name" value={name} onValue={setName} required />
            <Field label="Email" type="email" value={email} onValue={setEmail} required />
            <Field label="Phone" value={phone} onValue={setPhone} />
          </div>
          <TextArea label="Team notes" value={notes} onValue={setNotes} rows={2} />
          <Checkbox label="Email them a confirmation" checked={notify} onChecked={setNotify} />
        </section>
      </div>
      <div class="sticky-actions"><Button type="submit" variant="primary" busy={busy}>Book</Button></div>
    </form>
  );
}
