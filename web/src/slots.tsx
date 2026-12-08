/**
 * Timekeeper ·
 * web/src/slots.tsx
 *
 * Choosing a time for a booking: a day, then one of its free times, or any time at all.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import type { Slots } from './api';
import { addDays, dateIn, formatDay, formatTime, partsIn, type Hours } from './time';
import { Checkbox, Field, Loading, useLoad, UserError } from './ui';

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

export interface Chosen {
  /** A free time, as the server gave it. */
  slot: string | null;
  /** Any time at all, even outside the published hours. */
  force: boolean;
  date: string;
  time: string;
}

/** The instant chosen, for the server. */
export function startOf({ slot, force, date, time }: Chosen, zone: string): string {
  if (force && date && time) {
    const [h, m] = time.split(':').map(Number);
    return new Date(zoneMidnight(date, zone).getTime() + ((h ?? 0) * 60 + (m ?? 0)) * 60000).toISOString();
  }
  if (force || !slot) throw new UserError('Choose a time.');
  return slot;
}

/** `of` names whose times these are: a new one starts choosing again. */
export function TimePicker({ of, load, zone, hours, start, chosen, onChoose }: {
  of: string;
  load: (from: string, days: number) => Promise<Slots>;
  zone: string;
  hours: Hours;
  /** The first date to show. */
  start: string;
  chosen: Chosen;
  onChoose: (chosen: Chosen) => void;
}) {
  const [from, setFrom] = useState(start);
  const [day, setDay] = useState<string | null>(null);
  const [slots] = useLoad(() => load(from, 7), [of, from]);
  const today = dateIn(new Date(), zone);
  const days = Array.from({ length: 7 }, (_, i) => addDays(from, i));
  const free = slots.state === 'ready' ? slots.data.days : {};
  const open = day && free[day]?.length ? day : days.find((d) => free[d]?.length) ?? null;
  return (
    <>
      {!chosen.force ? (
        <div class="times">
          <div class="times__days">
            <button type="button" class="icon-button" aria-label="Earlier days" disabled={from <= today} onClick={() => setFrom(addDays(from, -7))}>‹</button>
            {days.map((d) => (
              <button key={d} type="button" class={`times__day${d === open ? ' is-active' : ''}`} aria-pressed={d === open} disabled={!free[d]?.length} onClick={() => setDay(d)}>
                {formatDay(d, 'short')}
              </button>
            ))}
            <button type="button" class="icon-button" aria-label="Later days" onClick={() => setFrom(addDays(from, 7))}>›</button>
          </div>
          <Loading result={slots}>
            {() => (open ? (
              <div class="chips">
                {free[open]!.map((iso) => (
                  <button type="button" key={iso} class={`chip${iso === chosen.slot ? ' is-active' : ''}`} aria-pressed={iso === chosen.slot}
                          onClick={() => onChoose({ ...chosen, slot: iso })}>
                    {formatTime(iso, zone, hours)}
                  </button>
                ))}
              </div>
            ) : <p class="muted">Nothing free these days. Press › to look later.</p>)}
          </Loading>
        </div>
      ) : (
        <div class="form-grid">
          <Field label="Date" type={'date' as 'text'} value={chosen.date} onValue={(date) => onChoose({ ...chosen, date })} required />
          <Field label={`Time (${zone.replace(/_/g, ' ')})`} type={'time' as 'text'} value={chosen.time} onValue={(time) => onChoose({ ...chosen, time })} required />
        </div>
      )}
      <Checkbox label="Choose any time, even outside your hours" checked={chosen.force} onChecked={(force) => onChoose({ ...chosen, force })} />
      {!chosen.force && chosen.slot && (
        <p class="times__chosen">{formatDay(dateIn(chosen.slot, zone))}, {formatTime(chosen.slot, zone, hours)}</p>
      )}
    </>
  );
}
