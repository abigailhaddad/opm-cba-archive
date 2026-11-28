"""Every word of the email lives in config/cba.yaml (text:): none of it is also typed into cba_digest/, and every
key there is used. Standard library, PyYAML and pytest only."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cba_digest.changes import TEXT  # noqa: E402

CODE = {p: p.read_text(encoding="utf-8") for p in (ROOT / "cba_digest").rglob("*.py")}
ALL_CODE = "\n".join(CODE.values())
MAPS = {"subject_phrases", "leads", "flag_labels", "opm_fields"}   # looked up by kind, flag or field, not by name


def _leaves(d, path=()):
    for k, v in d.items():
        if isinstance(v, dict) and k not in MAPS:
            yield from _leaves(v, path + (k,))
        else:
            yield path + (k,), v


def _strings(v):
    if isinstance(v, dict):
        return [s for x in v.values() for s in _strings(x)]
    if isinstance(v, list):
        return [s for x in v for s in _strings(x)]
    return [str(v)]


def test_no_text_typed_into_code():
    names = {k for m in MAPS for k in TEXT[m]}   # a field whose word is its own name ("local") is code, not text
    for key, value in _leaves(TEXT):
        for s in _strings(value):
            if s in names:
                continue
            # a sentence: its first 40 characters anywhere; a short phrase: as a string literal (not T["key"])
            pat = re.escape(s[:40]) if len(s) >= 25 else rf"""(?<!\[)["']{re.escape(s)}["']"""
            for p, text in CODE.items():
                assert not re.search(pat, text), f"{p.name} repeats config/cba.yaml text.{'.'.join(key)}: {s!r}"


def test_every_text_key_is_used():
    for key, _ in _leaves(TEXT):
        assert re.search(rf"""\[["']{re.escape(key[-1])}["']\]""", ALL_CODE), key


def test_every_kind_has_words():
    from cba_digest.changes import RANK
    for m in ("subject_phrases", "leads"):
        assert set(TEXT[m]) == set(RANK) and all(len(v) == 2 for v in TEXT[m].values()), m


def test_topic_name_written_only_in_the_yaml():
    for p, text in CODE.items():
        assert TEXT["tag"] not in text, p.name
