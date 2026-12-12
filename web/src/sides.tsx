/**
 * Bookings ·
 * web/src/sides.tsx
 *
 * The panels beside every screen. Left: what to do next, and who's coming. Right: how to do what
 * this screen is for, in a few short steps, with the exact words on the buttons.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import type { PanelContent } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Booking, type BookingType } from './api';
import { HUB, Link } from './router';
import { useIsOwner, useSession } from './session';
import { addDays, dateIn, formatDay, formatTime, type Hours } from './time';
import { count } from './ui';

// ---------------------------------------------------------------------------
// Left: what to do next

const changes = new EventTarget();
/** A booking or a setting changed: the left panel reads itself again. */
export function sidesChanged(): void {
  changes.dispatchEvent(new Event('change'));
}

interface Overview {
  pending: Booking[];
  coming: Booking[];
  types: number;
  email: boolean;
  unsent: number;
}

const DAY_MS = 86_400_000;

async function load(owner: boolean): Promise<Overview> {
  const start = encodeURIComponent(new Date().toISOString());
  const end = encodeURIComponent(new Date(Date.now() + 7 * DAY_MS).toISOString());
  const [pending, coming, types, email, unsent] = await Promise.all([
    api<{ data: Booking[] }>('/bookings/pending'),
    api<{ data: Booking[] }>(`/bookings?start=${start}&end=${end}&status=confirmed&places=true`),
    api<{ data: BookingType[] }>('/types'),
    owner && !HUB ? api<{ configured: boolean }>('/email') : { configured: true },
    owner ? api<{ data: unknown[] }>('/email/problems') : { data: [] },
  ]);
  return { pending: pending.data, coming: coming.data, types: types.data.length, email: email.configured, unsent: unsent.data.length };
}

export function useNextSteps(path: string): PanelContent {
  const owner = useIsOwner();
  const [overview, setOverview] = useState<Overview | null>(null);
  useEffect(() => {
    let current = true;
    const read = () => void load(owner).then((o) => current && setOverview(o)).catch(() => undefined);
    read();
    changes.addEventListener('change', read);
    return () => {
      current = false;
      changes.removeEventListener('change', read);
    };
  }, [path, owner]);
  return {
    title: 'What to do next',
    count: overview ? overview.pending.length + (overview.unsent ? 1 : 0) : 0,
    body: overview && <NextSteps overview={overview} />,
  };
}

function Next({ href, title, detail, now }: { href: string; title: string; detail: string; now?: boolean }) {
  return (
    <li class={`next${now ? ' next--now' : ''}`}>
      <Link href={href} class="next__link"><strong>{title}</strong><span>{detail}</span></Link>
    </li>
  );
}

function NextSteps({ overview: o }: { overview: Overview }) {
  const { session } = useSession();
  const owner = useIsOwner();
  const zone = session.user.time_zone;
  const hours = session.organisation.time_format as Hours;
  const today = dateIn(new Date(), zone);
  const dayOf = (b: Booking) => dateIn(b.start_utc, zone);
  const when = (b: Booking) => {
    const day = dayOf(b);
    const name = day === today ? 'Today' : day === addDays(today, 1) ? 'Tomorrow' : formatDay(day, 'short');
    return `${name}, ${formatTime(b.start_utc, zone, hours)}`;
  };
  const quiet = !o.pending.length && !o.unsent && o.email && o.types > 0;
  return (
    <>
      <ul class="next-list">
        {o.pending.slice(0, 3).map((b) => (
          <Next key={b.id} now href={`/bookings/${b.id}`} title={`Say yes or no to ${b.customer_name}`} detail={when(b)} />
        ))}
        {o.pending.length > 3 && <li class="muted small">And {o.pending.length - 3} more waiting.</li>}
        {o.unsent > 0 && <Next href="/settings/unsent" title={`${count(o.unsent, 'email')} not sent`} detail="See what went wrong" />}
        {!o.types && <Next href="/types/new" title="Say what people can book" detail="Then you get a link to share" />}
        {!o.email && <Next href="/settings/email" title="Set up email" detail="So customers get confirmations" />}
        {quiet && <li class="muted">Nothing waiting. You’re up to date.</li>}
      </ul>
      <h3 class="side-title">Coming up</h3>
      {o.coming.length ? (
        <ul class="coming">
          {upcoming(o.coming).slice(0, 5).map(({ b, people }) => (
            <li key={b.session_id ?? b.id}>
              {b.session_id
                ? <Link href={`/sessions/${b.session_id}`}>{b.title} · {count(people, 'person', 'people')}</Link>
                : <Link href={`/bookings/${b.id}`}>{b.customer_name}</Link>}
              <span>{when(b)}{owner && b.user_id !== session.user.id ? ` · ${b.user_name}` : ''}</span>
            </li>
          ))}
        </ul>
      ) : <p class="muted small">No one in the next week.</p>}
      <dl class="side-figures">
        <div><dt>Still to come today</dt><dd>{o.coming.filter((b) => dayOf(b) === today).length}</dd></div>
        <div><dt>In the next 7 days</dt><dd>{o.coming.length}</dd></div>
      </dl>
    </>
  );
}

// ---------------------------------------------------------------------------
// Right: how to

interface Help { steps?: string[]; good?: string[] }

