"""Every word of the email lives in config/cba.yaml (text:; the footer line is topic-mail's): none of it is also typed
into cba_digest/, and every key there is used. Standard library, PyYAML, topic-mail and pytest only."""
import sys
from pathlib import Path

from topic_mail import checks

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cba_digest.changes import TEXT  # noqa: E402

CODE = sorted((ROOT / "cba_digest").rglob("*.py"))
MAPS = ("subject_phrases", "leads", "flag_labels", "opm_fields")   # looked up by kind, flag or field, not by name


def test_no_text_typed_into_code():
    assert not checks.text_in_code_problems(TEXT, CODE)


def test_every_text_key_is_used():
    assert not checks.unused_text_keys(TEXT, CODE, skip=MAPS)


def test_every_kind_has_words():
    from cba_digest.changes import RANK
    for m in ("subject_phrases", "leads"):
        assert set(TEXT[m]) == set(RANK) and all(len(v) == 2 for v in TEXT[m].values()), m


def test_topic_name_written_only_in_the_yaml():
    for p in CODE:
        assert TEXT["tag"] not in p.read_text(encoding="utf-8"), p.name
