"""What is true of each language, and where it is spoken, so each language page says something no other page says.

Search engines treat pages that differ only by the language's name as copies of one another, and show few of them. Each
language page now carries its own section: the countries where the language is spoken, how it is written, the accents or
varieties people ask about, and the communities that speak it abroad. These are plain reference facts (nothing here is a
statistic, a ranking or a claim about the product): the product statements stay in webapp/app.py's language page.

REGIONS groups the languages into the hub pages at /regions/<region>, which link every language page for that part of
the world and answer the questions people there ask.
"""
from __future__ import annotations

import re

# code -> (countries and places where it is spoken, how it is written, accents and varieties, communities abroad)
PROFILES = {
    "af": (
        "South Africa and Namibia",
        "the Latin alphabet",
        "Accents differ between Cape Town, Gauteng and Namibia, and speakers often mix in English words.",
        "the United Kingdom, Australia, Canada and New Zealand",
    ),
    "am": (
        "Ethiopia",
        "the Ethiopic (Ge'ez) script",
        (
            "Amharic is the working language of Ethiopia's federal government, and its sounds are written with "
            "one symbol for each syllable."
        ),
        "the United States, Canada, the United Kingdom and Israel",
    ),
    "ar": (
        "more than twenty countries across the Middle East and North Africa",
        "the Arabic script, written right to left",
        (
            "Spoken Arabic varies a great deal: Egyptian, Levantine, Gulf and Maghrebi Arabic sound very "
            "different from Modern Standard Arabic, which is used in news and formal speech."
        ),
        "France, the United States and Canada",
    ),
    "az": (
        "Azerbaijan and northwest Iran",
        "the Latin alphabet in Azerbaijan and the Arabic script in Iran",
        "Azerbaijani spoken in Iran and in Azerbaijan differs in vocabulary and accent.",
        "Russia, Türkiye and the United States",
    ),
    "bg": (
        "Bulgaria",
        "the Cyrillic alphabet",
        "Bulgarian has no case endings on nouns, and regional accents are mild.",
        "the United Kingdom, Germany and Spain",
    ),
    "bn": (
        "Bangladesh and the Indian states of West Bengal and Tripura",
        "the Bengali script",
        "Spoken Bengali in Dhaka, Kolkata and Sylhet differs in accent and everyday words.",
        "the United Kingdom, the United States and the Gulf states",
    ),
    "bs": (
        "Bosnia and Herzegovina",
        "the Latin alphabet",
        "Bosnian, Croatian and Serbian are closely related, and speakers understand one another.",
        "Germany, Austria and the United States",
    ),
    "ca": (
        "Catalonia, Valencia, the Balearic Islands and Andorra",
        "the Latin alphabet",
        "In Valencia the language is called Valencian, and in the Balearic Islands accents differ again.",
        "France, in Northern Catalonia, and Argentina",
    ),
    "cs": (
        "Czechia",
        "the Latin alphabet with accents",
        "Czech and Slovak are closely related, and everyday Czech differs from the written standard.",
        "the United States and Germany",
    ),
    "cy": (
        "Wales",
        "the Latin alphabet",
        (
            "Northern and southern Welsh differ in vocabulary, and speakers often move between Welsh and "
            "English in one sentence."
        ),
        "Patagonia in Argentina",
    ),
    "da": (
        "Denmark",
        "the Latin alphabet",
        (
            "Spoken Danish runs words together, which makes it hard to follow even for people who read it "
            "well."
        ),
        "Germany and Sweden",
    ),
    "de": (
        "Germany, Austria and Switzerland",
        "the Latin alphabet",
        (
            "Swiss German dialects differ widely from Standard German, and Austrian and German accents differ "
            "too."
        ),
        "the United States, Brazil and Canada",
    ),
    "el": (
        "Greece and Cyprus",
        "the Greek alphabet",
        "Cypriot Greek has its own accent and words.",
        "Australia, the United States, the United Kingdom and Germany",
    ),
    "es": (
        "Spain, Mexico, Colombia, Argentina and most of Latin America",
        "the Latin alphabet",
        "Accents and words differ between Mexican, Caribbean, Andean, Rioplatense and Castilian Spanish.",
        "the United States",
    ),
    "et": (
        "Estonia",
        "the Latin alphabet",
        "Spoken Estonian has a southern variety, Võro, that sounds quite different from the standard.",
        "Finland and Sweden",
    ),
    "eu": (
        "the Basque Country in Spain and France",
        "the Latin alphabet",
        "Basque has several regional dialects, and the standard, Batua, is used in schools and news.",
        "Argentina and the United States",
    ),
    "fa": (
        "Iran, and as Dari in Afghanistan and Tajik in Tajikistan",
        "the Arabic script in Iran and Afghanistan, written right to left",
        (
            "Persian, Dari and Tajik differ in accent and vocabulary, and everyday speech differs from the "
            "written form."
        ),
        "the United States, Canada, the United Kingdom and Germany",
    ),
    "fi": (
        "Finland",
        "the Latin alphabet",
        "Spoken Finnish differs a lot from the written standard, and regional dialects are distinct.",
        "Sweden and the United States",
    ),
    "tl": (
        "the Philippines",
        "the Latin alphabet",
        (
            "Filipino is based on Tagalog, and speakers commonly mix in English, which is often called "
            "Taglish."
        ),
        "the United States, Canada, the Gulf states and Australia",
    ),
    "fr": (
        "France, Canada, Belgium, Switzerland and many countries in Africa",
        "the Latin alphabet with accents",
        "Quebec, Parisian, Belgian and West African French differ in accent and everyday vocabulary.",
        "Canada, the United States and the United Kingdom",
    ),
    "ga": (
        "Ireland",
        "the Latin alphabet",
        (
            "Irish has three main dialects, in Munster, Connacht and Ulster, which differ in sound and "
            "vocabulary."
        ),
        "the United States, the United Kingdom and Australia",
    ),
    "gl": (
        "Galicia in Spain",
        "the Latin alphabet",
        "Galician is close to Portuguese, and speakers often mix it with Spanish.",
        "Argentina, Uruguay and Cuba",
    ),
    "gu": (
        "the Indian state of Gujarat",
        "the Gujarati script",
        (
            "Gujarati varies between Saurashtra, Kutch and the cities, and many speakers mix in English or "
            "Hindi."
        ),
        "the United States, the United Kingdom, Canada and East Africa",
    ),
    "he": (
        "Israel",
        "the Hebrew alphabet, written right to left",
        (
            "Hebrew is usually written without most vowels, and everyday speech is faster and looser than the "
            "written form."
        ),
        "the United States and Canada",
    ),
    "hi": (
        "India",
        "the Devanagari script",
        "Everyday Hindi and Urdu sound alike, and many speakers mix in English, often called Hinglish.",
        "the United States, the United Kingdom, Canada and the Gulf states",
    ),
    "hr": (
        "Croatia and parts of Bosnia and Herzegovina",
        "the Latin alphabet",
        "Croatian has three main dialect groups, and it is close to Bosnian and Serbian.",
        "Germany, Austria, Australia and the United States",
    ),
    "hu": (
        "Hungary",
        "the Latin alphabet with accents",
        (
            "Hungarian is unrelated to its neighbors' languages, which is why names and place words are hard "
            "for outsiders."
        ),
        "the United States, Germany and Romania",
    ),
    "hy": (
        "Armenia",
        "the Armenian alphabet",
        (
            "Eastern and Western Armenian differ in sound and spelling, and Eastern is the standard in "
            "Armenia."
        ),
        "the United States, France, Russia and Lebanon",
    ),
    "id": (
        "Indonesia",
        "the Latin alphabet",
        (
            "Formal Indonesian differs from everyday speech, and many people also speak regional languages "
            "such as Javanese at home."
        ),
        "the Netherlands, Australia and the United States",
    ),
    "is": (
        "Iceland",
        "the Latin alphabet with special letters",
        "Icelandic changed little over centuries, so older texts are still readable.",
        "Denmark, Norway and Canada",
    ),
    "it": (
        "Italy and Switzerland",
        "the Latin alphabet",
        "Regional accents in Italy are strong, and many people also speak a regional language at home.",
        "the United States, Argentina, Brazil and Germany",
    ),
    "ja": (
        "Japan",
        "kanji, hiragana and katakana together",
        "Japanese uses polite and casual speech levels, and the same word can be written several ways.",
        "Brazil and the United States",
    ),
    "jv": (
        "the island of Java in Indonesia",
        "the Latin alphabet and the Javanese script",
        (
            "Javanese has speech levels, ngoko for everyday talk and krama for respect, which change many "
            "words."
        ),
        "Suriname, Malaysia and the Netherlands",
    ),
    "ka": (
        "Georgia",
        "the Georgian script",
        "Georgian has its own alphabet and several regional dialects.",
        "Russia, Türkiye and Germany",
    ),
    "kk": (
        "Kazakhstan",
        "the Cyrillic alphabet, with a move to Latin under way",
        "Many speakers mix in Russian within a sentence.",
        "China, Mongolia and Russia",
    ),
    "km": (
        "Cambodia",
        "the Khmer script",
        (
            "Khmer has no spaces between words in writing, and speech levels change with the person you speak "
            "to."
        ),
        "the United States, France and Australia",
    ),
    "kn": (
        "the Indian state of Karnataka",
        "the Kannada script",
        "Spoken Kannada in Bengaluru, Mysuru and the coast differs, and many speakers mix in English.",
        "the United States",
    ),
    "ko": (
        "South Korea and North Korea",
        "Hangul",
        "Seoul speech is the standard, and regional accents such as Busan's are distinct.",
        "the United States, Canada, Japan and China",
    ),
    "lo": (
        "Laos",
        "the Lao script",
        "Lao is close to the Thai spoken in northeastern Thailand.",
        "Thailand, the United States and France",
    ),
    "lt": (
        "Lithuania",
        "the Latin alphabet with accents",
        "Lithuanian keeps very old sounds, and regional accents are noticeable.",
        "the United Kingdom, Ireland and the United States",
    ),
    "lv": (
        "Latvia",
        "the Latin alphabet with accents",
        "Many Latvians also speak Russian, so recordings often mix both.",
        "Ireland and the United Kingdom",
    ),
    "mk": (
        "North Macedonia",
        "the Cyrillic alphabet",
        "Macedonian is close to Bulgarian and to southern Serbian.",
        "Australia, Canada and the United States",
    ),
    "ml": (
        "the Indian state of Kerala",
        "the Malayalam script",
        "Malayalam differs by region and religious community, and many speakers mix in English.",
        "the Gulf states, the United States and the United Kingdom",
    ),
    "mn": (
        "Mongolia and Inner Mongolia in China",
        "the Cyrillic alphabet in Mongolia and the traditional script in Inner Mongolia",
        "Khalkha, the dialect of Ulaanbaatar, is the standard in Mongolia.",
        "South Korea and the United States",
    ),
    "mr": (
        "the Indian state of Maharashtra, including Mumbai",
        "the Devanagari script",
        "Marathi has several dialects, and many speakers in Mumbai mix in Hindi and English.",
        "the United States and the United Kingdom",
    ),
    "ms": (
        "Malaysia, Brunei and Singapore",
        "the Latin alphabet",
        (
            "Malay is close to Indonesian, and Malaysian speakers often mix in English, Mandarin or Tamil "
            "words."
        ),
        "Australia and the United Kingdom",
    ),
    "mt": (
        "Malta",
        "the Latin alphabet with special letters",
        (
            "Maltese is a Semitic language with many Italian and English words, and speakers often move "
            "between Maltese and English."
        ),
        "Australia, Canada and the United Kingdom",
    ),
    "my": (
        "Myanmar",
        "the Burmese script",
        "Burmese has a polite and a casual register, and spoken Burmese differs from the written form.",
        "Thailand, Malaysia and the United States",
    ),
    "ne": (
        "Nepal, and in the Indian regions of Sikkim and Darjeeling",
        "the Devanagari script",
        "Nepali is the language of government, and most people also speak a first language of their own.",
        "India, the Gulf states, the United States, the United Kingdom and Australia",
    ),
    "nl": (
        "the Netherlands, Belgium and Suriname",
        "the Latin alphabet",
        "Flemish Dutch in Belgium and Dutch in the Netherlands differ in accent and some words.",
        "Canada, Australia and the United States",
    ),
    "no": (
        "Norway",
        "the Latin alphabet",
        "Norwegian has two written forms, Bokmål and Nynorsk, and strong regional dialects.",
        "the United States and Canada",
    ),
    "pa": (
        "Punjab in India and Pakistan",
        "the Gurmukhi script in India and the Shahmukhi script in Pakistan",
        (
            "Punjabi is spoken in Indian and Pakistani Punjab with different scripts, and many speakers mix in "
            "Hindi, Urdu or English."
        ),
        "Canada, the United Kingdom and the United States",
    ),
    "pl": (
        "Poland",
        "the Latin alphabet with accents",
        "Polish has long clusters of consonants, and regional accents are mild.",
        "the United Kingdom, Germany and the United States",
    ),
    "ps": (
        "Afghanistan and Pakistan",
        "the Arabic-based Pashto script, written right to left",
        "Pashto has a southern and a northern dialect that sound different.",
        "the United Arab Emirates, the United States and the United Kingdom",
    ),
    "pt": (
        "Portugal, Brazil, Angola and Mozambique",
        "the Latin alphabet with accents",
        "Brazilian and European Portuguese differ in accent, spelling and many everyday words.",
        "the United States, France and Canada",
    ),
    "ro": (
        "Romania and Moldova",
        "the Latin alphabet with accents",
        "Romanian is a Romance language with Slavic words, and regional accents are noticeable.",
        "Italy, Spain, Germany and the United Kingdom",
    ),
    "ru": (
        "Russia and across much of the former Soviet Union",
        "the Cyrillic alphabet",
        "Russian is widely spoken as a second language, so accents vary a great deal.",
        "Germany, the United States, Israel and Kazakhstan",
    ),
    "si": (
        "Sri Lanka",
        "the Sinhala script",
        "Spoken Sinhala differs strongly from the written form, and many speakers mix in English or Tamil.",
        "the United Kingdom, Canada and Australia",
    ),
    "sk": (
        "Slovakia",
        "the Latin alphabet with accents",
        "Slovak and Czech are closely related, and eastern Slovak dialects are distinct.",
        "the United States, Czechia and Canada",
    ),
    "sl": (
        "Slovenia",
        "the Latin alphabet",
        "Slovenian has dozens of local dialects, and it keeps a dual form for two people.",
        "Italy, Austria and the United States",
    ),
    "so": (
        "Somalia, Djibouti, Ethiopia's Somali Region and northeastern Kenya",
        "the Latin alphabet",
        (
            "Northern, Benaadir and Maay Somali differ, and recordings often mix in Arabic, English or Italian "
            "words."
        ),
        "the United States, the United Kingdom, Canada and the Nordic countries",
    ),
    "sq": (
        "Albania, Kosovo and North Macedonia",
        "the Latin alphabet",
        (
            "Albanian has two main dialects, Gheg in the north and Tosk in the south, and Tosk is the basis of "
            "the standard."
        ),
        "Italy, Germany, Switzerland and the United States",
    ),
    "sr": (
        "Serbia and parts of Bosnia and Herzegovina and Montenegro",
        "both the Cyrillic and the Latin alphabets",
        "Serbian is written in two alphabets and is close to Croatian and Bosnian.",
        "Germany, Austria, the United States and Canada",
    ),
    "sv": (
        "Sweden and Finland",
        "the Latin alphabet",
        "Swedish in Finland and in Sweden differ in accent and some words.",
        "the United States and Norway",
    ),
    "ta": (
        "the Indian state of Tamil Nadu, Sri Lanka, Singapore and Malaysia",
        "the Tamil script",
        (
            "Spoken Tamil differs from formal written Tamil, and Sri Lankan and Indian Tamil differ in accent "
            "and words."
        ),
        "Canada, the United Kingdom, Australia and the United States",
    ),
    "te": (
        "the Indian states of Telangana and Andhra Pradesh",
        "the Telugu script",
        (
            "Telugu has regional accents in Telangana, coastal Andhra and Rayalaseema, and many speakers mix "
            "in English."
        ),
        "the United States, Australia and the Gulf states",
    ),
    "th": (
        "Thailand",
        "the Thai script",
        (
            "Thai has five tones, no spaces between words in writing, and a clear difference between formal "
            "and casual speech."
        ),
        "the United States, Australia and Japan",
    ),
    "tr": (
        "Türkiye and northern Cyprus",
        "the Latin alphabet with special letters",
        "Turkish has a long chain of endings on each word, and regional accents are mild.",
        "Germany, the Netherlands and France",
    ),
    "uk": (
        "Ukraine",
        "the Cyrillic alphabet",
        "Many Ukrainians also speak Russian, so recordings often mix the two.",
        "Poland, Germany, Canada and the United States",
    ),
    "ur": (
        "Pakistan and India",
        "the Urdu script, a form of the Arabic script written right to left",
        "Everyday Urdu and Hindi sound alike, and Pakistani speakers often mix in English and Punjabi.",
        "the United Kingdom, the United States, Canada and the Gulf states",
    ),
    "uz": (
        "Uzbekistan",
        "the Latin alphabet, with Cyrillic still in use",
        "Uzbek speakers often mix in Russian, and regional dialects differ.",
        "Russia, Kazakhstan, Afghanistan and the United States",
    ),
    "vi": (
        "Vietnam",
        "the Latin alphabet with tone marks",
        (
            "Northern, central and southern accents differ in tones and words, so recordings from Hanoi and Ho "
            "Chi Minh City sound different."
        ),
        "the United States, Australia, France and Canada",
    ),
    "zh": (
        "mainland China, Taiwan and Singapore",
        "Simplified or Traditional characters",
        (
            "Mandarin is spoken with strong regional accents, and many speakers also use another Chinese "
            "language at home."
        ),
        "the United States, Canada, Australia and Malaysia",
    ),
    "yue": (
        "Hong Kong, Macau and Guangdong in China",
        "Traditional characters",
        (
            "Spoken Cantonese has many words that are not found in written Chinese, and speakers often mix in "
            "English."
        ),
        "Canada, the United States, the United Kingdom and Australia",
    ),
}

