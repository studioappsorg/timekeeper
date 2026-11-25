/**
 * BookingStudio ·
 * web/src/labels.ts
 *
 * Words for the app's codes, in one place.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import type { BookingStatus, LocationKind, QuestionKind } from './api';

export const LOCATION: Record<LocationKind, string> = {
  in_person: 'In person',
  phone: 'Phone call',
  jitsi: 'Video call (Jitsi)',
  url: 'Video call (your link)',
  ask: 'Customer says where',
};

export const QUESTION: Record<QuestionKind, string> = {
  text: 'Short answer',
  long_text: 'Long answer',
  choice: 'Choice',
  checkbox: 'Tick box',
  phone: 'Phone number',
  date: 'Date',
  time: 'Time',
};

export const STATUS: Record<BookingStatus, string> = {
  pending: 'Waiting for approval',
  confirmed: 'Confirmed',
  cancelled: 'Cancelled',
  declined: 'Declined',
  no_show: 'No-show',
};

export function notice(minutes: number): string {
  if (minutes === 0) return 'none';
  if (minutes % 1440 === 0) return `${minutes / 1440} day${minutes === 1440 ? '' : 's'}`;
  if (minutes % 60 === 0) return `${minutes / 60} hour${minutes === 60 ? '' : 's'}`;
  return `${minutes} minutes`;
}

/** Choices for notice-style settings, in minutes. */
export const NOTICE_CHOICES: Array<[number, string]> = [
  [0, 'No notice'], [30, '30 minutes'], [60, '1 hour'], [120, '2 hours'], [240, '4 hours'], [720, '12 hours'],
  [1440, '1 day'], [2880, '2 days'], [4320, '3 days'], [10080, '1 week'],
];
