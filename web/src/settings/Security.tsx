/**
 * BookingStudio ·
 * web/src/settings/Security.tsx
 *
 * Requiring two-factor login for everyone.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type Session } from '../api';
import { useSession } from '../session';
import { Button, describe, Notice } from '../ui';

export function SecurityTab() {
  const { session, updateUser } = useSession();
  const detail = session.user.two_factor_detail!;
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const toggle = () => {
    setBusy(true);
    setProblem(null);
    api('/auth/two-factor/requirement', 'PUT', { required: !detail.required })
      .then(async () => updateUser(await api<Session>('/auth/me')))
      .catch((e: unknown) => setProblem(describe(e)))
      .finally(() => setBusy(false));
  };
  return (
    <div class="card form-card">
      <h2>Two-factor login for everyone</h2>
      <p class="muted">
        When it's required, everyone who logs in with a password also enters a code emailed to them. People who sign in
        with Studio Apps use its own sign-in settings instead.
      </p>
      {problem && <Notice tone="error">{problem}</Notice>}
      <Notice tone={detail.required ? 'success' : 'info'}>{detail.required ? 'Required for everyone.' : 'Each person chooses for themselves.'}</Notice>
      <div class="actions">
        <Button onClick={toggle} busy={busy} variant={detail.required ? 'plain' : 'primary'}>
          {detail.required ? 'Let people choose' : 'Require it'}
        </Button>
      </div>
    </div>
  );
}
