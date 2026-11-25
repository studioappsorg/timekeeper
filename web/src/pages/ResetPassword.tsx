/**
 * BookingStudio ·
 * web/src/pages/ResetPassword.tsx
 *
 * Choosing a new password from an emailed link (/reset-password?token=…).
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api } from '../api';
import { Brand } from '../nav';
import { Link } from '../router';
import { Button, Field, Loading, Notice, useLoad, useSubmit } from '../ui';

export function ResetPassword() {
  const token = new URLSearchParams(location.search).get('token') ?? '';
  const [checked] = useLoad(() => api<{ email: string }>(`/auth/password-reset/${encodeURIComponent(token)}`), [token]);
  const [password, setPassword] = useState('');
  const [done, setDone] = useState(false);
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api('/auth/password-reset/finish', 'POST', { token, new_password: password });
    setDone(true);
  });
  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <Brand />
        <h1>Choose a new password</h1>
        <Loading result={checked}>
          {() =>
            done ? (
              <>
                <Notice tone="success">Done. Log in with your new password.</Notice>
                <Link href="/" class="btn btn--primary">Log in</Link>
              </>
            ) : (
              <>
                <p class="muted">For {checked.state === 'ready' ? checked.data.email : ''}.</p>
                {error && <Notice tone="error">{error}</Notice>}
                <Field
                  label="New password"
                  type="password"
                  value={password}
                  onValue={setPassword}
                  autoComplete="new-password"
                  hint="At least 10 characters."
                  required
                />
                <Button type="submit" variant="primary" busy={busy}>
                  Save and log in again
                </Button>
              </>
            )
          }
        </Loading>
      </form>
    </main>
  );
}
