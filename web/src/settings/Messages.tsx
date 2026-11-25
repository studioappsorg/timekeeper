/**
 * BookingStudio ·
 * web/src/settings/Messages.tsx
 *
 * The wording of every email, to customers and to the team, with {placeholders} for the
 * booking's details. Each can be switched off or put back to the standard wording.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import { api } from '../api';
import { Button, Checkbox, Field, Loading, Notice, TextArea, useLoad, useSubmit } from '../ui';

interface Template {
  subject: string;
  body: string;
  changed: boolean;
  enabled: boolean;
}

interface Templates {
  templates: Record<'customer' | 'team', Record<string, Template>>;
  placeholders: Record<string, string>;
}

const NAMES: Record<string, string> = {
  created: 'Booked',
  requested: 'Request received (needs approval)',
  approved: 'Approved',
  declined: 'Declined',
  rescheduled: 'Moved',
  cancelled: 'Cancelled',
  reminder: 'Reminder',
};

export function MessagesTab() {
  const [data, reload] = useLoad(() => api<Templates>('/email/templates'));
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Loading result={data}>
      {() => data.state === 'ready' && (
        <>
          {(['customer', 'team'] as const).map((audience) => (
            <section class="card" key={audience}>
              <h2 class="card__title">{audience === 'customer' ? 'To customers' : 'To the team member booked'}</h2>
              <ul class="plain-list">
                {Object.entries(data.data.templates[audience]).map(([event, t]) => {
                  const key = `${audience}/${event}`;
                  return (
                    <li key={key} class="message-row">
                      {open === key ? (
                        <Editor audience={audience} event={event} template={t} placeholders={data.data.placeholders}
                                onDone={() => { setOpen(null); reload(); }} />
                      ) : (
                        <>
                          <span>
                            <strong>{NAMES[event] ?? event}</strong>{' '}
                            {!t.enabled && <span class="badge">Off</span>}
                            {t.changed && <span class="badge">Your wording</span>}
                            <div class="muted small">{t.subject}</div>
                          </span>
                          <Button onClick={() => setOpen(key)}>Edit</Button>
                        </>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </>
      )}
    </Loading>
  );
}

function Editor({ audience, event, template, placeholders, onDone }: {
  audience: string; event: string; template: Template; placeholders: Record<string, string>; onDone: () => void;
}) {
  const [subject, setSubject] = useState(template.subject);
  const [body, setBody] = useState(template.body);
  const [enabled, setEnabled] = useState(template.enabled);
  const [preview, setPreview] = useState<{ subject: string; text: string } | null>(null);
  const save = useSubmit(async () => {
    await api(`/email/templates/${audience}/${event}`, 'PUT', { subject, body, enabled });
    onDone();
  });
  const reset = async () => {
    await api(`/email/templates/${audience}/${event}`, 'DELETE');
    onDone();
  };
  const show = async () => setPreview(await api(`/email/templates/${audience}/${event}/preview`, 'POST', { subject, body }));
  return (
    <form class="form message-editor" onSubmit={save.onSubmit}>
      <h3>{NAMES[event] ?? event}</h3>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <Checkbox label="Send this email" checked={enabled} onChecked={setEnabled} />
      <Field label="Subject" value={subject} onValue={setSubject} required />
      <TextArea label="Message" value={body} onValue={setBody} rows={10} />
      <details>
        <summary class="small">Placeholders</summary>
        <dl class="facts small">
          {Object.entries(placeholders).map(([k, v]) => <div key={k}><dt><code>{`{${k}}`}</code></dt><dd>{v}</dd></div>)}
        </dl>
      </details>
      {preview && (
        <div class="inset">
          <strong>{preview.subject}</strong>
          <pre class="message-preview">{preview.text}</pre>
        </div>
      )}
      <div class="row-actions question__actions">
        <Button type="submit" variant="primary" busy={save.busy}>Save</Button>
        <Button onClick={() => void show()}>Preview</Button>
        {template.changed && <Button onClick={() => void reset()}>Standard wording</Button>}
        <Button onClick={onDone}>Close</Button>
      </div>
    </form>
  );
}