/** Most specific first: the first that matches is used. */
const HELP: Array<[screen: RegExp, help: Help]> = [
  [/^\/bookings\/[^/]+\/notes/, { good: ['Only your team sees these. Customers never do.'] }],
  [/^\/bookings\/[^/]+\/history/, { good: ['Everything that has happened to this booking.'] }],
  [/^\/bookings\/(?!new)[^/]+/, {
    steps: ['To change the time, press Move.', 'To call it off, press Cancel booking.', 'To jot something down, choose Notes.'],
    good: ['The customer is emailed unless you untick it.'],
  }],
  [/^\/(bookings|$)/, {
    steps: ['Someone rang? Press New booking.', 'Click a booking to see it or move it.', 'Press ‹ or › to see other weeks.'],
    good: ['Customers can book themselves. Send them your link from Booking types.'],
  }],
  [/^\/availability\/dates/, {
    steps: ['Press Add a day.', 'Choose the date.', 'Say what hours you’ll work, if any.'],
    good: ['For a late start or a short day. It only changes that one day.'],
  }],
  [/^\/availability\/time-off/, {
    steps: ['Press Add time off.', 'Choose the first and last day.', 'Press Add.'],
    good: ['No one can book you then.', 'Bookings already made stay. Move them yourself.'],
  }],
  [/^\/availability\/limit/, { good: ['Once you reach it, that day shows as full.', 'Leave it empty for no limit.'] }],
  [/^\/availability\/calendars/, {
    steps: ['In Google or Outlook, find your calendar’s secret address.', 'Press Connect a calendar.', 'Paste the address.'],
    good: ['Then no one can book over your other appointments.', 'Bookings only reads the times.'],
  }],
  [/^\/availability\/feed/, {
    steps: ['Press Copy.', 'In your calendar app, choose to add a calendar from an address.', 'Paste it.'],
    good: ['Keep the address to yourself.'],
  }],
  [/^\/availability/, {
    steps: ['Tick the days you work.', 'Put in your start and finish times.', 'Press Save hours.'],
    good: ['Lunch break? Press Add a break.', 'Going on holiday? Choose Time off.'],
  }],
  [/^\/types/, {
    steps: ['Press New booking type.', 'Say what it is and how long it takes.', 'Press Copy and send people the link.'],
    good: ['Click one to change it.', 'Switch one off to stop new bookings for it.'],
  }],
  [/^\/customers\/[^/]+/, { good: ['Press New booking to book them in again.', 'Notes are only for your team.'] }],
  [/^\/customers/, {
    steps: ['Type part of a name to find someone.', 'Click them to see their bookings.'],
    good: ['People are added here when they book.'],
  }],
  [/^\/settings\/team/, {
    steps: ['Press Add someone.', 'Put in their name, email and a first password.', 'Tell them the password.'],
    good: ['Each person has their own hours and booking page.', 'Someone leaving? Press Switch off. Their bookings stay.'],
  }],
  [/^\/settings\/booking-page/, {
    steps: ['Press Copy beside your page.', 'Send it to customers, or put it on your website.'],
    good: ['To show it inside your website, paste the code below.'],
  }],
  [/^\/settings\/you/, { good: ['Customers see your name on your booking page.', 'Your hours are in your own time zone.'] }],
  [/^\/settings\/email/, {
    steps: ['Fill in the details from your email provider.', 'Press Save email settings.', 'Press Send test.'],
    good: ['You only do this once.', 'If someone looks after your email, they can help with this page.'],
  }],
  [/^\/settings\/unsent/, { good: ['Bookings keeps trying for about a day.'] }],
  [/^\/settings\/messages/, {
    steps: ['Find the email you want to change.', 'Press Edit and change the words.', 'Press Save.'],
    good: ['The standard words are fine for most people.'],
  }],
  [/^\/settings\/(integrations|security|backup|audit)/, { good: ['Most people never need this page.'] }],
  [/^\/settings/, {
    steps: ['Put in your business name.', 'Choose your colour and time zone.', 'Press Save.'],
    good: ['These show on your booking pages.'],
  }],
  [/^\/account/, { good: ['Customers see your name on your booking page.'] }],
  [/^\/welcome/, { good: ['Do these in order. It takes about two minutes.', 'You can change everything later.'] }],
  [/^\/help/, { good: ['Click a question to see its answer.'] }],
];

export function helpFor(path: string): PanelContent | undefined {
  const help = HELP.find(([screen]) => screen.test(path))?.[1];
  if (!help) return undefined;
  return {
    title: 'How to',
    body: (
      <div class="howto">
        {help.steps && <ol class="howto__steps">{help.steps.map((s) => <li key={s}>{s}</li>)}</ol>}
        {help.steps && help.good && <h3 class="side-title">Good to know</h3>}
        {help.good && <ul class="howto__good">{help.good.map((g) => <li key={g}>{g}</li>)}</ul>}
        {path !== '/help' && <p class="howto__more"><Link href="/help">More answers</Link></p>}
      </div>
    ),
  };
}

/** Appointments one by one; places in a group session as one line, with how many are coming. */
function upcoming(coming: Booking[]): Array<{ b: Booking; people: number }> {
  const out: Array<{ b: Booking; people: number }> = [];
  const seen = new Map<string, { b: Booking; people: number }>();
  for (const b of coming) {
    if (!b.session_id) { out.push({ b, people: 1 }); continue; }
    const had = seen.get(b.session_id);
    if (had) { had.people++; continue; }
    const line = { b, people: 1 };
    seen.set(b.session_id, line);
    out.push(line);
  }
  return out;
}
