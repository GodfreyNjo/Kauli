# Security and compliance

What protects customers' recordings and accounts, where each control lives, and what is still open. Keep this page honest: a control is listed as in place only when the code or the server does it today. **Kauli itself is not SOC 2 or ISO 27001 certified**; the security network in front of the site is. Never say otherwise to a customer.

## Uploads (files and video links)

| Control | Where |
|---|---|
| File names: percent-decoded, null bytes, control and hidden direction characters refused, extension allowlist; stored under a random id, the original name only in the database | `upload_security.clean_name`, `safe_stored_filename` |
| Contents: magic-byte signature, then ffprobe must find a real audio or video stream | `sniff_container`, `probe_media` |
| ffprobe and ffmpeg may read only the local file (`-protocol_whitelist file,pipe`), with a 3 GB memory and a CPU-time ceiling per run | `upload_security.SAFE_INPUT`, `_limits` |
| Malware scan by the always-on `clamd` (about a second), falling back to `clamscan`, never skipped | `scan_for_malware`, Dockerfile |
| Content-safety scan of video frames (holds the order for a person, never auto-rejects) | `scan_video_for_explicit_content` |
| Metadata, chapters, subtitle and data streams stripped by a re-mux | `sanitize_media_copy` |
| Size: 2 GB per file, streamed to disk; storage upload links are signed for the exact size (storage refuses any other) and last 15 minutes | `stream_save_with_limits`, `r2_uploads.generate_presigned_put` |
| Storage keys are random ids; only keys of that form are ever read or deleted (the bucket also holds backups), and a key is tied to the account that asked for it | `r2_uploads.is_upload_key`, `belongs_to` |
| Free try without an account: checked before upload, signed single-use pass, three a day per address, cancel cleans everything | `guest_try.py`, `guest_limits.py`, `guest_cleanup.py` |
| Video links: known sites only, no sign-in details or odd ports, the host must resolve only to public addresses, no download bigger than an upload | `video_links.site_for`, `public_host`, `YT_DLP_EXTRACTOR_ARGS` |
| Uploads are kept outside the web folder; nothing under `webapp/data` is served directly, and no uploaded file is ever executed | `app.mount("/static", ...)` only |

## Accounts and access

| Control | Where |
|---|---|
| Two-factor sign-in (authenticator app) with backup codes | `supabase_auth.py`, Settings > Security |
| Sign-ins are server-side records: sign out a device remotely | `sessions.py` |
| "Confirm it is you" before keys, team changes, closing the account | `sudo_mode.py` (see the account-area page) |
| Session cookie: signed, HttpOnly, Secure in production (`KAULI_HTTPS_ONLY_COOKIES=1`), SameSite=Lax, idle timeout | `SessionMiddleware` in `app.py` |
| Roles: client, staff (admins are staff with `is_admin`), voice actor; every order route checks the order belongs to the account | the top of each route; tests in `tests/` |
| Staff views of customers' files are logged (order page, editor, source audio, downloads), once per person and order per 10 minutes | `access_audit.py` → `/staff/security`, kind "staff_viewed_order" |
| Voice-cloning consent: on the order and in the append-only event log (who, when, from where, what was agreed) | `access_audit.consent` |

## Integrations, API and webhooks

| Control | Where |
|---|---|
| API keys: created and revoked by the customer behind "confirm it is you", shown once, stored hashed | Settings > Integrations |
| OAuth tokens encrypted at rest (Fernet): every integration connected from the Integrations tab, Notion, and YouTube from 2026-11-19 (old rows are sealed at start-up) | `connections._enc`, `token_vault.py` |
| Incoming webhooks are signature-checked (Paystack, the meeting bot, Calendly); a payment is believed only from a verified webhook or a server-side check with Paystack | `billing.paystack_verify_webhook_signature`, `meeting_bot.verify_webhook` |
| Outgoing webhooks are signed (`X-Kauli-Signature`, with a timestamp) and never follow redirects | `app.py` webhook sender, `staff_integrations.py` |

## The site

| Control | Where |
|---|---|
| Content Security Policy, `frame-ancestors 'none'`, `X-Frame-Options: DENY`, HSTS, no-sniff | `app.py` security headers |
| CSRF: the session cookie is SameSite=Lax, so a form on another site cannot post with it; destructive actions also ask "confirm it is you" | `SessionMiddleware`, `sudo_mode.py` |
| Templates escape everything by default; transcripts and subtitles are text, never HTML | Jinja autoescape |
| The container listens only on the server's loopback address; the security network's tunnel is the only way in, with its DDoS protection and TLS | Deploying page |
| Security scans in CI: `pip-audit` (dependencies) and `bandit` (code), report-only for now | `.github/workflows/ci.yml` |
| Content reports and takedowns: `/report` for anyone, Staff > Reports to decide and record | `content_reports.py` |

## Still open (in order of value)

1. **transformers 4.57.6 has published advisories** (pip-audit, 2026-11-19). The fix is a major version (5.x), which the voice-cloning and content-safety models must be re-tested against before it ships.
2. **Encryption at rest for recordings.** Files are on the server's disk unencrypted. The practical step is an encrypted volume on the server (LUKS) for `webapp/data`; app-level encryption would have to decrypt every file for ffmpeg.
3. **Two-factor is optional for staff.** Make it required for every staff account (enforce in `current_user` for `role == "staff"`), after every current staff member has set it up.
4. **Editors see every order.** Review access is by role, not by assignment. Limiting an editor to the orders assigned to them, and ending access when the order ships, needs an assignment table.
5. **Secrets live in the server's `.env`** (readable only by root). A secrets manager is the next step; `KAULI_TOKEN_KEY` is already separate so it can move first.
6. **Dependencies are not pinned to exact versions.** `pip freeze` from the running container is the starting lock file; install from it in the Dockerfile once a build has been tested with it.
7. **Workers share the web container.** ffmpeg runs with protocol and resource limits, but not in its own network-less container.
8. **No alerting on unusual volume** (a sudden spike of orders, exports or sign-ins). The events are logged; an hourly check that emails the team is the next step.
9. **Dubbed audio is not watermarked.**
10. **The older Slack and Teams webhook addresses saved in Settings are stored as plain text** (the ones connected from the Integrations tab are encrypted). Seal them with `token_vault` and open them where they are sent.
11. **No separate CSRF token or origin check**: SameSite=Lax is the protection. An origin check on POSTs (skipping `/webhooks/` and `/api/`) is a cheap second layer.

## If there is a breach

A breach is any unauthorised access to, or loss of, customer data: a leaked key, a file sent to the wrong person, a lost backup.

1. **Contain it at once:** revoke the key or token, sign out the sessions (`/settings/sessions`, or revoke rows in `user_sessions`), take the affected page down. Do not delete evidence: copy the relevant `security_events`, `app_errors` and container logs first.
2. **Tell the owner straight away**, with what is known and what is not.
3. **Work out who is affected and what data**, from the logs and the database (read-only, see the runbook).
4. **Notify within 72 hours** of becoming aware: the Office of the Data Protection Commissioner (Kenya Data Protection Act, section 43), and the relevant EU authority when EU residents are affected (GDPR article 33). Tell affected customers without undue delay when the breach is likely to put them at risk, in plain words: what happened, what data, what we have done, what they should do.
5. **Write it up**: timeline, cause, the fix, and the test or check that would have caught it. Add a decision-log entry if the fix changes how the system works.

Data Processing Agreements, the Privacy Policy and any compliance claim are legal documents: changes to them go through the owner and a lawyer, never only through code.
