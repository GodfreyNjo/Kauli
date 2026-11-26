# Decision log

Decisions that a newcomer would otherwise reverse by accident. Each says what was decided, why, and what it costs. Add a new entry when you make a decision that is hard to see from the code.
Newest first.

## D30. A human-checked dub is made in two stages, and ElevenLabs is used only where it is needed (2026-11)

**Decision.** A dub whose customer chose a human-checked tier goes through `webapp/dub_flow.py`: it is transcribed automatically and then waits for a person to make the transcript clean in Ereri (stage "transcript"); approving it starts translation (Claude, Lara or Azure, as the order was set up) and the AI voices by themselves (stage "dub"); the draft then opens in KeDApp for a person to check, and finishing sends it. The pipeline stops after transcribing through `stop_after="transcribe"`, and the second run resumes from the person's words. Instant AI dubs have no stages and stay fully automatic, a dub that reuses a transcript the customer already received skips stage 1, and a retry never re-stages an order. ElevenLabs (`webapp/kedapp_voices.py`) speaks a line only on a Premium job or a premium-voice order, and only for a speaker given an ElevenLabs voice, a line with an emotion tag, or an order bought with that voice; every line is checked against the credits first. A speaker's voice is cloned (`webapp/eleven_clones.py`) only when the customer consented to voice cloning when they ordered, and the clone is deleted when the dub is delivered.
**Why.** Dubbing quality comes from the words, so a person makes them clean before anything is translated or voiced, and the machine steps that follow need nobody. "Automatic where possible, human where needed" also keeps Instant AI what it is sold as.
**Cost.** A human-checked dub now has two human touches, so it takes longer than before and shows up in the queue twice (the notification says which check). Without credits, a standard order's line is spoken by the standard voice and the editor is told; a premium-voice order is refused rather than spoken by another voice. If a clone cannot be deleted at delivery the failure is silent (it never stops an order), so check the ElevenLabs voice list now and then.

## D29. Dubbing jobs open in KeDApp, from the same Jobs list as Ereri (2026-11)

