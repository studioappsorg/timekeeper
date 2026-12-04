/**
 * Timekeeper ·
 * web/src/settings/Team.tsx
 *
 * The team: everyone who can sign in and be booked. The owner adds people, changes roles and
 * switches people off when they leave (their bookings stay with the organisation).
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type TeamMember } from '../api';
import { ZonePicker } from '../pickers';
import { HUB } from '../router';
import { useIsOwner, useSession } from '../session';
import { Button, describe, Field, Loading, Notice, Select, useLoad, useSubmit } from '../ui';

export function TeamTab() {
  // Behind StudioHub, people and their roles are managed there.
  const owner = useIsOwner() && !HUB;
  const { session } = useSession();
  const [team, reload] = useLoad(() => api<{ data: TeamMember[] }>('/users'));
  const [problem, setProblem] = useState<string | null>(null);
  const change = (id: string, patch: Record<string, unknown>) => {
    setProblem(null);
    api(`/users/${id}`, 'PATCH', patch).then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  const remove = (member: TeamMember) => {
    if (!confirm(`Remove ${member.name}? This can't be undone.`)) return;
    setProblem(null);
    api(`/users/${member.id}`, 'DELETE').then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <>
      <div class="card">
        <h2 class="card__title">Team</h2>
        {HUB && (
          <p class="muted">
            People, and whether they're an owner or a team member, are managed in StudioHub (Account → People). Each
            person sets their own booking page and time zone in My account.
          </p>
        )}
        {problem && <Notice tone="error">{problem}</Notice>}
        <Loading result={team}>
          {() => (
            <table class="table table--plain">
              <thead>
                <tr><th>Name</th><th>Role</th><th>Booking page</th>{owner && <th />}</tr>
              </thead>
              <tbody>
                {team.state === 'ready' && team.data.data.map((m) => (
                  <tr key={m.id} class={m.active ? '' : 'is-off'}>
                    <td>
                      <strong>{m.name}</strong>
                      {m.email && <div class="muted small">{m.email}</div>}
                      {!m.active && <span class="badge">Switched off</span>}
                    </td>
                    <td>{m.role === 'owner' ? 'Owner' : 'Team member'}</td>
                    <td><code>/book/{m.slug}</code></td>
                    {owner && (
                      <td class="table__actions">
                        {m.id !== session.user.id && (
                          <span class="row-actions">
                            <Button onClick={() => change(m.id, { role: m.role === 'owner' ? 'user' : 'owner' })}>
                              {m.role === 'owner' ? 'Make team member' : 'Make owner'}
                            </Button>
                            <Button onClick={() => change(m.id, { active: !m.active })}>
                              {m.active ? 'Switch off' : 'Switch on'}
                            </Button>
                            <Button variant="danger" onClick={() => remove(m)}>Remove</Button>
                          </span>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Loading>
        {owner && (
          <p class="hint">
            Someone leaving? Switch them off: they can't sign in or be booked, and their bookings stay. Move their future
            bookings to someone else from Bookings.
          </p>
        )}
      </div>
      {owner && <AddPerson onAdded={reload} zone={session.organisation.time_zone} />}
    </>
  );
}

function AddPerson({ onAdded, zone: defaultZone }: { onAdded: () => void; zone: string }) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('user');
  const [zone, setZone] = useState(defaultZone);
  const [added, setAdded] = useState<string | null>(null);
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api('/users', 'POST', { name, email, password, role, time_zone: zone });
    setAdded(`${name} can log in with ${email} and the password you chose. Ask them to change it.`);
    setName('');
    setEmail('');
    setPassword('');
    onAdded();
  });
  return (
    <form class="card form-card" onSubmit={onSubmit}>
      <h2>Add someone</h2>
      {error && <Notice tone="error">{error}</Notice>}
      {added && <Notice tone="success">{added}</Notice>}
      <div class="form-grid">
        <Field label="Name" value={name} onValue={setName} required />
        <Field label="Email" type="email" value={email} onValue={setEmail} required />
        <Field label="Starting password" type="password" value={password} onValue={setPassword} hint="At least 10 characters. Pass it on; they can change it." required />
        <Select label="Role" value={role} onValue={setRole} options={[['user', 'Team member: their own hours and bookings'], ['owner', 'Owner: everything, including settings']]} />
      </div>
      <ZonePicker label="Their time zone" value={zone} onValue={setZone} />
      <div class="actions"><Button type="submit" variant="primary" busy={busy}>Add</Button></div>
    </form>
  );
}
