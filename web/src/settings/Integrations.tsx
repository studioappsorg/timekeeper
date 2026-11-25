/**
 * BookingStudio ·
 * web/src/settings/Integrations.tsx
 *
 * Connecting other things: Sign in with Studio (StudioHub), MailStudio newsletter sign-ups,
 * your own Jitsi server, API keys and webhooks.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api } from '../api';
import { Button, CopyText, describe, Field, formatDate, Loading, Notice, useLoad, useSubmit } from '../ui';

interface IntegrationState {
  jitsi: { base_url: string };
  mailstudio: { connected: boolean; url: string; list_id: string; list_name: string };
  studio: {
    connected: boolean; from_environment: boolean; issuer: string; client_id: string; hub_url: string;
    owner_group: string; user_group: string; callback_url?: string;
  };
}

export function IntegrationsTab() {
  const [state, reload] = useLoad(() => api<IntegrationState>('/integrations'));
  return (
    <Loading result={state}>
      {() => state.state === 'ready' && (
        <>
          <StudioCard s={state.data.studio} reload={reload} />
          <MailStudioCard m={state.data.mailstudio} reload={reload} />
          <JitsiCard j={state.data.jitsi} />
          <Keys />
          <Webhooks />
        </>
      )}
    </Loading>
  );
}

function StudioCard({ s, reload }: { s: IntegrationState['studio']; reload: () => void }) {
  const [issuer, setIssuer] = useState(s.issuer);
  const [clientId, setClientId] = useState(s.client_id);
  const [secret, setSecret] = useState('');
  const [hub, setHub] = useState(s.hub_url);
  const [ownerGroup, setOwnerGroup] = useState(s.owner_group);
  const [userGroup, setUserGroup] = useState(s.user_group);
  const [callback, setCallback] = useState(s.callback_url ?? `${location.origin}${(window as unknown as { __BASE__?: string }).__BASE__ ?? ''}/api/v1/auth/studio/callback`);
  const save = useSubmit(async () => {
    const result = await api<IntegrationState>('/integrations/studio', 'PUT', {
      issuer, client_id: clientId, client_secret: secret, hub_url: hub, owner_group: ownerGroup, user_group: userGroup,
    });
    if (result.studio.callback_url) setCallback(result.studio.callback_url);
    setSecret('');
    reload();
  });
  return (
    <form class="card form-card" onSubmit={save.onSubmit}>
      <h2>Sign in with Studio</h2>
      <p class="muted">
        Let your team sign in with their Studio Apps login (StudioHub). Who gets in, and as what, comes from their groups:
        <code> {ownerGroup}</code> for owners and <code>{userGroup}</code> for team members. Passwords here keep working too.
      </p>
      {s.from_environment ? <Notice>Set by the server for this install.</Notice> : (
        <>
          {save.error && <Notice tone="error">{save.error}</Notice>}
          {s.connected && <Notice tone="success">Connected.</Notice>}
          <p class="small">In StudioHub, add BookingStudio as a client with this callback address: <CopyText text={callback} /></p>
          <div class="form-grid">
            <Field label="Sign-in address (issuer)" value={issuer} onValue={setIssuer} placeholder="https://id.example.com" required />
            <Field label="StudioHub address" value={hub} onValue={setHub} placeholder="https://hub.example.com" hint="For the Apps link in the top bar." />
            <Field label="Client ID" value={clientId} onValue={setClientId} required />
            <Field label="Client secret" type="password" value={secret} onValue={setSecret} placeholder={s.connected ? 'Saved; leave blank to keep' : ''} />
            <Field label="Owners' group" value={ownerGroup} onValue={setOwnerGroup} required />
            <Field label="Team members' group" value={userGroup} onValue={setUserGroup} required />
          </div>
          <div class="actions">
            <Button type="submit" variant="primary" busy={save.busy}>{s.connected ? 'Save' : 'Connect'}</Button>
            {s.connected && <Button variant="danger" onClick={() => void api('/integrations/studio', 'DELETE').then(reload)}>Disconnect</Button>}
          </div>
        </>
      )}
    </form>
  );
}

function MailStudioCard({ m, reload }: { m: IntegrationState['mailstudio']; reload: () => void }) {
  const [url, setUrl] = useState(m.url);
  const [key, setKey] = useState('');
  const [list, setList] = useState(m.list_id);
  const save = useSubmit(async () => {
    await api('/integrations/mailstudio', 'PUT', { url, api_key: key, list_id: list });
    setKey('');
    reload();
  });
  return (
    <form class="card form-card" onSubmit={save.onSubmit}>
      <h2>MailStudio newsletter</h2>
      <p class="muted">
        Booking types can offer "Send me the newsletter" (an unticked box). Customers who tick it are added to this MailStudio
        list, with their booking recorded as how they agreed.
      </p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      {m.connected && <Notice tone="success">Connected to the list “{m.list_name || m.list_id}”.</Notice>}
      <div class="form-grid">
        <Field label="MailStudio address" value={url} onValue={setUrl} placeholder="https://mail.example.com" required />
        <Field label="List ID" value={list} onValue={setList} placeholder="lst_…" required />
        <Field label="API key" type="password" value={key} onValue={setKey} placeholder={m.connected ? 'Saved; leave blank to keep' : 'ms_…'} hint="Made in MailStudio, with permission to add contacts." />
      </div>
      <div class="actions">
        <Button type="submit" variant="primary" busy={save.busy}>{m.connected ? 'Save' : 'Connect'}</Button>
        {m.connected && <Button variant="danger" onClick={() => void api('/integrations/mailstudio', 'DELETE').then(reload)}>Disconnect</Button>}
      </div>
    </form>
  );
}

function JitsiCard({ j }: { j: IntegrationState['jitsi'] }) {
  const [base, setBase] = useState(j.base_url);
  const [saved, setSaved] = useState(false);
  const save = useSubmit(async () => {
    await api('/integrations/jitsi', 'PUT', { base_url: base });
    setSaved(true);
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
  const [name, setName] = useState('');
  const [made, setMade] = useState<string | null>(null);
  const add = useSubmit(async () => {
    const result = await api<{ key: string }>('/api-keys', 'POST', { name });
    setMade(result.key);
    setName('');
    reload();
  });
  return (
    <section class="card form-card">
      <h2>API keys</h2>
      <p class="muted">For other programs using the BookingStudio API (<a href={`${(window as unknown as { __BASE__?: string }).__BASE__ ?? ''}/api/docs`} target="_blank" rel="noopener">documentation</a>). A key can do anything the owner can, so keep it safe.</p>
      {made && <Notice tone="success">Copy it now; it won't be shown again: <CopyText text={made} /></Notice>}
      <Loading result={keys}>
        {() => keys.state === 'ready' && keys.data.data.length > 0 && (
          <ul class="plain-list">
            {keys.data.data.map((k) => (
              <li key={k.id}>
                <span><strong>{k.name}</strong> <code class="muted">{k.prefix}…</code>
                  <div class="muted small">{k.last_used_at ? `Last used ${formatDate(k.last_used_at)}` : 'Not used yet'}</div></span>
                <Button variant="danger" onClick={() => { if (confirm(`Revoke ${k.name}? Anything using it stops working.`)) void api(`/api-keys/${k.id}`, 'DELETE').then(reload); }}>Revoke</Button>
              </li>
            ))}
          </ul>
        )}
      </Loading>
      <form class="toolbar toolbar--plain" onSubmit={add.onSubmit}>
        <Field label="New key's name" value={name} onValue={setName} placeholder="Zapier" required />
        <Button type="submit" busy={add.busy}>Make a key</Button>
      </form>
      {add.error && <Notice tone="error">{add.error}</Notice>}
    </section>
  );
}

interface Hook { id: string; name: string; url: string; secret: string; events: string[]; active: boolean; last_status: string }

function Webhooks() {
  const [hooks, reload] = useLoad(() => api<{ data: Hook[]; events: string[] }>('/webhooks'));
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [problem, setProblem] = useState<string | null>(null);
  const [tested, setTested] = useState<string | null>(null);
  const add = useSubmit(async () => {
    await api('/webhooks', 'POST', { name, url, events: [] });
    setName('');
    setUrl('');
    reload();
  });
  const test = (h: Hook) => {
    setProblem(null);
    setTested(null);
    api(`/webhooks/${h.id}/test`, 'POST').then(() => { setTested(h.name); reload(); }).catch((e: unknown) => setProblem(describe(e)));
  };
  return (
    <section class="card form-card">
      <h2>Webhooks</h2>
      <p class="muted">
        Send a message to another app whenever a booking is made, moved or cancelled: LedgerStudio, FormStudio, a CRM or
        Zapier. Each message is signed (<code>X-BookingStudio-Signature</code>, HMAC-SHA256 with the secret).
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
      <form class="inset" onSubmit={add.onSubmit}>
        {add.error && <Notice tone="error">{add.error}</Notice>}
        <div class="form-grid">
          <Field label="Name" value={name} onValue={setName} placeholder="LedgerStudio" required />
          <Field label="Address" value={url} onValue={setUrl} placeholder="https://…" required />
        </div>
        <div class="actions"><Button type="submit" busy={add.busy}>Add webhook</Button></div>
      </form>
    </section>
  );
}

