/**
 * Bookings ·
 * web/src/pages/Availability.tsx
 *
 * When you can be booked: your weekly hours (and other schedules), dates with different hours,
 * and time off. Owners can switch to anyone on the team.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Pages, Tabs, type Tab } from '@studioapps/ui';
import { useState } from 'preact/hooks';
import { api, type Availability as AvailabilityData, type Block, type HoursPeriod, type Schedule, type TeamMember } from '../api';
import { ask, FormBox } from '../box';
import { CalendarSources, Feed } from '../calendars';
import { TimeInput } from '../pickers';
import { usePath } from '../router';
import { TimetableTab } from './Timetable';
import { useIsOwner, useSession } from '../session';
import { formatDay, minutesToText, textToMinutes, WEEKDAYS } from '../time';
import { Button, Checkbox, describe, Field, Loading, Notice, PageHeader, Select, useLoad, UserError, useSubmit } from '../ui';

export function Availability() {
  const { session } = useSession();
  const owner = useIsOwner();
  const path = usePath();
  const [userId, setUserId] = useState(session.user.id);
  const [team] = useLoad(() => (owner ? api<{ data: TeamMember[] }>('/users') : Promise.resolve({ data: [] })));
  const query = userId === session.user.id ? '' : `?user_id=${userId}`;
  const [data, reload] = useLoad(() => api<AvailabilityData>(`/availability${query}`), [query]);
  const people = team.state === 'ready' ? team.data.data.filter((m) => m.active) : [];
  const mine = userId === session.user.id;
  const header = (
    <PageHeader
      title="Availability"
      intro="When customers can book you."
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
  );
  if (data.state !== 'ready') return <>{header}<Loading result={data}>{() => null}</Loading></>;
  const section = { data: data.data, query, reload };
  const tabs: Tab[] = [
    ['/availability', 'Weekly hours', () => <Schedules {...section} />],
    ['/availability/timetable', 'Timetable', () => <TimetableTab />],
    ['/availability/time-off', 'Time off', () => <TimeOff {...section} />],
    ['/availability/dates', 'Different days', () => <Overrides {...section} />],
    ['/availability/limit', 'Daily limit', () => <DailyCap {...section} />],
    ['/availability/calendars', 'Your other calendars', () => <CalendarSources userId={userId} />],
    ...(mine ? [['/availability/feed', 'See bookings in your calendar', () => <Feed />] satisfies Tab] : []),
  ];
  return (
    <>
      {header}
      <Tabs key={userId} label="Availability" tabs={tabs} address={path} />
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
  const [box, setBox] = useState<'add' | 'rename' | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const schedule = data.schedules.find((s) => s.id === current) ?? data.schedules[0];
  const remove = async () => {
    if (!schedule || !(await ask(`Remove “${schedule.name}”?`, 'Remove it', 'Anything using these hours goes back to your usual ones.'))) return;
    api(`/availability/schedules/${schedule.id}${query}`, 'DELETE').then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <section class="card form-card">
      <div class="card__head">
        <h2>{data.schedules.length > 1 ? 'Hours' : 'Weekly hours'} <span class="muted small">({data.time_zone.replace(/_/g, ' ')} time)</span></h2>
        <div class="row-actions">
          {data.schedules.length > 1 && (
            <>
              <select value={schedule?.id} onChange={(e) => setCurrent(e.currentTarget.value)} aria-label="Which hours">
                {data.schedules.map((s) => <option key={s.id} value={s.id}>{s.name}{s.is_default ? ' (usual)' : ''}</option>)}
              </select>
              <Button onClick={() => setBox('rename')}>Change</Button>
              {schedule && !schedule.is_default && <Button variant="danger" onClick={() => void remove()}>Remove</Button>}
            </>
          )}
          <Button onClick={() => setBox('add')}>Add another set</Button>
        </div>
      </div>
      {problem && <Notice tone="error">{problem}</Notice>}
      {box && schedule && (
        <ScheduleBox schedule={schedule} query={query} add={box === 'add'} onClose={() => setBox(null)}
                     onSaved={(id) => { setBox(null); setCurrent(id); reload(); }} />
      )}
      {schedule && <WeekEditor key={schedule.id} schedule={schedule} query={query} onSaved={reload} />}
    </section>
  );
}

/** Another set of hours (for some booking types, or part of the year), or this one's name. */
function ScheduleBox({ schedule, query, add, onSaved, onClose }: {
  schedule: Schedule; query: string; add: boolean; onSaved: (id: string) => void; onClose: () => void;
}) {
  const [name, setName] = useState(add ? '' : schedule.name);
  const [usual, setUsual] = useState(!add && schedule.is_default);
  const { busy, error, onSubmit } = useSubmit(async () => {
    const body = { name, hours: schedule.hours, is_default: usual };
    const made = add
      ? await api<Schedule>(`/availability/schedules${query}`, 'POST', body)
      : await api<Schedule>(`/availability/schedules/${schedule.id}${query}`, 'PUT', body);
    onSaved(add ? made.id : schedule.id);
  });
  return (
    <FormBox title={add ? 'Another set of hours' : 'Change this set of hours'} action={add ? 'Add it' : 'Save'} busy={busy} error={error} onSubmit={onSubmit} onClose={onClose}
             intro={add ? 'Use them for some things people book, or for part of the year.' : undefined}>
      <Field label="Name" value={name} onValue={setName} placeholder="Summer hours" required />
      <Checkbox label="These are my usual hours" checked={usual} disabled={!add && schedule.is_default} onChecked={setUsual} />
    </FormBox>
  );
}

