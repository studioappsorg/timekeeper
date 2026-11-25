/**
 * BookingStudio ·
 * web/src/pages/Help.tsx
 *
 * Short answers to the common questions, one click from anywhere.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Link } from '../router';
import { PageHeader } from '../ui';

const QUESTIONS: Array<[string, preact.ComponentChildren]> = [
  ['How do customers book?', <>Send them your link (Settings → Booking page, or each booking type's own link). They choose a time, give their name and email, and they're booked. No account needed.</>],
  ['What times do customers see?', <>Your hours from <Link href="/availability">Availability</Link>, less anything already booked, your time off and events in calendars you've connected, less the booking type's notice and buffers. They see times in their own time zone.</>],
  ['Can two people book the same time?', <>No. Each booking is checked again the moment it's made; if someone has just taken the time, the customer is asked to choose another.</>],
  ['How do customers change or cancel?', <>Every email has their private link. The booking type decides whether they can, and how close to the time.</>],
  ['Why didn\'t an email arrive?', <>Check <Link href="/settings/email">Settings → Email</Link>: send a test message, and look at "Not sent yet" below it. Emails that fail are retried for about a day.</>],
  ['How do I see bookings in Google or Outlook?', <>On <Link href="/availability">Availability</Link>, copy "See your bookings in your calendar" and subscribe to it from your calendar app.</>],
  ['Someone is leaving. What happens to their bookings?', <>Switch them off in Settings → Team. Their bookings stay; an owner can move their upcoming ones to someone else from each booking (Move → With).</>],
  ['Where is my data?', <>In one file on your server, backed up daily by the installer. Download a copy any time from Settings → Backup.</>],
];

export function Help() {
  return (
    <>
      <PageHeader title="Help" intro="Quick answers. The full guide is in docs/user-guide.md." />
      <div class="settings">
        {QUESTIONS.map(([q, a]) => (
          <details class="card" key={q}>
            <summary><strong>{q}</strong></summary>
            <p class="help-answer">{a}</p>
          </details>
        ))}
        <p class="muted small">Getting started again: <Link href="/welcome">the three first steps</Link>.</p>
      </div>
    </>
  );
}
