/**
 * Timekeeper ·
 * web/src/pages/Welcome.tsx
 *
 * First run, straight after creating the owner's login: your hours, your first booking type,
 * and your link. A few minutes from installing to taking bookings.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type Availability, type BookingType, type LocationKind } from '../api';
import { TimeInput } from '../pickers';
import { href, HUB, Link } from '../router';
import { useSession } from '../session';
import { textToMinutes, WEEKDAYS } from '../time';
import { Button, CopyText, Field, Notice, PageHeader, Select, TextArea, UserError, useSubmit } from '../ui';

export function Welcome() {
  const [step, setStep] = useState(1);
  const [made, setMade] = useState<BookingType | null>(null);
  return (
    <>
      <PageHeader title="Let's get you bookable" intro="Three quick steps. You can change everything later." />
      <ol class="steps">
        <Step n={1} at={step} title="Your hours" done={step > 1}>
          <Hours onDone={() => setStep(2)} />
        </Step>
        <Step n={2} at={step} title="What people can book" done={step > 2}>
          <FirstType onDone={(t) => { setMade(t); setStep(3); }} />
        </Step>
        <Step n={3} at={step} title="Your booking link" done={false}>
          {made && <Share type={made} />}
        </Step>
      </ol>
    </>
  );
}

function Step({ n, at, title, done, children }: { n: number; at: number; title: string; done: boolean; children: preact.ComponentChildren }) {
  const open = n === at;
  return (
    <li class={`step${open ? ' is-open' : ''}${done ? ' is-done' : ''}`}>
      <div class="step__head"><span class="step__mark">{done ? '✓' : n}</span><strong>{title}</strong></div>
      {open && <div class="step__body">{children}</div>}
    </li>
  );
}

function Hours({ onDone }: { onDone: () => void }) {
  const [days, setDays] = useState([true, true, true, true, true, false, false]);
  const [start, setStart] = useState('09:00');
  const [end, setEnd] = useState('17:00');
  const { busy, error, onSubmit } = useSubmit(async () => {
    const a = textToMinutes(start), b = textToMinutes(end);
    if (a === null || b === null || b <= a) throw new UserError('The finish time must be after the start.');
    const found = await api<Availability>('/availability');
    const schedule = found.schedules.find((s) => s.is_default)!;
    const hours = days.flatMap((on, i) => (on ? [{ weekday: i + 1, start: a, end: b }] : []));
    await api(`/availability/schedules/${schedule.id}`, 'PUT', { name: schedule.name, is_default: true, hours });
    onDone();
  });
  return (
    <form class="form" onSubmit={onSubmit}>
      {error && <Notice tone="error">{error}</Notice>}
      <div class="chips">
        {WEEKDAYS.map((d, i) => (
          <label key={d} class={`chip${days[i] ? ' is-active' : ''}`}>
            <input type="checkbox" checked={days[i]} onChange={(e) => setDays(days.map((x, j) => (j === i ? e.currentTarget.checked : x)))} />
            {d.slice(0, 3)}
          </label>
        ))}
      </div>
      <span class="week__period">
        <TimeInput label="From" value={start} onValue={setStart} /><span class="muted">to</span><TimeInput label="Until" value={end} onValue={setEnd} />
      </span>
      <p class="hint">Breaks, split days and different hours per day are on the Availability screen.</p>
      <div class="actions"><Button type="submit" variant="primary" busy={busy}>Next</Button></div>
    </form>
  );
}

function FirstType({ onDone }: { onDone: (t: BookingType) => void }) {
  const [name, setName] = useState('Consultation');
  const [duration, setDuration] = useState('60');
  const [how, setHow] = useState<LocationKind>('jitsi');
  const [where, setWhere] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    onDone(await api<BookingType>('/types', 'POST', {
      name, duration: Number(duration), location_kind: how, location_value: where,
      phone_direction: 'we_call',
    }));
  });
  return (
    <form class="form" onSubmit={onSubmit}>
      {error && <Notice tone="error">{error}</Notice>}
      <div class="form-grid">
        <Field label="Name" value={name} onValue={setName} required />
        <Select label="Length" value={duration} onValue={setDuration} options={[['15', '15 min'], ['30', '30 min'], ['45', '45 min'], ['60', '1 h'], ['90', '1 h 30 min'], ['120', '2 h']]} />
      </div>
      <Select label="Where" value={how} onValue={(v) => setHow(v as LocationKind)}
              options={[['jitsi', 'Video call (a private room is made for each booking)'], ['in_person', 'In person'], ['phone', 'Phone (we call them)'], ['url', 'Video call on my own link (Zoom, Teams, Meet)']]} />
      {how === 'in_person' && <TextArea label="Address" value={where} onValue={setWhere} rows={2} required />}
      {how === 'url' && <Field label="Meeting address" value={where} onValue={setWhere} placeholder="https://" required />}
      <div class="actions"><Button type="submit" variant="primary" busy={busy}>Next</Button></div>
    </form>
  );
}

function Share({ type }: { type: BookingType }) {
  const { session } = useSession();
  const link = `${location.origin}${href(`/book/${session.user.slug}/${type.slug}`)}`;
  return (
    <div class="form">
      <p>You're ready. Send this link to customers, or put it on your website:</p>
      <CopyText text={link} />
      {!HUB && <Notice>
        So customers get confirmations and reminders, set up email in <Link href="/settings/email">Settings, Email</Link>.
      </Notice>}
      <div class="actions">
        <a class="btn" href={href(`/book/${session.user.slug}/${type.slug}`)} target="_blank" rel="noopener">See it as a customer</a>
        <Link href="/" class="btn btn--primary">Go to bookings</Link>
      </div>
    </div>
  );
}
