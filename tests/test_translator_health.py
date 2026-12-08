"""A refused translator key shows on the Diagnostics page, and pages stop asking for ten minutes, not every time."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
from webapp import diagnostics, page_translate as pt  # noqa: E402


def _setup(monkeypatch, status):
    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "k")
    monkeypatch.setenv("AZURE_TRANSLATOR_REGION", "r")
    monkeypatch.setattr(pt, "_failure", {"at": 0.0, "detail": "", "auth": False})
    monkeypatch.setattr(pt, "_claude_failure", {"at": 0.0, "detail": "", "auth": False})
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    calls = []

    def post(*a, **kw):
        calls.append(1)
        body = [{"translations": [{"text": "Hola"}]}]
        return SimpleNamespace(status_code=status, json=lambda: body, raise_for_status=lambda: None)
    import httpx
    monkeypatch.setattr(httpx, "post", post)
    return calls


def test_a_refused_key_shows_red_and_pauses_the_calls(monkeypatch):
    calls = _setup(monkeypatch, 401)
    assert pt._azure_batch(["Hello"], "es", 5) is None
    assert pt._azure_batch(["Hello"], "es", 5) is None
    assert len(calls) == 1                                                  # the second page did not ask again
    working, problem = pt.health()
    assert not working and "refused the key" in problem
    row = [r for r in diagnostics.configuration_checks() if r[0].startswith("Page translation")][0]
    assert row[1] is False and "refused the key" in row[2]


def test_a_working_key_is_green_and_clears_an_old_failure(monkeypatch):
    _setup(monkeypatch, 200)
    pt._failure.update(at=1.0, detail="old", auth=False)
    assert pt._azure_batch(["Hello"], "es", 5) == ["Hola"]
    assert pt.health() == (True, "")


def test_no_key_is_reported_as_off(monkeypatch):
    monkeypatch.delenv("AZURE_TRANSLATOR_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert pt.health() == (False, "no key set")


# ------------------------------------------------------------------- Claude stands in when Azure cannot translate
class _Claude:
    """A stand-in for the Anthropic client: answers with the strings marked, or raises what it is told to."""
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.asked = reply, error, []
        self.messages = self

    def __call__(self, **kw):
        return self

    def create(self, **kw):
        import json
        self.asked.append(json.loads(kw["messages"][0]["content"]))
        if self.error:
            raise self.error
        texts = self.asked[-1] if self.reply is None else self.reply
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps([f"«fr» {t}" for t in texts]))])


def _claude(monkeypatch, fake):
    import anthropic
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(pt, "_claude_failure", {"at": 0.0, "detail": "", "auth": False})
    monkeypatch.setattr(anthropic, "Anthropic", fake)
    return fake


def test_claude_translates_and_keeps_brand_names(monkeypatch):
    _claude(monkeypatch, _Claude())
    assert pt._claude_batch(["Upload to Kauli", "Hello"], "fr", 5) == ["«fr» Upload to Kauli", "«fr» Hello"]
    _claude(monkeypatch, _Claude(reply=["Téléverser sur Koli", "Bonjour"]))
    # a translation that lost a brand name is not kept
    assert pt._claude_batch(["Upload to Kauli", "Hello"], "fr", 5) == ["", "«fr» Bonjour"]


def test_when_azure_refuses_its_key_claude_fills_in_and_the_words_are_remembered(monkeypatch):
    _setup(monkeypatch, 401)
    fake = _claude(monkeypatch, _Claude())
    stored = {}
    monkeypatch.setattr(pt, "_cache_get", lambda lang, texts: {})
    monkeypatch.setattr(pt, "_cache_put", lambda lang, pairs: stored.update(pairs))
    monkeypatch.setattr(pt, "_queue", {})
    out, complete = pt.translate_many(["Welcome back", "See pricing"], "fr")
    assert not complete                                                    # the page goes out now, marked incomplete
    pt._worker["thread"].join(5)
    assert stored == {"Welcome back": "«fr» Welcome back", "See pricing": "«fr» See pricing"} and len(fake.asked) == 1
    assert pt.health() == (True, pt.health()[1]) and "Claude is translating instead" in pt.health()[1]


def test_no_credit_on_claude_shows_red_and_stops_asking(monkeypatch):
    _setup(monkeypatch, 401)
    no_credit = RuntimeError("Your credit balance is too low to access the Anthropic API")
    fake = _claude(monkeypatch, _Claude(error=no_credit))
    assert pt._azure_batch(["Hello"], "es", 5) is None
    assert pt._claude_batch(["Hello"], "es", 5) is None
    assert pt._claude_batch(["Hello"], "es", 5) is None
    assert len(fake.asked) == 1
    working, problem = pt.health()
    assert not working and "no credit" in problem and "refused the key" in problem

