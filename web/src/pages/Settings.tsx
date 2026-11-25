/**
 * BookingStudio ·
 * web/src/pages/Settings.tsx
 *
 * Settings, one tab per area. Only the owner changes them; everyone else sees the team.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import type { JSX } from 'preact';
import { navigate } from '../router';
import { useIsOwner } from '../session';
import { AuditTab } from '../settings/Audit';
import { BackupTab } from '../settings/Backup';
import { BookingPageTab } from '../settings/BookingPage';
import { EmailTab, SendingProblems } from '../settings/Email';
import { IntegrationsTab } from '../settings/Integrations';
import { MessagesTab } from '../settings/Messages';
import { OrganisationTab } from '../settings/Organisation';
import { SecurityTab } from '../settings/Security';
import { TeamTab } from '../settings/Team';
import { PageHeader } from '../ui';

interface Tab {
  slug: string;
  label: string;
  owner: boolean;
  render: () => JSX.Element;
}

const TABS: Tab[] = [
  { slug: 'organisation', label: 'Organisation', owner: true, render: () => <OrganisationTab /> },
  { slug: 'team', label: 'Team', owner: false, render: () => <TeamTab /> },
  { slug: 'booking-page', label: 'Booking page', owner: false, render: () => <BookingPageTab /> },
  { slug: 'email', label: 'Email', owner: true, render: () => <><EmailTab /><SendingProblems /></> },
  { slug: 'messages', label: 'Messages', owner: true, render: () => <MessagesTab /> },
  { slug: 'integrations', label: 'Integrations', owner: true, render: () => <IntegrationsTab /> },
  { slug: 'security', label: 'Security', owner: true, render: () => <SecurityTab /> },
  { slug: 'backup', label: 'Backup', owner: true, render: () => <BackupTab /> },
  { slug: 'audit', label: 'Audit log', owner: true, render: () => <AuditTab /> },
];

export function SettingsPage({ tab }: { tab?: string }) {
  const owner = useIsOwner();
  const tabs = TABS.filter((t) => owner || !t.owner);
  const current = tabs.find((t) => t.slug === tab) ?? tabs[0]!;
  return (
    <>
      <PageHeader title="Settings" intro={owner ? undefined : 'Only the owner can change settings.'} />
      <div class="tabs" role="tablist">
        {tabs.map((t) => (
          <button
            key={t.slug}
            type="button"
            role="tab"
            aria-selected={t === current}
            class={t === current ? 'is-active' : ''}
            onClick={() => navigate(`/settings/${t.slug}`)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div class="settings">{current.render()}</div>
    </>
  );
}
