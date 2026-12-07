"""The words on the Swahili and Kikuyu pages: /swahili, /kikuyu and the four service pages under each.

Everything here is a plain statement of what Kauli does today. Prices are never typed in: they appear as {ai_tr},
{ai_tl}, {ai_dub}, {hu_tr}, {hu_tl} and {hu_dub} and are filled from the price card, so a page can never disagree with
the order form. Every Kikuyu file is checked line by line by a Kikuyu speaker (a speech model may write the first
draft) and there is no synthetic Kikuyu voice, so no Kikuyu text claims an instant result or a Kikuyu voice. No hosting,
network or transcription provider is named, and no statistic is quoted that Kauli cannot back.
"""
from __future__ import annotations

SERVICES = ("transcription", "translation", "dubbing", "subtitles")
SERVICE_LABELS = {"transcription": "Transcription", "translation": "Translation", "dubbing": "Dubbing",
                  "subtitles": "Subtitles"}

LANGUAGES = {
    "swahili": {
        "name": "Swahili", "native": "Kiswahili", "code": "sw", "other": "kikuyu",
        "title": "Swahili Transcription, Translation & Dubbing",
        "description": "Swahili transcription, translation, subtitles and dubbing from a Nairobi team. Instant AI in "
                       "minutes or checked by a person, with prices shown up front.",
        "eyebrow": "Kiswahili transcription, translation, dubbing and subtitles",
        "h1": ("Swahili", "Transcription, Translation & Dubbing"),
        "lede": "Turn Swahili audio and video into accurate text, subtitles and dubbed voices. Get an Instant AI draft "
                "in minutes, or have a Swahili editor check every line against your recording.",
        "pills": ["Instant AI draft", "Checked by a person", "Prices shown up front", "Serving all of Kenya"],
        "trust": [
            ("Checked by a person", "A Swahili editor listens to your recording and fixes names, numbers and slang "
                                    "before you receive it."),
            ("Fast when you need it", "Instant AI returns a draft for most files in minutes, labelled as AI so you "
                                      "know what you have."),
            ("Everyday Kenyan speech", "Swahili mixed with English and Sheng is handled by people who speak it, not "
                                       "guessed by a model."),
            ("Prices you can see", "Every rate is on the page, with no quote form to fill before you learn the cost."),
        ],
        "steps": [
            ("Upload or paste a link", "Send an audio or video file, or a link to it."),
            ("Choose AI or human review", "Instant AI for speed, or a Swahili editor for the best accuracy."),
            ("Get your files", "Download text, Word, SRT and VTT files, or publish captions to YouTube."),
        ],
        "sample_title": "What a checked Swahili line looks like",
        "sample_intro": "The same line twice: once as it was spoken, with an English word in it, and once "
                        "standardised by an editor. You choose which style you want.",
        "before_label": "As spoken", "after_label": "Standard Swahili",
        "sample_before": "Karibu kwenye kipindi chetu cha leo, tuongee kuhusu budget ya mwaka huu.",
        "sample_after": "Karibu kwenye kipindi chetu cha leo, tuzungumze kuhusu bajeti ya mwaka huu.",
        "sample_note": "Word for word keeps mixed speech exactly as said. A clean read tidies it. Either way a "
                       "person checks it.",
        "compare_cols": ("Machine-only tools", "Typical agencies", "Kauli"),
        "compare": [
            ("Price shown on the page", ("Often", "Often a quote", "Yes")),
            ("Checked by a Swahili editor", ("No", "Yes", "Yes")),
            ("Draft in minutes", ("Yes", "Rarely", "Yes")),
            ("Swahili, Kikuyu and English in one place", ("Rarely", "Sometimes", "Yes")),
            ("SRT and VTT files, YouTube publishing", ("Sometimes", "Sometimes", "Yes")),
        ],
        "nairobi_title": "Swahili services for Nairobi and all of Kenya",
        "nairobi": [
            "Kauli began in Nairobi with Swahili and Kikuyu, and the team that reviews your work works in the "
            "language you are sending.",
            "Most customers work with us online from Nairobi, Mombasa, Kisumu, Nakuru and abroad.",
        ],
        "who": ["Churches and ministries", "Radio and TV producers", "NGOs and researchers", "Universities and schools",
                "YouTubers and podcasters", "Law firms and courts", "Call centres and banks",
                "Government and county teams"],
        "keywords": ["swahili", "kiswahili", "sheng"],
        "faq": [
            ("Can Kauli transcribe Swahili audio and video?",
             "Yes. Instant AI gives you a draft in minutes and is about 90% accurate on clear audio. It is always "
             "labelled as AI. Human review, where a Swahili editor checks the draft against your recording, reaches "
             "up to 99%."),
            ("How much does Swahili transcription cost?",
             "Instant AI transcription is ${ai_tr} a minute and a human-reviewed transcript is ${hu_tr} a minute. "
             "Translation is ${ai_tl} a minute with Instant AI and ${hu_tl} reviewed, and dubbing is ${ai_dub} and "
             "${hu_dub}. Your first 30 minutes of Instant AI each month are free."),
            ("Do you handle Swahili mixed with English or Sheng?",
             "Yes. Mixed speech is where machine transcripts slip most, so a person checks it when you choose human "
             "review. Tell us the style you want, a clean read or word for word, and add a list of names or terms "
             "if you have one."),
            ("Can I try it before I pay?",
             "Yes. The first 30 minutes of Instant AI transcription are free every month, and the free upload box "
             "on our home page lets you try a short Swahili clip without an account."),
            ("How long does it take?",
             "Instant AI returns most files in minutes. Human review takes longer and depends on the length of "
             "the recording and how busy the Swahili editors are, so tell us your deadline when you order."),
            ("Can you translate Swahili to English and English to Swahili?",
             "Yes, in both directions. Instant AI translation is quick, and a Swahili editor can check the result "
             "so it reads naturally to your audience."),
            ("Can you dub my video into Swahili?",
             "Yes. Swahili and English both have synthetic voices, so a video can be dubbed in either direction. "
             "The translation is checked before it is voiced if you choose human review."),
            ("Can I work with you from outside Nairobi?",
             "Yes. You can upload from anywhere, and customers in Nairobi, across Kenya and abroad use the same "
             "pages and prices."),
        ],
        "services": {
            "transcription": {
                "title": "Swahili Transcription Services | Nairobi",
                "description": "Swahili audio and video transcription from a Nairobi team: Instant AI in minutes or "
                               "checked by a person, with Word, text and SRT files.",
                "h1": "Swahili transcription services",
                "lede": "Upload Swahili audio or video and get an accurate transcript. Choose Instant AI for a "
                        "draft in minutes, or a Swahili editor for a checked, ready-to-publish text.",
                "sections": [
                    ("Two ways to get your Swahili transcript",
                     ["Instant AI transcribes your recording in minutes and is about 90% accurate on clear audio.",
                      "Human review adds a Swahili editor who listens to the recording and corrects the draft, "
                      "reaching up to 99%."]),
                    ("Built for the way Swahili is really spoken",
                     ["Interviews, sermons, meetings and radio rarely stay in one language.",
                      "Editors handle English words inside Swahili sentences and Sheng, and keep names and numbers "
                      "exactly as spoken."]),
                ],
                "points": ["Speaker labels and timestamps on request", "Clean read or word for word",
                           "Word, text, SRT and VTT downloads", "Private by default, with files you can delete"],
                "price_line": "Instant AI ${ai_tr} a minute. Human review ${hu_tr} a minute.",
                "keywords": ["transcrib", "swahili"],
                "faq": [
                    ("How accurate is Swahili transcription?",
                     "Instant AI is about 90% accurate on clear audio and is always labelled as AI. Human review, "
                     "where a Swahili editor checks it against your recording, reaches up to 99%."),
                    ("What audio gives the best result?",
                     "One speaker at a time, a quiet room and a microphone close to the speaker. Noise and people "
                     "talking over each other lower accuracy, which is where human review helps most."),
                    ("Can you transcribe interviews with two or more speakers?",
                     "Yes. Ask for speaker labels and each speaker's lines are marked, with timestamps if you want "
                     "them."),
                    ("What file types can I upload?",
                     "Common audio and video files, or a link to a video. The order form lists the accepted "
                     "formats and the size limit."),
                    ("How much does it cost per minute?",
                     "Instant AI is ${ai_tr} a minute and human-reviewed transcription is ${hu_tr} a minute. The "
                     "first 30 minutes of Instant AI each month are free."),
                ],
            },
            "translation": {
                "title": "Swahili to English Translation Services",
                "description": "Translate Swahili audio, video and text into English and back. Instant AI or checked "
                               "by a person, with the price shown before you order.",
                "h1": "Swahili to English translation",
                "lede": "Translate Swahili recordings into English, or English into Swahili, with a transcript you "
                        "can read, edit and download.",
                "sections": [
                    ("Translation that starts from an accurate transcript",
                     ["A translation is only as good as the words it starts from.",
                      "Kauli transcribes the Swahili first, then translates it, so you can read the source and the "
                      "translation side by side."]),
                    ("Meaning, not word for word",
                     ["Swahili proverbs, greetings and humour rarely survive a literal translation.",
                      "With human review a Swahili editor adjusts the English so it reads the way a native speaker "
                      "would write it."]),
                ],
                "points": ["Swahili to English and English to Swahili", "Transcript and translation together",
                           "Subtitle files in the target language", "Glossaries for names and terms"],
                "price_line": "Instant AI ${ai_tl} a minute. Human review ${hu_tl} a minute.",
                "keywords": ["translat", "swahili"],
                "faq": [
                    ("Do you translate audio and video, or only text?",
                     "Audio and video. Kauli transcribes the recording and then translates it, and you download "
                     "both versions."),
                    ("Which directions are available?",
                     "Swahili to English and English to Swahili. Tell us if you need another language alongside "
                     "Swahili."),
                    ("Is machine translation good enough?",
                     "Instant AI translation is good for understanding and quick drafts. For anything you publish, "
                     "choose human review so a Swahili editor checks tone and idiom."),
                    ("Can you keep names and terms consistent?",
                     "Yes. Send a list of names, places and terms with your order and the editor uses them "
                     "throughout."),
                    ("How much does it cost?",
                     "Translation is ${ai_tl} a minute with Instant AI and ${hu_tl} a minute with human review."),
                ],
            },
            "dubbing": {
                "title": "Swahili Dubbing & Voice-Over Services",
                "description": "Dub your video into Swahili or from Swahili into English with natural synthetic "
                               "voices and a checked translation. Prices shown up front.",
                "h1": "Swahili dubbing and voice-over",
                "lede": "Reach Swahili-speaking viewers in their own language. Kauli translates your video, checks "
                        "the script and voices it with a synthetic Swahili or English voice.",
                "sections": [
                    ("From your video to a finished dub",
                     ["Kauli transcribes the original speech, translates it and voices the translation.",
                      "You hear the result, ask for changes and download the dubbed audio."]),
                    ("Why the script matters most",
                     ["A dub sounds natural only when the translated script does.",
                      "With human review a Swahili editor checks the script before it is voiced, so the voice "
                      "reads words a person would say."]),
                ],
                "points": ["Synthetic voices in Swahili and English", "Translation checked before voicing",
                           "Dubbed audio you can download", "Works with training, marketing and education videos"],
                "price_line": "Instant AI ${ai_dub} a minute. Human review ${hu_dub} a minute.",
                "keywords": ["dubb", "swahili"],
                "faq": [
                    ("Which voices are available?",
                     "Swahili and English have synthetic voices today, so a video can be dubbed in either "
                     "direction."),
                    ("Is the dub a real person speaking?",
                     "No. The voice is synthetic, and the label says so. A person checks the translated script "
                     "before it is voiced when you choose human review."),
                    ("Can I fix a line I do not like?",
                     "Yes. Edit the script in the editor and the line is voiced again."),
                    ("What videos work best?",
                     "Explainers, training, product and education videos with clear speech. Fast overlapping "
                     "dialogue is harder to dub well."),
                    ("How much does dubbing cost?",
                     "Dubbing is ${ai_dub} a minute with Instant AI and ${hu_dub} a minute with a human-checked "
                     "script."),
                ],
            },
            "subtitles": {
                "title": "Swahili Subtitles & Closed Captions",
                "description": "Swahili subtitles and captions for YouTube, TV and training video: SRT and VTT files, "
                               "checked by a Swahili editor, with prices shown up front.",
                "h1": "Swahili subtitles and captions",
                "lede": "Add Swahili subtitles to your video, or English subtitles to Swahili content. Download SRT "
                        "and VTT files or publish captions straight to YouTube.",
                "sections": [
                    ("Subtitles viewers can actually read",
                     ["Good subtitles are timed to the speech and split into lines that are easy to read.",
                      "Kauli builds them from the transcript, so the words and the timing come from the same "
                      "source."]),
                    ("More people can watch",
                     ["Captions let deaf and hard-of-hearing viewers follow your video.",
                      "They also help anyone watching without sound, which on a phone is most of the time."]),
                ],
                "points": ["SRT and VTT files", "Publish captions to YouTube", "Swahili or English subtitles",
                           "Checked by a Swahili editor on request"],
                "price_line": "Subtitles are made from your transcript at the transcription rate: ${ai_tr} a minute "
                              "with Instant AI, ${hu_tr} reviewed.",
                "keywords": ["subtitle", "caption", "swahili"],
                "faq": [
                    ("Which subtitle formats do you provide?",
                     "SRT and VTT, which work on YouTube, Facebook, most video editors and learning platforms."),
                    ("Can you publish captions to YouTube for me?",
                     "Yes. Connect your channel and send the captions to a video, or download the file and upload "
                     "it yourself."),
                    ("Can you make English subtitles for Swahili video?",
                     "Yes. Kauli transcribes the Swahili, translates it and builds the English subtitles from "
                     "the translation."),
                    ("Are subtitles different from closed captions?",
                     "Subtitles carry the speech. Closed captions also mark sounds such as music and applause, "
                     "which helps deaf viewers. Ask for sound tags when you order."),
                    ("How much do subtitles cost?",
                     "They follow the transcription price: ${ai_tr} a minute with Instant AI and ${hu_tr} a minute "
                     "with human review. Adding a translation is priced per minute as well."),
                ],
            },
        },
    },
    "kikuyu": {
        "name": "Kikuyu", "native": "Gĩkũyũ", "code": "ke", "other": "swahili",
        "title": "Kikuyu Transcription, Translation & Dubbing",
        "description": "Kikuyu (Gĩkũyũ) transcription, translation, subtitles and dubbing by native speakers in "
                       "Nairobi. Every file is checked by a person, with prices up front.",
        "eyebrow": "Gĩkũyũ transcription, translation, dubbing and subtitles",
        "h1": ("Kikuyu", "Transcription, Translation & Dubbing"),
        "lede": "A Kikuyu speaker checks every recording line by line. Get transcripts, translations into English, "
                "Swahili and 74 other languages, subtitles and dubbed video.",
        "pills": ["Done by Kikuyu speakers", "Correct ĩ and ũ spelling", "Prices shown up front",
                  "Serving all of Kenya"],
        "trust": [
            ("A person on every file", "Our speech model writes a first draft, and someone who speaks Kikuyu "
                                       "checks every line against your recording."),
            ("Spelled the way it is written", "The vowels ĩ and ũ are kept, because a wrong vowel can change the "
                                              "meaning of a word."),
            ("Translation that keeps meaning", "Proverbs and respectful forms are carried across, not translated "
                                               "word for word."),
            ("Prices you can see", "Every rate is on the page, with no quote form to fill before you learn the cost."),
        ],
        "steps": [
            ("Upload or paste a link", "Send an audio or video file, or a link to it."),
            ("A Kikuyu speaker checks it", "The draft is corrected line by line against your recording."),
            ("Get your files", "Download text, Word, SRT and VTT files, plus a translation if you ask."),
        ],
        "sample_title": "Why the vowels matter",
        "sample_intro": "Kikuyu uses seven vowels, including ĩ and ũ. Plain English keyboards and most tools drop "
                        "them, which changes how the words read.",
        "before_label": "Without the vowels", "after_label": "Written correctly",
        "sample_before": "Gikuyu, mundu, uhoro",
        "sample_after": "Gĩkũyũ, mũndũ, ũhoro",
        "sample_note": "Kauli's editors type the full alphabet, so your transcript is ready to publish, print or "
                       "teach from.",
        "compare_cols": ("Machine-only tools", "Typical agencies", "Kauli"),
        "compare": [
            ("Kikuyu speaker on every file", ("No", "Yes", "Yes")),
            ("Price shown on the page", ("Sometimes", "Often a quote", "Yes")),
            ("Full ĩ and ũ spelling", ("Rarely", "Sometimes", "Yes")),
            ("Swahili and English in the same order", ("Rarely", "Sometimes", "Yes")),
            ("SRT and VTT files, YouTube publishing", ("Sometimes", "Sometimes", "Yes")),
        ],
        "nairobi_title": "Kikuyu services for Nairobi and all of Kenya",
        "nairobi": [
            "Kauli began in Nairobi with Swahili and Kikuyu. The people who check your Kikuyu work speak the "
            "language and know how it is written.",
            "Customers send files from Nairobi, Central Kenya and the diaspora.",
        ],
        "who": ["Churches and ministries", "Radio and vernacular TV", "Researchers and oral historians",
                "Families and community groups", "Universities and archives", "NGOs and health programmes",
                "Politicians and campaigns", "Authors and publishers"],
        "keywords": ["kikuyu", "gikuyu", "gĩkũyũ"],
        "faq": [
            ("Can Kauli transcribe Kikuyu audio and video?",
             "Yes. Our speech model writes a first draft and a Kikuyu speaker checks every line against your "
             "recording. Because a person checks every file, there is no Instant AI for Kikuyu."),
            ("How much does Kikuyu transcription cost?",
             "Kikuyu uses the human-reviewed rates: transcription ${hu_tr} a minute, translation ${hu_tl} a minute "
             "and dubbing ${hu_dub} a minute."),
            ("Do you keep the ĩ and ũ vowels?",
             "Yes. Editors type the full Kikuyu alphabet, so a word such as Gĩkũyũ is not flattened to Gikuyu."),
            ("Can you translate Kikuyu into English?",
             "Yes. A person checks the Kikuyu transcript and the English or Swahili translation. A checked Kikuyu "
             "transcript can also be translated by AI into 74 other languages, such as French, Spanish or Chinese. "
             "For work into Kikuyu we confirm what is possible before you pay."),
            ("Can you dub a Kikuyu video?",
             "We can voice a Kikuyu video in English or Swahili. There is no synthetic Kikuyu voice, so we do not "
             "offer dubbing into Kikuyu."),
            ("Can I try Kikuyu transcription for free?",
             "The free try box cannot run Kikuyu because a person checks every file. Create a free account and send "
             "a short clip to see the quality before you commit."),
            ("How long does it take?",
             "A person checks every Kikuyu file, so the time depends on the length of the recording and the "
             "queue. Tell us your deadline when you order."),
            ("Can I work with you from outside Nairobi?",
             "Yes. You can upload from anywhere, and customers in Nairobi, across Kenya and abroad use the same "
             "pages and prices."),
        ],
        "services": {
            "transcription": {
                "title": "Kikuyu Transcription Services | Nairobi",
                "description": "Kikuyu (Gĩkũyũ) audio and video transcription by native speakers in Nairobi, with "
                               "correct ĩ and ũ spelling, Word and SRT files and prices up front.",
                "h1": "Kikuyu transcription services",
                "lede": "Send Kikuyu audio or video and get an accurate transcript checked by a Kikuyu speaker, "
                        "with the full spelling and files you can download.",
                "sections": [
                    ("A first draft, then a Kikuyu speaker",
                     ["Our speech model writes a first draft of your recording.",
                      "A Kikuyu speaker then checks every line against the audio and corrects it before it "
                      "reaches you."]),
                    ("Spelling and dialect",
                     ["Kikuyu has four mutually intelligible dialects: Kirinyaga, Murang'a, Nyeri and Kiambu.",
                      "Tell us where your speakers are from and we match the editor and keep the spelling "
                      "consistent."]),
                ],
                "points": ["Full ĩ and ũ spelling", "Speaker labels and timestamps on request",
                           "Word, text, SRT and VTT downloads", "Private by default, with files you can delete"],
                "price_line": "Human-reviewed transcription ${hu_tr} a minute.",
                "keywords": ["kikuyu", "transcrib"],
                "faq": [
                    ("Why is there no instant Kikuyu transcript?",
                     "Machine drafts of Kikuyu still make too many mistakes to deliver on their own. A Kikuyu "
                     "speaker checks every line, so it takes longer than AI but you can trust it."),
                    ("Which dialects do you cover?",
                     "Tell us where the speakers are from, such as Kirinyaga, Murang'a, Nyeri or Kiambu, and we "
                     "match the editor to it."),
                    ("Can you transcribe church services and community meetings?",
                     "Yes. Long recordings with several speakers are common. Ask for speaker labels and tell us "
                     "the names so they are spelled correctly."),
                    ("What audio works best?",
                     "A clear recording with the microphone near the speaker. Old tapes and noisy halls can be "
                     "done, but they take longer."),
                    ("How much does it cost per minute?",
                     "Kikuyu transcription is ${hu_tr} a minute, the human-reviewed rate."),
                ],
            },
            "translation": {
                "title": "Kikuyu to English Translation Services",
                "description": "Translate Kikuyu (Gĩkũyũ) audio and video into English with a Kikuyu speaker. "
                               "Meaning-first translation, SRT files and prices shown up front.",
                "h1": "Kikuyu to English translation",
                "lede": "Understand and share Kikuyu recordings in English and other languages. A Kikuyu speaker "
                        "checks the transcript, then the translation is written to read naturally.",
                "sections": [
                    ("Transcribe first, then translate",
                     ["A Kikuyu speaker checks the transcript, and that text becomes the source for the translation.",
                      "You receive the Kikuyu transcript and the translation together. English and Swahili are "
                      "checked by a person; other languages are translated by AI from the checked transcript."]),
                    ("Meaning over word-for-word",
                     ["Proverbs, greetings and respectful forms carry meaning that a literal translation loses.",
                      "Editors explain them in English instead of copying the words one by one."]),
                ],
                "points": ["Kikuyu to English, Swahili and 74 more languages", "Transcript and translation together",
                           "English subtitle files", "Notes for proverbs and cultural terms"],
                "price_line": "Human-reviewed translation ${hu_tl} a minute.",
                "keywords": ["kikuyu", "translat"],
                "faq": [
                    ("Do you translate into Kikuyu as well?",
                     "Tell us the direction you need when you order. We confirm what is possible for work into "
                     "Kikuyu before you pay, so you are never charged for something we cannot do well."),
                    ("Is there machine translation for Kikuyu?",
                     "Yes, from a checked transcript. A Kikuyu speaker checks the transcript first, then it can be "
                     "translated by AI into 74 languages, such as French, Spanish or Chinese."),
                    ("How do you handle proverbs?",
                     "Editors translate the meaning and, where it helps, add a short note with the literal "
                     "wording."),
                    ("Can you translate old recordings and oral history?",
                     "Yes. Tell us the context and the dialect, and send names and places if you have them."),
                    ("How much does it cost?",
                     "Kikuyu translation is ${hu_tl} a minute, the human-reviewed rate."),
                ],
            },
            "dubbing": {
                "title": "Kikuyu Video Dubbing & Voice-Over",
                "description": "Dub a Kikuyu video into English or Swahili with a checked translation and a natural "
                               "synthetic voice. Honest about what is possible, with prices up front.",
                "h1": "Kikuyu video dubbing and voice-over",
                "lede": "Take a Kikuyu video to a wider audience. A Kikuyu speaker checks the transcript and "
                        "translation, then it is voiced in English or Swahili.",
                "sections": [
                    ("What dubbing means for Kikuyu",
                     ["Synthetic voices exist for English and Swahili, not yet for Kikuyu.",
                      "So we dub a Kikuyu video into English or Swahili, and we say so plainly instead of promising "
                      "a Kikuyu voice."]),
                    ("A checked script before any voice",
                     ["A person checks the Kikuyu transcript and the translation.",
                      "Only then is the script voiced, so the dub says what the speaker meant."]),
                ],
                "points": ["Kikuyu video voiced in English or Swahili", "Script checked by a Kikuyu speaker",
                           "Dubbed audio you can download", "Subtitles in the same order"],
                "price_line": "Human-reviewed dubbing ${hu_dub} a minute.",
                "keywords": ["kikuyu", "dubb"],
                "faq": [
                    ("Can you dub into Kikuyu?",
                     "Not today. There is no synthetic Kikuyu voice, so we dub Kikuyu video into English or "
                     "Swahili."),
                    ("Is the voice a real person?",
                     "No, the voice is synthetic and labelled that way. The script behind it is checked by a "
                     "person."),
                    ("Can I get subtitles instead?",
                     "Yes, and many customers prefer it for Kikuyu: the original voices stay and the viewer reads "
                     "English or Swahili. See the Kikuyu subtitles page."),
                    ("Can I choose Swahili or English?",
                     "Yes. Tell us which audience you want to reach."),
                    ("How much does it cost?",
                     "Dubbing a Kikuyu video is ${hu_dub} a minute, the human-reviewed rate."),
                ],
            },
            "subtitles": {
                "title": "Kikuyu Subtitles & Captions for Video",
                "description": "Kikuyu (Gĩkũyũ) subtitles and captions for YouTube and TV, written by native speakers "
                               "with correct spelling, SRT and VTT files and prices up front.",
                "h1": "Kikuyu subtitles and captions",
                "lede": "Add Kikuyu captions to your video, or English subtitles to Kikuyu content. Download SRT and "
                        "VTT files or publish captions straight to YouTube.",
                "sections": [
                    ("Subtitles written by Kikuyu speakers",
                     ["The subtitles come from a transcript checked line by line by a Kikuyu speaker.",
                      "Timing is set from the audio and lines are split so they are easy to read."]),
                    ("Reach more viewers",
                     ["Captions help deaf and hard-of-hearing viewers and anyone watching without sound.",
                      "English subtitles let viewers outside the Kikuyu community follow along."]),
                ],
                "points": ["SRT and VTT files", "Publish captions to YouTube", "Kikuyu or English subtitles",
                           "Full ĩ and ũ spelling"],
                "price_line": "Subtitles follow the human-reviewed transcription rate: ${hu_tr} a minute.",
                "keywords": ["kikuyu", "subtitle", "caption"],
                "faq": [
                    ("Which subtitle formats do you provide?",
                     "SRT and VTT, which work on YouTube, Facebook, most video editors and learning platforms."),
                    ("Can you publish captions to YouTube for me?",
                     "Yes. Connect your channel and send the captions to a video, or download the file and upload "
                     "it yourself."),
                    ("Can you make English subtitles for a Kikuyu video?",
                     "Yes. A Kikuyu speaker checks the transcript, it is translated, and the English subtitles are "
                     "built from the translation."),
                    ("Do the subtitles keep ĩ and ũ?",
                     "Yes. Make sure the player font supports them; YouTube and most browsers do."),
                    ("How much do subtitles cost?",
                     "They follow the human-reviewed transcription price of ${hu_tr} a minute. A translation is "
                     "priced per minute as well."),
                ],
            },
        },
    },
}

ORDER = ("swahili", "kikuyu")
