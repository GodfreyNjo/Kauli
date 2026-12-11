# Module map

Every Python module, with the first sentence of its own description. This page is **generated** by
`scripts/generate_module_map.py` from the modules' docstrings. Do not edit it by hand: improve the module's
docstring instead, then run the script.

## The website and its background work (`webapp/`)

| Module | Lines | What it is for |
|---|---:|---|
| `access_audit.py` | 81 | Who looked at a customer's recording, and who confirmed consent to clone a voice: both go to security_events |
| `account_closure.py` | 144 | Closing an account, done respectfully: one self-serve page (no call or email needed), a one-question survey that is optional, an honest alternative for whatever the reason is, a plain "what happens ne... |
| `account_hub.py` | 1367 | The customer-account tools beyond orders: AI Notes, Analytics, the team Workspace, Custom vocabulary, Plans, Rewards (referrals), Integrations, the help Assistant with hand-off to the team, and the st... |
| `account_security.py` | 120 | The account-security pages: where you are signed in, and confirming it is you before something sensitive |
| `app.py` | 12420 | The Kauli website and portals: every page and API route, and the wiring of all the other modules |
| `assistant_core.py` | 225 | The Kauli assistant's brain: what it knows, what it will not talk about, when a person has to step in, and the one inbox it feeds |
| `auth_messages.py` | 26 | What the sign-in page says when a password sign-in fails, in words that tell the person what to do next |
| `billing.py` | 1036 | Pricing, currency conversion, and payment provider integrations |
| `blog_ai_assist.py` | 108 | AI-assisted blog drafting for staff - the honest, human-reviewed version of the "Research Specialist / Content Writer / SEO Optimizer / Social Media Manager" pipeline a marketing doc asked for |
| `blog_audio.py` | 471 | Listenable blog posts: a narrated audio version of each post, a podcast feed for Apple Podcasts, Spotify and the rest, and the staff page that makes them |
| `blog_dubbing.py` | 168 | The guide to dubbing for film, series and other long-form work |
| `blog_faq.py` | 36 | FAQ markup for blog posts: a post with a "Frequently asked questions" section (an h2, then each question as an h3 followed by its answer in paragraphs) gets matching FAQ structured data, which search ... |
| `blog_guides.py` | 785 | Five guides written for the audiences the solution pages serve: podcasters with a website, teams that record meetings and interviews, media and broadcast partners, course creators, and NGOs and civil ... |
| `blog_images.py` | 50 | Blog cover pictures at the size a page shows them |
| `blog_language_guides.py` | 357 | Ten guides for the Swahili and Kikuyu blogs (/swahili/blog and /kikuyu/blog), five for each language |
| `blog_links.py` | 51 | Never link a visitor, or Google, to an article that is not published |
| `blog_repurposing.py` | 130 | A guide to content repurposing: what to make from one recording and how Kauli's services do each step |
| `blog_seed.py` | 870 | Blog posts written for US/global search intent (transcription, subtitles, translation) - the counterpart to the existing Kenya/Swahili-focused posts |
| `brand.py` | 56 | The Kauli name and logo as each reader sees them |
| `calendar_auto.py` | 160 | Kauli joins your meetings on its own: connect Google Calendar or Outlook with one click, and the notetaker is sent to every upcoming Zoom, Google Meet or Microsoft Teams call on that calendar, the way... |
| `calendar_feed.py` | 258 | Connect a Google or Outlook calendar with its private calendar link, see the next meetings that have a video link, and send Kauli to one |
| `caption_render.py` | 91 | The captioned video for a look chosen with a size and a colour (see kauli/caption_formats.py): which caption file to write and what size the finished video is, so the render in app.py stays a short li... |
| `cell_words.py` | 22 | How Ereri splits a segment's text into word cells |
| `charts.py` | 122 | Real inline SVG bar charts for staff pages - CRM (staff_leads.html) and Reports (staff_ops.html) - following the dataviz skill loaded for this work: horizontal bars (<=24px thick, 4px rounded ends), d... |
| `check_youtube.py` | 45 | Checks whether this server can fetch a YouTube link right now, and says which mitigations are configured |
| `client_view.py` | 69 | What a client sees of the original-language text |
| `cloud_import.py` | 266 | Import a recording straight from Google Drive, OneDrive or Dropbox |
| `cloud_links.py` | 94 | Turn a share link from Google Drive, OneDrive or Dropbox into an address the server can download |
| `companies.py` | 126 | Company accounts: who a client company is, who looks after it, what was agreed, and its quotes and orders |
| `connections.py` | 634 | One-click integrations: Connect, sign in on the provider's own page, "Connection successful", then a few switches |
| `content_reports.py` | 154 | Reporting content: anyone can tell us a shared page or an upload is illegal, infringes copyright, is harmful, or exposes someone's private information, and staff act on it |
| `contractor_agreement.py` | 50 | The independent contractor agreement, as the same plain blocks the sales documents use |
| `contractor_pay.py` | 143 | Paying independent contractors: per finished minute, once a month, with a statement |
| `contractors.py` | 239 | Independent contractors: the freelancers Kauli gives work to |
| `contractors_db.py` | 163 | Storage for independent contractors: what each offers, the agreement they signed and the work assigned to them |
| `db.py` | 5749 | The database: every table, its migrations, and every read and write the site makes (SQLite) |
| `delivery_pack.py` | 83 | The delivery pack of a dub: the files a production company asks for, in one download |
| `delivery_push.py` | 52 | Pushing a delivery to the client, so nobody has to come and fetch it |
| `demo_content.py` | 300 | Content for the interactive "Hear Kauli" demo (/try) |
| `demo_media.py` | 56 | The sound and picture of a demo: cutting the short clip from the prospect's file, and making the watermarked sample of each version that they watch |
| `demo_orders.py` | 51 | A version of a demo is an ordinary dubbing job on the short clip, owned by the staff member who made it: it goes through the same steps and editors as paid work, costs the prospect nothing and sends t... |
| `demos.py` | 347 | Demos for prospects who ask for one: a short piece of their own file, dubbed in several versions, so they can judge before ordering the full work |
| `demos_db.py` | 93 | Storage for client demos: the prospect, their short clip, the versions made of it and what they thought |
| `devto_publish.py` | 67 | Cross-post a Kauli blog post to DEV.to (dev.to, the Forem platform), with canonical_url pointing back to the real Kauli URL - same backlink mechanism as medium_publish.py, on a platform that's actuall... |
| `diagnostics.py` | 177 | Diagnostics: find out quickly what went wrong, and where |
| `diagnostics_routes.py` | 117 | The routes behind diagnostics and the engineering guide |
| `display.py` | 143 | Small wording helpers for what customers read: a recogniser's speaker label becomes a name a person would write |
| `draft_audio.py` | 148 | Throwing away the draft audio of a dub once the customer has it and has not asked for changes |
| `dub_flow.py` | 125 | The route a dubbing order takes, from upload to delivery: automatic where possible, a person where needed |
| `dub_languages.py` | 54 | One dub into several languages: the languages ticked under "Also dub into" in the order window |
| `dubbing_pages.py` | 226 | The dubbing page (levels, prices, how a project runs) and the quote request behind its button |
| `dubbing_services.py` | 118 | The dubbing levels Kauli sells, what each includes, what a quote charges and what the work is estimated to cost |
| `dunning.py` | 189 | When a subscription payment fails (low funds, expired card, a bank hiccup) the customer has not chosen to leave, so we do not treat them as if they had |
| `eleven_clones.py` | 48 | ElevenLabs voice clones made for one dub, and their removal |
| `email_activity.py` | 131 | Staff: did the customer get our emails, and did they open them? |
| `email_check.py` | 72 | Whether an address someone types is one we can really reach, without making them confirm it first |
| `email_prefs.py` | 109 | Unsubscribing from Kauli's emails, the way the law and the big mailbox providers expect it |
| `engagement.py` | 270 | Helping every customer, new or long-standing, get more out of Kauli: the account monitoring, pointed at ALL clients |
| `engineering_docs.py` | 42 | The engineering guide that staff read at /staff/engineering |
| `friendly_errors.py` | 62 | Bare error messages ("Order not found.") shown to a person as a page with the site around it and a way back |
| `funnel_audit.py` | 414 | Sign-up funnel audit: who signs up, how far they get, where they stop, and what staff can do to help |
| `funnel_snapshot.py` | 109 | The detailed snapshot under "What happened" in the sign-up analysis: what one customer who has not paid actually did |
| `ga_events.py` | 97 | Server-side GA4 event tracking via Measurement Protocol |
| `ga_reports.py` | 219 | Reads this site's Google Analytics 4 numbers through the GA4 Data API so staff can see how the website is doing inside Kauli (Staff > Site analytics), next to what Kauli itself knows (orders, payments... |
| `guest_cleanup.py` | 143 | Removing a free try completely, with no message to the visitor: the files, the order and the temporary guest account |
| `guest_limits.py` | 121 | Keeping the free try for the people it is meant for: limits that cannot be reset by cancelling, clearing cookies or waiting for a restart |
| `guest_try.py` | 524 | The free try-it box on the home page: send a file or a video link with no account, see a short part of the result, and open the whole thing in a free account |
| `human_review_content.py` | 145 | Content for the human-review pages: /human-review and one page per language |
| `instant_ai_release.py` | 71 | Instant AI orders ship by themselves: none waits for a person to mark it ready |
| `intake.py` | 212 | Setting up an order in the background, so nobody has to sit and wait for it |
| `integration_cards.py` | 36 | How the integration cards are dressed and laid out on the Integrations tab |
| `ip_intel.py` | 99 | Real, free datacenter/hosting-IP detection - a legitimate, honest signal that a signup or login is coming from a cloud server rather than a residential connection, without a paid IP-reputation API/Red... |
| `job_recovery.py` | 61 | Orders that were being worked on when the server restarted are picked up again, so nothing waits on staff |
| `js_strings.py` | 68 | The words the page's scripts show, in the reader's language |
| `kedapp.py` | 65 | KeDApp: the editor staff use for dubbing jobs, the way they use Ereri for transcript jobs |
| `kedapp_api.py` | 556 | KeDApp's editing API: every change a dubbing editor makes, saved the moment it is made |
| `kedapp_copy.py` | 80 | Our own copy of the video a YouTube order came from |
| `kedapp_history.py` | 86 | Undo and redo for KeDApp: the training says undo works for any action, including waveform changes, splits and merges |
| `kedapp_jobs.py` | 47 | The one thing KeDApp remembers about a dub that the order itself does not: how much care the customer asked for |
| `kedapp_media.py` | 79 | The pictures and sound KeDApp plays: the customer's video, the dub's mix and stems, and the waveforms drawn on the timeline |
| `kedapp_mixcache.py` | 243 | Keeps the dubbing editor's mix up to date without making the whole of it again after every edit |
| `kedapp_preview.py` | 96 | Hearing a voice before it is given to a speaker |
| `kedapp_render.py` | 279 | Making the audio for KeDApp: speak one line, fit it to its window, and rebuild the mixed dub |
| `kedapp_separate.py` | 94 | The voices and the background (music, applause, street noise) of a dubbing job's original, made apart |
| `kedapp_state.py` | 212 | What KeDApp's page needs to know about a job, as plain data: the lines, the speakers and their voices, the review     level, the customer's notes and glossary, and what undo can do |
| `kedapp_voices.py` | 339 | Which voice speaks a line in KeDApp, and when ElevenLabs is used |
| `language_hub_content.py` | 477 | The words on the Swahili and Kikuyu pages: /swahili, /kikuyu and the four service pages under each |
| `language_hubs.py` | 177 | The Swahili and Kikuyu pages: a hub for each language, four service pages under each, and a blog for each |
| `language_profiles.py` | 669 | What is true of each language, and where it is spoken, so each language page says something no other page says |
| `late_routes.py` | 26 | Route modules that must be registered last, in this order, so that app.py does not need a line for each |
| `lead_playbook.py` | 527 | Real, ready-to-use outreach content for the CRM's bulk-researched leads (NGOs, media houses, and future categories) - staff_lead_detail.html shows whichever stage matches the lead's own real pipeline ... |
| `legacy_orders.py` | 33 | Old orders that were parked for a staff sign-off nobody asked for |
| `legacy_paths.py` | 44 | Old addresses that still work: they send the visitor to the new one |
| `lifecycle.py` | 558 | The messages that follow a sale, each sent from the person a customer would expect to hear from: |
| `live_progress.py` | 23 | The words the order page shows while an order is being made: what it is doing right now, in one word |
| `locales.py` | 553 | Translated marketing-landing copy for the localized pages (/es, /zh, /ar ...) |
| `locations.py` | 60 | The two offices, each with a page of its own (/locations/nairobi, /locations/dallas) |
| `locked_preview.py` | 54 | What an order that is not yet unlocked shows: the whole page, with the words after the first 30 minutes hidden |
| `logging_setup.py` | 53 | Structured (JSON-lines) logging - the doc this was built against asks for a centralized aggregator (Datadog/New Relic/CloudWatch), which needs a real account/subscription this local prototype doesn't ... |
| `mailer.py` | 369 | Real outbound transactional email via Brevo's HTTP API - no SDK needed, just httpx (already a dependency, same one billing.py uses for Paystack) |
| `mcp_server.py` | 146 | Kauli's remote MCP server (Streamable HTTP, JSON responses only) |
| `media_library.py` | 288 | Staff > Resources > Media library: every video and audio piece Kauli has made, in one place, each with all of its separate audio (the full mix, the voice on its own, the music, the effects, music and ... |
| `medium_publish.py` | 81 | Cross-post a Kauli blog post to Medium, with a canonical link back to the real Kauli URL - that backlink is the actual SEO/referral point of doing this at all (a reader on Medium who clicks through, a... |
| `meeting_bot.py` | 174 | Kauli in your meetings: a bot joins a Zoom, Google Meet or Microsoft Teams call, records it, and the recording becomes an ordinary Instant AI order (transcript, preview player, downloads) when the mee... |
| `meeting_notes.py` | 86 | When a meeting Kauli attended has become a transcript, write its notes (summary, decisions, action items) without anyone asking, and, if the customer switched it on for their calendar, email those not... |
| `model_stats.py` | 229 | How the AI providers (including our own models) and the human reviewers are actually doing, for staff |
| `nav_icons.py` | 92 | Real inline SVG glyphs for the sidebar nav, replacing the old single- letter icon boxes ("O", "Q", "R"...) that read as unfinished/placeholder rather than a deliberate choice - see the Sept 2026 dashb... |
| `notifications.py` | 32 | Shared staff-notification helper - used by both app.py (order approvals, exception requests, new leads) and worker.py (background job outcomes: ready for review, dead-lettered), which can't import fro... |
| `notion_export.py` | 141 | Send a finished transcript to a customer's own Notion workspace |
| `onboarding.py` | 195 | Getting a new customer's first order ready with as little friction as possible, while keeping the platform safe |
| `order_ai_assist.py` | 164 | AI summary and Q&A for a client's own delivered order - a real Claude call grounded in that order's own final, human-reviewed transcript text, not a feature "pulled from Transkriptor": Transkriptor's ... |
| `order_delete.py` | 105 | A customer deletes an order: the recording and every file made from it go at once, like the leading services |
| `order_emails.py` | 100 | The "your order is ready" email, written the way the leading services write it |
| `order_instructions.py` | 72 | Change an order's instructions after reaching the payment page, then carry on paying |
| `order_memory.py` | 81 | The order form remembers what a person chose last time, in a cookie |
| `page_translate.py` | 541 | Every page in the visitor's own language, not just the screens we translated by hand |
| `pay_model.py` | 90 | What a piece of contractor work is worth, per finished minute |
| `pay_quote.py` | 49 | The pay model applied to a real job: what is known about its level, content and client is filled in from the project, quote and company it belongs to; staff choices come first |
| `pay_reminder.py` | 162 | The payment reminder: someone placed an order, did not pay, and was never told it is still waiting |
| `pay_retry.py` | 190 | One checkout per order: paying again is never refused, and the same order cannot be paid for twice |
| `paystack_setup.py` | 132 | Create (or find) Kauli's monthly and yearly plans on Paystack and print the environment lines that switch them on |
| `plan_rates.py` | 37 | The "from $0.008 a minute" figure, worked out from the plans so the site never quotes a price the plans do not give |
| `podcast.py` | 522 | The Podcast page (Resources > Podcast): play our shows and read their transcripts, and the staff tools that feed it |
| `pricing_engine.py` | 150 | The price of Instant AI, worked out from what it costs us to serve the order, never below our bottom line |
| `pricing_page.py` | 68 | /pricing: the full price list on its own page, so a visitor, an ad or a search result can link to it |
| `project_flow.py` | 38 | Where a project stands, from an accepted quote to a client who has had the work and said how it went |
| `projects.py` | 329 | A client's project, end to end |
| `projects_db.py` | 109 | Storage for client projects: one for each accepted quote, with what has happened and when |
| `promote.py` | 42 | Change a user's role after they've already signed up |
| `provider_apply.py` | 149 | Pointing one order at another dubbing provider and making its voices again, by itself |
| `provider_health.py` | 571 | Which outside provider an order failed on, what else could do the job, and what each provider has left |
| `quote_funnel.py` | 130 | The quote request in two steps: the email first, saved as a lead at once, then the project details |
| `quotes.py` | 245 | Quotes: staff build one from an inquiry or a company, send the client a private link, and see the answer |
| `r2_uploads.py` | 155 | Direct-to-storage client uploads via Cloudflare R2, presigned URLs |
| `rate_limit.py` | 67 | Rate limiting - the doc calls for a Redis-backed token bucket so limits survive across multiple app instances; this is a single-process app, so an in-memory bucket gives the exact same protection (bou... |
| `regions.py` | 107 | Regional hubs: /regions and /regions/<region> |
| `repurpose.py` | 198 | Do more with a file the customer already sent: translate it, dub it or have a person check it, without uploading it again |
| `resource_videos.py` | 136 | Kauli's own videos, kept on this server rather than on YouTube: a walk-through for every customer, one for studios and production houses, and the promos |
| `sales_db.py` | 191 | Storage for dubbing inquiries, quotes and company accounts |
| `sales_document_text.py` | 234 | The wording of each sales document, as plain blocks that can be shown on a page or written to a Word file |
| `sales_documents.py` | 177 | Staff: the documents a client project needs, built from its quote |
| `savings.py` | 38 | Tell a pay-as-you-go customer plainly when a monthly plan would have cost them less |
| `seo_languages.py` | 113 | Per-language facts for the English 'X audio to text' pages and the languages hub - the multilingual-SEO side of the site |
| `seo_pages.py` | 241 | Pages for the searches where a visitor already needs what Kauli sells: a language plus a job ("Spanish interview transcription") |
| `sessions.py` | 175 | Where you are signed in: a list of devices, and the power to sign any of them out |
| `sidebar_plan.py` | 33 | The plan card at the top of a customer's menu, and the upgrade button at its foot |
| `site_analytics.py` | 755 | Kauli's own analytics, alongside Google Analytics: a cookie-free visit counter, and the engines that turn visits, orders and payments into the numbers on the staff Site analytics tab (traffic, audienc... |
| `solution_creators.py` | 74 | The look and words of the two landing pages an ad lands on: the YouTube creators page and the podcast page |
| `solution_pages.py` | 795 | The /solutions/<slug> pages: what each service is, who it is for, how to choose between its options, and where to read or hear more |
| `solution_sectors.py` | 221 | The look and words of five sector pages: NGOs, media and broadcast, call centers, courses and training, interviews |
| `staff_decks.py` | 76 | The slide decks staff can download from Staff > Resources: one each for customers, investors, impact partners and recruiting language experts, as PowerPoint (to edit and present) and PDF (to send and ... |
| `staff_integrations.py` | 198 | Integrations for staff accounts: each staff member can have their alerts sent to their own Slack channel, Microsoft Teams channel or webhook |
| `start_intents.py` | 95 | From a button on the pricing page to the account, with the choice already made |
| `studio_pack.py` | 190 | The studio pack: a dub laid out the way a film or broadcast post-production team takes it |
| `sudo_mode.py` | 87 | Confirm it is you before something sensitive: re-enter your password, or use a code we email you |
| `summary_templates.py` | 222 | The summary formats a customer can choose from for a finished transcript |
| `supabase_auth.py` | 414 | Thin wrapper around supabase-py for email/password auth |
| `tat.py` | 147 | Turnaround-time (deadline) calculation - a real, deterministic formula from known variables (plan tier, service level, audio duration), not a guess and not an AI estimate |
| `token_vault.py` | 67 | Sign-in tokens we hold for customers' other accounts (YouTube today) are kept encrypted in the database |
| `transcript_alerts.py` | 112 | An email to staff when speech recognition gives a customer a very poor transcript, so it can be looked into |
| `transcript_export.py` | 174 | Plain-text and Word (.docx) transcript exports, built on demand from a finished job's segments - the formats people expect from a transcription service, next to the existing SRT |
| `transcript_reuse.py` | 138 | Nothing is transcribed twice |
| `transcripts.py` | 63 | Transcripts on public pages: one shape for every page that shows one (podcast episodes, demo videos) |
| `typed_language.py` | 24 | Orders transcribed by hand (no speech model for the language) may be typed in another language: Swahili typed for Kikuyu audio, say |
| `ui_text.py` | 1821 | The words of the screens a client lives in, in the ten languages Kauli's translated site speaks |
| `ui_text_cards.py` | 15 | Words for account home cards added after the main catalog (which may not grow): (title, hint) by language |
| `ui_text_live.py` | 166 | The words of the order progress panel (the circle, Uploaded, what is happening, Ready) in the ten languages, merged into ui_text's catalogue along with the payment page's words (see ui_text_pay) |
| `ui_text_pay.py` | 116 | The words of the order payment page ("Review and pay") in the ten languages, merged into ui_text's catalogue |
| `ui_text_plan.py` | 20 | The menu's plan card and upgrade button, and the Upload & Process card's hint, in the eleven languages |
| `unlock_payments.py` | 22 | Paying to open one transcript |
| `upload_security.py` | 538 | File upload security: everything a raw client upload has to pass before Kauli treats it as legitimate media |
| `us_market.py` | 115 | /us: one page for customers in the United States |
| `usage_prompts.py` | 84 | A kind word when someone has used half, and then most, of this month's free minutes |
| `user_names.py` | 68 | What to call a customer: their real first name, not the start of their email address |
| `video_links.py` | 144 | Which video links we will fetch, and what to say when one cannot be fetched |
| `visitor_flags.py` | 101 | The flags under the home page headline follow where the visitor is: the languages they are most likely to use |
| `web_security.py` | 96 | Request-level protections that sit in front of every route |
| `weekly_kpi.py` | 124 | The Monday email: the numbers that say whether the business is working, for real customers only, next to the day-30 targets from the growth plan |
| `winback.py` | 285 | Winning back customers who paid and then went quiet: a unique coupon code for one free month of their subscription, offered once |
| `worker.py` | 309 | Runs the real kauli pipeline in a background thread and syncs order status |
| `workspace.py` | 215 | The Workspace tab: the tools you connect, the team, the files and notes everyone shares, and what just happened |
| `youtube_captions.py` | 153 | Push a real, generated caption file straight onto a client's own YouTube video - webapp/app.py's /account/youtube/connect/callback/disconnect and /account/orders/{id}/push-captions-youtube routes |
| `youtube_poll.py` | 110 | Read-only YouTube channel/playlist polling - the "detect new uploads for you" half of automation, not the "process and bill automatically" half |

## The processing pipeline: transcription, translation, voices (`kauli/`)

| Module | Lines | What it is for |
|---|---:|---|
| `caption_formats.py` | 317 | More ways to deliver the same captions (kauli/subtitles.py decides what the captions are; this only writes them out): |
| `cli.py` | 93 | Run the processing pipeline from the command line, without the website: `python -m kauli.cli run ...` |
| `directions.py` | 54 | Notes to the voice that an editor writes into a line, in brackets |
| `dub_levels.py` | 71 | The three levels of care a customer can ask for on a dub, and what an editor does at each |
| `dub_markup.py` | 152 | The small markup a dubbing editor types into a translated line to steer the voice |
| `dub_mix.py` | 181 | Mixing for the dubbing workstation: put each dubbed line where its window says, level the original sound under it,     and draw a waveform for the editor |
| `dub_mix_window.py` | 167 | One stretch of the dub, mixed exactly as dub_mix.build_stems mixes the whole of it, so an edit in a long job only remakes the seconds it touched instead of every minute of the recording |
| `dub_ops.py` | 412 | What a dubbing editor can do to the lines of a job, as plain functions on the Job (no files, no web, no audio) |
| `mixer.py` | 152 | Lay rendered segments onto a single timeline |
| `models.py` | 444 | Core data model |
| `pipeline.py` | 894 | End-to-end orchestration: audio in, dubbed audio + subtitles + manifest out |
| `provider_audio.py` | 64 | Keeping each voice provider's audio when an order moves to another provider, and bringing it back on the way back |
| `providers/asr.py` | 571 | ASR providers |
| `providers/asr_cloud.py` | 224 | Low-cost cloud transcription: Groq (hosted Whisper) and AssemblyAI, plus the chain that tries providers in order |
| `providers/asr_kikuyu_draft.py` | 178 | A machine draft of Kikuyu speech, for a person to correct |
| `providers/elevenlabs_audio.py` | 165 | ElevenLabs audio services beyond voices, over their REST API (no SDK): |
| `providers/mt.py` | 648 | Translation providers |
| `providers/own_quality.py` | 58 | Where our own models are good enough to be used first, from measurement rather than hope |
| `providers/separate.py` | 197 | Splitting a recording into the voices and everything else (music, applause, street noise) |
| `providers/tts.py` | 467 | TTS providers |
| `screen_text.py` | 181 | Keeping captions clear of text that is already on the screen (lower-thirds, speaker names, titles, graphics) |
| `speaker_gender.py` | 147 | A real, if coarse, default for "who should get which dub voice" - autocorrelation pitch (F0) estimation over a speaker's own audio, classified male/female by a standard crossover threshold, then mappe... |
| `subtitles.py` | 355 | SRT / WebVTT writers |
| `timing.py` | 124 | Duration fitting |
| `voice_match.py` | 98 | Choosing the most fitting ready-made voice for each speaker of a dub |
| `word_sync.py` | 84 | Where the speech really is, so words are timed to it |

## Command-line tools (`scripts/`)

| Module | Lines | What it is for |
|---|---:|---|
| `check_whitespace.py` | 33 | Fails when a file has trailing whitespace or no final newline |
| `eval_asr.py` | 72 | Measure transcription providers on the same recordings, so we know where our own model is good enough and where an outside provider is still needed |
| `eval_languages.py` | 203 | Measure our own models, language by language, against real recordings and human translations (Google's FLEURS: the same sentences read aloud and translated by people in about 100 languages) |
| `export_media_library.py` | 214 | Gathers every video and audio piece Kauli has made into one folder for the staff media library, with each piece's separate audio: the voice on its own, the music, the sound effects, and music and effe... |
| `export_model_quality.py` | 35 | Turn the language evaluation (scripts/eval_languages.py -> results.jsonl) into kauli/providers/own_model_quality.json, the file that decides where our own models go first |
| `generate_module_map.py` | 73 | Writes the module map page of the engineering guide from the modules' own docstrings |
| `kikuyu_draft_eval.py` | 40 | Measure the Kikuyu draft model on a real recording: how many characters and words does a person have to fix? |
| `make_brand_sting.py` | 474 | Kauli's sonic logo and animated logo, made here from the real logo so there is nothing to license |
| `make_demo_audio.py` | 119 | Render the audio for the /try demo with ElevenLabs and save it under webapp/static/demo/ |
| `make_demo_music.py` | 95 | Background music for the demo videos, composed by ElevenLabs Music (instrumental, no vocals), so it sounds like a real track rather than a synthesizer loop |
| `make_demo_videos.py` | 440 | Render the demo videos shown on /try: people on screen who speak with the pre-rendered ElevenLabs voices, with the captions burned into the picture |
| `make_podcast_episode.py` | 355 | Turn a podcast script (marketing/podcast/episode-NN-script.md, pick it with --episode NN) into a finished episode, all on ElevenLabs: |
| `make_podcast_film_episode.py` | 361 | Kauli Guides episode 3, "Dubbing a Film": the two hosts, plus short film scenes written and produced for the episode ("Rain", a family drama, and "Third Floor", a night stakeout) played in English and... |
| `make_podcast_youtube.py` | 393 | The YouTube version of a podcast episode: a 1080p video, a thumbnail, channel art and captions |
| `make_promo_music.py` | 173 | Original music for the Kauli promo video, synthesized here so there is nothing to license |
| `make_promo_video.py` | 563 | Builds the Kauli promo video ("Type it? Never again.", about 75 seconds, 1920x1080) from the script in marketing/kauli-promo-script.md |
| `make_service_promos.py` | 262 | Two more YouTube promos built with the same machinery as scripts/make_promo_video.py: one for dubbing, one for translation |
| `make_tour_video.py` | 367 | A narrated walk-through video made from screenshots of the real app |
| `make_youtube_demos.py` | 206 | Makes the YouTube versions of the interactive demos: for each use case, the English original upscaled to 1080p with a short title card and an end card, plus a 1280x720 thumbnail and the title and desc... |
| `prepare_madlad.py` | 29 | Fetch Google's MADLAD-400 3B translation model (Apache-2.0) and convert it to a compact CTranslate2 int8 folder that Kauli can run on the server's CPU (kauli.providers.mt.MadladMT) |
| `quality_gate.py` | 190 | The quality gate: new code must meet the standard, and old code may not get worse |
| `reset_test_account.py` | 114 | Make one customer account brand new again, for testing sign-up, the free trial and payments |
| `separate_probe.py` | 37 | Try voice/background separation on one recording and report how long it takes |
