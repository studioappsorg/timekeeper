/**
 * BookingStudio ·
 * web/src/pages/Types.tsx
 *
 * Booking types: the list, and the editor for one.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { useState } from 'preact/hooks';
import {
  api,
  type Availability,
  type BookingType,
  type BookingTypeFields,
  type LocationKind,
  type Question,
  type QuestionKind,
  type TeamMember,
} from '../api';
import { LOCATION, notice, NOTICE_CHOICES, QUESTION } from '../labels';
import { href, Link, navigate } from '../router';
import { useIsOwner, useSession } from '../session';
import { duration } from '../time';
import { Button, Checkbox, CopyText, describe, EmptyState, Field, Loading, Notice, PageHeader, Select, TextArea, useLoad, useSubmit } from '../ui';

export function Types() {
  const { session } = useSession();
  const owner = useIsOwner();
  const [everyone, setEveryone] = useState(false);
  const [types, reload] = useLoad(() => api<{ data: BookingType[] }>(`/types${everyone ? '?everyone=true' : ''}`), [everyone]);
  const [problem, setProblem] = useState<string | null>(null);
  const act = (promise: Promise<unknown>) => {
    setProblem(null);
    promise.then(reload).catch((e: unknown) => setProblem(describe(e)));
  };
  const save = (t: BookingType, patch: Partial<BookingTypeFields>) => {
    const { id, user_id: _u, position: _p, user_name: _n, user_slug: _s, created_at: _c, updated_at: _up, ...fields } = t;
    act(api(`/types/${id}`, 'PUT', { ...fields, ...patch }));
  };
  return (
    <>
      <PageHeader
        title="Booking types"
        intro="What customers can book: how long, where, and what you ask them."
        actions={
          <>
            {owner && (
              <Button onClick={() => setEveryone(!everyone)}>{everyone ? 'Show just mine' : 'Show the whole team'}</Button>
            )}
            <Link href="/types/new" class="btn btn--primary">New booking type</Link>
          </>
        }
      />
      {problem && <Notice tone="error">{problem}</Notice>}
      <Loading result={types}>
        {() => types.state === 'ready' && (types.data.data.length === 0 ? (
          <EmptyState title="No booking types yet">
            <p>Make one to get a link customers can book with.</p>
            <p><Link href="/types/new" class="btn btn--primary">New booking type</Link></p>
          </EmptyState>
        ) : (
          <div class="type-list">
            {types.data.data.map((t) => {
              const slug = t.user_slug ?? session.user.slug;
              const link = `${location.origin}${href(`/book/${slug}/${t.slug}`)}`;
              return (
                <article key={t.id} class={`type-card${t.active ? '' : ' is-off'}`} style={{ '--type-colour': t.colour }}>
                  <div class="type-card__main">
                    <h2><Link href={`/types/${t.id}`}>{t.name}</Link></h2>
                    <p class="muted small">
                      {[duration(t.duration), ...t.durations.map(duration)].join(' / ')} · {LOCATION[t.location_kind]}
                      {t.requires_approval && ' · needs approval'}
                      {t.hidden && ' · not listed'}
                      {everyone && t.user_name && ` · ${t.user_name}`}
                    </p>
                    {t.active ? <CopyText text={link} /> : <span class="badge">Switched off</span>}
                  </div>
                  <div class="row-actions">
                    <a class="btn" href={href(`/book/${slug}/${t.slug}`)} target="_blank" rel="noopener">View</a>
                    <Button onClick={() => save(t, { active: !t.active })}>{t.active ? 'Switch off' : 'Switch on'}</Button>
                    <Button onClick={() => act(api<BookingType>(`/types/${t.id}/duplicate`, 'POST'))}>Copy</Button>
                  </div>
                </article>
              );
            })}
          </div>
        ))}
      </Loading>
    </>
  );
}

const DEFAULTS: BookingTypeFields = {
  name: '', slug: '', description: '', colour: '#2f7a68', duration: 30, durations: [], location_kind: 'jitsi',
  location_value: '', phone_direction: 'we_call', buffer_before: 0, buffer_after: 0, min_notice: 240,
  max_days_ahead: 60, slot_interval: null, daily_cap: null, schedule_id: null, requires_approval: false,
  questions: [], instructions: '', form_link: '', newsletter: false, reminders: [1440], allow_cancel: true,
  allow_reschedule: true, change_notice: 1440, active: true, hidden: false,
};

const COLOURS = ['#2f7a68', '#3b7dd8', '#7b5cc4', '#c4507a', '#d17a2f', '#8a8f2f', '#4a5568'];
const LENGTHS = [15, 20, 30, 45, 60, 75, 90, 120, 180];

export function TypeEditor({ id }: { id?: string }) {
  const [loaded] = useLoad(() => (id ? api<BookingType>(`/types/${id}`) : Promise.resolve(null)), [id]);
  return (
    <Loading result={loaded}>
      {() => loaded.state === 'ready' && <TypeForm existing={loaded.data} />}
    </Loading>
  );
}

function TypeForm({ existing }: { existing: BookingType | null }) {
  const { session } = useSession();
  const owner = useIsOwner();
  const [fields, setFields] = useState<BookingTypeFields>(() => {
    if (!existing) return { ...DEFAULTS };
    const { id: _i, user_id: _u, position: _p, created_at: _c, updated_at: _up, ...rest } = existing;
    return rest;
  });
  const [forUser, setForUser] = useState(existing?.user_id ?? session.user.id);
  const [team] = useLoad(() => (owner && !existing ? api<{ data: TeamMember[] }>('/users') : Promise.resolve({ data: [] })));
  const query = forUser === session.user.id ? '' : `?user_id=${forUser}`;
  const [schedules] = useLoad(() => api<Availability>(`/availability${query}`), [query]);
  const set = (patch: Partial<BookingTypeFields>) => setFields({ ...fields, ...patch });
  const { busy, error, onSubmit } = useSubmit(async () => {
    const saved = existing
      ? await api<BookingType>(`/types/${existing.id}`, 'PUT', fields)
      : await api<BookingType>(`/types${query}`, 'POST', fields);
    navigate(`/types/${saved.id}?saved=1`, { replace: !existing });
    if (existing) setFields({ ...fields, slug: saved.slug });
  });
  const remove = () => {
    if (!existing || !confirm(`Remove “${existing.name}”? Bookings already made with it stay.`)) return;
    api(`/types/${existing.id}`, 'DELETE').then(() => navigate('/types')).catch((e: unknown) => alert(describe(e)));
  };
  const justSaved = new URLSearchParams(location.search).get('saved') === '1';
  const people = team.state === 'ready' ? team.data.data.filter((m) => m.active) : [];

  return (
    <form onSubmit={onSubmit}>
      <PageHeader
        title={existing ? existing.name : 'New booking type'}
        actions={<Link href="/types" class="btn">Back to booking types</Link>}
      />
      {error && <Notice tone="error">{error}</Notice>}
      {justSaved && !error && <Notice tone="success">Saved.</Notice>}
      <div class="settings">
        <section class="card form-card">
          <h2>What it is</h2>
          {people.length > 1 && (
            <Select label="Who it's with" value={forUser} onValue={setForUser} options={people.map((m) => [m.id, m.name])} />
          )}
          <div class="form-grid">
            <Field label="Name" value={fields.name} onValue={(name) => set({ name })} required placeholder="Initial consultation" />
            <Field label="Address on your booking page" value={fields.slug} onValue={(slug) => set({ slug })} placeholder="Made from the name" />
          </div>
          <TextArea label="Description" value={fields.description} onValue={(description) => set({ description })} hint="Shown to customers before they book." />
          <div class="field">
            <span>Colour</span>
            <div class="swatches">
              {COLOURS.map((c) => (
                <button type="button" key={c} class={`swatch${fields.colour === c ? ' is-active' : ''}`} style={{ background: c }}
                        aria-label={`Colour ${c}`} onClick={() => set({ colour: c })} />
              ))}
            </div>
          </div>
          <div class="form-grid">
            <Select label="Length" value={String(fields.duration)} onValue={(v) => set({ duration: Number(v) })}
                    options={[...new Set([...LENGTHS, fields.duration])].sort((a, b) => a - b).map((m) => [String(m), duration(m)])} />
            <div class="field">
              <span>Customers may also choose</span>
              <div class="chips">
                {LENGTHS.filter((m) => m !== fields.duration).map((m) => (
                  <label key={m} class={`chip${fields.durations.includes(m) ? ' is-active' : ''}`}>
                    <input type="checkbox" checked={fields.durations.includes(m)} onChange={(e) => set({
                      durations: e.currentTarget.checked ? [...fields.durations, m] : fields.durations.filter((d) => d !== m),
                    })} />
                    {duration(m)}
                  </label>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section class="card form-card">
          <h2>Where</h2>
          <Select label="How you'll meet" value={fields.location_kind} onValue={(v) => set({ location_kind: v as LocationKind })}
                  options={Object.entries(LOCATION) as Array<[string, string]>} />
          {fields.location_kind === 'in_person' && (
            <TextArea label="Address" value={fields.location_value} onValue={(location_value) => set({ location_value })} rows={2} required />
          )}
          {fields.location_kind === 'phone' && (
            <>
              <Select label="Who calls" value={fields.phone_direction} onValue={(v) => set({ phone_direction: v as 'we_call' | 'they_call' })}
                      options={[['we_call', "We call the customer (we'll ask for their number)"], ['they_call', 'The customer calls us']]} />
              {fields.phone_direction === 'they_call' && (
                <Field label="Number to call" value={fields.location_value} onValue={(location_value) => set({ location_value })} required />
              )}
            </>
          )}
          {fields.location_kind === 'url' && (
            <Field label="Meeting address" type="url" value={fields.location_value} onValue={(location_value) => set({ location_value })}
                   placeholder="https://zoom.us/j/…" hint="Your Zoom, Teams or Google Meet link. Sent to customers once booked." required />
          )}
          {fields.location_kind === 'jitsi' && (
            <p class="hint">Each booking gets its own private video room, sent to the customer once booked.</p>
          )}
          {fields.location_kind === 'ask' && (
            <p class="hint">Customers type where they'd like to meet, or the number to call them on.</p>
          )}
        </section>

        <section class="card form-card">
          <h2>When</h2>
          <Loading result={schedules}>
            {() => schedules.state === 'ready' && schedules.data.schedules.length > 1 ? (
              <Select label="Hours" value={fields.schedule_id ?? ''} onValue={(v) => set({ schedule_id: v || null })}
                      options={[['', 'Default hours'], ...schedules.data.schedules.map((s): [string, string] => [s.id, s.name])]} />
            ) : (
              <p class="hint">Uses your hours from <Link href="/availability">Availability</Link>.</p>
            )}
          </Loading>
          <div class="form-grid">
            <Select label="Least notice" value={String(fields.min_notice)} onValue={(v) => set({ min_notice: Number(v) })}
                    options={withCurrent(NOTICE_CHOICES, fields.min_notice).map(([m, l]) => [String(m), l])} />
            <Select label="Furthest ahead" value={String(fields.max_days_ahead)} onValue={(v) => set({ max_days_ahead: Number(v) })}
                    options={[[7, '1 week'], [14, '2 weeks'], [30, '30 days'], [60, '60 days'], [90, '90 days'], [180, '6 months'], [365, '1 year'],
                      ...(([7, 14, 30, 60, 90, 180, 365].includes(fields.max_days_ahead)) ? [] : [[fields.max_days_ahead, `${fields.max_days_ahead} days`]])]
                      .map(([d, l]) => [String(d), String(l)])} />
            <Select label="Free time before" value={String(fields.buffer_before)} onValue={(v) => set({ buffer_before: Number(v) })}
                    options={[0, 5, 10, 15, 30, 45, 60].map((m) => [String(m), m ? duration(m) : 'None'])} />
            <Select label="Free time after" value={String(fields.buffer_after)} onValue={(v) => set({ buffer_after: Number(v) })}
                    options={[0, 5, 10, 15, 30, 45, 60].map((m) => [String(m), m ? duration(m) : 'None'])} />
            <Select label="Start times every" value={String(fields.slot_interval ?? '')} onValue={(v) => set({ slot_interval: v ? Number(v) : null })}
                    options={[['', `${duration(fields.duration)} (its length)`], ...[15, 30, 60].filter((m) => m !== fields.duration).map((m): [string, string] => [String(m), duration(m)])]} />
            <Field label="Most a day" type="number" value={fields.daily_cap ? String(fields.daily_cap) : ''} onValue={(v) => set({ daily_cap: v ? Number(v) : null })} placeholder="No limit" />
          </div>
        </section>

        <QuestionsEditor questions={fields.questions} onChange={(questions) => set({ questions })} />

        <section class="card form-card">
          <h2>After booking</h2>
          <Checkbox label="I approve each booking first" hint="Customers get a 'request received' email; it's confirmed once you approve it." checked={fields.requires_approval} onChecked={(requires_approval) => set({ requires_approval })} />
          <TextArea label="Instructions" value={fields.instructions} onValue={(instructions) => set({ instructions })} hint="Shown after booking and in the confirmation email: parking, what to bring." />
          <Field label="Form to fill in beforehand" type="url" value={fields.form_link} onValue={(form_link) => set({ form_link })} placeholder="https://…" hint="A FormStudio (or any) form link, included in the confirmation." />
          <div class="form-grid">
            <Select label="Reminder email" value={String(fields.reminders[0] ?? 0)} onValue={(v) => set({ reminders: v === '0' ? [] : [Number(v), ...fields.reminders.slice(1)] })}
                    options={[['0', 'None'], ['60', '1 hour before'], ['120', '2 hours before'], ['1440', '1 day before'], ['2880', '2 days before'], ['10080', '1 week before']]} />
            <Select label="Second reminder" value={String(fields.reminders[1] ?? 0)} onValue={(v) => set({ reminders: [fields.reminders[0] ?? 1440, ...(v === '0' ? [] : [Number(v)])] })}
                    options={[['0', 'None'], ['60', '1 hour before'], ['120', '2 hours before'], ['1440', '1 day before']]} />
          </div>
          <Checkbox label="Customers can cancel online" checked={fields.allow_cancel} onChecked={(allow_cancel) => set({ allow_cancel })} />
          <Checkbox label="Customers can reschedule online" checked={fields.allow_reschedule} onChecked={(allow_reschedule) => set({ allow_reschedule })} />
          {(fields.allow_cancel || fields.allow_reschedule) && (
            <Select label="Up until" value={String(fields.change_notice)} onValue={(v) => set({ change_notice: Number(v) })}
                    options={withCurrent(NOTICE_CHOICES, fields.change_notice).map(([m, l]) => [String(m), m ? `${l} before` : 'The start'])} />
          )}
          <Checkbox label="Offer to join our newsletter (MailStudio)" hint="An unticked box on the booking form. Set up MailStudio in Settings → Integrations." checked={fields.newsletter} onChecked={(newsletter) => set({ newsletter })} />
        </section>

        <section class="card form-card">
          <h2>Who sees it</h2>
          <Checkbox label="Bookable" hint="Switch off to stop new bookings; existing ones stay." checked={fields.active} onChecked={(active) => set({ active })} />
          <Checkbox label="Only by its own link" hint="Not listed on your booking page." checked={fields.hidden} onChecked={(hidden) => set({ hidden })} />
        </section>
      </div>
      <div class="sticky-actions">
        <Button type="submit" variant="primary" busy={busy}>{existing ? 'Save' : 'Create booking type'}</Button>
        {existing && <Button variant="danger" onClick={remove}>Remove</Button>}
      </div>
    </form>
  );
}

function withCurrent(choices: Array<[number, string]>, current: number): Array<[number, string]> {
  return choices.some(([m]) => m === current) ? choices : [...choices, [current, notice(current)]];
}

const PRESETS: Array<{ label: string; questions: Question[] }> = [
  {
    label: 'Phone number',
    questions: [{ id: 'phone', label: 'Phone number', kind: 'phone', required: true, options: [], help: '' }],
  },
  {
    label: 'Birth details (astrology)',
    questions: [
      { id: 'birth_date', label: 'Date of birth', kind: 'date', required: true, options: [], help: '' },
      { id: 'birth_time', label: 'Time of birth', kind: 'time', required: false, options: [], help: 'As exact as you know it. Leave blank if unknown.' },
      { id: 'birth_place', label: 'Place of birth', kind: 'text', required: true, options: [], help: 'Town and country.' },
    ],
  },
  {
    label: 'Reason for booking',
    questions: [{ id: 'reason', label: 'What would you like to talk about?', kind: 'long_text', required: false, options: [], help: '' }],
  },
];

function QuestionsEditor({ questions, onChange }: { questions: Question[]; onChange: (q: Question[]) => void }) {
  const update = (index: number, patch: Partial<Question>) => onChange(questions.map((q, i) => (i === index ? { ...q, ...patch } : q)));
  const fresh = (): Question => {
    let n = questions.length + 1;
    while (questions.some((q) => q.id === `q${n}`)) n++;
    return { id: `q${n}`, label: '', kind: 'text', required: false, options: [], help: '' };
  };
  const move = (index: number, by: number) => {
    const next = [...questions];
    const [item] = next.splice(index, 1);
    next.splice(index + by, 0, item!);
    onChange(next);
  };
  return (
    <section class="card form-card">
      <h2>Booking form</h2>
      <p class="muted">Name and email are always asked. Add anything else you need to know.</p>
      {questions.map((q, i) => (
        <div class="question" key={q.id}>
          <div class="form-grid">
            <Field label="Question" value={q.label} onValue={(label) => update(i, { label })} required />
            <Select label="Answer" value={q.kind} onValue={(v) => update(i, { kind: v as QuestionKind })} options={Object.entries(QUESTION) as Array<[string, string]>} />
          </div>
          {q.kind === 'choice' && (
            <label class="field">
              <span>Choices, one per line</span>
              <textarea rows={3} value={q.options.join('\n')}
                        onChange={(e) => update(i, { options: e.currentTarget.value.split('\n').map((o) => o.trim()).filter(Boolean) })} />
            </label>
          )}
          <Field label="Help text" value={q.help} onValue={(help) => update(i, { help })} placeholder="Optional" />
          <div class="row-actions question__actions">
            <Checkbox label="Required" checked={q.required} onChecked={(required) => update(i, { required })} />
            {i > 0 && <Button onClick={() => move(i, -1)}>Up</Button>}
            {i < questions.length - 1 && <Button onClick={() => move(i, 1)}>Down</Button>}
            <Button variant="danger" onClick={() => onChange(questions.filter((_, j) => j !== i))}>Remove</Button>
          </div>
        </div>
      ))}
      <div class="row-actions">
        <Button onClick={() => onChange([...questions, fresh()])}>Add a question</Button>
        {PRESETS.map((p) => (
          <Button key={p.label} onClick={() => onChange([...questions, ...p.questions.filter((n) => !questions.some((q) => q.id === n.id))])}>
            + {p.label}
          </Button>
        ))}
      </div>
    </section>
  );
}
