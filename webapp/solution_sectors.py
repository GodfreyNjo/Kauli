"""The look and words of five sector pages: NGOs, media and broadcast, call centers, courses and training, interviews.

Laid over the pages solution_pages.py builds, as solution_creators.py does for the YouTube and podcast pages: each
page keeps its long, search-friendly text and FAQ (under "Read more" / "Learn more") and changes only how it is dressed.
New keys used here (see solution_page.html and its partials):
  hero_try "bar"     one wide row: the drop area, the formats, the language and the button (the NGO page)
  hero_art           the picture on the right of the hero: video-srt, calls, lesson or interview (_sp_hero_art.html)
  hero_note          a line under the sub-heading, with a link (hero_note_link)
  pipeline           the "automated pipeline" card (_sp_pipeline.html). Every destination named in it is real: a
                     finished
                     order is sent by itself to the services the customer connected and switched on (connections.
                     deliver_order_ready), and to their signed webhook or through the API.
  point.art          a small drawing inside a benefit card (_sp_kb_art.html)
  kb_cta_href        where the button under the benefits goes (#sp-try opens the upload at the top)
  demo_tabs, demo_video   only the page's own playable demo, with its short video above it, after the benefits
"""
from __future__ import annotations

# Only what a customer can connect today on the Integrations tab (Dropbox and OneDrive are still "Coming soon").
DESTINATIONS = ["Google Drive", "Google Docs", "Notion", "Slack", "Microsoft Teams", "API and webhooks"]


def _video(slug: str, title: str, seconds: int) -> dict:
    return {"src": f"/static/demo/{slug}-demo.mp4", "poster": f"/static/demo/{slug}-demo.jpg", "title": title,
            "sub": f"{seconds} seconds"}


NGOS = {
    "hero_layout": "inline", "hero_try": "bar", "hero_talk": False, "tour": None,
    "kicker": "For NGOs and civil society",
    "hero_h1": "Reach every community in its own language", "hero_accent": "its own language",
    "hero_sub": "Transcripts, translations and dubbing for field interviews, training videos and campaigns.",
    "hero_dz": "Upload your video or audio", "hero_dz_sub": "Drag & drop or click to upload",
    "hero_formats": ["MP4", "MP3", "WAV"], "hero_cta": "Select files",
    "pipeline": {
        "heading": "From field recording to every language", "accent": "every language",
        "sub": "Upload once. Kauli transcribes, translates and dubs, then sends the result to where your team works.",
        "steps": [
            {"icon": "cloud", "title": "Upload", "text": "Video or audio from the field"},
            {"icon": "mic", "title": "Transcribe", "text": "76+ languages, speakers labelled"},
            {"icon": "translate", "title": "Translate and dub", "text": "Into the languages you serve"},
            {"icon": "bolt", "title": "Automate", "text": "Sent on by itself when it is ready"},
        ],
        "dest_title": "Use it anywhere", "dest": DESTINATIONS,
        "note": "Connect a tool once in your account; every finished order goes there without anyone copying files.",
    },
    "why_heading": "Built for field and campaign work", "why_accent": "campaign work", "kb_cols": 4,
    "kb_cta": True, "benefit_cta": "Upload free", "kb_cta_href": "#sp-try",
    "points": [
        {"title": "76+ languages", "short": "One platform, many communities.", "icon": "globe",
         "body": "Transcribe in the language spoken in the recording, from Swahili and Kikuyu to French, Arabic and "
                 "Spanish, and translate into the languages your programmes serve."},
        {"title": "High accuracy", "short": "AI, with a human review option.", "icon": "shield",
         "body": "Instant AI is fast and labelled as AI. Add human review in selected languages when the words must be "
                 "right, for a report, a donor or a court."},
        {"title": "Consent first", "short": "Voices are cloned only with consent.", "icon": "ok",
         "body": "A voice is cloned for a dub only after the person ordering confirms the speaker agreed, and that "
                 "confirmation is kept on the order."},
        {"title": "Clear pricing", "short": "Pay per minute, with invoices.", "icon": "coins",
         "body": "You see the price before you pay, per audio minute. Every payment has an invoice to download for "
                 "your grant reporting."},
    ],
    "real_demo": "field", "demo_tabs": ["field"],
    "demo_h2": "Hear it on a field recording",
    "demo_lede": "Watch the short demo, then play a field interview: the original audio, then the same words "
                 "translated.",
    "demo_video": _video("field", "A field recording, start to finish", 14),
}

