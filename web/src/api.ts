/**
 * BookingStudio ·
 * web/src/api.ts
 *
 * Talking to the BookingStudio API from the browser, and the shapes it returns.
 *
 * The session cookie travels automatically. Every change also carries the session's CSRF
 * token, which the server checks so other websites can't act on someone's behalf. Errors
 * arrive as RFC 9457 problem details and are thrown as ApiError.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { BASE } from './router';

export interface FieldError {
  location: string;
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly type: string;
  readonly detail: string | undefined;
  readonly errors: FieldError[];
  readonly body: Record<string, unknown> | null;

  constructor(status: number, body: Record<string, unknown> | null) {
    super(String(body?.title ?? `Request failed (${status})`));
    this.status = status;
    this.type = String(body?.type ?? '');
    this.detail = typeof body?.detail === 'string' ? body.detail : undefined;
    this.errors = Array.isArray(body?.errors) ? (body.errors as FieldError[]) : [];
    this.body = body;
  }

  /** The problem's short name, e.g. "slot-taken". */
  get slug(): string {
    return this.type.split('/').pop() ?? '';
  }

  /** One line suitable for showing to a person. */
  get summary(): string {
    if (this.errors.length) return this.errors.map((e) => e.message.replace(/^Value error, /, '')).join(' ');
    return this.detail ? `${this.message}. ${this.detail}` : this.message;
  }
}

let csrfToken: string | null = null;
let onSignedOut: (() => void) | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

/** Called when the server says the session has ended (expired, or logged out elsewhere). */
export function onSessionEnded(handler: () => void): void {
  onSignedOut = handler;
}

type Method = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';

export async function api<T>(path: string, method: Method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken;

  const response = await fetch(`${BASE}/api/v1${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;

  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const problem = (data && typeof data === 'object' ? data : null) as Record<string, unknown> | null;
    if (response.status === 401 && !path.startsWith('/auth/') && !path.startsWith('/public/')) onSignedOut?.();
    throw new ApiError(response.status, problem);
  }
  return data as T;
}

/** A full address for an API path, for links and downloads. */
export function apiUrl(path: string): string {
  return `${BASE}/api/v1${path}`;
}

// ---------------------------------------------------------------------------
// People and the organisation

export type Role = 'owner' | 'user';

export interface TwoFactor {
  on: boolean;
  required: boolean;
  trusted_devices: number;
  can_send: boolean;
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  slug: string;
  time_zone: string;
  signs_in_with: 'password' | 'studio';
  two_factor: boolean;
  active: boolean;
  created_at: string;
  last_login_at: string | null;
  two_factor_detail?: TwoFactor;
}

/** What others on the team see of someone. */
export interface TeamMember {
  id: string;
  name: string;
  slug: string;
  time_zone: string;
  role: Role;
  active: boolean;
  email?: string;
  last_login_at?: string | null;
  signs_in_with?: string;
  two_factor?: boolean;
}

export interface Organisation {
  name: string;
  time_zone: string;
  accent: string;
  logo_url: string;
  website: string;
  week_starts: number;
  time_format: '24h' | '12h';
}

export interface Session {
  user: User;
  csrf_token: string;
  organisation: Organisation;
}

export interface StudioLogin {
  enabled: boolean;
  label?: string;
  hub_url?: string;
}

export interface AuthStatus {
  setup_required: boolean;
  hosted: boolean;
  account: string;
  password_reset: boolean;
  studio: StudioLogin;
  organisation: { name: string };
  user: Session | null;
}

/** What /auth/login returns when a code has been emailed instead of logging straight in. */
export interface CodeNeeded {
  two_factor: { challenge: string; sent_to: string };
}

export interface Page<T> {
  data: T[];
  next_cursor?: string | null;
}
