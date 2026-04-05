# Personal Productivity Dashboard

A lightweight productivity dashboard built with Python, HTML, CSS, JavaScript, and SQLite.

## Pages

- Dashboard
- Tasks
- Habits
- Goals
- Analytics

## Features

- Login and signup pages with password hashing
- Optional Google sign-in with verified Google email
- Root route sends users straight to login or dashboard
- Email normalization and stronger password rules
- Remember me login support
- Real SMTP-based email actions for summary and pending reminders
- Reminder settings page for daily pending-work alerts at 8 AM or 8 PM
- Add, edit, complete, and delete tasks
- Add habits and mark daily completion
- Add goals and update progress
- View dashboard summaries and analytics
- Calendar task creation and shared data across all pages
- Automatic refresh on app pages for near real-time updates

## Run the project

```powershell
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000)

## Verify the project

```powershell
python -m unittest -v
```

## Email reminder setup

Set these environment variables before starting the app:

```powershell
$env:PPD_SMTP_HOST="smtp.gmail.com"
$env:PPD_SMTP_PORT="587"
$env:PPD_SMTP_USER="your-email@gmail.com"
$env:PPD_SMTP_PASS="your-app-password"
$env:PPD_EMAIL_FROM="your-email@gmail.com"
```

Optional:

```powershell
$env:PPD_SMTP_USE_TLS="true"
```

Or save the same values in a local file:

- `instance/email.local.json`
- Start from `instance/email.local.example.json`

Example:

```json
{
  "host": "smtp.gmail.com",
  "port": 587,
  "username": "your-email@gmail.com",
  "password": "your-app-password",
  "sender": "your-email@gmail.com",
  "use_tls": true
}
```

How it works:

- The Notifications page can now send real summary and pending-task emails.
- The Settings page lets you enable one automatic pending reminder per day at `08:00 AM` or `08:00 PM`.
- A background scheduler starts with `python app.py` and checks every minute for reminders to send while the server is running.
- If the app is started after `08:00 AM` or `08:00 PM`, it will still send that day's pending reminder on the first eligible check after the scheduled time.

## Google login setup

Set these environment variables before starting the app:

```powershell
$env:PPD_GOOGLE_CLIENT_ID="your-google-client-id"
$env:PPD_GOOGLE_CLIENT_SECRET="your-google-client-secret"
$env:PPD_GOOGLE_REDIRECT_URI="http://127.0.0.1:5000/auth/google/callback"
```

Or save the same values in:

- `instance/google_oauth.local.json`
- Start from `instance/google_oauth.local.example.json`

Example:

```json
{
  "client_id": "your-google-client-id",
  "client_secret": "your-google-client-secret",
  "redirect_uri": "http://127.0.0.1:5000/auth/google/callback"
}
```

Notes:

- In Google Cloud Console, add the same callback URL to your authorized redirect URIs.
- Google sign-in only appears on the auth page when these values are configured.
- Local password login still works for existing accounts.

## Authentication security

- Passwords use PBKDF2-SHA256 hashing and older hashes are upgraded on successful login.
- Passwords now require uppercase, lowercase, number, and special character.
- Login errors use a generic invalid-credentials message instead of revealing whether an email exists.
- Session cookies support the `Secure` flag when `PPD_COOKIE_SECURE=true`.
- Security response headers are sent on app pages, assets, and redirects.
- Google login uses Google's verified email claim.
- Local email/password signups validate email format, but they do not prove mailbox ownership unless you add an email verification flow later.

## Data storage

- User data is stored locally in SQLite at `instance/database.db`.
- Local secret files such as `instance/email.local.json` and `instance/google_oauth.local.json` are intentionally ignored by git and should never be committed.

## Project structure

- `app.py` - thin entrypoint that starts the server
- `ppd/config.py` - paths, host/port, navigation config
- `ppd/db.py` - SQLite setup and query helpers
- `ppd/auth.py` - password, session, and cookie helpers
- `ppd/pages.py` - page rendering and dashboard/task/goal/habit/calendar analytics views
- `ppd/handler.py` - HTTP routing and form actions
- `ppd/utils.py` - shared utility helpers
- `templates/` - HTML templates for auth and app pages
- `static/style.css` - styling
- `static/script.js` - frontend interactions and animations
- `instance/database.db` - SQLite database

## Notes

- No Flask or extra packages are required
- All pages are connected with one simple Python server
- Data is stored in `instance/database.db`
