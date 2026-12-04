/**
 * Timekeeper ·
 * web/src/app.tsx
 *
 * Top level. Public pages (booking pages, manage links, password resets) need no login and
 * show straight away. Everything else asks the server whether the account needs setting up
 * and who is logged in, then shows setup, login, or the app.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useCallback, useEffect, useState } from 'preact/hooks';
import { api, onSessionEnded, setCsrfToken, type AuthStatus, type Session } from './api';
import { Login } from './pages/Login';
import { ResetPassword } from './pages/ResetPassword';
import { Setup } from './pages/Setup';
import { Shell } from './pages/Shell';
import { publicPage } from './public';
import { HUB, navigate, usePath } from './router';
import { SessionContext } from './session';
import { describe, Notice } from './ui';

type State =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'setup' }
  | { kind: 'login'; status: AuthStatus }
  | { kind: 'app'; session: Session };

export function App() {
  const path = usePath();
  const page = publicPage(path);
  if (page) return page;
  if (path === '/reset-password') return <ResetPassword />;
  return <SignedInApp />;
}

function SignedInApp() {
  const [state, setState] = useState<State>({ kind: 'loading' });
  const [status, setStatus] = useState<AuthStatus | null>(null);

  const signedIn = useCallback((session: Session) => {
    setCsrfToken(session.csrf_token);
    setState({ kind: 'app', session });
  }, []);

  const load = useCallback(() => {
    api<AuthStatus>('/auth/status')
      .then((found) => {
        setStatus(found);
        if (found.hub && !found.user) setState({ kind: 'error', message: 'Open Timekeeper from StudioHub.' });
        else if (found.setup_required) setState({ kind: 'setup' });
        else if (found.user) signedIn(found.user);
        else setState({ kind: 'login', status: found });
      })
      .catch((error: unknown) => setState({ kind: 'error', message: describe(error) }));
  }, [signedIn]);

  useEffect(() => {
    onSessionEnded(() => {
      setCsrfToken(null);
      load();
    });
    load();
  }, [load]);

  switch (state.kind) {
    case 'loading':
      return null;
    case 'error':
      return (
        <main class="auth">
          <Notice tone="error">{state.message}</Notice>
        </main>
      );
    case 'setup':
      return (
        <Setup
          onDone={(session) => {
            navigate('/welcome', { replace: true });
            signedIn(session);
          }}
        />
      );
    case 'login':
      return <Login status={state.status} onDone={signedIn} />;
    case 'app': {
      const signOut = async () => {
        // Behind StudioHub, signing out is the hub's: back to its dashboard.
        if (HUB) {
          location.href = '/';
          return;
        }
        await api('/auth/logout', 'POST').catch(() => undefined);
        setCsrfToken(null);
        load();
      };
      return (
        <SessionContext.Provider value={{ session: state.session, status, signOut, updateUser: signedIn }}>
          <Shell />
        </SessionContext.Provider>
      );
    }
  }
}
