"""Five guides written for the audiences the solution pages serve: podcasters with a website, teams that record meetings and
interviews, media and broadcast partners, course creators, and NGOs and civil society groups.

Inserted by `seed_guides` at startup, published, once per slug (a small marker table remembers a guide was seeded, so one a
staff member edits or deletes is never put back). House style as in blog_seed.py: one sentence per paragraph, exactly three
key takeaways before the first h2, no invented statistics, clients or claims. Every product statement matches the live
product: if a feature changes, change the guide here (an already-seeded post is then edited in the staff blog editor).
"""
from __future__ import annotations

GUIDES = [
    {
        "slug": "podcast-transcripts-to-your-website-with-webhooks",
        "title": "How to Publish Podcast Transcripts to Your Website Automatically with Webhooks",
        "category": "Transcription Guides",
        "description": "Send every finished podcast transcript to your website without lifting a finger: how Kauli webhooks work, a no-code setup with Zapier, Make or n8n, and a short script if you prefer your own endpoint.",
        "body_html": """<p>Publishing a transcript for every episode helps listeners, search engines and the people who would rather read than listen.</p>
<p>Doing it by hand for every episode is the part most shows give up on.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>A Kauli webhook sends your website a signed message the moment a transcript is ready, with links to the finished files.</li>
<li>You can connect it without code through Zapier, Make or n8n, or receive it on your own endpoint.</li>
<li>Choose human review for the transcripts you publish under your name, which reaches up to 99% accuracy.</li>
</ul></div>

<h2>What a webhook does for a podcast</h2>
<p>A webhook is a message one service sends to another when something happens.</p>
<p>Here, the event is that an order is delivered, and the message is a signed POST to a web address you choose.</p>
<p>The message carries the order and secure links to the transcript in text, Word, SRT and VTT, so your website can fetch whichever it needs.</p>
<p>The full format is on the <a href="/developers#webhooks">developers page</a>.</p>

<h2>Step 1: Add your webhook address</h2>
<p>Sign in, open Settings and add the web address that should receive the message.</p>
<p>Kauli gives you a secret, which you use to check that a message really came from Kauli.</p>
<p>Nothing downloads from an account until a plan has been chosen, so choose one first, and the free plan counts.</p>

<h2>Step 2, the no-code route: Zapier, Make or n8n</h2>
<p>All three tools can start a workflow from a webhook, which they call a catch hook or webhook trigger.</p>
<p>Create the trigger, copy its address into Kauli's Settings, and send a test.</p>
<p>Add a step that fetches the plain-text transcript from the link in the message.</p>
<p>Add a final step that creates a post or page in your website, such as a WordPress, Ghost or Webflow item, and fills in the episode title and the transcript.</p>
<p>Because the trigger fires when the order is ready, the transcript appears on your site without anyone touching it.</p>

<h2>Step 2, the code route: your own endpoint</h2>
<p>If you run your own site, receive the message directly and check the signature before trusting it.</p>
<pre><code>import hmac, hashlib

def valid(secret, timestamp, body, header):
    expected = "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)</code></pre>
<p>The signature is in the X-Kauli-Signature header and the timestamp is in X-Kauli-Timestamp.</p>
<p>Once it checks out, read the transcript link from the order, download the text and save it with the episode.</p>

<h2>Starting the order automatically too</h2>
<p>The same automation can send new episodes to Kauli.</p>
<p>Your tool downloads the new audio from your feed, and calls the API to create an order with the file attached.</p>
<p>The webhook then brings the finished transcript back, so the whole path from new episode to published transcript runs on its own.</p>
<p>API keys and the order fields are explained on the <a href="/developers">developers page</a>.</p>

<h2>Choosing accuracy for published transcripts</h2>
<p>Instant AI is fast and is labelled as machine-generated.</p>
<p>Human review adds an editor who checks every line against the audio, and it reaches up to 99% accuracy.</p>
<p>Many shows publish Instant AI for every episode and choose human review for the ones they promote or quote.</p>
<p>The <a href="/blog/ai-vs-human-transcription-which-do-you-need">guide to choosing between them</a> goes through the trade-off.</p>

<h2>Where to go next</h2>
<p>See what the output looks like on the <a href="/solutions/podcast-transcription">podcast transcription page</a>, or hear it in the <a href="/try?use=podcast">demo</a>.</p>
<p>If you want help wiring it up to your site, <a href="/demo">book a demo</a> and we will walk through it with you.</p>""",
    },
    {
        "slug": "record-meetings-and-interviews-with-ai-post-processing",
        "title": "Record Meetings and Interviews, Then Let AI Do the Post-Processing",
        "category": "Process & Quality",
        "description": "How to capture live meetings and interviews with Kauli, either by sending the notetaker to your call or uploading a recording, and what you get back: speaker-labelled transcripts, summaries and exports.",
        "body_html": """<p>The recording is the easy part of a meeting or an interview.</p>
<p>The hours that follow, turning it into notes, quotes and next steps, are where the time goes.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>You can bring a conversation into Kauli by sending the meeting notetaker to the call or by uploading the recording.</li>
<li>AI post-processing gives you a speaker-labelled, timestamped transcript within minutes, plus exports and summaries.</li>
<li>For quotes and records that matter, add human review, which reaches up to 99% accuracy.</li>
</ul></div>

<h2>Two ways to capture the conversation</h2>
<p>The first is the meeting notetaker, which joins your Zoom, Google Meet or Microsoft Teams call from the Meetings tab of your dashboard.</p>
<p>You paste the meeting link, and the notetaker joins, records and hands the recording back as an order when the call ends.</p>
<p>The notetaker is part of the Pro and Premium plans, and it needs enough included minutes left to cover the meeting.</p>
<p>The second is simply an upload, for interviews you recorded on a phone, a recorder or another tool, in any common audio or video format.</p>
<p>You can also paste a YouTube link if the conversation is already online.</p>

<h2>What AI post-processing gives you</h2>
<p>Once the recording is in, Instant AI transcribes it in minutes, in more than 70 languages.</p>
<p>The transcript is timestamped, so you can jump straight to any moment.</p>
<p>Speakers can be labelled, so a quote is attached to the person who said it.</p>
<p>From the order page you can ask for a summary and ask questions of the transcript.</p>
<p>You can download the text as Word, plain text, SRT or VTT, and translate it into another language in the same order.</p>

<h2>Sending the result where your team works</h2>
<p>When the transcript is ready, Kauli can post to Slack or Microsoft Teams, and send the finished order to Notion.</p>
<p>Webhooks, Zapier, Make and n8n let you route it anywhere else, such as a project tool or a research repository.</p>
<p>The <a href="/developers">developer documentation</a> covers the API and webhooks if you want to build it yourself.</p>

<h2>Choosing the right level of accuracy</h2>
<p>For internal notes and action items, Instant AI is usually enough, and it is clearly labelled as machine-generated.</p>
<p>For research, journalism, legal records and quotes that will be published, add human review.</p>
<p>An editor checks the transcript against the audio, and the result reaches up to 99% accuracy.</p>
<p>Clear audio helps either way, so place the microphone close and ask people not to talk over each other.</p>

<h2>A checklist before you press record</h2>
<ul>
<li>Tell everyone the conversation is being recorded and why.</li>
<li>Check the audio before the conversation starts.</li>
<li>Ask people to say their names at the start so speaker labels are easy.</li>
<li>Write down names and technical terms in the order notes.</li>
</ul>
<p>The <a href="/blog/interview-transcription-checklist-research-journalism">interview checklist</a> goes into more detail.</p>

<h2>Try it</h2>
<p>Hear a sample in the <a href="/try?use=meeting">interactive demo</a>, or read about the <a href="/solutions/interview-transcription">interview transcription service</a>.</p>""",
    },
    {
        "slug": "media-and-broadcast-partner-with-kauli-fast-turnarounds",
        "title": "Media and Broadcast: How to Partner with Kauli for Fast, Accurate Turnarounds",
        "category": "Process & Quality",
        "description": "A practical guide for newsrooms, broadcasters and production companies: how a Kauli partnership works, from a pilot to an Enterprise agreement with faster turnarounds, and what you can expect at each step.",
        "body_html": """<p>Broadcast work runs on deadlines, and transcripts, subtitles and translations sit on the critical path.</p>
<p>This guide explains how media teams work with Kauli, from a first pilot to a standing partnership built around fast turnarounds.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Instant AI returns transcripts and subtitles in minutes, and human review brings them up to 99% accuracy before air.</li>
<li>An Enterprise partnership adds negotiated rates, invoicing, a dedicated account manager and a faster dedicated turnaround tier.</li>
<li>You can start with a single segment, and connect your systems through the API and webhooks when you are ready.</li>
</ul></div>

<h2>Where Kauli fits in a media workflow</h2>
<p>Kauli turns footage into timestamped transcripts, subtitle files, translations and dubbed tracks.</p>
<p>Journalists and producers use the transcript to find the quote, editors use the subtitles, and distribution teams use the translations to reach new audiences.</p>
<p>Deliverables include SRT and VTT subtitle files, Word and text transcripts, burned-in captions and dubbed video files.</p>

<h2>Two speeds, chosen per job</h2>
<p>Instant AI is for speed.</p>
<p>It returns a draft when processing finishes, and it is labelled as machine-generated, so use it for logging, monitoring and first-pass subtitles.</p>
<p>Human review is for what goes to air.</p>
<p>A real editor checks the draft against the audio, and the result reaches up to 99% accuracy, with an estimated delivery time shown on your dashboard from the moment the order is confirmed.</p>

<h2>How a partnership works</h2>
<ol>
<li><strong>Start with a pilot.</strong> Send a representative segment through both Instant AI and human review and compare the output with your house style.</li>
<li><strong>Talk through your deadlines.</strong> Tell us your typical volumes, languages and the times of day that matter, so the turnaround can be agreed against real needs.</li>
<li><strong>Agree an Enterprise plan.</strong> This is where the volume rate, invoicing, a named account manager and the faster dedicated turnaround tier come in.</li>
<li><strong>Connect your systems.</strong> Use the API to submit footage and webhooks to be told the moment a transcript is ready, so nobody has to refresh a page.</li>
</ol>

<h2>Built for the details broadcasters care about</h2>
<ul>
<li>Names, places and numbers are what editors check, and human review pays particular attention to them.</li>
<li>Style notes and a style guide travel with the order, so captions follow your conventions.</li>
<li>Voice cloning for a dub is never assumed: it needs your confirmation of rights and consent.</li>
<li>Your files and generated deliverables stay private to your account, and you can ask us to delete them at any time.</li>
</ul>

<h2>Reaching new audiences</h2>
<p>Subtitles and translations extend a story beyond its first audience.</p>
<p>Instant AI translates between more than 70 languages, and dubbing is available in selected languages, with more coming.</p>
<p>Human review is available in selected languages too, and the <a href="/human-review">human review page</a> lists what is available now.</p>

<h2>Next step</h2>
<p>Read about the <a href="/solutions/media-broadcast">media and broadcast service</a>, then <a href="/demo">book a call</a> to talk through your deadlines.</p>
<p>Or start with a clip today, since your first minutes are free.</p>""",
    },
    {
        "slug": "course-creators-accurate-transcripts-and-fast-localization",
        "title": "Course Creators: Accurate Transcripts and Fast Localization for Every Lesson",
        "category": "Localization",
        "description": "How online course creators and training teams can turn lessons into accurate transcripts and subtitles, then localize them quickly and affordably for learners in other languages.",
        "body_html": """<p>A course is a library of spoken lessons, and a transcript is what makes each one searchable, accessible and ready to translate.</p>
<p>This guide shows a workflow that keeps accuracy high and the cost of localizing low.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Transcribe every lesson once, check it, and use that transcript as the source for subtitles and translations.</li>
<li>Instant AI makes localization fast and affordable, and human review lifts the lessons that matter most to up to 99% accuracy.</li>
<li>Pro and Premium include monthly minutes that cover both transcription and translation.</li>
</ul></div>

<h2>Step 1: Transcribe each lesson</h2>
<p>Upload the lesson video or audio, or paste a link if it is hosted on YouTube.</p>
<p>Instant AI returns a timestamped transcript in minutes, ready to download as Word, text, SRT or VTT.</p>
<p>A transcript lets learners search for a topic, follow along, and learn in noisy places or without sound.</p>

<h2>Step 2: Check the terminology</h2>
<p>Courses are full of terms that an automatic transcript can get wrong, such as product names, acronyms and the names of frameworks.</p>
<p>Add notes to the order or upload a style guide, and a human editor follows it across every lesson.</p>
<p>Human review is available in selected languages and reaches up to 99% accuracy, so keep it for the foundations of the course and the lessons that learners rewatch.</p>

<h2>Step 3: Localize</h2>
<p>With a checked transcript, translation is the next step.</p>
<p>Instant AI translates between more than 70 languages, so one lesson can be ready for several audiences the same day.</p>
<p>Download translated subtitle files for your course platform, since SRT and VTT work on most of them.</p>
<p>If learners prefer to listen, dubbing is available in selected languages, with natural AI voices and an option for a human voice actor.</p>

<h2>Keeping the cost under control</h2>
<ul>
<li>Your first few minutes every month are free, so you can test a lesson end to end.</li>
<li>Pro includes 2,500 Instant AI minutes a month and Premium includes 6,500 (about 108 hours), and they cover transcription and translation.</li>
<li>Premium also includes burned-in captions and dubbed video files.</li>
</ul>

<h2>A simple course workflow</h2>
<ol>
<li>Record the lesson and upload it as soon as it is final.</li>
<li>Use Instant AI for the transcript and subtitles.</li>
<li>Choose human review for key lessons and anything learners will quote.</li>
<li>Translate the transcript and subtitles into your target languages.</li>
<li>Upload the subtitle files to your platform and publish.</li>
</ol>

<h2>See it on a lesson</h2>
<p>Play the <a href="/try?use=course">course demo</a> to hear and read a sample, and see the <a href="/solutions/e-learning">course creators page</a> for options and pricing.</p>
<p>Your first minutes are free, so run one lesson through and compare.</p>""",
    },
    {
        "slug": "call-center-transcription-quality-assurance-and-integrations",
        "title": "Call Center Transcription: Quality Assurance, Speaker Labels and How to Connect Your Recordings",
        "category": "Transcription Guides",
        "description": "How a call center can turn recorded calls into searchable text with agent and customer separated, review more calls with less effort, and send transcripts to the tools it already uses.",
        "body_html": """<p>Most call centers record every call and listen to almost none of them.</p>
<p>Text changes that, because a transcript can be searched, skimmed and counted in a way audio cannot.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>A transcript with the agent and the customer separated lets a reviewer read a call in a minute instead of listening for ten.</li>
<li>Upload recordings, send them through the API as they are made, or have finished transcripts pushed to your tools with webhooks.</li>
<li>Use human review for the calls that matter most, such as complaints, disputes and compliance checks, which reaches up to 99% accuracy.</li>
</ul></div>

<h2>What a call transcript gives your team</h2>
<p>Each line of the transcript is tied to a time in the recording and to a speaker, so you can jump to the moment that matters.</p>
<p>Searching across transcripts finds every call that mentions a product, a competitor or a phrase you are watching for.</p>
<p>The AI notes feature turns a call into an overview, key points and action items that an agent or a supervisor can check in seconds.</p>

<h2>Review more calls without more reviewers</h2>
<p>Quality teams usually score a small sample because listening is slow.</p>
<p>Reading is faster, so the same people can look at more calls, and they can start from the calls with the most complaints or the longest handling time.</p>
<p>Download a set of transcripts as CSV to sort and count them in a spreadsheet.</p>

<h2>Instant AI or human review</h2>
<p>Instant AI is ready in minutes and is machine-generated, so treat it as a strong first draft.</p>
<p>Human review has a real editor check the text against the audio, and it can reach up to 99% accuracy.</p>
<p>Many teams use Instant AI for coaching and trend work and human review for evidence they may need to show a customer or a regulator.</p>

<h2>Getting recordings in</h2>
<ol>
<li>Upload audio or video files from your account, or paste a link.</li>
<li>Send recordings from your own systems with the <a href="/developers">API</a>, so every call is transcribed as it is made.</li>
<li>Join online calls with the meeting recorder for Zoom, Google Meet and Microsoft Teams.</li>
</ol>
<p>Any phone system that can export its recordings can use the first two routes.</p>

<h2>Getting transcripts out</h2>
<p>When an order finishes, a signed webhook tells your system, with links to the transcript in text, Word, SRT and VTT.</p>
<p>Tools such as Zapier, Make and n8n can pass it on to a helpdesk, a CRM or a spreadsheet without code.</p>
<p>The <a href="/blog/podcast-transcripts-to-your-website-with-webhooks">webhook guide</a> shows the same steps in detail.</p>

<h2>Customers in other languages</h2>
<p>A call in one language can be transcribed and translated, so a supervisor who does not speak it can still review the call.</p>
<p>Machine translation is labelled as such, and human review is available in selected languages.</p>

<h2>Privacy and consent</h2>
<p>Tell callers that calls are recorded, as the rules where you operate require.</p>
<p>Your recordings are not shared with anyone else, and you can ask us at any time to delete files or account data.</p>
<p>If you have specific compliance needs, <a href="/demo">talk to us</a> before you start.</p>

<h2>Next step</h2>
<p>Hear a sample on the <a href="/try?use=call">call center demo</a>, and read the <a href="/solutions/call-centers">call centers page</a> for options and plans.</p>
<p>Your first minutes are free, so you can test it on your own recordings.</p>""",
    },
    {
        "slug": "ngos-and-civil-society-transcription-and-translation",
        "title": "Transcription and Translation for NGOs and Civil Society Groups: A Practical Guide",
        "category": "Process & Quality",
        "description": "How NGOs and civil society organizations can turn interviews, field recordings and campaign videos into accurate transcripts and translations on a budget, with privacy and consent in mind.",
        "body_html": """<p>Civil society organizations collect a great deal of spoken evidence, from interviews and focus groups to community meetings and training sessions.</p>
<p>Turning it into text, and into the languages your audiences speak, is often slow and expensive.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Instant AI transcribes and translates in more than 70 languages in minutes, at a per-minute price you can budget.</li>
<li>Human review, which reaches up to 99% accuracy, is worth it for donor reports, evidence and anything published under your name.</li>
<li>Consent and confidentiality come first: tell people how recordings are used, and delete files when you no longer need them.</li>
</ul></div>

<h2>What you can do with it</h2>
<ul>
<li>Transcribe interviews and focus groups, with speakers and timestamps, for analysis and reporting.</li>
<li>Translate reports, training videos and campaign material for communities that speak other languages.</li>
<li>Add subtitles to videos so they can be watched without sound.</li>
<li>Produce dubbed versions in selected languages for community screenings.</li>
</ul>

<h2>Planning around the budget</h2>
<p>Use Instant AI for everything first, since it is the lowest cost and ready in minutes.</p>
<p>Your first minutes each month are free, and paid plans include monthly minutes for transcription and translation, so predictable work is cheaper on a plan.</p>
<p>Add human review where the cost of an error is high, such as quotes in a report to a donor.</p>
<p>Organizations with an ongoing relationship can arrange invoicing and a negotiated rate on an Enterprise plan.</p>

<h2>Languages that models do not cover</h2>
<p>Speech recognition is strong in more than 70 languages, but not every community language is covered.</p>
<p>For Kikuyu, a speech model writes a first draft and a Kikuyu speaker checks every line, at a somewhat higher
per-minute price.</p>
<p>Check the <a href="/languages">languages page</a> for what Instant AI covers, and the <a href="/human-review">human review page</a> for where a person checks the work.</p>

<h2>Privacy, consent and sensitive material</h2>
<p>Recordings from the field can include people who are at risk if they are identified.</p>
<p>Get informed consent that covers transcription, translation and storage, and record only what you need.</p>
<p>Files are visible only to your account and our staff, and we do not share your data or run ad tracking on this site.</p>
<p>Files are kept until you delete them, so use the Your data section in Settings, or ask us, to delete a file or your account data whenever you wish.</p>
<p>If you want a dub in the speaker's own voice, we require your confirmation of rights and consent before cloning runs.</p>

<h2>A workflow that works for small teams</h2>
<ol>
<li>Record with consent and clear audio.</li>
<li>Upload the files and choose Instant AI for transcription.</li>
<li>Read the transcript, and correct names and terms.</li>
<li>Choose human review for the material you will publish or send to funders.</li>
<li>Translate the final text into the languages your audiences use.</li>
</ol>

<h2>Next step</h2>
<p>See the <a href="/solutions/ngos">NGO and civil society page</a> for options and plans, or <a href="/demo">talk to us</a> about invoicing and volume.</p>
<p>You can also run a sample today, because the first minutes are free.</p>""",
    },
    {
        "slug": "course-creators-record-live-sessions-with-a-meeting-notetaker",
        "title": "Course Creators: Let a Notetaker Attend Your Live Sessions and Turn Every Call into Course Material",
        "category": "Transcription Guides",
        "description": "How course creators and coaches can send Kauli Notetaker to live cohort calls, Q&As and webinars on Zoom, Google Meet or Teams, then turn each recording into a transcript, study notes, subtitles and new lessons.",
        "body_html": """<p>Live sessions are often the best teaching you do, and most of it disappears the moment the call ends.</p>
<p>A notetaker that joins the call for you turns each session into something learners can search, read and revisit.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Kauli Notetaker joins your Zoom, Google Meet or Microsoft Teams session, records it, and hands you a speaker-labelled transcript when it ends.</li>
<li>One recording can become a transcript, study notes, subtitles for the replay, a translation and the start of your next lesson.</li>
<li>Captions and a transcript are the accessible baseline, so keep notes as an extra and choose human review, which reaches up to 99% accuracy, for lessons people rely on.</li>
</ul></div>

<h2>What course creators keep asking for</h2>
<p>Learners ask for a recap of the call they missed, and they want to find the exact answer you gave to a question.</p>
<p>They also need captions and a transcript, because some learners cannot hear the audio and many prefer to read.</p>
<p>Notes help people study, but they are a summary, so they work best alongside captions and a transcript and not instead of them.</p>
<p>Creators want to reuse a good session without watching it again, and they need to get the names, product terms and jargon right when they do.</p>

<h2>Why the built-in transcript is often not enough</h2>
<p>A meeting app's own transcript depends on your plan, and it has to be switched on before the session starts.</p>
<p>It usually arrives later as a plain file, with no notes, no translation and no editor.</p>
<p>A notetaker that you send to the call gives you the transcript, the notes and the downloads in one place, and it works the same way on Zoom, Google Meet and Microsoft Teams.</p>

<h2>Step 1: Send Kauli to your session</h2>
<p>Open Meetings in your Kauli account and paste the meeting link.</p>
<p>Choose the language that will be spoken, then pick Join now or schedule a start time up to 30 days ahead.</p>
<p>Kauli joins as "Kauli Notetaker" and posts a message in the meeting chat saying that it is recording.</p>
<p>Anyone who does not want to be recorded should tell the host, who can remove the notetaker from the meeting at any time.</p>
<p>The host may need to admit it from the waiting room, so let your co-host know before you start.</p>
<p>Sending Kauli to a call is available on Pro and Premium, and the minutes come out of your plan.</p>

<h2>Step 2: Teach as normal</h2>
<p>Ask people to say their name before they speak for the first time, so the speaker labels are easy to read.</p>
<p>When the meeting ends, the recording becomes an ordinary Instant AI order, with a timestamped transcript in minutes.</p>

<h2>Step 3: Get the notes learners ask for</h2>
<p>Kauli writes meeting notes for you, with the discussion topics, the decisions and the action items.</p>
<p>For a teaching session you can also ask for the same transcript in a Lecture Notes, Study Guide or Class Discussion layout.</p>
<p>Read the notes before you share them, because they are a summary and a person should check them.</p>

<h2>Step 4: Turn the recording into more than a replay</h2>
<ul>
<li>Download the transcript as Word or text and post it beside the replay, so learners can search it.</li>
<li>Download SRT or VTT subtitles and add them to the replay video on your course platform.</li>
<li>Turn the strongest Q&amp;A answers into a short FAQ lesson or a written guide.</li>
<li>Pull quotes and key moments from a guest expert call for your newsletter or a blog post.</li>
<li>Translate the transcript and subtitles for learners in other languages.</li>
</ul>

<h2>Where human review is worth it</h2>
<p>Automatic transcripts can stumble on specialist terms, names and accents.</p>
<p>Add notes about your terminology to the order, and choose human review for the sessions you will publish as lessons.</p>
<p>Human review is available in selected languages and reaches up to 99% accuracy.</p>

<h2>Record with consent</h2>
<p>Tell your learners before the session that it will be recorded, say what you will do with the recording, and give people a way to opt out of being included.</p>
<p>Get permission before you publish a learner's question or voice outside the group.</p>
<p>Coaching and one-to-one calls are private, so keep those transcripts to yourself and your client unless they agree otherwise.</p>

<h2>A simple workflow for every live session</h2>
<ol>
<li>Announce that the session will be recorded.</li>
<li>Paste the meeting link into Meetings before you start, or schedule it.</li>
<li>Admit Kauli Notetaker and teach as normal.</li>
<li>When the call ends, read the transcript and the notes, and correct names and terms.</li>
<li>Share the transcript and subtitles with the replay, and translate them if your audience needs it.</li>
<li>Choose human review for the sessions that become permanent lessons.</li>
</ol>

<h2>Try it on one session</h2>
<p>See the <a href="/solutions/e-learning">course creators page</a> for options and plans, and play the <a href="/try?use=course">course demo</a> to see a sample transcript.</p>
<p>For more on recording calls and interviews, read <a href="/blog/record-meetings-and-interviews-with-ai-post-processing">Record Meetings and Interviews, Then Let AI Do the Post-Processing</a>.</p>""",
    },
    {
        "slug": "add-captions-and-dub-videos-for-tiktok-reels-and-shorts",
        "title": "How to Add Captions and Dub Your Videos for TikTok, Reels and Shorts",
        "category": "Transcription Guides",
        "description": (
            "Add captions with one big word on screen in your own color, dub your video into another "
            "language, resize it for TikTok, Reels and Shorts, and share it."
        ),
        "body_html": """<p>Short videos live or die in the first seconds, and words on the screen are what keep
people watching.</p>
<p>Here is the whole process with Kauli, from a raw video to a captioned file you can post, in about as long as it
takes to make a coffee.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Upload your video and Kauli's Instant AI writes the captions in minutes, in your language or translated into
another one.</li>
<li>Choose the one-word-at-a-time look in the color you like, burn it into the video, and pick the size for TikTok,
Instagram Reels, YouTube Shorts or a regular YouTube video.</li>
<li>Share the finished video from your phone's share sheet, or open the platform's upload page in one tap, and you
stay in control of your own accounts.</li>
</ul></div>

<h2>Why captions matter on short videos</h2>
<p>A lot of people scroll with the sound off, so the words on the screen are what they actually take in.</p>
<p>Captions also help anyone who is deaf or hard of hearing, anyone watching in a noisy place, and anyone who speaks
a different first language.</p>
<p>The style that works on short videos is not the small subtitle line from a film: it is one big word at a time,
lit up as it is spoken.</p>

<h2>Step 1: Upload your video</h2>
<p>Sign in, choose <strong>Upload &amp; Process</strong>, and drop in your video file.</p>
<p>Pick the language spoken in the video and the service you need, such as transcription, transcription with
translation, or a full dub.</p>
<p>For most creators, Instant AI is the right choice: it is ready in minutes, and every new account gets free
minutes each month to try it.</p>

<h2>Step 2: Check the words</h2>
<p>When the order is ready, open it and read the transcript beside your video.</p>
<p>On Instant AI orders you can fix a name, a brand or a slang word right there in the transcript.</p>
<p>The captions are made from your corrected text, so a fix here means the right word on the screen.</p>

<h2>Step 3: Pick a caption look and a color</h2>
<p>Under the video, open <strong>Caption Style</strong> and choose how the words appear.</p>
<ul>
<li><strong>One word:</strong> a single big word on the screen at a time, popping in as you say it, in the color you
choose.</li>
<li><strong>Social:</strong> the whole phrase on screen, with the word being spoken lit up in your color.</li>
<li><strong>Default, Minimal, Highlight, Underlined and Shadow:</strong> classic caption looks for longer videos.</li>
</ul>
<p>Pick a highlight color from the swatches, or choose any color you like, and watch the preview change over your
video straight away.</p>

<h2>Step 4: Choose the size for where you will post</h2>
<p>Each platform likes a different shape, so choose it before you download.</p>
<ul>
<li><strong>Vertical 9:16:</strong> TikTok, Instagram Reels and YouTube Shorts.</li>
<li><strong>Square 1:1:</strong> Instagram, Facebook and LinkedIn feeds.</li>
<li><strong>Portrait 4:5:</strong> Instagram and Facebook feed posts that need the most space.</li>
<li><strong>Landscape 16:9:</strong> regular YouTube videos, X and LinkedIn.</li>
</ul>
<p>If your video is a different shape, Kauli fits it in the middle and fills the rest with a soft blurred copy of
the picture, the way many creators do it by hand.</p>
<p>As a rule of thumb, a vertical video under 60 seconds works on every platform.</p>

<h2>Step 5: Download it and share it</h2>
<p>Choose <strong>Download</strong>, then <strong>Video with captions</strong>, and press <strong>Download
video</strong>.</p>
<p>Kauli burns the captions into the video and shows you how far along it is, and your file downloads when it is
ready.</p>
<p>Then share it: on a phone, <strong>Share</strong> opens your phone's own share sheet with the video attached, and
on any device the buttons for YouTube, TikTok, Instagram, Facebook, X and LinkedIn open that site's upload page in
one tap.</p>
<p>Kauli does not log in to your accounts or post for you, so you check the video and press post yourself.</p>

<h2>Dubbing your video into another language</h2>
<p>If your audience speaks another language, you can reach them without recording the video again.</p>
<p>Choose transcription with translation to get captions in the new language, or choose a full dub to get a version
of the video spoken in it.</p>
<p>A person can check the translation before it is voiced, which is worth doing for anything that carries your name.</p>
<p>Read more on the <a href="/solutions/video-dubbing">video dubbing page</a>, or see how <a
href="/blog/add-subtitles-to-video-in-another-language">adding subtitles in another language</a> works.</p>

<h2>What it costs</h2>
<p>You see the exact price before you pay, and a short video uses very few minutes.</p>
<p>Burned-in captions come with the Premium and Enterprise plans, or you can add them to a single order.</p>

<h2>Frequently asked questions</h2>
<h3>Can I choose the color of the highlighted word?</h3>
<p>Yes, pick one of the swatches or choose any color you like, and the preview and the downloaded video use it.</p>
<h3>Which sizes can I download for social media?</h3>
<p>You can make the video vertical 9:16 for TikTok, Reels and Shorts, square 1:1, portrait 4:5, or landscape 16:9,
or keep your video's own size.</p>
<h3>Does Kauli post to my accounts for me?</h3>
<p>No, you share the finished video yourself from your phone's share sheet or from the platform's upload page, which
Kauli opens for you.</p>
<h3>Can I fix a wrong word before the captions are burned in?</h3>
<p>Yes, on Instant AI orders you can edit the transcript, and the captions are made from your corrected text.</p>

<h2>Try it on one video</h2>
<p>Play the <a href="/demo">demo</a> to see a sample, or read the <a href="/solutions/youtubers">page for
YouTubers</a> and the <a href="/solutions/captioning">captioning page</a> for plans and options.</p>
<p>New to the difference between the formats? Read <a href="/blog/captions-vs-subtitles-vs-transcripts">captions vs
subtitles vs transcripts</a> and <a href="/blog/srt-vs-vtt-which-subtitle-format-to-use">SRT vs VTT</a>.</p>"""
    },
    {
        "slug": "translate-kikuyu-swahili-video-to-english-in-the-us",
        "title": "Translate a Kikuyu or Swahili Video to English in the US",
        "category": "Localization",
        "description": (
            "How families, churches and creators in the United States can turn Kikuyu or Swahili video into "
            "English text, subtitles and captions, checked by a person."
        ),
        "body_html": """<p>Many families in the United States hold videos in Kikuyu or Swahili that the next
generation cannot follow.</p>
<p>There are wedding and dowry ceremonies, church services, funerals, community meetings and family messages
recorded on a phone.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Upload the video to Kauli from anywhere in the US, and get an English transcript, subtitles and captions you can
burn into the video.</li>
<li>Swahili is transcribed by AI and can be checked by a person, while a Kikuyu draft is checked line by line by a
Kikuyu speaker before it is translated.</li>
<li>You see the price in US dollars before you pay, and the order page shows when to expect your files.</li>
</ul></div>

<h2>Who uses this</h2>
<p>Families use it to understand and share recordings of grandparents, weddings and funerals with relatives who do
not speak the language.</p>
<p>Churches and community groups use it to subtitle sermons and meetings so more people can follow.</p>
<p>Creators and channel owners use it to reach English-speaking viewers without re-recording.</p>

<h2>How it works</h2>
<p>Sign in, choose <strong>Upload &amp; Process</strong>, pick Kikuyu or Swahili as the spoken language and English
as the target.</p>
<p>Choose transcription with translation, and choose human review when the result matters to you.</p>
<p>You see the price before you pay, and you pay in US dollars.</p>

<h2>Swahili and Kikuyu are handled differently</h2>
<p>Swahili has AI speech recognition, so the first draft is ready in minutes, and you can add a person to check it.</p>
<p>Kikuyu speech models are newer and still make too many errors to use alone, so a Kikuyu speaker checks every
line of the draft first.</p>
<p>The English translation is then made and checked, so Kikuyu orders take longer than Swahili ones, and the order
page shows the expected delivery date.</p>
<p>You can read why in <a href="/blog/how-to-transcribe-swahili-audio">how to transcribe Swahili audio</a>.</p>

<h2>What you get back</h2>
<ul>
<li>An English transcript you can read, search and download as Word, PDF or plain text.</li>
<li>English subtitle files in SRT and VTT for YouTube, Facebook and video editors.</li>
<li>Your video with the English captions burned in, one word at a time or as a full line, sized for TikTok, Reels,
Shorts or YouTube.</li>
</ul>

<h2>Tips for a better result</h2>
<ul>
<li>Record as close to the speaker as you can, because clear audio matters more than anything else.</li>
<li>Send a list of names and places if you have one, so they are spelled the way the family spells them.</li>
<li>Cut very long recordings into parts so you can check each one as it arrives.</li>
</ul>

<h2>What Kauli does not do</h2>
<p>Kauli is built for audio and video, and it does not issue certified or sworn translations.</p>
<p>If an immigration office, a court or a school asks for a certified translation of a document, ask them what they
accept.</p>

<h2>Frequently asked questions</h2>
<h3>Can you translate Kikuyu to English?</h3>
<p>Yes, a Kikuyu speaker checks the transcript, then it is translated into English and checked, so it takes
longer than a Swahili order.</p>
<p>The checked Kikuyu transcript can also be translated by AI into 74 other languages.</p>
<h3>How long does a Kikuyu video take?</h3>
<p>It depends on the length and the review you choose, and your order page shows the expected delivery date as soon
as you order.</p>
<h3>Do I pay in US dollars?</h3>
<p>Yes, and the price is shown before you pay.</p>
<h3>Can I get captions burned into my video?</h3>
<p>Yes, with the Premium plan or as an add-on, in a look and size of your choice.</p>

<h2>Get started</h2>
<p>Play the <a href="/demo">demo</a>, see the <a href="/languages">full language list</a>, or read about our <a
href="/locations/dallas">Dallas office</a>.</p>
<p>For human review of the work, see the <a href="/human-review">human review page</a>.</p>"""
    },
    {
        "slug": "video-captioning-for-ada-and-wcag-guide-for-us-teams",
        "title": "Video Captioning for ADA and WCAG: A Plain-English Guide for US Teams",
        "category": "Accessibility & Compliance",
        "description": (
            "What the ADA, Section 508 and WCAG mean for captioning your videos, what makes captions good "
            "enough, and how to caption a video in minutes. Not legal advice."
        ),
        "body_html": """<p>If you publish video in the United States, someone will eventually ask whether it has
captions.</p>
<p>This guide explains in plain English what the main rules point to, what good captions look like, and how to
caption a video quickly, and it is not legal advice.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Captions for recorded video are a basic part of web accessibility under WCAG, the standard that the ADA's web
guidance, Section 508 and many agencies point to.</li>
<li>Good captions are accurate, in sync with the audio, complete, and easy to read, so an AI draft needs a check
before you rely on it.</li>
<li>With Kauli you upload the video, review the transcript, and download SRT or VTT files or a video with the
captions burned in.</li>
</ul></div>

<h2>The rules, in one minute</h2>
<p>The Americans with Disabilities Act is a civil rights law, and courts and the Department of Justice have looked
to WCAG when they judge whether web content is accessible.</p>
<p>Section 508 applies to federal agencies and to what they buy, and it also points to WCAG.</p>
<p>In 2024 the Department of Justice finalized a rule saying state and local governments must meet WCAG 2.1 Level AA
for their web content, with dates that depend on the size of the government, so check the current dates for
yours.</p>
<p>The FCC has its own rules for online video that was shown on television with captions.</p>
<p>Which rule applies depends on who you are, so ask your counsel or compliance team about yours.</p>

<h2>What WCAG asks of recorded video</h2>
<ul>
<li><strong>Captions for recorded video (1.2.2, Level A):</strong> speech and meaningful sounds in your videos are
available as text on screen.</li>
<li><strong>Audio description or a text alternative (1.2.3, Level A, and 1.2.5, Level AA):</strong> things that are
shown but not said are described.</li>
<li><strong>Live captions (1.2.4, Level AA):</strong> live events are captioned as they happen.</li>
<li><strong>Transcripts for audio only (1.2.1, Level A):</strong> a podcast or recording has a text version.</li>
</ul>
<p>Kauli helps with the text parts: captions for recorded video and a transcript for audio, while audio description
and live captions need other tools.</p>

<h2>What makes a caption good enough</h2>
<p>The FCC's caption quality standards are a useful checklist even when they do not apply to you.</p>
<ul>
<li><strong>Accuracy:</strong> the words match what was said, including names and numbers.</li>
<li><strong>Synchronization:</strong> the captions appear when the words are spoken.</li>
<li><strong>Completeness:</strong> the captions run from the start to the end, and include other speakers and sounds
such as [APPLAUSE].</li>
<li><strong>Placement:</strong> the captions do not cover important things on the screen.</li>
</ul>
<p>An AI draft gets you most of the way there quickly, and a person checking names, numbers and specialist terms
gets the rest.</p>

<h2>How to caption a video with Kauli</h2>
<ol>
<li>Sign in, choose <strong>Upload &amp; Process</strong>, and add your video.</li>
<li>Pick the spoken language and choose Instant AI, or add human review where the language offers it.</li>
<li>When it is ready, read the transcript beside the video and fix any wrong names or terms.</li>
<li>Download the captions as SRT or VTT for your video player, or download the video with the captions burned in.</li>
</ol>
<p>Kauli's captions follow set layout rules: at most two lines on screen (or one, if you choose), a limit on the
length of each line, timing to the word, and a reading speed that stays comfortable.</p>
<p>You can read how these file types differ in <a href="/blog/srt-vs-vtt-which-subtitle-format-to-use">SRT vs
VTT</a> and <a href="/blog/captions-vs-subtitles-vs-transcripts">captions vs subtitles vs transcripts</a>.</p>

<h2>Frequently asked questions</h2>
<h3>Are AI captions enough to meet the ADA?</h3>
<p>An AI draft is a starting point, because the standard is about captions being accurate, so check it, or add human
review where the language offers it.</p>
<h3>Does Kauli certify that my video is compliant?</h3>
<p>No, Kauli gives you captions and transcripts, and whether a video meets a rule depends on the rule that applies
to you.</p>
<h3>Which caption files can I download?</h3>
<p>You can download SRT, VTT, SBV and TTML files, a Word, PDF or text transcript, and a video with the captions
burned in.</p>
<h3>Can you caption live events?</h3>
<p>No, Kauli captions recordings, so live captioning needs a different service.</p>

<h2>Try it on one video</h2>
<p>See the <a href="/solutions/accessibility-compliance">accessibility and compliance page</a> and the <a
href="/solutions/captioning">captioning page</a> for options and plans.</p>
<p>You can also play the <a href="/demo">demo</a>, read about the <a href="/human-review">human review</a>
languages, or see how Kauli serves <a href="/us">customers in the United States</a>.</p>"""
    },
    {
        "slug": "spanish-transcription-and-captions-for-us-audiences",
        "title": "Spanish Transcription and Captions for US Businesses and Creators",
        "category": "Localization",
        "description": (
            "How US businesses, schools and creators can transcribe Spanish audio, add Spanish captions, "
            "and translate between Spanish and English in minutes."
        ),
        "body_html": """<p>Spanish is spoken in homes, classrooms, churches and workplaces across the United States.</p>
<p>If your audience speaks it, a transcript and captions in Spanish, and subtitles in English, are some of the most
useful things you can add to a video.</p>

<div class="m-key-takeaways"><p class="m-key-takeaways-label">Key takeaways</p><ul>
<li>Upload a Spanish recording and Kauli's Instant AI transcribes it in minutes, with Word, text and SRT downloads.</li>
<li>You can translate between Spanish and English, so one video can serve both audiences with captions or
subtitles.</li>
<li>Spanish varies a lot by country, so check names, places and slang in the transcript before you publish.</li>
</ul></div>

<h2>Spanish in the US is many Spanishes</h2>
<p>Mexican, Caribbean, Central American, Andean and Castilian Spanish differ in accent and in everyday words.</p>
<p>Speakers in the US also mix in English, which is often called Spanglish, and mixed sentences are harder to
transcribe than either language alone.</p>
<p>Instant AI is machine transcription and is not reviewed by a person, so read the transcript for names and
mixed-language phrases.</p>

<h2>Three things to do with Spanish video</h2>
<h3>1. Transcribe it</h3>
<p>Choose Spanish as the spoken language and download a transcript for notes, search, or a blog post.</p>
<h3>2. Caption it in Spanish</h3>
<p>Download an SRT or VTT file for your video player, or burn the captions into the video, one word at a time or as
a full line, for social media.</p>
<h3>3. Add English subtitles</h3>
<p>Choose transcription with translation, with Spanish as the spoken language and English as the target, and get
subtitles for English-speaking viewers.</p>
<p>It works the other way round too: English video with Spanish subtitles.</p>

<h2>Who uses it</h2>
<ul>
<li>Teachers and schools who send home lessons and notices in two languages.</li>
<li>Churches and community groups who caption services and meetings.</li>
<li>Small businesses and creators who post the same video to English and Spanish audiences.</li>
<li>Researchers and journalists who transcribe interviews.</li>
</ul>

<h2>What Kauli does not do</h2>
<p>Kauli is built for audio and video, and it does not issue certified or sworn translations.</p>
<p>Instant AI translation is machine translation that is not reviewed by a person, so for anything formal, have it
checked.</p>

<h2>Frequently asked questions</h2>
<h3>Can Kauli transcribe Spanish audio?</h3>
<p>Yes, choose Spanish as the spoken language and Instant AI transcribes it in minutes.</p>
<h3>Can I get English subtitles for a Spanish video?</h3>
<p>Yes, choose transcription with translation, with Spanish as the spoken language and English as the target.</p>
<h3>Does a person review Spanish transcripts?</h3>
<p>Instant AI is not reviewed by a person, and the Spanish human review page shows whether human review is available
for Spanish right now.</p>
<h3>How much does it cost?</h3>
<p>Your first minutes are free, then it is priced per audio-minute in US dollars, and you see the price before you
order.</p>

<h2>Get started</h2>
<p>See the <a href="/transcribe/spanish">Spanish transcription page</a>, the <a href="/human-review/spanish">Spanish
human review page</a>, and how Kauli serves <a href="/us">customers in the United States</a>.</p>
<p>Making video for social media? Read <a href="/blog/add-captions-and-dub-videos-for-tiktok-reels-and-shorts">how
to add captions and dub your videos for TikTok, Reels and Shorts</a>.</p>"""
    },
]


