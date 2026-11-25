/**
 * BookingStudio ·
 * web/src/calendars.tsx
 *
 * On the Availability screen: calendars whose events block booking times, and your private feed
 * address for seeing your bookings in Google, Outlook or Apple Calendar.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api } from './api';
import { useSession } from './session';
import { Button, CopyText, describe, Field, formatDate, Loading, Notice, Select, useLoad, useSubmit } from './ui';

interface Source {
  id: string;
  name: string;
  kind: 'ics' | 'caldav';
  url: string;
  username: string;
  last_synced_at: string | null;
  last_error: string;
  events: number;
  active: boolean;
}

export function CalendarSources({ userId }: { userId: string }) {
  const { session } = useSession();
  const mine = userId === session.user.id;
  const query = mine ? '' : `?user_id=${userId}`;
  const [sources, reload] = useLoad(() => api<{ data: Source[] }>(`/calendars${query}`), [query]);
  const [adding, setAdding] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const act = (p: Promise<unknown>) => { setProblem(null); p.then(reload).catch((e: unknown) => setProblem(describe(e))); };
  return (
    <>
      <section class="card form-card">
        <h2>Calendars that block times</h2>
        <p class="muted">
          Connect your own calendar so customers can't book over your other appointments. Only the times are read, never what
          they're about. Google and Outlook: use the calendar's <em>secret address in iCal format</em>. Apple iCloud, Fastmail,
          Nextcloud and others: CalDAV with an app password.
        </p>
        {problem && <Notice tone="error">{problem}</Notice>}
        <Loading result={sources}>
          {() => sources.state === 'ready' && sources.data.data.length > 0 && (
            <ul class="plain-list">
              {sources.data.data.map((s) => (
                <li key={s.id}>
                  <span>
                    <strong>{s.name}</strong> <span class="muted small">{s.kind === 'caldav' ? 'CalDAV' : 'iCal address'}</span>
                    <div class={`small ${s.last_error ? 'field__error' : 'muted'}`}>
                      {s.last_error || `${s.events} busy time${s.events === 1 ? '' : 's'} · read ${s.last_synced_at ? formatDate(s.last_synced_at) : 'not yet'}`}
                    </div>
                  </span>
                  <span class="row-actions">
                    <Button onClick={() => act(api(`/calendars/${s.id}/refresh`, 'POST'))}>Read now</Button>
                    <Button variant="danger" onClick={() => act(api(`/calendars/${s.id}`, 'DELETE'))}>Disconnect</Button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Loading>
        {adding ? <AddSource query={query} onDone={() => { setAdding(false); reload(); }} onBack={() => setAdding(false)} />
          : <div class="actions"><Button onClick={() => setAdding(true)}>Connect a calendar</Button></div>}
      </section>
      {mine && <Feed />}
    </>
  );
}

function AddSource({ query, onDone, onBack }: { query: string; onDone: () => void; onBack: () => void }) {
  const [kind, setKind] = useState<'ics' | 'caldav'>('ics');
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api(`/calendars${query}`, 'POST', { kind, name, url, username, password });
    onDone();
  });
  return (
    <form class="inset" onSubmit={onSubmit}>
      {error && <Notice tone="error">{error}</Notice>}
      <div class="form-grid">
        <Select label="Kind" value={kind} onValue={(v) => setKind(v as 'ics' | 'caldav')}
                options={[['ics', 'iCal address (Google, Outlook, any .ics link)'], ['caldav', 'CalDAV (iCloud, Fastmail, Nextcloud…)']]} />
        <Field label="Name" value={name} onValue={setName} placeholder="My Google calendar" required />
      </div>
      <Field label={kind === 'ics' ? 'iCal address' : 'CalDAV calendar address'} value={url} onValue={setUrl} placeholder="https://…" required />
      {kind === 'caldav' && (
        <div class="form-grid">
          <Field label="Username" value={username} onValue={setUsername} required />
          <Field label="Password" type="password" value={password} onValue={setPassword} hint="An app-specific password is best." required />
        </div>
      )}
      <div class="actions">
        <Button type="submit" variant="primary" busy={busy}>Connect</Button>
        <Button onClick={onBack}>Cancel</Button>
      </div>
    </form>
  );
}

function Feed() {
  const [feed, reload] = useLoad(() => api<{ url: string }>('/calendars/feed'));
  const reset = () => {
    if (!confirm('Make a new address? Calendars subscribed to the old one stop updating.')) return;
    void api('/calendars/feed/reset', 'POST').then(reload);
  };
  return (
    <section class="card form-card">
      <h2>See your bookings in your calendar</h2>
      <p class="muted">
        Subscribe to this address in Google Calendar (<em>Other calendars → From URL</em>), Outlook (<em>Add calendar →
        Subscribe from web</em>) or Apple Calendar (<em>File → New Calendar Subscription</em>). It's private: anyone with it can
        see your bookings, including customers' names.
      </p>
      <Loading result={feed}>{() => feed.state === 'ready' && <CopyText text={feed.data.url} />}</Loading>
      <div class="actions"><Button onClick={reset}>Make a new address</Button></div>
    </section>
  );
}
