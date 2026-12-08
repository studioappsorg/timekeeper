/**
 * Timekeeper ·
 * web/src/pages/Help.tsx
 *
 * Short answers to the common questions, one click from anywhere.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { HUB, Link } from '../router';
import { PageHeader } from '../ui';

const QUESTIONS: Array<[string, preact.ComponentChildren]> = [
  ['How do customers book?', <>Send them your link (from Booking types). They choose a time, give their name and email, and they're booked. No account needed.</>],
  ['What times do customers see?', <>Your hours from <Link href="/availability">Availability</Link>, less anything already booked, your time off and events in calendars you've connected, less the booking type's notice and buffers. They see times in their own time zone.</>],
  ['Can two people book the same time?', <>No. Each booking is checked again the moment it's made; if someone has just taken the time, the customer is asked to choose another.</>],
  ['How do customers change or cancel?', <>Every email has their private link. The booking type decides whether they can, and how close to the time.</>],
  ['Why didn\'t an email arrive?', <>{HUB ? <>Email is set up in StudioHub.</> : <>Check <Link href="/settings/email">Settings, Email</Link> and send a test.</>} Anything that failed shows on the left, under What to do next. Timekeeper keeps trying for about a day.</>],
  ['How do I see bookings in Google or Outlook?', <>On <Link href="/availability/feed">Availability, See bookings in your calendar</Link>, copy the address and add it in your calendar app.</>],
  ['Someone is leaving. What happens to their bookings?', <>{HUB ? 'Take them out in StudioHub.' : 'Switch them off in Settings, Team.'} Their bookings stay; an owner can move their upcoming ones to someone else from each booking (press Move).</>],
  ['Where is my data?', <>In one file on your server, backed up daily by the installer. Download a copy any time from Settings, Backup.</>],
];

export function Help() {
  return (
    <>
      <PageHeader title="Help" intro="Quick answers. Click a question." />
      <div class="help">
        {QUESTIONS.map(([q, a]) => (
          <details class="card" key={q} name="help">
            <summary><strong>{q}</strong></summary>
            <p class="help-answer">{a}</p>
          </details>
        ))}
        <p class="muted small">Getting started again: <Link href="/welcome">the three first steps</Link>.</p>
      </div>
    </>
  );
}
