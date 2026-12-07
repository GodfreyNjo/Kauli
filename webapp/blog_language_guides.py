"""Ten guides for the Swahili and Kikuyu blogs (/swahili/blog and /kikuyu/blog), five for each language.

Seeded and published at startup like the other guides (see blog_guides.seed_guides). House style as in blog_seed.py: one
sentence per paragraph, exactly three key takeaways before the first h2, no invented statistics, no named providers, no
claim that Kauli itself is certified. Every product statement matches the live product: every Kikuyu transcript
is checked by a person, there is no synthetic Kikuyu voice, and Instant AI is about 90% accurate on clear audio
while human review reaches up to 99%. Prices are not quoted here, so a guide cannot go stale: each one links to the
page that shows the rates.
"""
from __future__ import annotations


def _post(intro: list[str], takeaways: list[str], sections: list[tuple[str, list[str]]]) -> str:
    """The article body in the house layout: intro, three key takeaways, then each section as an h2 and paragraphs."""
    out = [f"<p>{p}</p>" for p in intro]
    items = "\n".join(f"<li>{t}</li>" for t in takeaways)
    label = '<p class="m-key-takeaways-label">Key takeaways</p>'
    out.append(f'<div class="m-key-takeaways">{label}<ul>\n{items}\n</ul></div>')
    for heading, paras in sections:
        out.append(f"<h2>{heading}</h2>")
        out += [f"<p>{p}</p>" for p in paras]
    return "\n".join(out)


def _guide(slug, title, category, description, intro, takeaways, sections) -> dict:
    return {"slug": slug, "title": title, "category": category, "description": description,
            "body_html": _post(intro, takeaways, sections)}


