/**
 * BookingStudio ·
 * web/src/session.tsx
 *
 * The logged-in person, available to every signed-in screen.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { createContext } from 'preact';
import { useContext } from 'preact/hooks';
import type { AuthStatus, Session } from './api';

export interface SessionContextValue {
  session: Session;
  status: AuthStatus | null;
  signOut: () => Promise<void>;
  updateUser: (session: Session) => void;
}

export const SessionContext = createContext<SessionContextValue | null>(null);

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession() used outside a signed-in screen');
  return value;
}

export function useIsOwner(): boolean {
  return useSession().session.user.role === 'owner';
}
