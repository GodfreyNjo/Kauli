"""A failed translator must not fail the order while another is connected: the chosen one, then each backup."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli.providers import mt  # noqa: E402
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import provider_health  # noqa: E402

NO_CREDIT = "Error code: 400 - Your credit balance is too low to access the Anthropic API. Please purchase credits."
BAD_KEY = "Client error '401 Unauthorized' for url 'https://api.cognitive.microsofttranslator.com/translate'"


class Engine:
    def __init__(self, name, error=None):
        self.name, self.error, self.calls = name, error, 0

    def translate(self, text, target_chars, source_lang="sw", target_lang="en"):
        self.calls += 1
        if self.error:
            raise RuntimeError(self.error)
        return {"literal": f"{self.name}: {text}"}


def test_every_connected_translator_is_tried_until_one_answers_and_it_stays():
    claude, azure, lara = Engine("claude", NO_CREDIT), Engine("azure-translate", BAD_KEY), Engine("lara")
    chain = mt.ResilientMT(claude, [azure, lara])
    assert chain.translate("moja", 10)["literal"] == "lara: moja"
    assert chain.translate("mbili", 10)["literal"] == "lara: mbili"
    assert (claude.calls, azure.calls, lara.calls) == (1, 1, 2)       # the failed ones are not asked again this job
    assert chain.fallback_used and chain.fallback_name == "lara"
    assert [n.split(" failed")[0] for n in chain.fallback_notes] == ["claude", "azure-translate"]
    assert all(n.endswith("used lara instead") for n in chain.fallback_notes)


def test_when_nothing_answers_the_error_names_each_translator_and_the_next_line_starts_again():
    claude, azure = Engine("claude", NO_CREDIT), Engine("azure-translate", BAD_KEY)
    chain = mt.ResilientMT(claude, [azure])
    with pytest.raises(RuntimeError, match=r"(?s)claude: .*credit balance.*azure-translate: .*401"):
        chain.translate("moja", 10)
    assert not chain.fallback_used
    claude.error = None                                                # a passing fault: the chosen one is back
    assert chain.translate("mbili", 10)["literal"] == "claude: mbili"


def test_the_order_of_backups_and_staff_switching_one_off(env, monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "AZURE_TRANSLATOR_KEY", "LARA_ACCESS_KEY_ID", "LARA_ACCESS_KEY_SECRET"):
        monkeypatch.setenv(key, "k")
    monkeypatch.setattr(mt.MadladMT, "available", classmethod(lambda cls: True))
    assert [p.name for p in mt.get_mt("claude").backups] == ["azure-translate", "lara", "madlad"]
    assert [p.name for p in mt.get_mt("azure-translate").backups] == ["lara", "madlad"]
    assert mt.fallback_allowed is provider_health.is_enabled
    monkeypatch.setattr(mt, "fallback_allowed", lambda name: name != "lara")
    assert [p.name for p in mt.get_mt("claude").backups] == ["azure-translate", "madlad"]


def test_a_kikuyu_line_is_only_backed_up_by_the_translators_chosen_for_kikuyu():
    claude, azure, lara = Engine("claude", NO_CREDIT), Engine("azure-translate"), Engine("lara")
    chain = mt.ResilientMT(claude, [azure, lara])
    assert chain.translate("Wĩ mwega", 10, source_lang="ki", target_lang="en")["literal"] == "lara: Wĩ mwega"
    assert azure.calls == 0


def test_staff_are_told_once_when_a_key_or_the_credit_is_the_problem(env, monkeypatch):
    told = []
    monkeypatch.setattr(env.db, "notify_all_staff", lambda kind, title, link=None: told.append(title))
    monkeypatch.setattr(provider_health, "_paused", {})
    job = SimpleNamespace(warnings=[f"claude failed ({NO_CREDIT}) - used lara instead",
                                    "azure-translate failed (connection timed out) - used lara instead"])
    provider_health.note_job_fallbacks(job)
    provider_health.note_job_fallbacks(job)                            # the next order, while it is still set aside
    assert len(told) == 1 and "out of quota" in told[0]
    assert provider_health.is_paused("claude") and provider_health.is_paused("azure-translate")
