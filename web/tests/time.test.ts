/**
 * BookingStudio ·
 * web/tests/time.test.ts
 *
 * Dates, times and zones in the browser: the calendar arithmetic and zone conversions the
 * booking page and the week view rely on.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { addDays, dateIn, duration, minutesToText, partsIn, startOfMonth, startOfWeek, textToMinutes, weekday } from '../src/time';

test('calendar arithmetic stays on whole dates', () => {
  assert.equal(addDays('2027-03-27', 2), '2027-03-29'); // across a clock change
  assert.equal(addDays('2026-12-31', 1), '2027-01-01');
  assert.equal(weekday('2026-11-30'), 1);
  assert.equal(weekday('2026-11-29'), 7);
  assert.equal(startOfWeek('2026-11-26', 1), '2026-11-23');
  assert.equal(startOfWeek('2026-11-26', 7), '2026-11-22');
  assert.equal(startOfMonth('2026-11-26'), '2026-11-01');
});

test('instants are read in the right zone', () => {
  const instant = '2027-03-26T16:00:00Z';
  assert.equal(dateIn(instant, 'Europe/London'), '2027-03-26');
  assert.equal(dateIn(instant, 'Australia/Perth'), '2027-03-27');
  assert.equal(partsIn(instant, 'Australia/Perth').time, '00:00');
  assert.equal(partsIn('2027-03-29T08:00:00Z', 'Europe/London').time, '09:00'); // summer time
});

test('times of day and lengths', () => {
  assert.equal(minutesToText(570), '09:30');
  assert.equal(textToMinutes('24:00'), 1440);
  assert.equal(textToMinutes('9:5'), null);
  assert.equal(textToMinutes('12:60'), null);
  assert.equal(duration(90), '1 h 30 min');
  assert.equal(duration(45), '45 min');
});
