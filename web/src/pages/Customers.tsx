/**
 * BookingStudio ·
 * web/src/pages/Customers.tsx
 *
 * Everyone who has booked, and one customer's details, notes and bookings.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type Customer } from '../api';
import { STATUS } from '../labels';
import { Link, navigate } from '../router';
import { useIsOwner, useSession } from '../session';
import { dateIn, formatDay, formatTime, type Hours } from '../time';
import { Button, describe, EmptyState, Field, Loading, Notice, PageHeader, TextArea, useDebounced, useLoad, useSubmit } from '../ui';

export function Customers() {
  const [q, setQ] = useState('');
  const search = useDebounced(q);
  const [list] = useLoad(() => api<{ data: Customer[]; more: boolean }>(`/customers?q=${encodeURIComponent(search)}`), [search]);
  const { session } = useSession();
  const zone = session.user.time_zone;
  return (
    <>
      <PageHeader title="Customers" intro="Everyone who has booked. Customers never need an account." />
      <div class="toolbar">
        <input class="search" type="search" placeholder="Search by name, email or phone" value={q} onInput={(e) => setQ(e.currentTarget.value)} aria-label="Search customers" />
      </div>
      <Loading result={list}>
        {() => list.state === 'ready' && (list.data.data.length === 0 ? (
          <EmptyState title={search ? 'No one matches' : 'No customers yet'}>
            <p>{search ? 'Try part of their name or email.' : 'They appear here when they book.'}</p>
          </EmptyState>
        ) : (
          <table class="table">
            <thead><tr><th>Name</th><th>Email</th><th>Bookings</th><th>Latest</th></tr></thead>
            <tbody>
              {list.data.data.map((c) => (
                <tr key={c.id} class="is-link" onClick={() => navigate(`/customers/${c.id}`)}>
                  <td><Link href={`/customers/${c.id}`}><strong>{c.name}</strong></Link></td>
                  <td>{c.email}</td>
                  <td>{c.bookings}</td>
                  <td>{c.last_booking ? formatDay(dateIn(c.last_booking, zone), 'short') : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ))}
      </Loading>
    </>
  );
}

export function CustomerDetail({ id }: { id: string }) {
  const [customer, reload] = useLoad(() => api<Customer>(`/customers/${id}`), [id]);
  return <Loading result={customer}>{() => customer.state === 'ready' && <CustomerView c={customer.data} reload={reload} />}</Loading>;
}

function CustomerView({ c, reload }: { c: Customer; reload: () => void }) {
  const { session } = useSession();
  const owner = useIsOwner();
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
  const forget = () => {
    if (!confirm(`Remove ${c.name}'s personal details for good? Upcoming bookings are cancelled without emailing them. This can't be undone.`)) return;
    api(`/customers/${c.id}/forget`, 'POST').then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <>
      <div class="crumbs"><Link href="/customers">← Customers</Link></div>
      <PageHeader title={c.name} intro={c.email} actions={<Link href="/bookings/new" class="btn">New booking</Link>} />
      {problem && <Notice tone="error">{problem}</Notice>}
      <div class="columns">
        <form class="card form-card" onSubmit={onSubmit}>
          <h2>Details</h2>
          {error && <Notice tone="error">{error}</Notice>}
          {saved && <Notice tone="success">Saved.</Notice>}
          <Field label="Name" value={name} onValue={setName} required />
          <Field label="Phone" value={phone} onValue={setPhone} />
          <TextArea label="Team notes" value={notes} onValue={setNotes} rows={4} hint="Customers never see these." />
          <div class="actions"><Button type="submit" busy={busy}>Save</Button></div>
        </form>
        <section class="card">
          <h2 class="card__title">Bookings</h2>
          <ul class="plain-list">
            {(c.history ?? []).map((b) => (
              <li key={b.id}>
                <span>
                  <Link href={`/bookings/${b.id}`}>{formatDay(dateIn(b.start_utc, zone), 'short')}, {formatTime(b.start_utc, zone, hours)}</Link>{' '}
                  <span class="muted">{b.title} · {b.user_name}</span>
                </span>
                {b.status !== 'confirmed' && <span class={`badge badge--${b.status}`}>{STATUS[b.status]}</span>}
              </li>
            ))}
          </ul>
        </section>
      </div>
      {owner && !c.email.endsWith('@invalid') && (
        <div class="danger-zone">
          <div><strong>Remove their personal details</strong><p class="muted small">For a privacy request. Their past bookings stay, without their name, email, phone or answers.</p></div>
          <Button variant="danger" onClick={forget}>Remove details</Button>
        </div>
      )}
    </>
  );
}
