"""How the CBA email is made. Shown on data-stories.abigailhaddad.com/cba/#how (from
methods/cba.md, which `python -m cba_digest.methods` writes); each email ends with one line linking there. tests/test_digest.py
checks the committed file matches this module and states nothing that lives in code.
"""
from __future__ import annotations

import sys
from pathlib import Path

import topic_mail

SLUG = "cba"

REPO = "https://github.com/abigailhaddad/opm-cba-archive"
CODE = REPO + "/blob/main/"

# One sentence, then one bullet per step linking to the file that holds its rules. No field lists, days, counts
# or ordering here: they live in the linked files, so this page can't drift from them.
METHOD = f"""\
What changed that week in this archive's copy of OPM's public database of federal union contracts, sent only when \
something changed; written entirely by code.

- Data: [OPM's database](https://www.opm.gov/cba/), refreshed weekly ([refresh.py]({CODE}scripts/refresh.py)) into \
[one table]({CODE}data/cba_agreements.csv), with the files [on Hugging Face](https://huggingface.co/datasets/abigailhaddad/opm-cba-agreements)
- Comparison: what counts as a change, and which of OPM's fields are compared ([changes.py]({CODE}cba_digest/changes.py))
- Termination flags: this archive's, not OPM's, each from recorded sources ([data/terminations]({REPO}/tree/main/data/terminations))
- Order: which kind of change leads the email ([changes.py]({CODE}cba_digest/changes.py), [render.py]({CODE}cba_digest/render.py))
- Caveat: a removal from OPM's listing is not evidence an agreement ended; OPM doesn't say why, and its database \
holds what agencies submit.
- Caveat: a termination flag is a lead to check, not a finding; court rulings can change an agreement's status \
before the flag catches up.
"""


def footer() -> str:
    """The email's last line (topic-mail's footer): no "Written with Claude", the email is written entirely by code."""
    return topic_mail.footer(topic_mail.how_url(SLUG), REPO, claude=False)


def text() -> str:
    return METHOD


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
