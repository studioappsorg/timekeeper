/**
 * BookingStudio ·
 * web/src/settings/BookingPage.tsx
 *
 * Sharing the booking pages: the links, and the code to show them inside your own website.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { href } from '../router';
import { useSession } from '../session';
import { CopyText, Select } from '../ui';

export function BookingPageTab() {
  const { session } = useSession();
  const origin = location.origin;
  const everyone = `${origin}${href('/book')}`;
  const mine = `${origin}${href(`/book/${session.user.slug}`)}`;
  const [which, setWhich] = useState(mine);
  const snippet = `<div data-bookingstudio="${which}"></div>\n<script src="${origin}${href('/embed.js')}" async></script>`;
  return (
    <>
      <section class="card form-card">
        <h2>Your booking pages</h2>
        <dl class="facts">
          <div><dt>Everyone</dt><dd><CopyText text={everyone} /></dd></div>
          <div><dt>You</dt><dd><CopyText text={mine} /></dd></div>
        </dl>
        <p class="hint">Each booking type also has its own link, on Booking types.</p>
      </section>
      <section class="card form-card">
        <h2>Show it on your website</h2>
        <p class="muted">Paste this where the booking page should appear. It grows to fit, and works in WordPress (a Custom HTML block), Kirby, Squarespace and most site builders.</p>
        <Select label="Which page" value={which} onValue={setWhich} options={[[mine, 'Your page'], [everyone, 'Everyone']]} />
        <textarea class="code" rows={3} readOnly value={snippet} onFocus={(e) => e.currentTarget.select()} aria-label="Code to paste" />
      </section>
    </>
  );
}
