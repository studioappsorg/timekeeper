/**
 * Timekeeper ·
 * web/src/main.tsx
 *
 * Copyright (c) 2026 Gavin Melhuish
 * MIT License; see LICENSE in the project root.
 * SPDX-License-Identifier: MIT
 */

import { render } from 'preact';
import { configureUi } from '@studioapps/ui';
import { App } from './app';
import { BASE, navigate } from './router';
import { startTheme } from './theme';

configureUi({ navigate, prefsPrefix: 'tk_ui_', basePath: BASE });
startTheme();
render(<App />, document.getElementById('app')!);
