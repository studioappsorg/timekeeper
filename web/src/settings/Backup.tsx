/**
 * BookingStudio ·
 * web/src/settings/Backup.tsx
 *
 * Your data: download a complete copy, or bookings and customers for a spreadsheet.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { apiUrl } from '../api';

export function BackupTab() {
  return (
    <section class="card form-card">
      <h2>Backup and export</h2>
      <p class="muted">
        The server also keeps a daily backup (two weeks of them) if you installed with the one-line installer:
        <code> bookingstudio backup</code> and <code>bookingstudio restore</code> on the server.
      </p>
      <ul class="plain-list">
        <li><span><strong>Everything</strong><div class="muted small">The whole database, as a SQLite file.</div></span>
          <a class="btn" href={apiUrl('/export/backup')}>Download</a></li>
        <li><span><strong>Bookings</strong><div class="muted small">Every booking, for a spreadsheet (CSV).</div></span>
          <a class="btn" href={apiUrl('/export/bookings.csv')}>Download</a></li>
        <li><span><strong>Customers</strong><div class="muted small">Names, emails, phone numbers and notes (CSV).</div></span>
          <a class="btn" href={apiUrl('/export/customers.csv')}>Download</a></li>
      </ul>
    </section>
  );
}
