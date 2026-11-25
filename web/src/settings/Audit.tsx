/**
 * BookingStudio ·
 * web/src/settings/Audit.tsx
 *
 * The audit log: who changed what, newest first. Kept for 12 months.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api } from '../api';
import { Button, formatDate, Loading, useLoad } from '../ui';

interface Entry {
  id: number;
  at: string;
  actor: string;
  actor_name: string | null;
  action: string;
  target: string | null;
  detail: Record<string, unknown>;
}

function who(entry: Entry): string {
  if (entry.actor_name) return entry.actor_name;
  if (entry.actor.startsWith('api:')) return 'An API key';
  if (entry.actor === 'customer') return 'A customer';
  if (entry.actor === 'system') return 'BookingStudio';
  return entry.actor === 'anonymous' ? 'Someone' : entry.actor;
}

export function AuditTab() {
  const [before, setBefore] = useState<number | null>(null);
  const [pages, setPages] = useState<Entry[]>([]);
  const [result] = useLoad(
    () => api<{ data: Entry[]; next_before: number | null }>(`/audit${before ? `?before=${before}` : ''}`),
    [before],
  );
  const rows = [...pages, ...(result.state === 'ready' ? result.data.data : [])];
  return (
    <div class="card">
      <h2 class="card__title">Audit log</h2>
      <Loading result={result}>
        {() => (
          <>
            <table class="table table--plain table--compact">
              <thead><tr><th>When</th><th>Who</th><th>What</th><th>Details</th></tr></thead>
              <tbody>
                {rows.map((e) => (
                  <tr key={e.id}>
                    <td>{formatDate(e.at)}</td>
                    <td>{who(e)}</td>
                    <td><code>{e.action}</code></td>
                    <td class="muted small audit__detail">{Object.entries(e.detail).map(([k, v]) => `${k}: ${String(v)}`).join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {result.state === 'ready' && result.data.next_before && (
              <div class="more">
                <Button onClick={() => { setPages(rows); setBefore(result.data.next_before); }}>Show older</Button>
              </div>
            )}
          </>
        )}
      </Loading>
    </div>
  );
}
