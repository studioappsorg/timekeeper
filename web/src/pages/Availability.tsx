/**
 * BookingStudio ·
 * web/src/pages/Availability.tsx
 *
 * When you can be booked: your weekly hours (and other schedules), dates with different hours,
 * and time off. Owners can switch to anyone on the team.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useEffect, useState } from 'preact/hooks';
import { api, type Availability as AvailabilityData, type Block, type HoursPeriod, type Schedule, type TeamMember } from '../api';
import { CalendarSources } from '../calendars';
import { TimeInput } from '../pickers';
import { useIsOwner, useSession } from '../session';
import { formatDay, minutesToText, textToMinutes, WEEKDAYS } from '../time';
import { Button, Checkbox, describe, Field, Loading, Notice, PageHeader, Select, useLoad, useSubmit } from '../ui';

export function Availability() {
  const { session } = useSession();
  const owner = useIsOwner();
  const [userId, setUserId] = useState(session.user.id);
  const [team] = useLoad(() => (owner ? api<{ data: TeamMember[] }>('/users') : Promise.resolve({ data: [] })));
  const query = userId === session.user.id ? '' : `?user_id=${userId}`;
  const [data, reload] = useLoad(() => api<AvailabilityData>(`/availability${query}`), [query]);
  const people = team.state === 'ready' ? team.data.data.filter((m) => m.active) : [];

  return (
    <>
      <PageHeader
        title="Availability"
        intro="When customers can book. Times are in the zone shown; customers see them in their own."
        actions={
          owner && people.length > 1 ? (
            <label class="inline-select">
              <span class="muted small">Whose</span>
              <select value={userId} onChange={(e) => setUserId(e.currentTarget.value)}>
                {people.map((m) => <option key={m.id} value={m.id}>{m.id === session.user.id ? `${m.name} (you)` : m.name}</option>)}
              </select>
            </label>
          ) : undefined
        }
      />
      <Loading result={data}>
        {() => data.state === 'ready' && (
          <div class="settings">
            <Schedules key={userId} data={data.data} query={query} reload={reload} />
            <Overrides data={data.data} query={query} reload={reload} />
            <TimeOff data={data.data} query={query} reload={reload} />
            <DailyCap data={data.data} query={query} />
            <CalendarSources userId={userId} />
          </div>
        )}
      </Loading>
    </>
  );
}

interface Section {
  data: AvailabilityData;
  query: string;
  reload: () => void;
}

// ---------------------------------------------------------------------------
// Weekly hours

function Schedules({ data, query, reload }: Section) {
  const [current, setCurrent] = useState(data.schedules.find((s) => s.is_default)?.id ?? data.schedules[0]?.id);
  const schedule = data.schedules.find((s) => s.id === current) ?? data.schedules[0];
  const add = () => {
    const name = prompt('Name for the new schedule (for example "Summer hours")');
    if (!name) return;
    api<Schedule>(`/availability/schedules${query}`, 'POST', { name, hours: schedule?.hours ?? [], is_default: false })
      .then((made) => { setCurrent(made.id); reload(); })
      .catch((e: unknown) => alert(describe(e)));
  };
  return (
    <section class="card form-card">
      <div class="card__head">
        <h2>Weekly hours <span class="muted small">({data.time_zone.replace(/_/g, ' ')})</span></h2>
        <div class="row-actions">
          {data.schedules.length > 1 && (
            <select value={schedule?.id} onChange={(e) => setCurrent(e.currentTarget.value)} aria-label="Schedule">
              {data.schedules.map((s) => <option key={s.id} value={s.id}>{s.name}{s.is_default ? ' (default)' : ''}</option>)}
            </select>
          )}
          <Button onClick={add}>Add a schedule</Button>
        </div>
      </div>
      {schedule && <WeekEditor key={schedule.id} schedule={schedule} query={query} onSaved={reload} canDelete={data.schedules.length > 1} />}
    </section>
  );
}

type Day = Array<{ start: string; end: string }>;

function toDays(hours: HoursPeriod[]): Day[] {
  return [1, 2, 3, 4, 5, 6, 7].map((weekday) =>
    hours.filter((h) => h.weekday === weekday).map((h) => ({ start: minutesToText(h.start), end: minutesToText(h.end) })));
}

function WeekEditor({ schedule, query, onSaved, canDelete }: {
  schedule: Schedule; query: string; onSaved: () => void; canDelete: boolean;
}) {
  const [name, setName] = useState(schedule.name);
  const [days, setDays] = useState<Day[]>(toDays(schedule.hours));
  const [isDefault, setDefault] = useState(schedule.is_default);
  const [saved, setSaved] = useState(false);
  const setDay = (index: number, day: Day) => {
    setSaved(false);
    setDays(days.map((d, i) => (i === index ? day : d)));
  };
  const { busy, error, onSubmit } = useSubmit(async () => {
    const hours: HoursPeriod[] = [];
    days.forEach((day, index) => day.forEach((period) => {
      const start = textToMinutes(period.start);
      const end = period.end === '00:00' ? 1440 : textToMinutes(period.end);
      if (start === null || end === null || end <= start) throw new Error(`Check the times on ${WEEKDAYS[index]}.`);
      hours.push({ weekday: index + 1, start, end });
    }));
    await api(`/availability/schedules/${schedule.id}${query}`, 'PUT', { name, hours, is_default: isDefault });
    setSaved(true);
    onSaved();
  });
  const remove = () => {
    if (!confirm(`Remove “${schedule.name}”? Booking types using it go back to your default hours.`)) return;
    api(`/availability/schedules/${schedule.id}${query}`, 'DELETE').then(onSaved).catch((e: unknown) => alert(describe(e)));
  };
  return (
    <form class="form" onSubmit={onSubmit}>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">Saved.</Notice>}
      <div class="week">
        {days.map((day, index) => (
          <div class={`week__day${day.length ? '' : ' is-off'}`} key={index}>
            <label class="week__name check">
              <input
                type="checkbox"
                checked={day.length > 0}
                onChange={(e) => setDay(index, e.currentTarget.checked ? [{ start: '09:00', end: '17:00' }] : [])}
              />
              <span>{WEEKDAYS[index]}</span>
            </label>
            <div class="week__periods">
              {day.length === 0 && <span class="muted">Not working</span>}
              {day.map((period, p) => (
                <span class="week__period" key={p}>
                  <TimeInput label={`${WEEKDAYS[index]} from`} value={period.start} onValue={(start) => setDay(index, day.map((x, i) => (i === p ? { ...x, start } : x)))} />
                  <span class="muted">to</span>
                  <TimeInput label={`${WEEKDAYS[index]} until`} value={period.end} onValue={(end) => setDay(index, day.map((x, i) => (i === p ? { ...x, end } : x)))} />
                  <button type="button" class="icon-button" aria-label="Remove this period" onClick={() => setDay(index, day.filter((_, i) => i !== p))}>×</button>
                </span>
              ))}
              {day.length > 0 && (
                <button type="button" class="link-button small" onClick={() => {
                  const last = day[day.length - 1]!;
                  setDay(index, [...day, { start: last.end, end: last.end < '23:00' ? `${String(Number(last.end.slice(0, 2)) + 1).padStart(2, '0')}:${last.end.slice(3)}` : '23:59' }]);
                }}>+ Add a period</button>
              )}
            </div>
            {day.length > 0 && index < 6 && (
              <button type="button" class="link-button small week__copy" title="Copy these hours to the following days" onClick={() => {
                setSaved(false);
                setDays(days.map((d, i) => (i > index && i < 5 ? day.map((x) => ({ ...x })) : d)));
              }}>Copy to weekdays after</button>
            )}
          </div>
        ))}
      </div>
      <div class="form-grid">
        <Field label="Schedule name" value={name} onValue={setName} required />
        <div class="field">
          <span>Default</span>
          <Checkbox label="Use for booking types that don't choose a schedule" checked={isDefault} disabled={schedule.is_default} onChecked={setDefault} />
        </div>
      </div>
      <div class="actions">
        <Button type="submit" variant="primary" busy={busy}>Save hours</Button>
        {canDelete && !schedule.is_default && <Button variant="danger" onClick={remove}>Remove schedule</Button>}
      </div>
    </form>
  );
}

// ---------------------------------------------------------------------------
// Dates with different hours

function Overrides({ data, query, reload }: Section) {
  const [day, setDay] = useState('');
  const [closed, setClosed] = useState(true);
  const [start, setStart] = useState('10:00');
  const [end, setEnd] = useState('14:00');
  const [note, setNote] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    const periods = closed ? [] : [[textToMinutes(start), textToMinutes(end)]];
    await api(`/availability/overrides/${day}${query}`, 'PUT', { day, periods, note });
    setDay('');
    setNote('');
    reload();
  });
  const grouped = new Map<string, typeof data.overrides>();
  for (const o of data.overrides) grouped.set(o.day, [...(grouped.get(o.day) ?? []), o]);
  const remove = (date: string) => api(`/availability/overrides/${date}${query}`, 'DELETE').then(reload);
  return (
    <section class="card form-card">
      <h2>Dates with different hours</h2>
      <p class="muted">A late start, a short day, or a day you're not working. These replace your weekly hours for that date.</p>
      {grouped.size > 0 && (
        <ul class="plain-list">
          {[...grouped.entries()].map(([date, rows]) => (
            <li key={date}>
              <span>
                <strong>{formatDay(date)}</strong>{' '}
                <span class="muted">
                  {rows[0]!.start === null ? 'Not working' : rows.map((r) => `${minutesToText(r.start!)}–${minutesToText(r.end!)}`).join(', ')}
                  {rows[0]!.note && ` · ${rows[0]!.note}`}
                </span>
              </span>
              <Button onClick={() => void remove(date)}>Remove</Button>
            </li>
          ))}
        </ul>
      )}
      <form class="inset" onSubmit={onSubmit}>
        {error && <Notice tone="error">{error}</Notice>}
        <div class="form-grid">
          <Field label="Date" type={'date' as 'text'} value={day} onValue={setDay} required />
          <Field label="Note (just for you)" value={note} onValue={setNote} placeholder="School sports day" />
        </div>
        <div class="toolbar toolbar--plain">
          <Checkbox label="Not working that day" checked={closed} onChecked={setClosed} />
          {!closed && (
            <span class="week__period">
              <TimeInput label="From" value={start} onValue={setStart} />
              <span class="muted">to</span>
              <TimeInput label="Until" value={end} onValue={setEnd} />
            </span>
          )}
        </div>
        <div class="actions"><Button type="submit" busy={busy}>Add date</Button></div>
      </form>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Time off

const KINDS: Array<[Block['kind'], string]> = [['leave', 'Leave'], ['holiday', 'Public holiday'], ['block', 'Blocked time']];

function TimeOff({ data, query, reload }: Section) {
  const [kind, setKind] = useState<Block['kind']>('leave');
  const [allDay, setAllDay] = useState(true);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [startTime, setStartTime] = useState('12:00');
  const [endTime, setEndTime] = useState('13:00');
  const [reason, setReason] = useState('');
  const [clashes, setClashes] = useState<Block['clashes']>([]);
  const { busy, error, onSubmit } = useSubmit(async () => {
    const made = await api<Block>(`/availability/blocks${query}`, 'POST', {
      kind, all_day: allDay, start_date: startDate, end_date: endDate || null,
      start_time: allDay ? null : startTime, end_time: allDay ? null : endTime, reason,
    });
    setClashes(made.clashes ?? []);
    setStartDate('');
    setEndDate('');
    setReason('');
    reload();
  });
  useEffect(() => { if (allDay && kind === 'block') setKind('leave'); }, [allDay]);
  const remove = (id: string) => api(`/availability/blocks/${id}${query}`, 'DELETE').then(reload);
  return (
    <section class="card form-card">
      <h2>Time off</h2>
      <p class="muted">Leave, public holidays and blocked time. Customers can't book these times.</p>
      {data.blocks.length > 0 ? (
        <ul class="plain-list">
          {data.blocks.map((b) => (
            <li key={b.id}>
              <span>
                <span class="badge">{KINDS.find(([k]) => k === b.kind)?.[1]}</span>{' '}
                <strong>
                  {b.all_day
                    ? b.start_date === b.end_date ? formatDay(b.start_date) : `${formatDay(b.start_date, 'short')} – ${formatDay(b.end_date, 'short')}`
                    : `${formatDay(b.start_date, 'short')}, ${b.start_time}–${b.end_time}`}
                </strong>
                {b.reason && <span class="muted"> · {b.reason}</span>}
              </span>
              <Button onClick={() => void remove(b.id)}>Remove</Button>
            </li>
          ))}
        </ul>
      ) : (
        <p class="muted small">None coming up.</p>
      )}
      {clashes && clashes.length > 0 && (
        <Notice tone="error">
          {clashes.length === 1 ? 'One booking falls' : `${clashes.length} bookings fall`} in that time and still stand. Move or cancel{' '}
          {clashes.length === 1 ? 'it' : 'them'} from Bookings.
        </Notice>
      )}
      <form class="inset" onSubmit={onSubmit}>
        {error && <Notice tone="error">{error}</Notice>}
        <div class="toolbar toolbar--plain">
          <Select label="What" value={kind} onValue={(v) => setKind(v as Block['kind'])} options={allDay ? KINDS : KINDS.filter(([k]) => k !== 'holiday')} />
          <Checkbox label="All day" checked={allDay} onChecked={setAllDay} />
        </div>
        <div class="form-grid">
          <Field label={allDay ? 'First day' : 'Date'} type={'date' as 'text'} value={startDate} onValue={setStartDate} required />
          {allDay ? (
            <Field label="Last day" type={'date' as 'text'} value={endDate} onValue={setEndDate} hint="Leave blank for one day." />
          ) : (
            <div class="field">
              <span>Time</span>
              <span class="week__period">
                <TimeInput label="From" value={startTime} onValue={setStartTime} />
                <span class="muted">to</span>
                <TimeInput label="Until" value={endTime} onValue={setEndTime} />
              </span>
            </div>
          )}
        </div>
        <Field label="Reason (just for the team)" value={reason} onValue={setReason} />
        <div class="actions"><Button type="submit" busy={busy}>Add time off</Button></div>
      </form>
    </section>
  );
}

function DailyCap({ data, query }: { data: AvailabilityData; query: string }) {
  const [cap, setCap] = useState(data.daily_cap ? String(data.daily_cap) : '');
  const [saved, setSaved] = useState(false);
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api(`/availability/daily-cap${query}`, 'PUT', { daily_cap: cap ? Number(cap) : null });
    setSaved(true);
  });
  return (
    <form class="card form-card" onSubmit={onSubmit}>
      <h2>Most bookings in a day</h2>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">Saved.</Notice>}
      <div class="toolbar toolbar--plain">
        <Field label="Across all booking types" type="number" value={cap} onValue={(v) => { setSaved(false); setCap(v); }} placeholder="No limit" />
        <Button type="submit" busy={busy}>Save</Button>
      </div>
    </form>
  );
}

