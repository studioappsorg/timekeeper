/**
 * BookingStudio ·
 * web/src/pickers.tsx
 *
 * Inputs shared by several screens: time zones, times of day, dates.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useMemo } from 'preact/hooks';
import { zones } from './time';

export function ZonePicker({ label, value, onValue, hint }: {
  label: string; value: string; onValue: (zone: string) => void; hint?: string;
}) {
  const list = useMemo(() => {
    const all = zones();
    return all.includes(value) ? all : [value, ...all];
  }, [value]);
  const id = `zone-${label.toLowerCase().replace(/\W+/g, '-')}`;
  return (
    <label class="field" for={id}>
      <span>{label}</span>
      <select id={id} value={value} onChange={(e) => onValue(e.currentTarget.value)}>
        {list.map((zone) => (
          <option key={zone} value={zone}>
            {zone.replace(/_/g, ' ')}
          </option>
        ))}
      </select>
      {hint && <small class="muted">{hint}</small>}
    </label>
  );
}

/** A time of day ("09:30"), in steps of `step` minutes. */
export function TimeInput({ value, onValue, label, step = 15 }: {
  value: string; onValue: (time: string) => void; label: string; step?: number;
}) {
  return (
    <input
      class="time-input"
      type="time"
      aria-label={label}
      value={value}
      step={step * 60}
      onInput={(e) => onValue(e.currentTarget.value)}
    />
  );
}