def seed_guides(author_id: str, publish: bool = True, guides: list[dict] | None = None) -> list[tuple[str, str]]:
    """Insert each guide whose slug is neither in the blog nor in the seeded-guides marker. Returns [(slug, outcome)].
    `guides` defaults to GUIDES; the Swahili and Kikuyu guides (blog_language_guides) are seeded the same way."""
    from . import db

    conn = db.get_conn()
    conn.execute("CREATE TABLE IF NOT EXISTS seeded_guides (slug TEXT PRIMARY KEY, seeded_at REAL NOT NULL)")
    done = {r["slug"] for r in conn.execute("SELECT slug FROM seeded_guides")}
    conn.commit()
    conn.close()
    existing = {p["slug"] for p in db.list_blog_posts(published_only=False)}
    out = []
    for post in (GUIDES if guides is None else guides):
        if post["slug"] in done:
            out.append((post["slug"], "already seeded"))
            continue
        if post["slug"] not in existing:
            db.create_blog_post(slug=post["slug"], title=post["title"], description=post["description"], body_html=post["body_html"],
                                author_id=author_id, status="published" if publish else "draft", category=post["category"])
            out.append((post["slug"], "published" if publish else "draft"))
        else:
            out.append((post["slug"], "kept the existing post"))
        conn = db.get_conn()
        conn.execute("INSERT OR IGNORE INTO seeded_guides (slug, seeded_at) VALUES (?, strftime('%s','now'))", (post["slug"],))
        conn.commit()
        conn.close()
    return out


def seed_guides_at_startup() -> None:
    """Called once when the app starts. Does nothing until a staff account exists to be the author."""
    try:
        from . import blog_seed
        author = blog_seed._default_author_id()
        if author:
            from . import blog_dubbing, blog_language_guides, blog_repurposing
            seed_guides(author)
            seed_guides(author, guides=blog_language_guides.GUIDES + blog_repurposing.GUIDES + blog_dubbing.GUIDES)
    except Exception:
        pass     # a guide failing to seed must never stop the site starting
