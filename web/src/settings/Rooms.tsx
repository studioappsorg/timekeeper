/**
 * Bookings ·
 * web/src/settings/Rooms.tsx
 *
 * Rooms: where group sessions run, and how many each holds. Optional; a business with one space
 * needs none. Only one session at a time in a room, and never more places than it holds.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api, type Room } from '../api';
import { ask, FormBox } from '../box';
import { Button, Checkbox, describe, EmptyState, Field, Loading, Notice, useLoad, useSubmit } from '../ui';

export function RoomsTab() {
  const [rooms, reload] = useLoad(() => api<{ data: Room[] }>('/rooms'));
  const [editing, setEditing] = useState<Room | 'new' | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const remove = async (room: Room) => {
    if (!(await ask(`Remove ${room.name}?`, 'Remove it', 'Sessions already in it keep running, with no room.'))) return;
    setProblem(null);
    api(`/rooms/${room.id}`, 'DELETE').then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <section class="card">
      <div class="card__head">
        <h2 class="card__title">Rooms</h2>
        <Button variant="primary" onClick={() => setEditing('new')}>Add a room</Button>
      </div>
      <p class="muted">Where groups meet. A session in a room never has more places than the room holds, and a room has one session at a time.</p>
      {problem && <Notice tone="error">{problem}</Notice>}
      {warning && <Notice>{warning}</Notice>}
      {editing && (
        <RoomBox room={editing === 'new' ? null : editing} onClose={() => setEditing(null)}
                 onSaved={(note) => { setEditing(null); setWarning(note); reload(); }} />
      )}
      <Loading result={rooms}>
        {() => rooms.state === 'ready' && (rooms.data.data.length === 0 ? (
          <EmptyState title="No rooms"><p>You only need rooms if groups meet in more than one space.</p></EmptyState>
        ) : (
          <table class="table">
            <thead><tr><th>Room</th><th>Holds</th><th aria-label="Actions" /></tr></thead>
            <tbody>
              {rooms.data.data.map((r) => (
                <tr key={r.id} class={r.active ? '' : 'is-off'}>
                  <td><strong>{r.name}</strong>{!r.active && <span class="badge">Not in use</span>}</td>
                  <td>{r.capacity} {r.capacity === 1 ? 'person' : 'people'}</td>
                  <td class="row-actions">
                    <Button onClick={() => setEditing(r)}>Change</Button>
                    <Button variant="danger" onClick={() => void remove(r)}>Remove</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ))}
      </Loading>
    </section>
  );
}

function RoomBox({ room, onClose, onSaved }: { room: Room | null; onClose: () => void; onSaved: (note: string | null) => void }) {
  const [name, setName] = useState(room?.name ?? '');
  const [capacity, setCapacity] = useState(String(room?.capacity ?? 10));
  const [active, setActive] = useState(room?.active ?? true);
  const { busy, error, onSubmit } = useSubmit(async () => {
    const body = { name, capacity: Number(capacity), active };
    if (!room) {
      await api('/rooms', 'POST', body);
      onSaved(null);
      return;
    }
    const saved = await api<Room & { too_small: unknown[] }>(`/rooms/${room.id}`, 'PUT', body);
    const n = saved.too_small.length;
    onSaved(n ? `${n} upcoming session${n === 1 ? ' has' : 's have'} more places than ${name} now holds. Open ${n === 1 ? 'it' : 'them'} under Bookings to change the places.` : null);
  });
  return (
    <FormBox title={room ? `Change ${room.name}` : 'Add a room'} action={room ? 'Save' : 'Add it'} busy={busy} error={error}
             onSubmit={onSubmit} onClose={onClose}>
      <div class="form-grid">
        <Field label="Name" value={name} onValue={setName} required placeholder="Main studio" />
        <Field label="How many it holds" type="number" value={capacity} onValue={setCapacity} required />
      </div>
      {room && <Checkbox label="In use" hint="Rooms not in use can't be chosen for new sessions." checked={active} onChecked={setActive} />}
    </FormBox>
  );
}
