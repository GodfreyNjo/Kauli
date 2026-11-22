"""A guide to content repurposing: what to make from one recording and how Kauli's services do each step.

Seeded and published at startup like the other guides (see blog_guides.seed_guides). House style as in blog_seed.py: one
sentence per paragraph, exactly three key takeaways before the first h2, no invented statistics, no named providers.
Every product statement matches the live product: a follow-up order starts from the transcript the customer already has
(with their corrections), subtitles come as SRT and VTT or go to YouTube, dubbing is Instant AI in English and
Swahili and human-reviewed in Chinese, German and Spanish, and finished files are delivered to Google Drive, Google
Docs, Notion, Slack, Microsoft Teams, the API and webhooks. Prices are not quoted, so the guide cannot go stale.
"""
from __future__ import annotations

from .blog_language_guides import _guide

FAQ = [
    ("What is content repurposing?",
     ["Content repurposing means turning one piece of content, such as a recording, into several other forms.",
      "A single interview can become a transcript, an article, subtitles, translations, a dubbed video and "
      "a summary."]),
    ("How do I repurpose a video or podcast?",
     ["Start with an accurate transcript, because every other form is built from it.",
      "Then add subtitles, write articles or show notes from the text, translate it, and dub the video if you want "
      "to reach people in another language."]),
    ("What is the best way to turn a recording into a blog post?",
     ["Transcribe it with human review if you will publish it, then edit the text into an article.",
      "A summary written from your own transcript gives you headings and key points to start from."]),
    ("Can I repurpose content into other languages?",
     ["Yes, a checked transcript can be translated, turned into subtitles or dubbed.",
      'See <a href="/languages">all the languages Kauli supports</a>.']),
    ("How much does repurposing cost with Kauli?",
     ["Each step is priced per minute of audio, and you only pay for the steps you add.",
      'Your first 30 minutes of Instant AI transcription each month are free, and the rates are on the <a '
      'href="/pricing">pricing page</a>.']),
]


def _with_faq(guide: dict) -> dict:
    """Fill the "Frequently asked questions" section: each question an h3 with its answer, for search results."""
    items = "".join(f"<h3>{q}</h3>" + "".join(f"<p>{p}</p>" for p in answer) for q, answer in FAQ)
    guide["body_html"] = guide["body_html"].rstrip() + items
    return guide


