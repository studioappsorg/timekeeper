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
import { BookingDetail, NewBooking } from './BookingDetail';
import { Bookings } from './Bookings';
import { CustomerDetail, Customers } from './Customers';
import { TypeEditor, Types } from './Types';
import { Welcome } from './Welcome';
import { Help } from './Help';
import { NotFound } from './NotFound';
import { SettingsPage } from './Settings';

type Params = Record<string, string>;

/** Exact patterns, most specific first. */
const ROUTES: Array<[string, (p: Params) => JSX.Element]> = [
  ['/', () => <Bookings />],
  ['/bookings', () => <Bookings />],
  ['/bookings/new', () => <NewBooking />],
  ['/bookings/:id', (p) => <BookingDetail key={p.id} id={p.id!} />],
  ['/customers', () => <Customers />],
  ['/customers/:id', (p) => <CustomerDetail key={p.id} id={p.id!} />],
  ['/account', () => <Account />],
  ['/availability', () => <Availability />],
  ['/welcome', () => <Welcome />],
  ['/help', () => <Help />],
  ['/types', () => <Types />],
  ['/types/new', () => <TypeEditor key="new" />],
  ['/types/:id', (p) => <TypeEditor key={p.id} id={p.id} />],
  ['/settings', () => <SettingsPage />],
  ['/settings/:tab', (p) => <SettingsPage tab={p.tab} />],
];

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
