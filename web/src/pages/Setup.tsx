/**
 * BookingStudio ·
 * web/src/pages/Setup.tsx
 *
 * First run: create the owner's login. Shown only while the account has no one in it.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type Session } from '../api';
import { Brand } from '../nav';
import { ZonePicker } from '../pickers';
import { browserZone } from '../time';
import { Button, Field, Notice, useSubmit } from '../ui';

export function Setup({ onDone }: { onDone: (session: Session) => void }) {
  const [name, setName] = useState('');
  const [organisation, setOrganisation] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [zone, setZone] = useState(browserZone());
  const { busy, error, onSubmit } = useSubmit(async () => {
    onDone(await api<Session>('/auth/setup', 'POST', { name, email, password, organisation, time_zone: zone }));
  });

  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <Brand />
        <h1>Welcome to BookingStudio</h1>
        <p class="muted">Create your login. Next you'll set your hours and your first booking type.</p>
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Your name" value={name} onValue={setName} autoComplete="name" required />
        <Field
          label="Business or organisation"
          value={organisation}
          onValue={setOrganisation}
          hint="Shown on your booking pages. Leave blank to use your name."
        />
        <Field label="Email" type="email" value={email} onValue={setEmail} autoComplete="email" required />
        <Field
          label="Password"
          type="password"
          value={password}
          onValue={setPassword}
          autoComplete="new-password"
          hint="At least 10 characters. A few random words works well."
          required
        />
        <ZonePicker label="Your time zone" value={zone} onValue={setZone} />
        <Button type="submit" variant="primary" busy={busy}>
          Create account
        </Button>
      </form>
    </main>
  );
}