MEDIA = {
    "hero_layout": "art", "hero_art": "video-srt", "hero_try": "button", "hero_talk": True, "tour": None,
    "kicker": "For media and broadcast",
    "hero_h1": "Ready subtitles and dubs. Your deadline.", "hero_accent": "Your deadline.",
    "hero_sub": "Fast. Accurate. In your workflow.",
    "hero_note": "AI-powered, human-reviewed when you choose, and delivered",
    "hero_note_link": {"text": "automatically through our integrations", "href": "/#integrations"},
    "hero_cta": "Upload Free", "hero_dz_sub": "Drag & drop or click to upload",
    "pipeline": {
        "style": "card", "heading": "Automated pipeline",
        "sub": "From upload to delivery, integrations keep your workflow moving.",
        "steps": [
            {"icon": "cloud", "title": "1. Upload", "text": "Video or audio"},
            {"icon": "bolt", "title": "2. AI and review", "text": "Transcribe, subtitle or dub"},
            {"icon": "download", "title": "3. Deliver", "text": "SRT, VTT or video"},
        ],
        "dest_title": "Sent to your tools", "dest": DESTINATIONS,
    },
    "why_heading": "Built for real deadlines", "why_accent": "real deadlines", "kb_cols": 3,
    "kb_cta": True, "benefit_cta": "Talk to us about your next deadline", "kb_cta_href": "/demo",
    "points": [
        {"title": "Fast", "short": "Get to editing faster.", "icon": "bolt", "art": "stopwatch",
         "body": "Instant AI has a first draft of subtitles in minutes, so editors start from text, not from silence."},
        {"title": "76+ languages", "short": "Global coverage for your content.", "icon": "globe", "art": "flags",
         "body": "Subtitle and dub into the languages your audience speaks, from one upload."},
        {"title": "High accuracy", "short": "AI draft + human review.", "icon": "target", "art": "srt",
         "body": "Add human review for the programmes that go to air, and download broadcast-ready SRT, VTT or video."},
    ],
    "real_demo": "news", "demo_tabs": ["news"],
    "demo_h2": "See it on a news segment",
    "demo_lede": "Watch the short demo, then play a news clip: the original audio, then the same words translated.",
    "demo_video": _video("news", "A news segment, start to finish", 17),
}

CALLS = {
    "hero_layout": "art", "hero_art": "calls", "hero_try": "button", "hero_talk": False, "tour": None,
    "hero_h1": "Every call transcribed, searchable and ready to review", "hero_accent": "ready to review",
    "hero_sub": "Recorded calls hold what your customers actually say. We make them easy to find and review.",
    "hero_cta": "Upload now", "hero_dz_sub": "Upload your audio or video: drag and drop or click",
    "pipeline": {
        "heading": "Calls in, notes out", "accent": "notes out",
        "sub": "Every finished call goes on to your team's tools by itself.",
        "steps": [
            {"icon": "cloud", "title": "Upload", "text": "Call recordings, one or many"},
            {"icon": "mic", "title": "Transcribe", "text": "Agent and customer labelled"},
            {"icon": "sparkle", "title": "Summarize", "text": "Key points and action items"},
            {"icon": "bolt", "title": "Automate", "text": "Sent on when it is ready"},
        ],
        "dest_title": "Into your tools",
        "dest": ["Google Sheets", "Slack", "Notion", "Google Drive", "API and webhooks"],
    },
    "why_heading": "Built for quality, coaching and review", "why_accent": "coaching and review", "kb_cols": 3,
    "kb_checks": ["Review calls faster", "Coach with real examples", "Search every call", "Keep a written record"],
    "kb_cta": True, "benefit_cta": "Try it on one of your own calls", "kb_cta_href": "#sp-try",
    "points": [
        {"title": "Agent and customer, separated", "short": "Distinct speaker labels and timestamps.", "icon": "mic",
         "art": "bubbles",
         "body": "Each voice gets its own label and every line its time, so a reviewer jumps straight to the moment."},
        {"title": "Notes in seconds", "short": "AI summaries and action items.", "icon": "check", "art": "notes",
         "body": "Every call gets an overview, key points and action items, ready for the coaching session."},
        {"title": "Up to 99% accurate where it matters", "short": "Human review for the calls that count.",
         "icon": "shield", "art": "shield99",
         "body": "Add human review for escalations and disputes, so the words in the record are the words said."},
    ],
    "real_demo": "call", "demo_tabs": ["call"],
    "demo_h2": "Hear it on a support call",
    "demo_lede": "Watch the short demo, then play a support call: the original audio, then the same words translated.",
    "demo_video": _video("call", "A support call, start to finish", 23),
}

