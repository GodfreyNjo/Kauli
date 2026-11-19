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
    assert pt.health() == (False, "no key set")