# slug -> (name, intro paragraph, language codes). Every supported language is in at least one region.
REGIONS = {
    "europe": (
        "Europe",
        "Europe has dozens of languages, and many people switch between two or three in one recording.",
        ("bg", "bs", "ca", "cs", "cy", "da", "de", "el", "et", "eu", "fi", "fr", "ga", "gl", "hr", "hu",
            "is", "it", "lt", "lv", "mk", "mt", "nl", "no", "pl", "pt", "ro", "ru", "sk", "sl", "sq", "sr",
            "sv", "uk"),
    ),
    "middle-east-and-north-africa": (
        "the Middle East and North Africa",
        (
            "Arabic dialects, Persian, Hebrew, Turkish and Pashto share a region, and spoken Arabic differs a "
            "great deal from the written standard."
        ),
        ("ar", "fa", "he", "ps", "tr"),
    ),
    "south-asia": (
        "South Asia",
        (
            "South Asian recordings often mix a regional language with English or Hindi, and each language has "
            "its own script."
        ),
        ("bn", "gu", "hi", "kn", "ml", "mr", "ne", "pa", "si", "ta", "te", "ur"),
    ),
    "east-asia": (
        "East Asia",
        (
            "Chinese, Japanese, Korean and Mongolian each use a different writing system, and spoken styles "
            "change with politeness."
        ),
        ("ja", "ko", "mn", "yue", "zh"),
    ),
    "southeast-asia": (
        "Southeast Asia",
        (
            "Southeast Asian languages range from tonal Thai and Vietnamese to Indonesian and Malay, and "
            "speakers often mix in English."
        ),
        ("id", "jv", "km", "lo", "ms", "my", "th", "tl", "vi"),
    ),
    "central-asia-and-the-caucasus": (
        "Central Asia and the Caucasus",
        "Recordings in this region often mix the local language with Russian.",
        ("az", "hy", "ka", "kk", "uz"),
    ),
    "africa": (
        "Africa",
        (
            "Africa has thousands of languages, so Kauli's coverage here is narrower: Amharic, Somali, "
            "Afrikaans, Arabic, French and Portuguese with Instant AI, and Swahili and Kikuyu with a person "
            "checking the work."
        ),
        ("af", "am", "ar", "fr", "pt", "so"),
    ),
    "americas": (
        "the Americas",
        (
            "Spanish and Portuguese are spoken across the Americas, and the United States has large "
            "communities speaking languages from every other region."
        ),
        ("es", "fr", "pt"),
    ),
}