COURSES = {
    "hero_layout": "art", "hero_art": "lesson", "hero_try": "button", "hero_talk": False, "tour": None,
    "hero_h1": "Built for courses and training", "hero_accent": "courses and training",
    "hero_sub": "Transcripts, subtitles and dubbing for every lesson.",
    "hero_cta": "Upload a lesson", "hero_dz_sub": "Drag & drop or click to upload",
    "pipeline": {
        "heading": "From one lesson to every language", "accent": "every language",
        "sub": "Upload a lesson once. The transcript, the subtitles and the dubbed versions follow, and go where your "
               "course lives.",
        "steps": [
            {"icon": "cloud", "title": "Upload a lesson", "text": "Video or audio"},
            {"icon": "mic", "title": "Transcribe and subtitle", "text": "Searchable text, SRT and VTT"},
            {"icon": "translate", "title": "Translate and dub", "text": "Into your learners' languages"},
            {"icon": "bolt", "title": "Automate", "text": "Sent on by itself when it is ready"},
        ],
        "dest_title": "Where your course lives", "dest": DESTINATIONS,
    },
    "why_heading": "Built for courses and training", "why_accent": "and training", "kb_style": "tiles", "kb_cols": 4,
    "kb_cta": True, "benefit_cta": "Run a lesson through Kauli", "kb_cta_href": "#sp-try",
    "points": [
        {"title": "Searchable transcripts", "short": "Find what you need, fast.", "icon": "mic",
         "body": "Every lesson becomes text learners can search, quote and revise from."},
        {"title": "Downloadable subtitles", "short": "SRT and VTT for every lesson.", "icon": "download",
         "body": "Download subtitles for your learning platform, or a video with them burned in."},
        {"title": "Localize in minutes", "short": "Translate and dub.", "icon": "translate",
         "body": "Translate the subtitles or dub the lesson into another language from the same upload."},
        {"title": "Consistent terminology", "short": "Add notes or a style guide.", "icon": "tag",
         "body": "Give the names and terms of your course once, as notes or a style guide, and they are used every "
                 "time."},
    ],
    "real_demo": "course", "demo_tabs": ["course"],
    "demo_h2": "Hear it on a lesson",
    "demo_lede": "Watch the short demo, then play a lesson: the original audio, then the same words translated.",
    "demo_video": _video("course", "A lesson, start to finish", 16),
}

INTERVIEWS = {
    "hero_layout": "art", "hero_art": "interview", "hero_try": "card", "hero_talk": True, "tour": None,
    "hero_h1": "Interview transcripts with speaker labels and timestamps",
    "hero_accent": "speaker labels and timestamps",
    "hero_sub": "Turn interviews into searchable, quotable text, fast.",
    "hero_dz": "Upload your video or audio", "hero_cta": "Transcribe Now",
    "pipeline": {
        "heading": "From recording to quotes", "accent": "quotes",
        "sub": "The transcript is ready to quote, and goes on to your notes by itself.",
        "steps": [
            {"icon": "cloud", "title": "Upload", "text": "The interview recording"},
            {"icon": "mic", "title": "Transcribe", "text": "Who spoke, and when"},
            {"icon": "check", "title": "Review", "text": "Edit in the browser, or add human review"},
            {"icon": "bolt", "title": "Automate", "text": "Sent on when it is ready"},
        ],
        "dest_title": "Into your notes",
        "dest": ["Google Docs", "Notion", "Google Drive", "Google Sheets", "API and webhooks"],
    },
    "why_heading": "Built for interviews, not just meetings", "why_accent": "just meetings", "kb_cols": 2,
    "kb_cta": True, "benefit_cta": "Try it on a real interview", "kb_cta_href": "#sp-try",
    "points": [
        {"title": "Know who spoke and when", "short": "Speaker labels + timestamps.", "icon": "mic",
         "body": "Interviewer and guest are labelled and every line has its time, so a quote is easy to check."},
        {"title": "76+ languages", "short": "Transcribe in the interview's language.", "icon": "globe",
         "body": "Transcribe in the language the interview was held in, then translate it if you need to."},
        {"title": "Clean read or verbatim", "short": "Human-reviewed orders: choose your format.", "icon": "bolt",
         "body": "Clean read drops the ums and false starts; verbatim keeps every word, for research that needs it."},
        {"title": "Export to Word or text", "short": "Download .docx or .txt.", "icon": "download",
         "body": "Download Word, text, PDF or subtitles, or have the transcript sent to Google Docs or Notion."},
        {"title": "Human review where it counts", "short": "Instant AI isn't reviewed by a person.", "icon": "shield",
         "body": "Instant AI is fast and labelled as AI. Add human review when a quote will be published."},
    ],
    "real_demo": "interview", "demo_tabs": ["interview"],
    "demo_h2": "Hear it on an interview",
    "demo_lede": "Watch the short demo, then play an interview: the original audio, then the same words translated.",
    "demo_video": _video("interview", "An interview, start to finish", 14),
}

PAGES = {"ngos": NGOS, "media-broadcast": MEDIA, "call-centers": CALLS, "e-learning": COURSES,
         "interview-transcription": INTERVIEWS}


def apply(pages: dict) -> None:
    for slug, look in PAGES.items():
        if slug in pages:
            pages[slug].update(look)
