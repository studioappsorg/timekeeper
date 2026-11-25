# BookingStudio web app

Preact and TypeScript, bundled with esbuild into `dist/`, which the server serves.

```sh
npm ci
npm run build       # or: npm run dev (rebuild on save)
npm run typecheck
npm test            # unit tests in tests/, with Node's own test runner
```

`src/public/` is what customers see (booking pages, manage links); everything else is the team's
app. `src/embed.js` is the script websites paste in to show a booking page.
