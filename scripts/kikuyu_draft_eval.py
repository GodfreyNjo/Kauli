"""Measure the Kikuyu draft model on a real recording: how many characters and words does a person have to fix?

python scripts/kikuyu_draft_eval.py recording.wav correct_text.txt

Give it a recording of Kikuyu speech and the text a Kikuyu speaker wrote for it (the same words, in order). It runs
the draft model exactly as an order would, prints the draft, and reports the character and word error rates. Run it on
several kinds of audio (a clear single speaker, a noisy room, two people, Kikuyu mixed with English) before turning
KAULI_KIKUYU_DRAFT on. Uses the engine KAULI_KIKUYU_ENGINE names (sunflower by default, whose model folder must
be in place; see kauli/providers/asr_kikuyu_draft.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kauli.providers.asr_kikuyu_draft import KikuyuDraftASR, enabled, engine, error_rates  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    audio, reference = argv[1], Path(argv[2]).read_text(encoding="utf-8")
    if not enabled():
        print(f"Set KAULI_KIKUYU_DRAFT=on and put the {engine()} model in place first.")
        return 1
    asr = KikuyuDraftASR()
    segments = asr.transcribe(audio, "ki")
    draft = " ".join(s.source_transcript for s in segments if s.source_transcript)
    rates = error_rates(reference, draft)
    print(f"engine: {asr.engine} (change with KAULI_KIKUYU_ENGINE)\n")
    print(draft, "\n")
    print(*asr.notes, sep="\n")
    print(f"\ncharacter error rate {rates['cer']:.1%}   word error rate {rates['wer']:.1%}")
    print("Lower is better. Above about 40% word errors, correcting a draft costs as much as typing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