type Day = Array<{ start: string; end: string }>;

function toDays(hours: HoursPeriod[]): Day[] {
  return [1, 2, 3, 4, 5, 6, 7].map((weekday) =>
    hours.filter((h) => h.weekday === weekday).map((h) => ({ start: minutesToText(h.start), end: minutesToText(h.end) })));
}

/** Splits the longest stretch for an hour's break in its middle (12 to 1 if that's inside it). */
function withBreak(day: Day): Day {
  const spans = day.map((p) => ({ start: textToMinutes(p.start) ?? 0, end: p.end === '00:00' ? 1440 : textToMinutes(p.end) ?? 0 }));
  const i = spans.reduce((best, p, n) => (p.end - p.start > spans[best]!.end - spans[best]!.start ? n : best), 0);
  const { start, end } = spans[i]!;
  if (end - start < 120) return [...day, { start: day.at(-1)!.end, end: day.at(-1)!.end }];
  const at = start < 720 && end > 780 ? 720 : Math.round((start + end) / 2 / 30) * 30 - 30;
  return [...day.slice(0, i), { start: day[i]!.start, end: minutesToText(at) }, { start: minutesToText(at + 60), end: day[i]!.end }, ...day.slice(i + 1)];
}

function WeekEditor({ schedule, query, onSaved }: { schedule: Schedule; query: string; onSaved: () => void }) {
  const [days, setDays] = useState<Day[]>(toDays(schedule.hours));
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
      if (start === null || end === null || end <= start) throw new UserError(`Check the times on ${WEEKDAYS[index]}.`);
      hours.push({ weekday: index + 1, start, end });
    }));
    await api(`/availability/schedules/${schedule.id}${query}`, 'PUT', { name: schedule.name, hours, is_default: schedule.is_default });
    setSaved(true);
    onSaved();
  });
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
                  setDay(index, withBreak(day));
                }}>+ Add a break</button>
              )}
            </div>
            {day.length > 0 && index < 4 && (
              <button type="button" class="link-button small week__copy" title="Use these hours for the rest of the weekdays" onClick={() => {
                setSaved(false);
                setDays(days.map((d, i) => (i > index && i < 5 ? day.map((x) => ({ ...x })) : d)));
              }}>Copy down</button>
            )}
          </div>
        ))}
      </div>
      <div class="actions"><Button type="submit" variant="primary" busy={busy}>Save hours</Button></div>
    </form>
  );
}

// ---------------------------------------------------------------------------
// Dates with different hours

function Overrides({ data, query, reload }: Section) {
  const [adding, setAdding] = useState(false);
  const grouped = new Map<string, typeof data.overrides>();
  for (const o of data.overrides) grouped.set(o.day, [...(grouped.get(o.day) ?? []), o]);
  const remove = (date: string) => api(`/availability/overrides/${date}${query}`, 'DELETE').then(reload);
  return (
    <section class="card form-card">
      <div class="card__head">
        <h2>Days with different hours</h2>
        <Button variant="primary" onClick={() => setAdding(true)}>Add a day</Button>
      </div>
      {adding && <OverrideBox query={query} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); reload(); }} />}
      {grouped.size === 0 ? <p class="muted">None. Every week follows your weekly hours.</p> : (
        <Pages items={[...grouped.entries()]} row={54} head={0}>
          {(shown) => (
            <ul class="plain-list">
              {shown.map(([date, rows]) => (
                <li key={date}>
                  <span>
                    <strong>{formatDay(date)}</strong>{' '}
                    <span class="muted">
                      {rows[0]!.start === null ? 'Not working' : rows.map((r) => `${minutesToText(r.start!)}–${minutesToText(r.end!)}`).join(', ')}
                      {rows[0]!.note && ` · ${rows[0]!.note}`}
                    </span>
                  </span>
                  <span class="row-actions"><Button onClick={() => void remove(date)}>Remove</Button></span>
                </li>
              ))}
            </ul>
          )}
        </Pages>
      )}
    </section>
  );
}

