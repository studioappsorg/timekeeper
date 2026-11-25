/**
 * BookingStudio ·
 * web/src/pages/Shell.tsx
 *
 * The signed-in layout: the app bar across the top and the current screen below.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import type { JSX } from 'preact';
import { AppBar } from '../nav';
import { match, usePath } from '../router';
import { Account } from './Account';
import { Availability } from './Availability';
import { TypeEditor, Types } from './Types';
import { NotFound } from './NotFound';
import { SettingsPage } from './Settings';

type Params = Record<string, string>;

/** Exact patterns, most specific first. */
const ROUTES: Array<[string, (p: Params) => JSX.Element]> = [
  ['/', () => <Home />],
  ['/account', () => <Account />],
  ['/availability', () => <Availability />],
  ['/types', () => <Types />],
  ['/types/new', () => <TypeEditor key="new" />],
  ['/types/:id', (p) => <TypeEditor key={p.id} id={p.id} />],
  ['/settings', () => <SettingsPage />],
  ['/settings/:tab', (p) => <SettingsPage tab={p.tab} />],
];

function Home() {
  return <p class="muted">Bookings arrive in 0.5.</p>;
}

export function Shell() {
  const path = usePath();
  let page: JSX.Element | null = null;
  for (const [pattern, render] of ROUTES) {
    const params = match(pattern, path);
    if (params) {
      page = render(params);
      break;
    }
  }
  return (
    <div class="shell">
      <AppBar />
      <main class="content">{page ?? <NotFound />}</main>
    </div>
  );
}