SWAHILI = [
    _guide(
        "swahili-interview-sermon-and-radio-transcription-workflow",
        "Swahili Transcription for Interviews, Sermons and Radio: A Practical Workflow",
        "Transcription Guides",
        "A step-by-step workflow for turning Swahili interviews, sermons and radio shows into accurate text, from "
        "recording well to choosing between Instant AI and human review.",
        ["Swahili recordings are often long, lively and full of names, which makes a good workflow matter more than "
         "any single tool.",
         "This guide follows the steps that give the cleanest transcript with the least rework."],
        ["Record close to the speaker and one voice at a time, because audio quality sets the ceiling for accuracy.",
         "Use Instant AI for a fast draft and human review for anything you will publish or quote.",
         "Send a list of names and terms with the order so they are spelled the same way throughout."],
        [("Step 1: Record for the transcript", [
            "Put the microphone close to each speaker and record in a quiet room if you can.",
            "Ask people to speak one at a time, because overlapping voices are the hardest thing for any transcriber, "
            "human or machine.",
            "If you are recording a sermon or a public talk, a recorder near the speaker beats a phone at the back of "
            "the hall."]),
         ("Step 2: Decide how accurate it needs to be", [
            "Instant AI returns a draft in minutes and is about 90% accurate on clear audio.",
            "Human review adds a Swahili editor who listens to the recording and corrects the draft, reaching up to "
            "99%.",
            "A good rule is Instant AI to search and skim, and human review for anything that carries your name.",
            'The page on <a href="/swahili/transcription">Swahili transcription</a> shows the rates side by side.']),
         ("Step 3: Tell the editor what you need", [
            "Say whether you want a clean read, which tidies filler words, or word for word, which keeps everything.",
            'The difference is explained in <a href="/blog/verbatim-vs-clean-read-transcription">verbatim vs clean '
            "read transcription</a>.",
            "Add speaker names and a short list of places, organisations and terms, so the editor spells them "
            "correctly from the first line."]),
         ("Step 4: Check the first page yourself", [
            "Read the first page of the transcript against the audio before you use the rest.",
            "If a name or term is wrong, tell the editor once and the rest of the transcript follows.",
            "Download the format you need, whether Word for editing, text for search or SRT for subtitles."]),
         ("Where to go next", [
            'Our general guide <a href="/blog/how-to-transcribe-swahili-audio">how to transcribe Swahili audio</a> '
            "covers the basics, and the Swahili hub lists every service.",
            'See <a href="/swahili">Swahili transcription, translation and dubbing</a> for prices and questions.'])],
    ),
    _guide(
        "swahili-transcription-cost-what-changes-the-price",
        "Swahili Transcription Cost: What Changes the Price and How to Pay Less",
        "Transcription Guides",
        "What really drives the cost of Swahili transcription, from audio quality to review level and deadline, and "
        "practical ways to get a good result without overpaying.",
        ["The price of a Swahili transcript depends on a few things you can control.",
         "Knowing them lets you compare quotes fairly and pay only for the accuracy you need."],
        ["The biggest price difference is between an AI draft and a transcript checked by a person.",
         "Clean audio and a clear brief reduce the editing time, which keeps the cost down.",
         "A published per-minute rate lets you compare providers without waiting for a quote."],
        [("AI draft or checked by a person", [
            "An AI draft costs the least because no person is involved, and it is labelled as AI.",
            "A transcript checked by a Swahili editor costs more because a person listens to every minute.",
            "Choose the level by what happens to the text next, not by habit."]),
         ("Audio quality", [
            "Noise, echo and several people talking at once all make a recording slower to check.",
            "A recording made close to the speaker in a quiet place is cheaper to finish well than a hall recording.",
            "If you cannot re-record, say so when you order so the editor knows to expect difficult audio."]),
         ("Mixed language and specialist terms", [
            "Swahili mixed with English and Sheng, or full of legal or medical terms, takes an editor longer.",
            "A glossary of names and terms saves time on every file you send afterwards."]),
         ("Deadline and length", [
            "Longer recordings and tight deadlines need more editor time.",
            "If the schedule allows, order early and say when you need the files."]),
         ("How to compare providers", [
            "Look for a published rate per minute, what accuracy it buys and what formats you receive.",
            'Kauli shows every rate on <a href="/swahili/transcription">its Swahili transcription page</a>, and the '
            'general guide <a href="/blog/transcription-cost-2026-price-guide">transcription cost: a price '
            "guide</a> explains the market.",
            "Your first 30 minutes of Instant AI each month are free, so you can judge the quality before you pay."])],
    ),
    _guide(
        "add-swahili-subtitles-to-youtube-videos",
        "How to Add Swahili Subtitles to YouTube Videos",
        "Localization",
        "Add Swahili subtitles, or English subtitles to Swahili video, with an accurate transcript, an SRT file and "
        "a few clicks in YouTube Studio.",
        ["Subtitles help people watching without sound, learners, and viewers who prefer to read along.",
         "This guide shows the quickest route to correct Swahili subtitles on YouTube."],
        ["Start from an accurate transcript so the timing and the words come from the same source.",
         "Download an SRT file, or publish the captions to your channel straight from Kauli.",
         "Have a Swahili editor check anything you publish, because auto-captions often miss names and slang."],
        [("Step 1: Get an accurate Swahili transcript", [
            "Upload the video or paste its link and choose Swahili as the language.",
            "Choose Instant AI for a quick draft, or human review if you want a Swahili editor to check every line.",
            'See <a href="/swahili/subtitles">Swahili subtitles</a> for the options.']),
         ("Step 2: Build the subtitles", [
            "Kauli turns the transcript into timed subtitle lines that are easy to read.",
            "You can download SRT or VTT files.",
            'If you are not sure which to pick, read <a href="/blog/srt-vs-vtt-which-subtitle-format-to-use">SRT vs '
            "VTT</a>; YouTube accepts both."]),
         ("Step 3: Add them to your video", [
            "Connect your channel and send the captions to the video, or upload the file yourself in YouTube Studio "
            "under Subtitles.",
            "Choose Swahili as the language of the track so viewers can find it.",
            "Preview the video with captions on before you publish."]),
         ("Subtitles in more than one language", [
            "To reach English speakers, add an English subtitle track made from a checked translation.",
            'The guide <a href="/blog/add-subtitles-to-video-in-another-language">add subtitles to video in another '
            "language</a> walks through it.",
            'To publish titles and descriptions in other languages too, see <a '
            'href="/blog/translate-youtube-titles-descriptions-and-captions">translating YouTube titles, descriptions '
            "and captions</a>."])],
    ),
    _guide(
        "swahili-to-english-translation-for-video-and-audio",
        "Swahili to English Translation for Video and Audio: What to Know",
        "Localization",
        "How to translate Swahili audio and video into English you can publish: transcribe first, handle idiom and "
        "mixed speech, and choose between machine and human translation.",
        ["Translating a Swahili recording is two jobs: hearing the words correctly and then carrying their meaning "
         "into English.",
         "Getting the first right makes the second much easier."],
        ["Transcribe the Swahili accurately first, because errors in the source become errors in the translation.",
         "Machine translation is good for understanding, and a human check is better for publishing.",
         "Proverbs, greetings and humour need meaning-first translation, not word for word."],
        [("Start with the Swahili transcript", [
            "Kauli transcribes the recording and then translates it, so you can read the source and the English side "
            "by side.",
            "If a word is wrong in the Swahili, fix it before translating, and the English follows."]),
         ("Machine or human translation", [
            "Instant AI translation is quick and works well for understanding what a recording says.",
            "For anything public, such as subtitles, a report or a news piece, a Swahili editor should check the "
            "English.",
            'See <a href="/swahili/translation">Swahili to English translation</a> for the options and the rates.']),
         ("Idiom, proverbs and mixed speech", [
            "Swahili proverbs and greetings often lose their sense when translated word for word.",
            "Editors give the English a person would actually say, and can add a note where the original matters.",
            "Speech that mixes Swahili, English and Sheng is read as a whole and not word by word."]),
         ("Names, places and consistency", [
            "Send a list of names, places and terms so they are written the same way in every file.",
            "For a series of videos, reuse the same list each time."]),
         ("Subtitles and dubbing from the translation", [
            "The English translation can become subtitles or a dub.",
            'Compare <a href="/blog/captions-vs-subtitles-vs-transcripts">captions, subtitles and transcripts</a> to '
            "choose the right output for your audience."])],
    ),
    _guide(
        "swahili-transcription-in-nairobi-what-to-look-for",
        "Swahili Transcription in Nairobi: What to Look For in a Provider",
        "Process & Quality",
        "Choosing a Swahili transcription provider in Nairobi: questions to ask about accuracy, review, mixed speech, "
        "prices, privacy and delivery before you send a recording.",
        ["Nairobi has freelancers, agencies and software for Swahili transcription, and they are not interchangeable.",
         "These are the questions that separate a transcript you can use from one you will have to redo."],
        ["Ask who checks the transcript, because accuracy depends on a person listening.",
         "Ask for the rate per minute and the formats you receive before you send any audio.",
         "Ask how the provider handles Swahili mixed with English and Sheng, since that is how Nairobi speaks."],
        [("Who checks the transcript", [
            "Ask whether a Swahili speaker reviews the text or whether it is machine output sent as it is.",
            "A clear answer matters more than a claim of high accuracy."]),
         ("Mixed language", [
            "Everyday Nairobi speech moves between Swahili, English and Sheng within a sentence.",
            "Ask for a sample on your own audio, and look at how the transcript treats the mixed words."]),
         ("Prices and delivery", [
            "A published rate per minute lets you budget before you ask.",
            "Ask what formats you receive, such as Word, text, SRT and VTT, and when.",
            'Kauli publishes its rates on <a href="/swahili/transcription">the Swahili transcription page</a>.']),
         ("Privacy", [
            "Interviews and meetings can be sensitive, so ask who can hear or read your files and how to delete them.",
            "Choose a provider that lets you delete a recording when you are done."]),
         ("Local presence", [
            "Kauli began in Nairobi with Swahili and Kikuyu, and customers work with us online from across Kenya "
            "and abroad.",
            'The <a href="/swahili">Swahili hub</a> has the full list of services.'])],
    ),
]

