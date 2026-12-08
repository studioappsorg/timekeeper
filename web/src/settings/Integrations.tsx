/**
 * Timekeeper ·
 * web/src/settings/Integrations.tsx
 *
 * Connecting other things: Campaign newsletter sign-ups, your own Jitsi server, API keys and
 * webhooks.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api } from '../api';
import { ask, FormBox } from '../box';
import { Button, CopyText, describe, Field, formatDate, Loading, Notice, useLoad, useSubmit } from '../ui';

interface IntegrationState {
  jitsi: { base_url: string };
  campaign: { connected: boolean; url: string; list_id: string; list_name: string };
}

const PARTS = [['campaign', 'Newsletter'], ['video', 'Video calls'], ['keys', 'API keys'], ['webhooks', 'Webhooks']] as const;

export function IntegrationsTab() {
  const [state, reload] = useLoad(() => api<IntegrationState>('/integrations'));
  const [part, setPart] = useState<(typeof PARTS)[number][0]>('campaign');
  return (
    <Loading result={state}>
      {() => state.state === 'ready' && (
        <>
          <div class="segmented parts" role="group" aria-label="Connections">
            {PARTS.map(([key, name]) => (
              <button key={key} type="button" class={part === key ? 'is-active' : ''} aria-pressed={part === key} onClick={() => setPart(key)}>{name}</button>
            ))}
          </div>
          {part === 'campaign' && <CampaignCard m={state.data.campaign} reload={reload} />}
          {part === 'video' && <JitsiCard j={state.data.jitsi} onSaved={reload} />}
          {part === 'keys' && <Keys />}
          {part === 'webhooks' && <Webhooks />}
        </>
      )}
    </Loading>
  );
}

function CampaignCard({ m, reload }: { m: IntegrationState['campaign']; reload: () => void }) {
  const [url, setUrl] = useState(m.url);
  const [key, setKey] = useState('');
  const [list, setList] = useState(m.list_id);
  const save = useSubmit(async () => {
    await api('/integrations/campaign', 'PUT', { url, api_key: key, list_id: list });
    setKey('');
    reload();
  });
  return (
    <form class="card form-card" onSubmit={save.onSubmit}>
      <h2>Campaign newsletter</h2>
      <p class="muted">
        Booking types can offer "Send me the newsletter" (an unticked box). Customers who tick it are added to this Campaign
        list, with their booking recorded as how they agreed.
      </p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      {m.connected && <Notice tone="success">Connected to the list “{m.list_name || m.list_id}”.</Notice>}
      <div class="form-grid">
        <Field label="Campaign address" value={url} onValue={setUrl} placeholder="https://mail.example.com" required />
        <Field label="List ID" value={list} onValue={setList} placeholder="lst_…" required />
        <Field label="API key" type="password" value={key} onValue={setKey} placeholder={m.connected ? 'Saved; leave blank to keep' : 'ms_…'} hint="Made in Campaign, with permission to add contacts." />
      </div>
      <div class="actions">
        <Button type="submit" variant="primary" busy={save.busy}>{m.connected ? 'Save' : 'Connect'}</Button>
        {m.connected && <Button variant="danger" onClick={() => void api('/integrations/campaign', 'DELETE').then(reload)}>Disconnect</Button>}
      </div>
    </form>
  );
}

function JitsiCard({ j, onSaved }: { j: IntegrationState['jitsi']; onSaved: () => void }) {
  const [base, setBase] = useState(j.base_url);
  const [saved, setSaved] = useState(false);
  const save = useSubmit(async () => {
    await api('/integrations/jitsi', 'PUT', { base_url: base });
    setSaved(true);
    onSaved();
  });
  return (
    <form class="card form-card" onSubmit={save.onSubmit}>
      <h2>Video calls</h2>
      <p class="muted">Jitsi video rooms come from meet.jit.si unless you run your own Jitsi server. (meet.jit.si asks the host to sign in to start a meeting.)</p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      {saved && <Notice tone="success">Saved. New bookings use it.</Notice>}
      <Field label="Your Jitsi server" value={base} onValue={(v) => { setSaved(false); setBase(v); }} placeholder="https://meet.jit.si" />
      <div class="actions"><Button type="submit" busy={save.busy}>Save</Button></div>
    </form>
  );
}

interface Key { id: string; name: string; prefix: string; created_at: string; last_used_at: string | null }

function Keys() {
  const [keys, reload] = useLoad(() => api<{ data: Key[] }>('/api-keys'));
  const [adding, setAdding] = useState(false);
  const [made, setMade] = useState<string | null>(null);
  const revoke = async (k: Key) => {
    if (await ask(`Turn off “${k.name}”?`, 'Turn it off', 'Anything using this key stops working.')) void api(`/api-keys/${k.id}`, 'DELETE').then(reload);
  };
  return (
    <section class="card form-card">
      <div class="card__head">
        <h2>API keys</h2>
        <Button variant="primary" onClick={() => setAdding(true)}>New key</Button>
      </div>
      {adding && <NewKey onClose={() => setAdding(false)} onMade={(key) => { setAdding(false); setMade(key); reload(); }} />}
      <p class="muted">For other programs using the Timekeeper API (<a href={`${(window as unknown as { __BASE__?: string }).__BASE__ ?? ''}/api/docs`} target="_blank" rel="noopener">documentation</a>). A key can do anything the owner can, so keep it safe.</p>
      {made && <Notice tone="success">Copy it now; it won't be shown again: <CopyText text={made} /></Notice>}
      <Loading result={keys}>
        {() => keys.state === 'ready' && keys.data.data.length > 0 && (
          <ul class="plain-list">
            {keys.data.data.map((k) => (
              <li key={k.id}>
                <span><strong>{k.name}</strong> <code class="muted">{k.prefix}…</code>
                  <div class="muted small">{k.last_used_at ? `Last used ${formatDate(k.last_used_at)}` : 'Not used yet'}</div></span>
                <span class="row-actions"><Button variant="danger" onClick={() => void revoke(k)}>Turn off</Button></span>
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </section>
  );
}

function NewKey({ onMade, onClose }: { onMade: (key: string) => void; onClose: () => void }) {
  const [name, setName] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    onMade((await api<{ key: string }>('/api-keys', 'POST', { name })).key);
  });
  return (
    <FormBox title="New key" action="Make it" busy={busy} error={error} onSubmit={onSubmit} onClose={onClose}>
      <Field label="What it's for" value={name} onValue={setName} placeholder="Zapier" required />
    </FormBox>
  );
}

interface Hook { id: string; name: string; url: string; secret: string; events: string[]; active: boolean; last_status: string }

function Webhooks() {
  const [hooks, reload] = useLoad(() => api<{ data: Hook[]; events: string[] }>('/webhooks'));
  const [adding, setAdding] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [tested, setTested] = useState<string | null>(null);
  const test = (h: Hook) => {
    setProblem(null);
    setTested(null);
    api(`/webhooks/${h.id}/test`, 'POST').then(() => { setTested(h.name); reload(); }).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <section class="card form-card">
      <div class="card__head">
        <h2>Webhooks</h2>
        <Button variant="primary" onClick={() => setAdding(true)}>New webhook</Button>
      </div>
      {adding && <NewWebhook onClose={() => setAdding(false)} onMade={() => { setAdding(false); reload(); }} />}
      <p class="muted">
        Send a message to another app whenever a booking is made, moved or cancelled: Zapier,
        say. Each message is signed (<code>X-Timekeeper-Signature</code>, HMAC-SHA256 with the secret).
      </p>
      {problem && <Notice tone="error">{problem}</Notice>}
      {tested && <Notice tone="success">Sent a test message to {tested}.</Notice>}
      <Loading result={hooks}>
        {() => hooks.state === 'ready' && hooks.data.data.length > 0 && (
          <ul class="plain-list">
            {hooks.data.data.map((h) => (
              <li key={h.id} class="message-row">
                <span>
                  <strong>{h.name}</strong> {!h.active && <span class="badge">Off</span>}
                  <div class="muted small">{h.url}</div>
                  <div class="muted small">{h.events.length ? h.events.join(', ') : 'Every event'}{h.last_status && ` · last: ${h.last_status}`}</div>
                  <details class="small"><summary>Secret</summary><CopyText text={h.secret} /></details>
                </span>
                <span class="row-actions">
                  <Button onClick={() => test(h)}>Test</Button>
                  <Button onClick={() => void api(`/webhooks/${h.id}`, 'PUT', { name: h.name, url: h.url, events: h.events, active: !h.active }).then(reload)}>{h.active ? 'Pause' : 'Resume'}</Button>
                  <Button variant="danger" onClick={() => void api(`/webhooks/${h.id}`, 'DELETE').then(reload)}>Remove</Button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </section>
  );
}

function NewWebhook({ onMade, onClose }: { onMade: () => void; onClose: () => void }) {
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => {
    await api('/webhooks', 'POST', { name, url, events: [] });
    onMade();
  });
  return (
    <FormBox title="New webhook" action="Add" busy={busy} error={error} onSubmit={onSubmit} onClose={onClose}>
      <Field label="Name" value={name} onValue={setName} placeholder="Zapier" required />
      <Field label="Address" value={url} onValue={setUrl} placeholder="https://…" required />
    </FormBox>
  );
}
