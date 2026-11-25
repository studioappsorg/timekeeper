/**
 * BookingStudio ·
 * web/src/pages/Login.tsx
 *
 * Logging in: email and password, then the emailed code when two-factor login is on.
 * "Sign in with Studio" appears when the owner has connected StudioHub.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, apiUrl, type AuthStatus, type CodeNeeded, type Session } from '../api';
import { Brand } from '../nav';
import { Button, Checkbox, describe, Field, Notice, useSubmit } from '../ui';

export function Login({ status, onDone }: { status: AuthStatus; onDone: (session: Session) => void }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [waiting, setWaiting] = useState<CodeNeeded['two_factor'] | null>(null);
  const [forgot, setForgot] = useState(false);
  const failed = new URLSearchParams(location.search).get('studio_error');
  const { busy, error, onSubmit } = useSubmit(async () => {
    const result = await api<Session | CodeNeeded>('/auth/login', 'POST', { email, password });
    if ('two_factor' in result) setWaiting(result.two_factor);
    else onDone(result);
  });

  if (waiting) return <CodeStep waiting={waiting} onDone={onDone} onBack={() => setWaiting(null)} />;
  if (forgot) return <Forgot email={email} onBack={() => setForgot(false)} />;
  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <Brand />
        <h1>Log in{status.organisation.name ? ` to ${status.organisation.name}` : ''}</h1>
        {failed && <Notice tone="error">{failed}</Notice>}
        {status.studio.enabled && (
          <>
            <a class="btn btn--primary" href={apiUrl('/auth/studio/start')}>
              Sign in with Studio
            </a>
            <p class="divider small muted">or with your BookingStudio password</p>
          </>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Email" type="email" value={email} onValue={setEmail} autoComplete="username" required />
        <Field
          label="Password"
          type="password"
          value={password}
          onValue={setPassword}
          autoComplete="current-password"
          required
        />
        <Button type="submit" variant={status.studio.enabled ? 'plain' : 'primary'} busy={busy}>
          Log in
        </Button>
        {status.password_reset ? (
          <p class="small">
            <button type="button" class="link-button" onClick={() => setForgot(true)}>
              Forgot your password?
            </button>
          </p>
        ) : (
          <p class="muted small">
            Locked out? Someone with access to the server can run{' '}
            <code>bookingstudio reset-password --email you@…</code>
          </p>
        )}
      </form>
    </main>
  );
}

function Forgot({ email: initial, onBack }: { email: string; onBack: () => void }) {
  const [email, setEmail] = useState(initial);
  const [sent, setSent] = useState(false);
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api('/auth/password-reset', 'POST', { email });
    setSent(true);
  });
  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <Brand />
        <h1>Forgot your password?</h1>
        {sent ? (
          <Notice tone="success">If there's a login for {email}, a link to choose a new password is on its way.</Notice>
        ) : (
          <>
            <p class="muted">We'll email you a link to choose a new one. It works for an hour.</p>
            {error && <Notice tone="error">{error}</Notice>}
            <Field label="Email" type="email" value={email} onValue={setEmail} autoComplete="username" required />
            <Button type="submit" variant="primary" busy={busy}>
              Send the link
            </Button>
          </>
        )}
        <p class="small">
          <button type="button" class="link-button" onClick={onBack}>
            Back to log in
          </button>
        </p>
      </form>
    </main>
  );
}

/** The second step: the 6-digit code from the email. */
function CodeStep({ waiting, onDone, onBack }: {
  waiting: CodeNeeded['two_factor'];
  onDone: (session: Session) => void;
  onBack: () => void;
}) {
  const [code, setCode] = useState('');
  const [remember, setRemember] = useState(false);
  const [sent, setSent] = useState<string | null>(null);
  const [resendError, setResendError] = useState<string | null>(null);
  const { busy, error, onSubmit } = useSubmit(async () => {
    onDone(await api<Session>('/auth/login/code', 'POST', { challenge: waiting.challenge, code, remember }));
  });
  const resend = () => {
    setSent(null);
    setResendError(null);
    api('/auth/login/resend', 'POST', { challenge: waiting.challenge })
      .then(() => setSent('A new code is on its way. The earlier one no longer works.'))
      .catch((e: unknown) => setResendError(describe(e)));
  };

  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <Brand />
        <h1>Check your email</h1>
        <p class="muted">We've sent a 6-digit code to {waiting.sent_to}. It works for 10 minutes.</p>
        {error && <Notice tone="error">{error}</Notice>}
        {sent && <Notice tone="success">{sent}</Notice>}
        {resendError && <Notice tone="error">{resendError}</Notice>}
        <label class="field code-input" for="field-code">
          <span>Code</span>
          <input
            id="field-code"
            value={code}
            onInput={(e) => setCode(e.currentTarget.value.replace(/[^0-9]/g, '').slice(0, 6))}
            inputMode="numeric"
            autoComplete="one-time-code"
            autoFocus
            required
          />
        </label>
        <Checkbox label="Don't ask again on this device for 30 days" checked={remember} onChecked={setRemember} />
        <Button type="submit" variant="primary" busy={busy}>
          Log in
        </Button>
        <p class="small auth__links">
          <button type="button" class="link-button" onClick={resend}>Send another code</button>
          <button type="button" class="link-button" onClick={onBack}>Back</button>
        </p>
      </form>
    </main>
  );
}
