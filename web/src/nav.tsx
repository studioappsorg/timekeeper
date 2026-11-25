/**
 * BookingStudio ·
 * web/src/nav.tsx
 *
 * The app bar across the top of every signed-in screen: the logo, every section, and your
 * account. Everything is one click away from anywhere.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Link, usePath } from './router';
import { useSession } from './session';
import { useTheme } from './theme';

/** The logo. As a link it goes to the bookings screen. */
export function Brand({ link = false }: { link?: boolean }) {
  const mark = (
    <>
      <span class="brand__mark" aria-hidden="true">◷</span> <span class="brand__accent">Booking</span>Studio
    </>
  );
  return link ? (
    <Link href="/" class="brand brand--link">
      {mark}
    </Link>
  ) : (
    <div class="brand">{mark}</div>
  );
}

const SECTIONS: Array<{ href: string; label: string; also?: string[] }> = [
  { href: '/', label: 'Bookings', also: ['/bookings'] },
  { href: '/availability', label: 'Availability' },
  { href: '/types', label: 'Booking types' },
  { href: '/customers', label: 'Customers' },
  { href: '/settings', label: 'Settings' },
];

export function AppBar() {
  const path = usePath();
  const { session, status, signOut } = useSession();
  const [theme, setTheme] = useTheme();
  const under = (href: string) => path === href || path.startsWith(`${href}/`);
  const current = (href: string, also: string[] = []) => (href === '/' ? path === '/' : under(href)) || also.some(under);
  const hub = status?.studio.enabled ? status.studio.hub_url : undefined;

  return (
    <header class="app-bar">
      <Brand link />
      <nav aria-label="Main" class="app-bar__nav">
        {SECTIONS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            class={`app-bar__link${current(item.href, item.also) ? ' is-active' : ''}`}
            aria-current={current(item.href, item.also) ? 'page' : undefined}
          >
            {item.label}
          </Link>
        ))}
      </nav>
      <div class="app-bar__user">
        {hub && (
          <a class="app-bar__link" href={hub} title="Your other Studio apps">
            Apps
          </a>
        )}
        <Link href="/help" class={`app-bar__link${path === '/help' ? ' is-active' : ''}`}>
          Help
        </Link>
        <Link href="/account" class={`app-bar__link${path === '/account' ? ' is-active' : ''}`}>
          {session.user.name || session.user.email}
        </Link>
        <button
          type="button"
          class="app-bar__link app-bar__button"
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
          aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
        >
          {theme === 'dark' ? '☀' : '☾'}
        </button>
        <button type="button" class="app-bar__link app-bar__button" onClick={() => void signOut()}>
          Log out
        </button>
      </div>
    </header>
  );
}
