/**
 * Timekeeper ·
 * web/src/settings/Audit.tsx
 *
 * The audit log: who changed what, newest first. Kept for 12 months.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { ServerPages } from '@studioapps/ui';
import { api } from '../api';
import { describe, formatDate } from '../ui';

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
  if (entry.actor === 'system') return 'Timekeeper';
  return entry.actor === 'anonymous' ? 'Someone' : entry.actor;
}

export function AuditTab() {
  return (
    <div class="card">
      <ServerPages<Entry> of="audit" row={38} problem={describe} load={(limit, offset) => api(`/audit?limit=${limit}&offset=${offset}`)}
                          empty={<p class="muted">Nothing yet.</p>}>
        {(shown) => (
          <table class="table table--plain table--compact audit">
            <thead><tr><th>When</th><th>Who</th><th>What</th><th>Details</th></tr></thead>
            <tbody>
              {shown.map((e) => {
                const detail = Object.entries(e.detail).map(([k, v]) => `${k}: ${String(v)}`).join(', ');
                return (
                  <tr key={e.id}>
                    <td>{formatDate(e.at)}</td>
                    <td>{who(e)}</td>
                    <td>{e.action.replace(/[._]/g, ' ')}</td>
                    <td class="muted small audit__detail" title={detail}>{detail}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </ServerPages>
    </div>
  );
}
