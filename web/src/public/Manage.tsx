/**
 * Bookings ·
 * web/src/public/Manage.tsx
 *
 * A customer's own booking, from the private link in their emails (and straight after
 * booking): when and where, add it to a calendar, move it, or cancel it.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, apiUrl, ApiError, type BookingStatus, type LocationKind } from '../api';
import { oneOf, usePref } from '../prefs';
import { dateIn, formatDay, formatTime, type Hours } from '../time';
import { Button, Notice, TextArea, useLoad, useSubmit } from '../ui';
import { embedded, Place, PublicFrame, type PublicOrg } from './index';
import { TimePicker } from './Picker';

interface ManageView {
  token: string;
  status: BookingStatus;
  title: string;
  start_utc: string;
  end_utc: string;
  time_zone: string;
  with: { name: string; slug: string };
  customer: { name: string; email: string };
  location_kind: LocationKind;
  location: string;
  phone_direction: string;
  instructions: string;
  form_link: string;
  type_slug: string | null;
  organisation: PublicOrg;
  cant_cancel: string | null;
  cant_reschedule: string | null;
  cancel_reason: string;
  /** A place in a group session: it can be cancelled, never moved. */
  group: boolean;
}

const validHours = oneOf<Hours>('12h', '24h');

export function Manage({ token, justBooked = false }: { token: string; justBooked?: boolean }) {
  const [view, reload] = useLoad(() => api<ManageView>(`/public/manage/${token}`), [token]);
  const [mode, setMode] = useState<'view' | 'move' | 'cancel'>('view');
  const [changed, setChanged] = useState<string | null>(null);
  const [hours, setHours] = usePref<Hours>('hours', '24h', validHours);
  if (view.state === 'loading') return null;
  if (view.state === 'error') {
    return <PublicFrame org={null}><div class="card public__card"><Notice tone="error">{view.error}</Notice></div></PublicFrame>;
  }
  const b = view.data;
  const zone = b.time_zone;
  const active = b.status === 'confirmed' || b.status === 'pending';
  const heading = changed ?? (
    b.status === 'cancelled' ? 'This booking is cancelled'
      : b.status === 'declined' ? 'This request was declined'
        : b.status === 'pending' ? (justBooked ? 'Request sent' : 'Waiting for confirmation')
          : justBooked ? "You're booked" : 'Your booking'
  );

  return (
    <PublicFrame org={b.organisation}>
      <div class="card public__card public__manage">
        <div class={`public__status public__status--${b.status}`} aria-hidden="true">
          {b.status === 'confirmed' ? '✓' : b.status === 'pending' ? '…' : '×'}
        </div>
        <h1>{heading}</h1>
        {b.status === 'pending' && <p class="muted">{b.with.name} will confirm it soon. We've emailed {b.customer.email}.</p>}
        {b.status === 'confirmed' && justBooked && <p class="muted">A confirmation is on its way to {b.customer.email}.</p>}
        {b.status === 'declined' && b.cancel_reason && <p class="muted">{b.cancel_reason}</p>}
        <dl class="public__summary">
          <div><dt>What</dt><dd>{b.title} with {b.with.name}</dd></div>
          <div>
            <dt>When</dt>
            <dd class={active ? '' : 'is-struck'}>
              {formatDay(dateIn(b.start_utc, zone))}<br />
              {formatTime(b.start_utc, zone, hours)} – {formatTime(b.end_utc, zone, hours)} <span class="muted small">({zone.replace(/_/g, ' ')})</span>
            </dd>
          </div>
          {active && <div><dt>Where</dt><dd><Place kind={b.location_kind} location={b.location} direction={b.phone_direction} /></dd></div>}
        </dl>
        {active && b.instructions && <div class="public__instructions">{b.instructions}</div>}
        {active && b.form_link && (
          <Notice>Please fill in <a href={b.form_link} target="_blank" rel="noopener">this short form</a> before your appointment.</Notice>
        )}
        {mode === 'view' && active && (
          <div class="row-actions public__actions">
            {b.status === 'confirmed' && <a class="btn" href={apiUrl(`/public/manage/${token}/calendar.ics`)}>Add to calendar</a>}
            {!b.cant_reschedule && <Button onClick={() => setMode('move')}>Change time</Button>}
            {!b.cant_cancel && <Button variant="danger" onClick={() => setMode('cancel')}>Cancel</Button>}
          </div>
        )}
        {mode === 'view' && active && !b.group && (b.cant_cancel || b.cant_reschedule) && (
          <p class="muted small">{b.cant_reschedule === b.cant_cancel ? b.cant_cancel : [b.cant_reschedule, b.cant_cancel].filter(Boolean).join(' ')}</p>
        )}
        {mode === 'view' && active && b.group && (
          <p class="muted small">{b.cant_cancel ?? "Can't come? Cancel, and book another class."}</p>
        )}
        {mode === 'cancel' && <CancelForm token={token} onDone={() => { setChanged('Cancelled'); setMode('view'); reload(); }} onBack={() => setMode('view')} />}
        {mode === 'move' && (
          <MoveForm token={token} zone={zone} hours={hours} onHours={setHours} weekStarts={b.organisation.week_starts}
                    onDone={() => { setChanged('Your booking has moved'); setMode('view'); reload(); }} onBack={() => setMode('view')} />
        )}
        {!embedded && b.type_slug && (b.group || !active) && (
          <p><a href={b.group ? `../book/classes/${b.type_slug}` : `../book/${b.with.slug}/${b.type_slug}`}>{b.group ? 'See other times for this class' : 'Book another time'}</a></p>
        )}
      </div>
    </PublicFrame>
  );
}

function CancelForm({ token, onDone, onBack }: { token: string; onDone: () => void; onBack: () => void }) {
  const [reason, setReason] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api(`/public/manage/${token}/cancel`, 'POST', { reason });
    onDone();
  });
  return (
    <form class="form public__form" onSubmit={onSubmit}>
      {error && <Notice tone="error">{error}</Notice>}
      <TextArea label="Anything you'd like to tell us? (optional)" value={reason} onValue={setReason} rows={2} />
      <div class="row-actions">
        <Button type="submit" variant="danger-solid" busy={busy}>Cancel my booking</Button>
        <Button onClick={onBack}>Keep it</Button>
      </div>
    </form>
  );
}

function MoveForm({ token, zone: initialZone, hours, onHours, weekStarts, onDone, onBack }: {
  token: string; zone: string; hours: Hours; onHours: (h: Hours) => void; weekStarts: number;
  onDone: () => void; onBack: () => void;
}) {
  const [zone, setZone] = useState(initialZone);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  const move = (start: string) => {
    setError(null);
    api(`/public/manage/${token}/reschedule`, 'POST', { start })
      .then(onDone)
      .catch((e: unknown) => {
        setError(e instanceof ApiError && e.slug === 'slot-taken' ? 'Sorry, that time has just been taken. Please choose another.'
          : e instanceof ApiError ? e.summary : 'Something went wrong. Please try again.');
        setNonce(nonce + 1);
      });
  };
  return (
    <div class="public__move">
      <h2>Choose a new time</h2>
      {error && <Notice tone="error">{error}</Notice>}
      <TimePicker key={nonce} source={`/public/manage/${token}/slots`} zone={zone} onZone={setZone} hours={hours} onHours={onHours}
                  weekStarts={weekStarts} onPick={move} />
      <Button onClick={onBack}>Keep the current time</Button>
    </div>
  );
}
