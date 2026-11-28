"""How the Federal union contracts email is made. Shown on data-stories.abigailhaddad.com/cba/#how (from
methods/cba.md, which `python -m cba_digest.methods` writes); each email ends with one line linking there. Keep this
in step with changes.py, render.py and run.py; tests/test_digest.py checks the committed file matches this module.
"""
from __future__ import annotations

import sys
from pathlib import Path

SITE = "https://data-stories.abigailhaddad.com"
SLUG = "cba"

METHOD = """\
This email reports what changed in this archive's copy of OPM's public database of federal collective bargaining \
agreements (opm.gov/cba). It is sent only in a week when something changed. The archive \
(github.com/abigailhaddad/opm-cba-archive) fetches OPM's full listing every Monday, downloads any new or changed \
agreement file, and rebuilds one table, data/cba_agreements.csv, with a row per agreement; copies of the files are \
at huggingface.co/datasets/abigailhaddad/opm-cba-agreements.

Every Wednesday a job compares that table as it stands with the table as it stood when the previous email went out \
(or a week earlier, if none has), using the table's history in git. It reports: agreements newly in OPM's listing; \
agreements no longer in it (their rows and files are kept, so the archived copy stays linked); changes to the \
termination flag; a different file served for an agreement (new name, address or contents); and changes to the \
expiration date, agency, component, activity/office/region, union, local or bargaining unit (BUS) codes, as OPM's \
listing gives them. Each agreement is identified by OPM's fields and links to the file on opm.gov and to the \
archived copy. OPM's database has no record page for a single agreement, and an agreement OPM removes loses its \
opm.gov link.

The termination flags are not OPM's: OPM's database has no termination field. They are this archive's, set from \
agency documents, court records and press reports that a person reads and records in data/terminations/, or by a \
rule for agencies that ended all their agreements of a kind. Each flag change in the email gives the flag, its \
meaning and links to its sources. A flag is a lead to check, not a finding; court rulings can change an agreement's \
status before the flag catches up. A flag change shows up only once the weekly refresh rebuilds the table.

What "removed" means: the agreement no longer appears in OPM's listing. OPM doesn't say why, and a removal is not by \
itself evidence that an agreement ended. OPM's database holds what agencies submit, so it can be incomplete or late.

The email is written entirely by code; no AI is used. It leads with the most notable kind of change, in this \
order: removals from OPM's database, flags newly naming the agency and union, new agreements, other flag changes, \
replaced files, expiration dates, other fields. Code: github.com/abigailhaddad/opm-cba-archive (cba_digest/).
"""


def footer() -> str:
    return f"How this is made, and past editions: {SITE}/{SLUG}/#how"


def text() -> str:
    return METHOD


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
