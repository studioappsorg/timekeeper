/**
 * Bookings ·
 * web/src/pages/Timetable.tsx
 *
 * The timetable: the weekly pattern group sessions are made from, as a week of columns. Adding
 * a class can put it on several days at once. Changing one asks what to do with sessions
 * already made; booked ones are never changed behind people's backs, only listed to check.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type BookingType, type Room, type TeamMember, type Timetable as Data, type TimetableEntry } from '../api';
import { FormBox } from '../box';
import { TimeInput } from '../pickers';
import { Link } from '../router';
import { useIsOwner, useSession } from '../session';
import { sidesChanged } from '../sides';
import { dateIn, duration, formatDay, minutesToText, textToMinutes, WEEKDAYS } from '../time';
import { Button, describe, EmptyState, Field, Loading, Notice, Select, useLoad, UserError, useSubmit } from '../ui';

interface Checked { id: string; title: string; start_utc: string; booked: number }

export function TimetableTab() {
  const owner = useIsOwner();
  const { session } = useSession();
  const [data, reload] = useLoad(() => api<Data>('/timetable'));
  const [types] = useLoad(() => api<{ data: BookingType[] }>('/types?everyone=true'));
  const [editing, setEditing] = useState<TimetableEntry | 'new' | null>(null);
  const [checks, setChecks] = useState<Checked[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [ended, setEnded] = useState(false);
  const groups = types.state === 'ready' ? types.data.data.filter((t) => t.kind === 'group' && t.active) : [];
  const zone = data.state === 'ready' ? data.data.time_zone : session.organisation.time_zone;
  const done = (result: { to_check?: Checked[] }) => {
    setEditing(null);
    setChecks(result.to_check ?? []);
    reload();
    sidesChanged();
  };
  const retry = (id: string, day: string) => {
    setProblem(null);
    api(`/timetable/${id}/retry/${day}`, 'POST').then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <section class="card timetable">
      <div class="card__head">
        <p class="muted">Each week's group sessions, made {groups.length ? 'ahead as far as each group can be booked' : 'from your groups'}. Times are in {zone.replace(/_/g, ' ')}.</p>
        <span class="row-actions">
          <Button onClick={() => setEnded(!ended)}>{ended ? 'Hide finished' : 'Show finished'}</Button>
          {owner && groups.length > 0 && <Button variant="primary" onClick={() => setEditing('new')}>Add to the timetable</Button>}
        </span>
      </div>
      {problem && <Notice tone="error">{problem}</Notice>}
      {checks.length > 0 && (
        <Notice>
          {checks.length === 1 ? 'One session already had people booked, so it stays as it was:' : `${checks.length} sessions already had people booked, so they stay as they were:`}{' '}
          {checks.map((c, i) => (
            <span key={c.id}>{i > 0 && ', '}<Link href={`/sessions/${c.id}`}>{formatDay(dateIn(c.start_utc, zone), 'short')}</Link></span>
          ))}. Open one to move it, or leave it.
        </Notice>
      )}
      <Loading result={data}>
        {() => data.state === 'ready' && (
          <>
            {data.data.skipped.length > 0 && (
              <Notice tone="error">
                Couldn't make:{' '}
                {data.data.skipped.map((k, i) => (
                  <span key={`${k.timetable_id}${k.occurs_on}`}>
                    {i > 0 && '; '}{k.title}, {formatDay(k.occurs_on, 'short')} ({k.reason.toLowerCase()})
                    {owner && <> <button type="button" class="link-button" onClick={() => retry(k.timetable_id, k.occurs_on)}>Try again</button></>}
                  </span>
                ))}
              </Notice>
            )}
            {groups.length === 0 && data.data.entries.length === 0 ? (
              <EmptyState title="No groups yet">
                <p>The timetable is for classes, workshops and tours. First <Link href="/types/new">make a booking type</Link> that's a place in a group.</p>
              </EmptyState>
            ) : (
              <Week entries={data.data.entries.filter((e) => ended || e.running)} owner={owner} onOpen={setEditing} />
            )}
          </>
        )}
      </Loading>
      {editing && (
        <EntryBox entry={editing === 'new' ? null : editing} groups={groups} onClose={() => setEditing(null)} onDone={done} />
      )}
    </section>
  );
}

function Week({ entries, owner, onOpen }: { entries: TimetableEntry[]; owner: boolean; onOpen: (e: TimetableEntry) => void }) {
  if (entries.length === 0) return <EmptyState title="Nothing on the timetable"><p>Add a group, on the days it runs.</p></EmptyState>;
  return (
    <div class="timetable__week">
      {WEEKDAYS.map((name, i) => (
        <div key={name} class="timetable__day">
          <h3>{name.slice(0, 3)}</h3>
          {entries.filter((e) => e.weekday === i + 1).map((e) => (
            <button type="button" key={e.id} class={`timetable__entry${e.running ? '' : ' is-off'}`} style={{ '--type-colour': e.colour }}
                    disabled={!owner} onClick={() => onOpen(e)}>
              <strong>{minutesToText(e.start_min)} {e.title}</strong>
              <span>{e.user_name}</span>
              <span class="muted">{[e.room_name, `${e.places} places`].filter(Boolean).join(' · ')}</span>
              {e.ends_on && <span class="muted">{e.running ? 'until' : 'ended'} {formatDay(e.ends_on, 'short')}</span>}
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

function EntryBox({ entry, groups, onClose, onDone }: {
  entry: TimetableEntry | null; groups: BookingType[]; onClose: () => void; onDone: (r: { to_check?: Checked[] }) => void;
}) {
  const { session } = useSession();
  const today = dateIn(new Date(), session.organisation.time_zone);
  const [typeId, setTypeId] = useState(entry?.type_id ?? groups[0]?.id ?? '');
  const kind = groups.find((g) => g.id === typeId);
  const [userId, setUserId] = useState(entry?.user_id ?? kind?.user_id ?? session.user.id);
  const [days, setDays] = useState<number[]>(entry ? [entry.weekday] : []);
  const [time, setTime] = useState(entry ? minutesToText(entry.start_min) : '06:00');
  const [roomId, setRoomId] = useState(entry?.room_id ?? '');
  const [capacity, setCapacity] = useState(entry?.capacity ? String(entry.capacity) : '');
  const [startsOn, setStartsOn] = useState(entry?.starts_on ?? today);
  const [endsOn, setEndsOn] = useState(entry?.ends_on ?? '');
  const [apply, setApply] = useState<'future' | 'new'>('future');
  const [stopping, setStopping] = useState(false);
  const [team] = useLoad(() => api<{ data: TeamMember[] }>('/users'));
  const [rooms] = useLoad(() => api<{ data: Room[] }>('/rooms'));
  const people = team.state === 'ready' ? team.data.data.filter((m) => m.active || m.id === entry?.user_id) : [];
  const roomList = rooms.state === 'ready' ? rooms.data.data.filter((r) => r.active || r.id === entry?.room_id) : [];
  const { busy, error, onSubmit } = useSubmit(async () => {
    if (stopping) {
      onDone(await api(`/timetable/${entry!.id}/end`, 'POST', { last_day: endsOn || null }));
      return;
    }
    const start = textToMinutes(time);
    if (start === null) throw new UserError('Give the time it starts, like 06:00.');
    if (days.length === 0) throw new UserError('Choose the days it runs.');
    const body = {
      type_id: typeId, user_id: userId, weekdays: days, start_min: start, room_id: roomId || null,
      capacity: capacity ? Number(capacity) : null, starts_on: startsOn, ends_on: endsOn || null,
    };
    onDone(entry ? await api(`/timetable/${entry.id}`, 'PUT', { ...body, apply }) : await api('/timetable', 'POST', body));
  });
  if (stopping && entry) {
    return (
      <FormBox title={`Stop ${entry.title} on ${WEEKDAYS[entry.weekday - 1]}s?`} action={endsOn ? 'Stop it then' : 'Remove it'}
               busy={busy} error={error} onSubmit={onSubmit} onClose={() => setStopping(false)} close="Go back"
               intro="Sessions after that which nobody has booked are removed. Booked ones stay, and you'll see which.">
        <Field label="Last day it runs" type="date" value={endsOn} onValue={setEndsOn} hint="Leave empty to remove it from the timetable altogether." />
      </FormBox>
    );
  }
  return (
    <FormBox title={entry ? `${entry.title}, ${WEEKDAYS[entry.weekday - 1]}s` : 'Add to the timetable'} action={entry ? 'Save' : 'Add it'}
             busy={busy} error={error} onSubmit={onSubmit} onClose={onClose}
             extra={entry ? <Button variant="danger" onClick={() => { setEndsOn(''); setStopping(true); }}>Stop or remove</Button> : undefined}>
      <div class="form-grid">
        <Select label="Group" value={typeId} onValue={(v) => { setTypeId(v); const g = groups.find((x) => x.id === v); if (g && !entry) setUserId(g.user_id); }}
                options={groups.map((g) => [g.id, `${g.name} (${duration(g.duration)})`])} />
        <label class="field"><span>Starts at</span><TimeInput label="Starts at" value={time} onValue={setTime} /></label>
      </div>
      <div class="field">
        <span>{entry ? 'Day' : 'Days'}</span>
        <div class="chips">
          {WEEKDAYS.map((name, i) => (
            <label key={name} class={`chip${days.includes(i + 1) ? ' is-active' : ''}`}>
              <input type={entry ? 'radio' : 'checkbox'} name="weekday" checked={days.includes(i + 1)}
                     onChange={(e) => setDays(entry ? [i + 1] : e.currentTarget.checked ? [...days, i + 1] : days.filter((d) => d !== i + 1))} />
              {name.slice(0, 3)}
            </label>
          ))}
        </div>
      </div>
      <div class="form-grid">
        <Select label="Run by" value={userId} onValue={setUserId} options={people.map((m) => [m.id, m.name])} />
        {roomList.length > 0 && (
          <Select label="Room" value={roomId} onValue={setRoomId}
                  options={[['', 'No room'], ...roomList.map((r): [string, string] => [r.id, `${r.name} (holds ${r.capacity})`])]} />
        )}
        <Field label="Places" type="number" value={capacity} onValue={setCapacity} placeholder={kind ? `${kind.capacity} (the group's)` : ''} />
        <Field label="From" type="date" value={startsOn} onValue={setStartsOn} required />
        <Field label="Until" type="date" value={endsOn} onValue={setEndsOn} hint="Leave empty to keep going." />
      </div>
      {entry && (
        <Select label="Sessions already made" value={apply} onValue={(v) => setApply(v as 'future' | 'new')}
                options={[['future', 'Change them too (booked ones stay as they are)'], ['new', 'Leave them; change only new ones']]} />
      )}
    </FormBox>
  );
}

export function CoverNote({ needs }: { needs: boolean }) {
  return needs ? <span class="badge badge--cancelled">Needs cover</span> : null;
}