def label_for(code: str) -> str:
    """The name used in running text: 'Chinese (Mandarin)' -> 'Mandarin Chinese'."""
    from kauli.providers.asr import TRANSKRIPTOR_LANGUAGES
    from . import seo_languages
    return seo_languages.display_name(TRANSKRIPTOR_LANGUAGES[code][0])


def fit(text: str, limit: int = 158) -> str:
    """A description that fits a search result: cut at a word, never in the middle of one."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;: ")
    return cut + "."


def enrich(page: dict, code: str) -> dict:
    """The language page with its own section and questions added, and a description that fits a search result and
    says where the language is spoken."""
    where, script, varieties, abroad = PROFILES[code]
    label = label_for(code)
    home = where.split(",")[0].split(" and ")[0]
    points = list(page["points"])
    points.insert(1, {"title": f"Where {label} is spoken",
                      "body": f"{label} is spoken in {where}. It is written in {script}. {varieties} "
                              f"People who speak it also live in {abroad}."})
    faq = list(page["faq"])
    faq.insert(0, {"q": f"Where is {label} spoken, and which kinds of {label} can I upload?",
                   "a": f"{label} is spoken in {where}. {varieties} Choose {label} as the spoken language when you "
                        "order, and check names and numbers in the transcript, because accuracy depends on the "
                        "accent and the audio."})
    faq.insert(1, {"q": f"Can I transcribe {label} recordings from outside {home}?",
                   "a": f"Yes. Kauli is an online service, so you can upload {label} recordings from anywhere, "
                        f"including {abroad}, and download the transcript as Word, text or SRT."})
    description = _description(page["meta_description"], label, where)
    return {**page, "points": points, "faq": faq, "meta_description": description}


def _description(old: str, label: str, where: str) -> str:
    """The page's own description, rewritten to say where the language is spoken, within a search result's length."""
    price = re.search(r"from \$([\d.]+) a minute", old)
    start = old.split(" audio and video to text")[0]          # "Transcribe Hebrew (עברית)" or "Transcribe Hebrew"
    cost = f", from ${price.group(1)} a minute" if price else ""
    long = f"{start} audio to text in minutes{cost}. Spoken in {where}. Word, text and SRT downloads."
    first = where.split(",")[0].split(" and ")[0]                   # one place, when the full list is too long
    near = f"{start} audio to text in minutes{cost}. Spoken in {first}. Word, text and SRT downloads."
    short = f"{start} audio to text in minutes{cost}. Word, text and SRT downloads. First minutes free."
    return fit(next((d for d in (long, near) if len(d) <= 158), short))


def region_of(code: str) -> str | None:
    return next((slug for slug, (_n, _i, codes) in REGIONS.items() if code in codes), None)


def slugify(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def sitemap_entries(base: str) -> list[tuple[str, str]]:
    """[(url, priority)] for the pages that list languages: the languages and solutions hubs and each regional hub."""
    return ([(f"{base}/languages", "0.8"), (f"{base}/solutions", "0.8"), (f"{base}/regions", "0.7"),
             (f"{base}/us", "0.8"),
            (f"{base}/pricing", "0.9")]
            + [(f"{base}/regions/{slug}", "0.7") for slug in REGIONS])