**Decision.** A dub (service level "dub") opens in KeDApp, the dubbing workstation, and a transcript opens in Ereri. There is no KeDApp tab or job list: `/staff/orders/{id}/editor` hands a dub to `/staff/kedapp/{id}/editor` (`?app=ereri` keeps the transcript editor reachable, and KeDApp's top bar has an Ereri button). Return, finish and messages use the same order routes Ereri uses. The rules for a line live in `kauli/dub_ops.py`, the tags in `kauli/dub_markup.py`, the mix in `kauli/dub_mix.py` and the care levels in `kauli/dub_levels.py`; `webapp/kedapp_*.py` is the page, the editing API, the audio and the undo history.
**Why.** Staff already know where jobs are. A second list would split the work, and the reference training (a human-in-the-loop dubbing QA tool) works the same way: one place for jobs, the right editor for each.
**Cost.** KeDApp never overwrites an audio file (every resynthesis writes a new one) so undo can bring back any of the last sixty changes; old files stay on disk until the order is cleaned up. A job has no claim, as in Ereri, so two editors on one job is a matter for the team; edits to one job are serialised so they cannot overwrite each other. Emotion tags are only acted by voices that can (ElevenLabs once `KAULI_ELEVENLABS_AUDIO_TAGS=1`), and Kikuyu has no voice, so a Kikuyu video is dubbed into English or Swahili only.

## D28. A very poor transcript emails staff, and asking for the same work again transcribes it again (2026-11)

**Decision.** When an order finishes, `transcript_alerts.py` judges the transcript from the recogniser's own numbers (mean confidence, the share of low-confidence lines, repeated lines, and next to no words for the length) and emails staff once per order with the numbers, the provider and a link. Limits come from real orders: good transcripts had a mean confidence of 0.68 or more, the poor ones 0.42 to 0.46. The same file sent again for the same work is no longer answered from the earlier transcript, and choosing another speech-recognition provider on an order that already has a transcript moves the old transcript aside and transcribes the audio again.
**Why.** A customer's 115-minute file came back wrong, staff switched the provider, and the new provider was never asked: the second order copied the first one's transcript, and a resumed run skips recognition whenever every line already has text. Separately, one provider returned blank text for the same file and it was delivered without anyone noticing.
**Cost.** A customer who sends the same plain order twice is now transcribed twice. Transkriptor reports no confidence, so for it only the blank-text and repeated-line checks apply. The email is a heads-up only: delivery is unchanged. Tune the limits at the top of `transcript_alerts.py` if it is too quiet or too noisy.

## D27. Swahili and Kikuyu each get a hub, four service pages and a blog, and Kikuyu never promises AI (2026-11)

**Decision.** `/swahili` and `/kikuyu` are the pages meant to rank for "transcription, translation, dubbing and subtitles" in each language, from a Nairobi office. Each has four service pages (`/swahili/transcription` and so on) and a blog (`/swahili/blog`), built by `language_hubs.py` from the words in `language_hub_content.py` and ten seeded guides in `blog_language_guides.py`. Prices are never typed in the words: they are filled from the price card. The two human-review pages keep their own addresses and were retitled so they do not compete with the new ones.
**Why.** The two languages are what Kauli began with and the searches people make for them are specific. A page for each service answers one search well, and the hub ties them together with a Nairobi address, published prices and honest comparisons.
**Cost.** Kikuyu is always transcribed by a person and has no synthetic voice, so its pages say that plainly: no instant draft, no dubbing into Kikuyu, and the free try box is replaced by a free account. A test checks that no Kikuyu text claims otherwise. Search ranking takes weeks: submit the new addresses in Search Console after each deploy.

## D26. Sector pages name only the integrations that really deliver (2026-11)

**Decision.** The NGO, media and broadcast, call center, courses and interview pages (`solution_sectors.py`) each have a hero picture, an "automated pipeline" card, short benefit cards, and only their own demo with its short video, as on the YouTube and podcast pages (D23). The pipeline names only destinations a finished order is really sent to: the services in `connections.deliver_order_ready`, the signed webhook and the API. A test fails if a page names any other.
**Why.** "Delivered automatically through our integrations" is the strongest line on these pages, and it is only worth anything if every name in it is true.
**Cost.** Adding a destination to a page means adding it to `deliver_order_ready` first. The pages' long search text stays under "Read more" and "Learn more".

## D25. Storage keys come only from us, media tools read only the local file, and staff views are logged (2026-11)

**Decision.** Direct-to-storage uploads use a random key (no file name) signed for the exact size, and only keys of that form are ever read or deleted. ffprobe and ffmpeg run with `-protocol_whitelist file,pipe` and memory and CPU ceilings. Link fetches must resolve to public addresses and are capped at the upload size. Every staff opening of a customer's order or files is written to `security_events`, as is every voice-cloning consent. YouTube tokens are encrypted like the other integrations'. Anyone can report content at `/report`. The full map, and what is still open, is on [Security and compliance](/staff/engineering/09-security-and-compliance).
**Why.** A review of the upload path found that the storage key came back from the browser unchecked, in a bucket that also holds the backups: a signed-in customer could have had a backup object deleted. A crafted media file could make ffmpeg fetch internal addresses. The rest closes gaps a customer's security review would ask about first.
**Cost.** A page left open from before the change gets "please refresh" for files over 100 MB. The staff access log adds one row per person, order and ten minutes.

## D24. The malware scanner runs as an always-on daemon (2026-11)

**Decision.** The image installs `clamav-daemon`, and the container starts `clamd` next to the app. `scan_for_malware()` asks `clamdscan` first. When that gives no verdict (the daemon is still loading or is down), it runs `clamscan`.
**Why.** Measured live, `clamscan` took 29 seconds per file because it loads every signature on each call. A free try from a phone took 70 seconds and looked broken. `clamdscan` answers in about a second. This reverses the first Dockerfile's choice of `clamscan` alone, which had assumed the wait did not matter.
**Cost.** About 1 GB more memory for the loaded signatures. Two processes share one container with no supervisor. If `clamd` dies, scans are slow again until the next restart, but they are never skipped.

## D23. Ad landing pages show only their own demo (2026-11)

**Decision.** `/solutions/youtubers` and `/solutions/podcast-transcription` use the "art" hero and short cards (`solution_creators.py`). Each shows only the demo that fits it (`demo_tabs`), and the podcast page adds a 16-second video. The other solution pages keep their own look.
**Why.** A visitor from an ad decides in seconds. A tab bar of call-centre and lecture demos on a podcast page tells them the page is not for them.
**Cost.** These two pages differ from the rest, so a change to the shared solution template must be checked on both.

## D22. The free try is checked before a single byte uploads (2026-11)

**Decision.** `/try/precheck` checks the name, the size, the first bytes and the day's limits, then hands out a signed, single-use pass. `/try/start` and `/try/link` refuse any request without one (`guest_gate`). Every page with a try box uses `guest_try_client.js`.
**Why.** Without it, anyone could send large or fake files to an address that needs no account. Visitors also waited through a whole upload only to be told the file was not allowed.
**Cost.** One extra request before each try. A page that posts to `/try/start` directly fails, as the solution pages did until they moved to the shared client. New try boxes must use it.

## D21. Only marketing and success emails can be unsubscribed, in one click (2026-11)

**Decision.** Emails sent as `marketing` or `success` carry `List-Unsubscribe` and `List-Unsubscribe-Post` headers and a footer link to `/unsubscribe/{id}`. Receipts, sign-in links and order emails have no unsubscribe.
**Why.** Gmail and Yahoo require one-click unsubscribe from bulk senders, and CAN-SPAM and GDPR require a way out of marketing. Stopping a receipt or a sign-in link would break the service.
**Cost.** A customer who wants no email at all has to close the account.

## D20. Payment methods follow where the visit comes from (2026-11)

**Decision.** M-Pesa and Airtel Money are shown only when the visitor's country is Kenya. Everyone else sees the card, plus Apple Pay when the browser says it can use it. The pricing page never mentions Kenya or shillings.
**Why.** The site is being sold to US customers, and mobile money and shilling prices told them it was not for them. Deciding by the account was also wrong: it misjudged a Kenyan customer abroad and a US customer whose account was opened in Kenya.
**Cost.** A Kenyan customer abroad or on a VPN sees only the card. Paystack still offers every method on its own page.

## D19. Instant AI orders ship by themselves (2026-11)

**Decision.** Instant AI orders go straight to `ready_for_delivery`. `instant_ai_release.py` releases any that sit in `awaiting_review` for more than three minutes. A missing delivery choice counts as Instant AI. Transcription and translation orders skip text-to-speech.
**Why.** Instant AI orders were sitting in review for hours, waiting for a staff sign-off nobody needed, which defeated the point of "instant".
**Cost.** No person looks at an Instant AI order unless the content-safety scan flags it. That is exactly what the "not reviewed by a person" label already says (D3).

## D18. "Free" buttons open the upload, and pricing has its own page (2026-11)

**Decision.** Every "free" button on the home page (banner, nav, hero, pricing, final band) opens the no-account upload and
its file picker in the same click (`data-upload-cta` in `marketing.html`); from other pages the nav button goes to
`/#try-card`. The full price list moved to `/pricing` (`_pricing_full.html`, `webapp/pricing_page.py`); the home page
shows `_pricing_teaser.html`. The hero lost its "Learn more" block, the repeated band and the second languages section;
on phones the integrations fold to four kinds and the second demo becomes a button to `/try`.
**Why.** 4 of 169 people who reached the sign-up form made an account, while the upload that needs no account sat four
phone screens down. `/pricing` returned 404 and the price list was screen 15 of 31 on a phone.
**Cost.** Sign-up is one tap further (the nav's "Sign in", or after the first result). Tests pin the new labels.

## D17. Pages for the United States say only what is true, and never promise compliance (2026-11)

**Decision.** `/us`, the ADA/WCAG guide and the Spanish guide are in US English and US dollars. They say what captions can and cannot do, that Kauli does not certify compliance, that this is not legal advice, and that Kauli does not issue certified or sworn translations. The Dallas office is described as it is. Tests reject wording like "is ADA compliant" or "guarantee".
**Why.** A compliance claim that turns out wrong is a legal problem for the customer, not just a wording problem. CCPA and other privacy-rights text and support hours are deliberately **not** written until a lawyer and the team supply them.
**Cost.** The pages are more cautious than a competitor's.

## D16. One background for every signed-in page (2026-11)

**Decision.** `body.staff-ui` (customers and staff) gets the account home's soft blue wash and top-right glow, in light and dark, from one rule at the end of `style.css`. Pages no longer set their own.
**Why.** The home, order window and order pages each carried a copy, and other pages used a flat colour, so moving between pages changed the look.
**Cost.** A page with its own solid panel or full-width band can cover the wash; fix that page, not the shared rule.

## D15. Payment opens in the same window, never in a pop-up (2026-11)

**Decision.** When an order is waiting for payment, the progress window goes to the payment page itself (`order_follow.js`), and Paystack brings the person back to the order. A "Continue to payment" button appears only if that is slow.
**Why.** The pop-up was opened from a timer, not a click, so browsers blocked it and customers were told to open the payment window themselves.
**Cost.** The progress window is replaced by the payment page instead of staying behind it.

## D14. Hand-typed orders can hide the original text from the customer (2026-11)

**Decision.** For an order where staff typed the source (for example Kikuyu typed in Swahili to help translate), a per-order switch (`hide_source_<order id>`, in `client_view.py`) shows, shares and exports only the final translation.
**Why.** The Swahili was a working aid, and showing it confused the customer.
**Cost.** The original is still in the manifest; it is hidden in the customer's view, not deleted.

## D13. Social captions show one word at a time, timed to the speech, and are not posted for the customer (2026-11)

**Decision.** The "oneword" look (`kauli/caption_formats.py`) shows one word at a time with a colour the customer picks, in four sizes. Words never overlap, each lasts at least 140 ms, and a `[bracketed tag]` stays whole. For hand-typed recordings `kauli/word_sync.py` times words to where the voice is. Customers download or share with their device's share sheet; Kauli does not post for them.
**Why.** This is the look people expect from short video, and even word timing is what makes it readable. Posting directly needs each platform's approval of the app.
**Cost.** Word timing for typed text is an estimate from the audio, not a recognised transcript.

## D12. Sign-ins are server-side records, and sensitive actions ask "is it you?" again (2026-11)

**Decision.** Every sign-in is a row in `user_sessions` and every request checks the row has not been revoked. Actions that cannot be undone or that give others access need a recent confirmation (password, or a code emailed to the customer) through the `sudo_mode.required` dependency.
**Why.** The sign-in cookie is signed but stateless, so before this a stolen or forgotten laptop could not be signed out remotely, and a left-open browser could create an API key or close the account. Large sites do both, and customers expect it.
**Cost.** One small indexed read per request (the row is also touched at most every five minutes). A POST to a guarded route from an unconfirmed session redirects to the confirm page, and the person presses the button again afterwards. Tests that call a guarded route must be signed in as confirmed (the shared `env` fixture does this).

## D11. "Account" and "customers", not "client" (2026-11)

**Decision.** Customers see `/account`; staff see `/staff/customers`. The old `/client` and `/staff/clients` addresses redirect (308) and stay out of search results. The OAuth callbacks keep their old addresses.
**Why.** "Client" is the word of a firm that serves clients. A product has accounts and customers, and the sites customers already use say "account". Old links in sent emails, notifications and bookmarks could not be allowed to break.
**Cost.** One redirect hop for old links. Code, database values and variable names still say `client`; renaming them was not worth the risk. The redirects can be removed after the old emails have aged out, but the OAuth callbacks never move.

## D10. The quality gate is a ratchet, not a clean-slate rule (2026-11)

**Decision.** `scripts/quality_gate.py` holds new code to the full standard and lets old shortcomings stay but never grow. `quality-baseline.json` is the record.
**Why.** The code had thousands of long lines and over a hundred long functions when the standard was introduced. Demanding a clean slate would have blocked every change; ignoring
the standard would have let it spread. A ratchet makes every change at least as good as the last.
**Cost.** The baseline file must be committed and shrinks only through `--update`.

## D9. Tests never read a developer's real `.env` (2026-11)

**Decision.** `tests/conftest.py` removes every name found in `.env` and `.env.example` from the environment for each test.
**Why.** Five tests passed on one machine and failed in the full run because they quietly read an integration key, the public URL, or the Transkriptor key from the real `.env`.
**Cost.** A test that needs a setting must set it itself.

## D8. Anyone who has paid can download and edit everything (2026-11)

**Decision.** A real payment of any kind opens downloads and editing on every order of that account, including orders made with free minutes. Before the first payment, an order
made with free minutes can be read but not downloaded.
**Why.** A customer who has paid is a customer; keeping their free-minute orders locked read as a trap and added a second payment step.
**Cost.** A customer could pay a small amount and then open their other free-minute orders. The free minutes are 30 a month and cost little to serve.

## D7. Large Instant AI orders are paid before the file is uploaded, using prepaid credits (2026-11)

**Decision.** When the browser reports a recording longer than the free minutes cover, the customer pays on `/client/pay-first` first. The payment is a wallet top-up for exactly the amount due;
the file then uploads and the order uses those credits.
**Why.** Hundreds of megabytes were being uploaded and stored for orders that were never paid for, and a customer could wait many minutes for an upload before seeing a price.
**Alternatives rejected.** A new "awaiting upload" order status would have touched every page and job that lists orders. Credits already exist, are applied automatically, and never expire,
so a customer who pays and never uploads loses nothing.
**Cost.** Orders with add-ons, human review, dubbing or rush are not covered (their price has parts credits do not pay for) and keep the older flow. A recording whose length the browser cannot read also keeps it.

## D6. Free-minute notices are sent only after the work has started (2026-11)

**Decision.** "You have used half of your free minutes" and "You have 0 free minutes left" are sent when an order actually starts, not when it is created.
**Why.** An order waiting for payment has processed nothing, so telling a customer their free minutes are gone was wrong and confusing.

## D5. Kenyan customers are charged in shillings at checkout (earlier)

**Decision.** For customers in Kenya on the shillings price card, Paystack charges in KES at the day's rate; everyone else pays in dollars. Our pages now say the shilling amount before checkout.
**Why.** Mobile money works only in shillings, and the card price must match what the customer expects to see.

## D4. Emails to customers are signed "Kauli Team"

**Decision.** Customer emails are signed by the team, never by one person's name. **Why.** The business must not depend on one person.

## D3. Instant AI is always labelled as AI-generated and not reviewed by a person

**Decision.** Everywhere Instant AI output or its price is shown, it says so. **Why.** Honesty about what the customer is getting; human review is a separate, paid service.

## D2. No discounts and no percentage coupons

**Decision.** Prices are the same for everyone. The free minutes are the only free offer. Plan `discount` fields exist in `billing.py` and are all zero.
**Why.** A single, honest price list that can be explained in one sentence.

## D1. One SQLite file, backed up nightly

**Decision.** The site uses a single SQLite database on a data volume, backed up every night to object storage and checked every morning.
**Why.** At the current size it is simple, fast and easy to back up and restore. **Cost.** One writer at a time; the day this is the bottleneck is the day to move to a server database.
