/**
 * Timekeeper ·
 * web/src/pages/Shell.tsx
 *
 * The signed-in layout: the app bar across the top, then the current screen with what to do next
 * on its left and how to do it on its right.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Workspace } from '@studioapps/ui';
import type { JSX } from 'preact';
import { useEffect, useRef } from 'preact/hooks';
import { AppBar } from '../nav';
import { match, usePath } from '../router';
import { helpFor, useNextSteps } from '../sides';
import { Account } from './Account';
import { Availability } from './Availability';
import { BookingDetail } from './BookingDetail';
import { Bookings } from './Bookings';
import { CustomerDetail, Customers } from './Customers';
import { Types } from './Types';
import { Welcome } from './Welcome';
import { Help } from './Help';
import { NotFound } from './NotFound';
import { SettingsPage } from './Settings';

type Params = Record<string, string>;

/** Exact patterns, most specific first. A box over a list has its own address. */
const ROUTES: Array<[string, (p: Params) => JSX.Element]> = [
  ['/', () => <Bookings key="bookings" />],
  ['/bookings', () => <Bookings key="bookings" />],
  ['/bookings/new', () => <Bookings key="bookings" adding />],
  ['/bookings/:id', (p) => <BookingDetail key={p.id} id={p.id!} />],
  ['/bookings/:id/:tab', (p) => <BookingDetail key={p.id} id={p.id!} />],
  ['/customers', () => <Customers />],
  ['/customers/:id', (p) => <CustomerDetail key={p.id} id={p.id!} />],
  ['/customers/:id/:tab', (p) => <CustomerDetail key={p.id} id={p.id!} />],
  ['/account', () => <Account />],
  ['/account/:tab', () => <Account />],
  ['/availability', () => <Availability />],
  ['/availability/:tab', () => <Availability />],
  ['/welcome', () => <Welcome />],
  ['/help', () => <Help />],
  ['/types', () => <Types key="types" />],
  ['/types/:id', (p) => <Types key="types" open={p.id} />],
  ['/settings', () => <SettingsPage />],
  ['/settings/:tab', () => <SettingsPage />],
];

export function Shell() {
  const path = usePath();
  const left = useNextSteps(path);
  const main = useRef<HTMLElement>(null);
  // On a computer this part scrolls, not the window, so a new screen starts at its top.
  useEffect(() => main.current?.scrollTo(0, 0), [path]);
  let page: JSX.Element | null = null;
  for (const [pattern, render] of ROUTES) {
    const params = match(pattern, path);
    if (params) {
      page = render(params);
      break;
    }
  }
  return (
    <div class="shell shell--app">
      <AppBar />
      <Workspace left={left} right={helpFor(path)}>
        <main class="content" ref={main}><div class="content__page">{page ?? <NotFound />}</div></main>
      </Workspace>
    </div>
  );
}
