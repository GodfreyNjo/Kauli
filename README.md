# Kauli

Kauli turns audio and video into transcripts, subtitles, captions, translations and dubbed voices. People upload a recording (or record one in the browser, or paste a video link), choose a service, and pay per audio-minute. It is live at <https://kauli-forgemedia.com>.

- **Instant AI** is processed by machines and is always labelled as AI-generated and not reviewed by a person.
- **Human review** adds an editor who checks the work against the audio, in the languages that offer it.
- The first minutes are free, there is no subscription, and prices are shown before anything is charged (US dollars, or shillings for customers in Kenya).
- Instant AI orders ship by themselves as soon as they are made; only human-review orders wait for a person.

The pipeline began as a Kiswahili ↔ English dubbing tool. It now covers 76+ spoken languages for transcription, with translation between most of them.

## What is in it

| For | What it does |
|---|---|
| **Customers** (`/account`) | Upload, record, paste a link or import from the cloud; follow the order with a progress circle that names each step (Transcribing, Translating, Dubbing); read the transcript beside the audio or video; download Word, PDF, TXT, CSV, SRT, VTT, SBV and TTML; download a video with captions burned in, including **social captions** (one big highlighted word at a time, sized for TikTok, Reels and Shorts); notes, a billing dashboard, a Workspace tab (team, shared files, integrations), API keys; a one-click unsubscribe from marketing email. |
| **Staff** (`/staff`) | Order queue, **Ereri** (the word-synced transcript editor), review and approval, customers and sign-up analysis, lifecycle emails and whether customers open them, pricing and providers, diagnostics, the blog. |
| **Visitors** | A free try-it box that needs no account (checked before anything uploads), ad landing pages for YouTube creators and podcasts (`/solutions/youtubers`, `/solutions/podcast-transcription`), service, language, region and solution pages (`/transcribe/<language>`, `/regions`, `/solutions/...`), a page for the United States (`/us`), office pages, a blog, a live demo. |

## How it is built

- **Processing pipeline** (`kauli/`): speech recognition, translation, text-to-speech and caption/subtitle formats, each behind a swappable provider with a free local stub.
- **Website** (`webapp/`): FastAPI, Jinja templates and plain browser scripts on one SQLite database. `webapp/app.py` is the large core; features live in modules that `register()` themselves at the bottom of it.
- **Payments**: Paystack. Cards everywhere; Apple Pay outside Kenya on devices that have it; M-Pesa and Airtel Money only for visits from Kenya. Bank transfer is a manual option.
- **Email**: Brevo. **Analytics**: Google Analytics.
- **Hosting**: one server running Docker behind a security network, with nightly backups to object storage.
- **Upload safety**: every upload is checked by type, signature, an always-on malware scanner (about a second a file) and a content-safety scan, and its metadata is stripped.

`manifest.json` still records every order's work (transcript, translation, edits). Any stage can be re-run against it, and the editor reads and writes it.

## Run it on your machine

```bash
git clone https://github.com/GodfreyNjo/Kauli.git && cd Kauli
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env            # every key is optional; the comments say what each unlocks
uvicorn webapp.app:app --reload --port 8000
```

Without any keys the stub providers run, so you can walk the whole flow offline. `ffmpeg` is needed for audio and video work.

Check the processing pipeline from the command line:

```bash
python -m kauli.cli run /dev/null -o ./output --asr stub --mt stub --tts stub
python -m kauli.cli report ./output/manifest.json
```

## Before you commit

```bash
bash scripts/check.sh          # quality gate, the busiest tests, then the whole suite
bash scripts/check.sh fast     # skips the whole suite
```

- **The quality gate** (`scripts/quality_gate.py`) is a ratchet: new code meets the full standard (120-character lines, short functions, low complexity), and old shortcomings may stay but never grow. `quality-baseline.json` is the record.
- **GitHub Actions** runs the same gate and the whole test suite on every push and pull request (`.github/workflows`). A failing check must be fixed before deploying.
- **Tests** (`tests/`, about 140 files) never read your real `.env`; a test that needs a setting sets it itself.

## Deploying

A push to `main` deploys: once GitHub's checks pass, the server builds the new version, waits for running orders, backs up the database, switches over and rolls back by itself if the new version does not answer. The full procedure and the checks to run afterwards are in the engineering guide, [Deploying](webapp/staff_docs/engineering/05-deploying.md).

## Where to read next

The engineering guide lives in `webapp/staff_docs/engineering/` and is also shown to staff in the app:

1. [Start here](webapp/staff_docs/engineering/00-start-here.md)
2. [Architecture](webapp/staff_docs/engineering/01-architecture.md)
3. [Coding standards](webapp/staff_docs/engineering/02-coding-standards.md)
4. [Working on the code](webapp/staff_docs/engineering/03-working-on-the-code.md)
5. [Diagnostics runbook](webapp/staff_docs/engineering/04-diagnostics-runbook.md)
6. [Decision log](webapp/staff_docs/engineering/06-decision-log.md): the decisions a newcomer would otherwise reverse by accident
7. [Module map](webapp/staff_docs/engineering/08-module-map.md): every module in one line, generated from the code
8. [Security and compliance](webapp/staff_docs/engineering/09-security-and-compliance.md): every control, what is still open, and what to do in a breach

`06-platform-roadmap.md` is the early plan for growing from a one-person pipeline to a client-facing platform. Much of it has since been built, so read it as history and for its "build the manual version first" thinking.

## House rules

- **Spend nothing you do not have to.** Every provider has a free local option; move a stage to a paid one only when it beats the free one on your own audio.
- No discounts or percentage coupons: the free minutes are the only free offer.
- Instant AI is always labelled; emails to customers are signed "Kauli Team".
- Secrets never go in code, docs, chat or commits. Never commit `.env`, customer audio, `output/` or `marketing/` media.
- Every human edit is training data. Keep every manifest.