GUIDES = [
    _guide(
        "content-repurposing-get-more-from-every-recording",
        "Content Repurposing: Get More from Every Recording",
        "Localization",
        "Content repurposing made simple: turn one recording into a transcript, articles, subtitles, translations, "
        "dubbed video and summaries with Kauli.",
        ["Most recordings are used once, on the day they are published, and then forgotten.",
         "Repurposing means getting more from what you already made, and a good transcript is where it starts."],
        ["One accurate transcript is the base for written content, subtitles, translations, dubs and summaries.",
         "Kauli starts each follow-up from the transcript you already have, corrections included, so you never "
         "upload or pay to transcribe the same file twice.",
         "Choose human review for anything you publish under your name, and use Instant AI for drafts and "
         "searching."],
        [("What is content repurposing, and why do it", [
            "A talk, interview, lesson or video contains ideas that can reach people in more than one form.",
            "Some people read, some watch without sound, and some speak another language.",
            "Repurposing meets each of them without recording anything new."]),
         ("How to repurpose a video or podcast, step 1: start with an accurate transcript", [
            "Upload the recording and choose Instant AI for a draft in minutes, or human review for a transcript "
            "checked against your audio.",
            "Instant AI is about 90% accurate on clear audio and is always labelled as AI, and human review reaches "
            "up to 99%.",
            "Fix names and terms once, because every later step starts from your corrected text.",
            'The <a href="/blog/verbatim-vs-clean-read-transcription">difference between verbatim and clean read</a> '
            "helps you choose the style before you order."]),
         ("Step 2: Turn the transcript into written content", [
            "A transcript is raw material for articles, show notes, newsletters and quotes.",
            "Kauli can write a summary from your transcript in the format you choose, such as a meeting summary, "
            "lesson recap or interview highlights.",
            "The summary is written only from what was said, and a section the recording does not cover says so "
            "instead of being made up.",
            'See <a href="/blog/podcast-transcripts-why-and-how">why podcast transcripts matter</a> for ideas that '
            "apply to any recording."]),
         ("Step 3: Add subtitles and captions", [
            "Subtitles let people follow your video without sound, which is how much video is watched.",
            "Captions also open your content to deaf and hard-of-hearing viewers.",
            "Download SRT or VTT files, or connect your channel and publish the captions to YouTube.",
            'The guide <a href="/blog/srt-vs-vtt-which-subtitle-format-to-use">SRT vs VTT</a> explains which to '
            "pick, and <a href=\"/solutions/captioning\">captioning</a> shows the options."]),
         ("Step 4: Translate for new audiences", [
            "A checked transcript can be translated into other languages, so the same recording reaches viewers "
            "who would never have found it.",
            "Instant AI translation is quick, and human review adds an editor who makes the result read naturally.",
            'Read <a href="/blog/add-subtitles-to-video-in-another-language">adding subtitles in another '
            'language</a> and <a href="/solutions/video-translation">video translation</a> to see how it works.',
            'If your audience speaks Swahili or Kikuyu, our <a href="/swahili">Swahili</a> and <a '
            'href="/kikuyu">Kikuyu</a> pages show what we do for each.']),
         ("Step 5: Dub the video", [
            "A dub replaces the original voice with a voice in the viewer's language.",
            "Dubbing with Instant AI is available in English and Swahili, and in Chinese, German and Spanish with "
            "human review.",
            "Because the voice is synthetic it is always labelled as such, and a person checks the translated script "
            "first when you choose human review.",
            'See <a href="/solutions/video-dubbing">video dubbing</a> for how a dub is made.']),
         ("Step 6: Do more with the same file", [
            'On a finished order, the "Do more with this file" button offers the next step, such as a translation, '
            "a dub or a human check.",
            "It creates a normal order from the stored file, so you do not upload again.",
            "Your corrections, speaker names and formatting carry over, and the new order goes straight to the new "
            "work.",
            "Each step is priced the usual way, so you only pay for what you add."]),
         ("Step 7: Send the results where you work", [
            "Finished files can be delivered to Google Drive, Google Docs, Notion, Slack, Microsoft Teams, or to "
            "your own system through the API and webhooks.",
            "That turns repurposing into a routine: record, and the transcript and subtitles arrive where your team "
            "already looks.",
            'The guide <a href="/blog/podcast-transcripts-to-your-website-with-webhooks">publishing transcripts '
            'with webhooks</a> and the <a href="/developers">developers page</a> show how.']),
         ("A simple plan for one recording", [
            "Day one: upload the recording and get the transcript, then fix names and terms.",
            "Next: publish the subtitles on the video and turn the transcript into an article or show notes.",
            "Then: translate the best recordings and dub the ones that earn the most views.",
            "Finally: let your integrations deliver each new transcript automatically."]),
         ("Who uses this", [
            'Video creators use it to grow their channels, as shown on the <a href="/solutions/youtubers">YouTubers '
            "page</a>.",
            'Course creators use it to reach learners in their own language, as shown on the <a '
            'href="/solutions/e-learning">e-learning page</a>.',
            "Podcasters, churches, newsrooms and training teams use the same steps on their own recordings."]),
         ("Getting started", [
            "Create a free account, and your first 30 minutes of Instant AI transcription each month are free.",
            'Try it on one recording and follow the steps above, or <a href="/demo">book a demo</a> to see the '
            "whole workflow."]),
         ("Frequently asked questions", [])],
    ),
]
GUIDES = [_with_faq(g) for g in GUIDES]
