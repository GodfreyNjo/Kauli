"""FAQ markup for blog posts: a post with a "Frequently asked questions" section (an h2, then each question as an h3
followed by its answer in paragraphs) gets matching FAQ structured data, which search engines can show as expandable
answers.

The structured data only ever repeats what is on the page, word for word, so it never claims more than the article
says."""
from __future__ import annotations

import re

_TAGS = re.compile(r"<[^>]+>")


def _text(html: str) -> str:
    return " ".join(_TAGS.sub(" ", html).replace("&amp;", "&").split())


def faq_pairs(body_html: str) -> list[tuple[str, str]]:
    """[(question, answer)] from the post's FAQ section, or [] when it has none."""
    parts = re.split(r"(?i)<h2[^>]*>", body_html or "")
    for part in parts[1:]:
        heading, _, rest = part.partition("</h2>")
        if "frequently asked" not in _text(heading).lower() and _text(heading).lower() != "faq":
            continue
        pairs = []
        for block in re.split(r"(?i)<h3[^>]*>", rest)[1:]:
            question, _, answer = block.partition("</h3>")
            paragraphs = re.findall(r"(?is)<p[^>]*>(.*?)</p>", answer)
            if _text(question) and paragraphs:
                pairs.append((_text(question), _text(" ".join(paragraphs))))
        return pairs
    return []


def register(app_module) -> None:
    app_module.templates.env.globals["faq_pairs"] = faq_pairs