function OverrideBox({ query, onSaved, onClose }: { query: string; onSaved: () => void; onClose: () => void }) {
  const [day, setDay] = useState('');
  const [closed, setClosed] = useState(false);
  const [start, setStart] = useState('10:00');
  const [end, setEnd] = useState('14:00');
  const [note, setNote] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    const periods = closed ? [] : [[textToMinutes(start), textToMinutes(end)]];
    await api(`/availability/overrides/${day}${query}`, 'PUT', { day, periods, note });
    onSaved();
  });
  return (
    <FormBox title="A day with different hours" action="Add" busy={busy} error={error} onSubmit={onSubmit} onClose={onClose}>
      <Field label="Date" type={'date' as 'text'} value={day} onValue={setDay} required />
      <Checkbox label="Not working that day" checked={closed} onChecked={setClosed} />
      {!closed && (
        <span class="week__period">
          <TimeInput label="From" value={start} onValue={setStart} />
          <span class="muted">to</span>
          <TimeInput label="Until" value={end} onValue={setEnd} />
        </span>
      )}
      <Field label="Why (just for you)" value={note} onValue={setNote} placeholder="School sports day" />
    </FormBox>
  );
}

// ---------------------------------------------------------------------------
// Time off

const KINDS: Array<[Block['kind'], string]> = [['leave', 'Holiday or leave'], ['holiday', 'Public holiday'], ['block', 'Busy']];

function TimeOff({ data, query, reload }: Section) {
  const [adding, setAdding] = useState(false);
  const [clashes, setClashes] = useState<Block['clashes']>([]);
  const remove = (id: string) => api(`/availability/blocks/${id}${query}`, 'DELETE').then(reload);
  return (
    <section class="card form-card">
      <div class="card__head">
        <h2>Time off</h2>
        <Button variant="primary" onClick={() => setAdding(true)}>Add time off</Button>
      </div>
      {adding && (
        <TimeOffBox query={query} onClose={() => setAdding(false)}
                    onSaved={(made) => { setAdding(false); setClashes(made.clashes ?? []); reload(); }} />
      )}
      {clashes && clashes.length > 0 && (
        <Notice tone="error">
          {clashes.length === 1 ? 'One booking falls' : `${clashes.length} bookings fall`} in that time and still stand. Move or cancel{' '}
          {clashes.length === 1 ? 'it' : 'them'} from Bookings.
        </Notice>
      )}
      {data.blocks.length > 0 ? (
        <Pages items={data.blocks} row={54} head={0}>
          {(shown) => (
            <ul class="plain-list">
              {shown.map((b) => (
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
                  <span class="row-actions"><Button onClick={() => void remove(b.id)}>Remove</Button></span>
                </li>
              ))}
            </ul>
          )}
        </Pages>
      ) : (
        <p class="muted">None coming up.</p>
      )}
    </section>
  );
}

function TimeOffBox({ query, onSaved, onClose }: { query: string; onSaved: (made: Block) => void; onClose: () => void }) {
  const [kind, setKind] = useState<Block['kind']>('leave');
  const [allDay, setAllDay] = useState(true);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [startTime, setStartTime] = useState('12:00');
  const [endTime, setEndTime] = useState('13:00');
  const [reason, setReason] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    onSaved(await api<Block>(`/availability/blocks${query}`, 'POST', {
      kind, all_day: allDay, start_date: startDate, end_date: (allDay && endDate) || null,
      start_time: allDay ? null : startTime, end_time: allDay ? null : endTime, reason,
    }));
  });
  const choices = allDay ? KINDS : KINDS.filter(([k]) => k !== 'holiday');
  return (
    <FormBox title="Time off" intro="No one can book you then." action="Add" busy={busy} error={error} onSubmit={onSubmit} onClose={onClose}>
      <Checkbox label="All day" checked={allDay} onChecked={(on) => { setAllDay(on); setKind(on ? 'leave' : 'block'); }} />
      <div class="form-grid">
        <Field label={allDay ? 'First day' : 'Date'} type={'date' as 'text'} value={startDate} onValue={setStartDate} required />
        {allDay ? (
          <Field label="Last day" type={'date' as 'text'} value={endDate} onValue={setEndDate} hint="Leave empty for one day." />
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
        <Select label="What" value={kind} onValue={(v) => setKind(v as Block['kind'])} options={choices} />
        <Field label="Reason (just for the team)" value={reason} onValue={setReason} />
      </div>
    </FormBox>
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

