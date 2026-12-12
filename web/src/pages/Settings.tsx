/**
 * Bookings ·
 * web/src/pages/Settings.tsx
 *
 * Settings, one tab per area. Only the owner changes them; everyone else sees the team.
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Tabs, type Tab } from '@studioapps/ui';
import { api } from '../api';
import { HUB, usePath } from '../router';
import { useIsOwner } from '../session';
import { AuditTab } from '../settings/Audit';
import { BackupTab } from '../settings/Backup';
import { BookingPageTab } from '../settings/BookingPage';
import { EmailTab, SendingProblems } from '../settings/Email';
import { IntegrationsTab } from '../settings/Integrations';
import { MessagesTab } from '../settings/Messages';
import { OrganisationTab } from '../settings/Organisation';
import { RoomsTab } from '../settings/Rooms';
import { SecurityTab } from '../settings/Security';
import { TeamTab } from '../settings/Team';
import { PageHeader, useLoad } from '../ui';
import { You } from './Account';

export function SettingsPage() {
  const owner = useIsOwner();
  const path = usePath();
  const [problems] = useLoad(() => (owner ? api<{ data: unknown[] }>('/email/problems') : Promise.resolve({ data: [] })));
  const unsent = path === '/settings/unsent' || (problems.state === 'ready' && problems.data.data.length > 0);
  const when = (show: boolean, ...tab: Tab): Tab[] => (show ? [tab] : []);
  // Behind StudioHub, people, sign-in and email are set up there, once for every app.
  const tabs: Tab[] = [
    ...when(owner, '/settings', 'Business', () => <OrganisationTab />),
    ...when(HUB, '/settings/you', 'You', () => <You />),
    ...when(!HUB, '/settings/team', 'Team', () => <TeamTab />),
    ...when(true, '/settings/booking-page', 'Booking page', () => <BookingPageTab />),
    ...when(owner, '/settings/rooms', 'Rooms', () => <RoomsTab />),
    ...when(owner && !HUB, '/settings/email', 'Email', () => <EmailTab />),
    ...when(owner && unsent, '/settings/unsent', 'Not sent', () => <SendingProblems />),
    ...when(owner, '/settings/messages', 'Messages', () => <MessagesTab />),
    ...when(owner, '/settings/integrations', 'Connections', () => <IntegrationsTab />),
    ...when(owner && !HUB, '/settings/security', 'Security', () => <SecurityTab />),
    ...when(owner, '/settings/backup', 'Backup', () => <BackupTab />),
    ...when(owner, '/settings/audit', 'History', () => <AuditTab />),
  ];
  return (
    <>
      <PageHeader title="Settings" />
      <Tabs label="Settings" tabs={tabs} address={path} />
    </>
  );
}