KIKUYU = [
    _guide(
        "kikuyu-transcription-services-what-to-expect",
        "Kikuyu Transcription Services: What to Expect, Cost and Turnaround",
        "Transcription Guides",
        "What to expect from Kikuyu (Gĩkũyũ) transcription: why a person checks every line, how dialects and spelling "
        "are handled, what affects the price, and how to prepare your audio.",
        ["Kikuyu is the language of millions of Kenyans, yet few tools can transcribe it.",
         "Here is how Kikuyu transcription really works and what to prepare."],
        ["A speech model writes a first draft and a Kikuyu speaker checks every line, because no model is accurate "
         "enough alone.",
         "Tell us the dialect and send names, so spelling stays consistent through the file.",
         "Time and price depend on the length and clarity of the audio, so give a deadline when you order."],
        [("Why a person checks every line", [
            "Speech-recognition models need large amounts of recorded and written language to learn from.",
            "Speech models trained on Kikuyu are new and still get many words wrong.",
            "A model writes a first draft, and a Kikuyu speaker listens and corrects every line.",
            "This is slower than AI alone, and you can trust what you receive."]),
         ("Dialects", [
            "Kikuyu has four mutually intelligible dialects, from Kirinyaga, Murang'a, Nyeri and Kiambu.",
            "Tell us where your speakers come from, and we match the editor and keep the spelling consistent."]),
         ("Spelling", [
            "Kikuyu uses the vowels ĩ and ũ, and a wrong vowel can change a word.",
            "Editors type the full alphabet, so Gĩkũyũ is not flattened to Gikuyu."]),
         ("What affects cost and time", [
            "Every Kikuyu file is checked by a person, so length matters most.",
            "Clear audio is faster to finish than a noisy hall recording or an old tape.",
            'Rates are on <a href="/kikuyu/transcription">the Kikuyu transcription page</a>, and you can say when '
            "you need the files."]),
         ("How to prepare", [
            "Record near the speaker, with one voice at a time if you can.",
            "Send a list of names and places, and say if you want speaker labels or timestamps.",
            'The <a href="/kikuyu">Kikuyu hub</a> lists every service, and <a href="/human-review/kikuyu">Kikuyu '
            "human review</a> explains what editors check."])],
    ),
    _guide(
        "how-to-write-gikuyu-correctly-the-vowels-i-and-u",
        "How to Write Gĩkũyũ Correctly: The Vowels ĩ and ũ",
        "Process & Quality",
        "A short guide to writing Gĩkũyũ (Kikuyu) with the vowels ĩ and ũ, why they matter in transcripts and "
        "subtitles, and how to keep them from being lost.",
        ["Kikuyu is written with seven vowels, and two of them carry marks that English keyboards drop.",
         "Losing the marks makes a transcript look careless and can change what a word means."],
        ["Kikuyu uses ĩ and ũ in addition to i and u, so they are separate letters and not decoration.",
         "Many fonts, keyboards and tools drop them, so check your finished files before you publish.",
         "Ask for a transcript that keeps the full alphabet, and use a font that shows it."],
        [("The seven vowels", [
            "The Kikuyu vowels are a, e, i, ĩ, o, u and ũ.",
            "The marked vowels ĩ and ũ are distinct sounds, which is why words such as Gĩkũyũ are spelled the way "
            "they are."]),
         ("Why the marks matter", [
            "A reader who knows Kikuyu recognises a flattened word, but it looks wrong in a book, a subtitle or a "
            "church bulletin.",
            "In some cases the plain letters spell a different word, so the marks protect the meaning."]),
         ("Where the marks get lost", [
            "Many machine tools and English-only keyboards replace ĩ and ũ with i and u.",
            "Copying text between apps can also lose them, so check the final file."]),
         ("Keeping them in transcripts and subtitles", [
            "Kauli's editors type the full alphabet in transcripts and in the subtitle files built from them.",
            "YouTube and most browsers show ĩ and ũ correctly, but check a caption in your own video player.",
            'See <a href="/kikuyu/subtitles">Kikuyu subtitles</a> for how a subtitle file is made.']),
         ("Where to go next", [
            'The <a href="/kikuyu">Kikuyu hub</a> lists every service, and <a href="/human-review/kikuyu">Kikuyu '
            "human review</a> explains what editors check."])],
    ),
    _guide(
        "kikuyu-to-english-translation-proverbs-and-meaning",
        "Kikuyu to English Translation: Proverbs, Idiom and Meaning",
        "Localization",
        "How to translate Kikuyu (Gĩkũyũ) into English without losing the meaning: transcribe first, handle proverbs "
        "and respectful forms, and what to tell the translator.",
        ["Kikuyu speech is rich in proverbs, greetings and respectful forms that a literal translation flattens.",
         "A good translation carries the meaning, and sometimes explains it."],
        ["A Kikuyu speaker should check the transcript first, because the English can only be as good as the source.",
         "Proverbs and respectful forms need meaning-first translation with a short note where it helps.",
         "Tell the translator the audience and the direction you need, so the right register is used."],
        [("Check the transcript first", [
            "A speech model drafts the Kikuyu, and a Kikuyu speaker checks every line against the audio.",
            "That transcript becomes the source for the English."]),
         ("Meaning over word for word", [
            "A proverb translated word for word often makes no sense in English.",
            "Editors give the sense in natural English and can add the literal wording in a short note.",
            "Respectful forms and greetings are carried across in a way an English reader will understand."]),
         ("What to tell the translator", [
            "Say who will read the English, such as researchers, a congregation or the general public.",
            "Say the direction you need, and tell us if you need work into Kikuyu, so we can confirm what is "
            "possible before you pay.",
            "Send names and places so they are spelled the same way each time.",
            "A checked Kikuyu transcript can also be translated by AI into 74 other languages."]),
         ("From translation to subtitles", [
            "A checked English translation can become subtitle files for the original video.",
            'See <a href="/kikuyu/translation">Kikuyu to English translation</a> for rates and questions.']),
         ("Related reading", [
            'Our guide <a href="/blog/translate-kikuyu-swahili-video-to-english-in-the-us">translating Kikuyu and '
            "Swahili video to English</a> covers the same workflow for US readers."])],
    ),
    _guide(
        "how-to-add-subtitles-to-a-kikuyu-video",
        "How to Add Subtitles to a Kikuyu Video",
        "Accessibility & Compliance",
        "Add Kikuyu or English subtitles to a Kikuyu (Gĩkũyũ) video: a transcript checked by a Kikuyu speaker, an SRT "
        "file and how to upload it to YouTube.",
        ["Subtitles let more people follow a Kikuyu video, including viewers who are deaf, hard of hearing or "
         "watching without sound.",
         "English subtitles also open the video to viewers outside the Kikuyu community."],
        ["Start from a transcript checked by a Kikuyu speaker, because an AI draft alone is not accurate enough.",
         "Choose Kikuyu subtitles, English subtitles or both, and download SRT or VTT files.",
         "Add the file in YouTube Studio, or publish the captions from Kauli."],
        [("Step 1: Get the transcript", [
            "Upload the video or paste its link and choose Kikuyu.",
            "A speech model drafts the transcript and a Kikuyu speaker checks every line, keeping ĩ and ũ."]),
         ("Step 2: Choose the subtitle language", [
            "Kikuyu subtitles help Kikuyu viewers who cannot hear the audio.",
            "English subtitles are made from a checked translation of the transcript.",
            "Many creators publish both as separate tracks."]),
         ("Step 3: Download or publish", [
            "Download SRT or VTT files, or connect your channel and send the captions to the video.",
            'The difference between the two is in <a href="/blog/srt-vs-vtt-which-subtitle-format-to-use">SRT vs '
            "VTT</a>.",
            "Add the language to each track in YouTube Studio so viewers can pick it."]),
         ("What about dubbing", [
            "There is no synthetic Kikuyu voice, so we do not dub into Kikuyu.",
            "A Kikuyu video can be voiced in English or Swahili, and many creators prefer subtitles because the "
            "original voices stay.",
            'See the <a href="/kikuyu/dubbing">Kikuyu dubbing page</a> for what is possible today.'])],
    ),
    _guide(
        "transcribing-kikuyu-oral-history-church-and-community-recordings",
        "Transcribing Kikuyu Oral History, Church and Community Recordings",
        "Transcription Guides",
        "How to turn Kikuyu oral history, sermons and community meetings into searchable, shareable text: preparing "
        "old recordings, naming speakers and keeping the spelling right.",
        ["Many of the most valuable Kikuyu recordings are interviews with elders, church services and community "
         "meetings.",
         "Turning them into text makes them searchable and keeps them for the next generation."],
        ["Digitise old tapes and keep the original files, because a clear copy is easier to transcribe.",
         "Name the speakers and send a list of places and names, so each one is spelled the same way throughout.",
         "A Kikuyu speaker checks every line and keeps the full spelling, which suits archives and publications."],
        [("Prepare the recording", [
            "Convert old tapes to digital audio and keep the original files safe.",
            "A louder, cleaner copy is quicker to transcribe, but do not over-process the audio.",
            "Note the date, place and people on each recording."]),
         ("Name the speakers", [
            "Say who is speaking, and ask for speaker labels in the transcript.",
            "For oral history, give the elder's name, the place and the year, so the transcript can be catalogued."]),
         ("Dialect and spelling", [
            "Tell us the dialect, for example Kirinyaga, Murang'a, Nyeri or Kiambu.",
            "Editors keep the full alphabet with ĩ and ũ, so the text can be published or taught from."]),
         ("From transcript to translation", [
            "A checked English translation lets researchers and the diaspora read what was said.",
            'See <a href="/kikuyu/translation">Kikuyu to English translation</a> and <a '
            'href="/kikuyu/transcription">Kikuyu transcription</a>.']),
         ("Privacy and consent", [
            "Oral history and church recordings are personal, so get permission from the people speaking.",
            "Choose a provider that lets you delete the files when you are done, and Kauli does."])],
    ),
]

GUIDES = SWAHILI + KIKUYU
