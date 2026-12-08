/**
 * Timekeeper ·
 * web/src/pages/Customers.tsx
 *
 * Everyone who has booked, and one customer's details, notes and bookings.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Pages, ServerPages, Tabs, type Tab } from '@studioapps/ui';
import { useState } from 'preact/hooks';
import { api, type Customer } from '../api';
import { STATUS } from '../labels';
import { ask } from '../box';
import { sidesChanged } from '../sides';
import { Link, navigate, usePath } from '../router';
import { useIsOwner, useSession } from '../session';
import { dateIn, formatDay, formatTime, type Hours } from '../time';
import { Button, describe, EmptyState, Field, Loading, Notice, PageHeader, TextArea, useDebounced, useLoad, useSubmit } from '../ui';

export function Customers() {
  const [q, setQ] = useState('');
  const search = useDebounced(q);
  const { session } = useSession();
  const zone = session.user.time_zone;
  return (
    <>
      <PageHeader title="Customers" intro="Everyone who has booked. Customers never need an account." />
      <div class="toolbar">
        <input class="search" type="search" placeholder="Search by name, email or phone" value={q} onInput={(e) => setQ(e.currentTarget.value)} aria-label="Search customers" />
      </div>
      <ServerPages<Customer>
        of={search} row={42} problem={describe}
        load={(limit, offset) => api(`/customers?q=${encodeURIComponent(search)}&limit=${limit}&offset=${offset}`)}
        empty={(
          <EmptyState title={search ? 'No one matches' : 'No customers yet'}>
            <p>{search ? 'Try part of their name or email.' : 'They appear here when they book.'}</p>
          </EmptyState>
        )}
      >
        {(shown) => (
          <table class="table">
            <thead><tr><th>Name</th><th>Email</th><th>Bookings</th><th>Latest</th></tr></thead>
            <tbody>
              {shown.map((c) => (
                <tr key={c.id} class="is-link" onClick={() => navigate(`/customers/${c.id}`)}>
                  <td><Link href={`/customers/${c.id}`}><strong>{c.name}</strong></Link></td>
                  <td>{c.email}</td>
                  <td>{c.bookings}</td>
                  <td>{c.last_booking ? formatDay(dateIn(c.last_booking, zone), 'short') : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </ServerPages>
    </>
  );
}

export function CustomerDetail({ id }: { id: string }) {
  const [customer, reload] = useLoad(() => api<Customer>(`/customers/${id}`), [id]);
  if (customer.state !== 'ready') return <Loading result={customer}>{() => null}</Loading>;
  return <CustomerView c={customer.data} reload={reload} />;
}

function CustomerView({ c, reload }: { c: Customer; reload: () => void }) {
  const { session } = useSession();
  const owner = useIsOwner();
  const path = usePath();
  const zone = session.user.time_zone;
  const hours = session.organisation.time_format as Hours;
  const [name, setName] = useState(c.name);
  const [phone, setPhone] = useState(c.phone);
  const [notes, setNotes] = useState(c.notes);
  const [saved, setSaved] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api(`/customers/${c.id}`, 'PATCH', { name, phone, notes });
    setSaved(true);
    reload();
  });
  const forget = async () => {
    if (!(await ask(`Remove ${c.name}'s details for good?`, 'Remove them', 'Anything they have coming up is cancelled, without emailing them.'))) return;
    api(`/customers/${c.id}/forget`, 'POST').then(() => { reload(); sidesChanged(); navigate(base); }).catch((e: unknown) => setProblem(describe(e)));
  };
  const history = c.history ?? [];
  const base = `/customers/${c.id}`;
  const tabs: Tab[] = [
    [base, 'Bookings', () => (history.length === 0 ? <EmptyState title="No bookings" /> : (
      <Pages items={history} row={42}>
        {(shown) => (
          <table class="table">
            <thead><tr><th>When</th><th>What</th><th>With</th><th aria-label="Status" /></tr></thead>
            <tbody>
              {shown.map((b) => (
                <tr key={b.id}>
                  <td><Link href={`/bookings/${b.id}`}>{formatDay(dateIn(b.start_utc, zone), 'short')}, {formatTime(b.start_utc, zone, hours)}</Link></td>
                  <td>{b.title}</td>
                  <td>{b.user_name}</td>
                  <td>{b.status !== 'confirmed' && <span class={`badge badge--${b.status}`}>{STATUS[b.status]}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Pages>
    ))],
    [`${base}/details`, 'Details and notes', () => (
      <form class="card form-card" onSubmit={onSubmit}>
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="success">Saved.</Notice>}
        <div class="form-grid">
          <Field label="Name" value={name} onValue={setName} required />
          <Field label="Phone" value={phone} onValue={setPhone} />
        </div>
        <TextArea label="Notes, just for your team" value={notes} onValue={setNotes} rows={5} />
        <div class="actions"><Button type="submit" variant="primary" busy={busy}>Save</Button></div>
      </form>
    )],
    ...(owner && !c.email.endsWith('@invalid') ? [[`${base}/remove`, 'Remove', () => (
      <section class="card form-card">
        <h2>Remove their personal details</h2>
        <p class="muted">For when someone asks you to forget them. Their past bookings stay, without their name, email, phone or answers.</p>
        <div class="actions"><Button variant="danger" onClick={() => void forget()}>Remove details</Button></div>
      </section>
    )] satisfies Tab] : []),
  ];
  return (
    <>
      <div class="crumbs"><Link href="/customers">← Customers</Link></div>
      <PageHeader title={c.name} intro={[c.email, c.phone].filter(Boolean).join(' · ')}
                  actions={<Link href={`/bookings/new?customer=${c.id}`} class="btn btn--primary">New booking</Link>} />
      {problem && <Notice tone="error">{problem}</Notice>}
      <Tabs label="This customer" tabs={tabs} address={path} />
    </>
  );
}
