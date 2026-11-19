"""The look and words of the two landing pages an ad lands on: the YouTube creators page and the podcast page.

These keys are laid over the pages that solution_pages.py builds (see refresh there), so each page keeps its long,
search-friendly text and its FAQ and only changes how it is dressed:
  hero_layout "art"   headline on the left, the way in under it, a picture on the right (hero_art: link or transcript)
  hero_try            "button" (one Upload Now button) or "card" (the drop area, the language and the button)
  hero_bar            the Fast / 76+ languages / High Accuracy strip sits under the menu instead of under the hero
  points, kb_cols     short cards (a title and one line each); the long text stays under "Learn more"
  link_bar            a band under the cards: paste a YouTube link and press Get Audio
  real_demo, demo_tabs, demo_video   the playable demo from the home page, with the recording types that suit the
                      page, and a short video above it
"""
from __future__ import annotations

from . import solution_sectors

YOUTUBERS = {
    "hero_layout": "art", "hero_art": "link", "hero_try": "button",
    "hero_h1": "Translate your YouTube videos", "hero_accent": "YouTube videos",
    "hero_sub": "Paste a link to get started.", "hero_cta": "Upload Now",
    "hero_dz_sub": "Drag & drop or click to upload",
    "hero_talk": False, "try_lang": "en", "tour": None,
    "why_heading": "Built for how creators work", "why_accent": "creators work", "kb_cta": False, "kb_cols": 2,
    "points": [
        {"title": "Paste a link, not a file", "short": "Just a YouTube URL.", "icon": "link",
         "body": "Give us a YouTube URL and we fetch the audio, so there is no download and re-upload."},
        {"title": "Push captions to your channel", "short": "Publish captions in your language.", "icon": "download",
         "body": "Connect your channel and publish finished captions to the video, in the languages you ordered."},
        {"title": "Auto-import your channel", "short": "New uploads, one-click orders.", "icon": "bolt",
         "body": "New public uploads appear as one-click pending orders. Nothing runs or bills until you choose."},
        {"title": "Up to 99% accurate", "short": "Review what matters.", "icon": "target",
         "body": "Add human review for your best videos, so the words that matter are right."},
    ],
    "link_bar": {"heading": "Turn YouTube videos into captions.", "cta": "Try It Now"},
    "real_demo": "video", "demo_tabs": ["video"],
    "demo_h2": "See it on a video like yours",
    "demo_lede": "Play the original video, then the same video with its words in another language.",
}

PODCAST = {
    "hero_layout": "art", "hero_art": "transcript", "hero_try": "card", "hero_bar": True,
    "hero_h1": "Podcast transcripts in minutes, for pennies a minute",
    "hero_accent": "in minutes, for pennies a minute",
    "hero_sub": "Upload an episode. Get a timestamped transcript.", "hero_dz": "Upload your video or audio",
    "hero_cta": "Transcribe Now", "hero_talk": True, "tour": None,
    "why_heading": "Built for show notes, not just archives", "why_accent": "show notes", "kb_cta": False, "kb_cols": 4,
    "points": [
        {"title": "Speaker labels", "short": "Host and guest labels.", "icon": "mic",
         "body": "Hosts and guests are labelled where the recording has multiple voices, so the transcript reads like "
                 "a conversation."},
        {"title": "Timestamped lines", "short": "Jump to any moment.", "icon": "clock",
         "body": "Jump to any moment from the transcript - handy for chapters, clips and quotes."},
        {"title": "Word, text and SRT", "short": "Download in your format.", "icon": "download",
         "body": "Paste into your CMS from the .txt, edit in the .docx, or use the SRT for captions on video "
                 "versions of the episode."},
        {"title": "Pricing for creators", "short": "First minutes free.", "icon": "coins",
         "body": "Your first minutes are free, and the price of a full episode is shown before you order."},
        {"title": "76+ languages", "short": "AI transcription, with human review options.", "icon": "globe",
         "body": "Instant AI transcribes 76+ languages, and podcasts in Swahili, Kikuyu, English, Chinese (Mandarin), "
                 "German and Spanish can add human review."},
    ],
    "real_demo": "podcast", "demo_tabs": ["podcast"],
    "demo_h2": "Hear it on a podcast",
    "demo_lede": "Watch the short demo, then play a sample episode: the original audio, then the same words "
                 "translated.",
    "demo_video": {"src": "/static/demo/pods-demo.mp4", "poster": "/static/demo/pods-demo.jpg",
                   "title": "A podcast episode, start to finish", "sub": "16 seconds"},
}


def apply(pages: dict) -> None:
    pages.get("youtubers", {}).update(YOUTUBERS)
    pages.get("podcast-transcription", {}).update(PODCAST)
    solution_sectors.apply(pages)          # NGOs, media and broadcast, call centers, courses, interviews
