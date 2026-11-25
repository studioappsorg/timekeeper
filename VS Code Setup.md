# VS Code Setup

Running BookingStudio from source, for development.

## You need

- **Python 3.12 or newer** (on Windows, tick *Add python.exe to PATH* when installing).
- **Node.js 22 or newer**.
- **VS Code** with the Python extension (it offers the recommended extensions when you open the folder).

## Run it

Open the folder in VS Code, go to **Run and Debug** and press **▶ BookingStudio** (or F5).

The first time, it makes the Python environment in `.venv` and installs the web app's packages
(a minute or two). After that it starts in seconds. Everything appears in the Debug Console; the
server builds the web app, rebuilds it whenever you save, and your browser opens at
<http://localhost:8120>. Stop the debug session to stop the server. There's no second terminal.

The first visit shows the setup screen: the login you create there is the owner. Your data is
in `data/main/booking/booking.db`; delete the `data` folder to start again.

Port 8120 lets it run alongside MailStudio (8080), LedgerStudio (8090), AstrologyStudio (8100)
and FormStudio (8110).

### Python breakpoints

Once the first F5 has made `.venv`, use **Server (Python breakpoints)** to stop at breakpoints in
`server/bookingstudio`.

### Email while developing

Point Settings → Email at a local mail catcher such as Mailpit (`localhost`, port 1025, security
*None*), and every email the app sends appears there.

## Checks

**Terminal → Run Task… → check: everything (as on GitHub)** runs ruff, mypy, the server tests,
the web app's type check and its build. Or by hand:

```sh
cd server && ruff check . && ruff format --check . && mypy bookingstudio && pytest -q
cd web && npm run typecheck && npm test && npm run build
cd server && pytest -m e2e      # browser tests; needs Playwright and Chromium
```

## Settings

| Variable | Default | |
|---|---|---|
| `BOOKINGSTUDIO_DATA_DIR` | `./data` | Every account's database, the secret key and backups |
| `BOOKINGSTUDIO_BASE_URL` | `http://localhost:8080` | The public address (links in emails) |
| `BOOKINGSTUDIO_ACCOUNT` | `main` | A self-hosted install's one account |
| `BOOKINGSTUDIO_HOSTED` | off | One install for many accounts (see docs/hosting.md) |
| `BOOKINGSTUDIO_WORKER` | `1` | `0` stops the background worker (emails, reminders, calendars) |
| `BOOKINGSTUDIO_PORT` | `8120` | F5's port |
