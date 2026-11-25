/**
 * BookingStudio ·
 * web/src/pages/NotFound.tsx
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { Link } from '../router';
import { EmptyState } from '../ui';

export function NotFound() {
  return (
    <EmptyState title="Nothing here">
      <p>
        That page doesn't exist. <Link href="/">Go to your bookings</Link>
      </p>
    </EmptyState>
  );
}
