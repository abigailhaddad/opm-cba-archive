"""Tests for cba_digest (the CBA email). Standard library, PyYAML and pytest only; no network."""
import ast
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from topic_mail import checks, posts  # noqa: E402

from cba_digest import changes, methods, render, run  # noqa: E402

FIELDS = ["id", "agencyName", "subAgencyOrComponent", "activityOfficeRegion", "laborUnionName", "local", "busCodes",
          "expirationDate", "fileName", "fileUrl", "sha256", "termination_flag", "termination_basis",
          "termination_sources", "in_current_listing"]


def row(i, **kw):
    r = {"id": i, "agencyName": "Department of Labor", "subAgencyOrComponent": "", "activityOfficeRegion": "",
         "laborUnionName": "AFGE- American Federation of Government Employees", "local": "12", "busCodes": "1234",
         "expirationDate": "2030-01-01", "fileName": f"{i}.pdf", "fileUrl": f"https://www.opm.gov/cba/api/documents/{i}/attachments/{i} a.pdf",
         "sha256": "aa" + i, "termination_flag": "not_flagged_no_source_found", "termination_basis": "",
         "termination_sources": "", "in_current_listing": "True"}
    r.update(kw)
    return r


def test_flag_labels_match_summary_script():
    tree = ast.parse((ROOT / "scripts" / "summary.py").read_text())
    labels = next(ast.literal_eval(n.value) for n in ast.walk(tree)
                  if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "labels")
    assert dict(labels) == changes.FLAG_LABELS


def test_every_flag_in_table_has_label():
    flags = {r["termination_flag"] for r in csv.DictReader(open(ROOT / "data" / "cba_agreements.csv"))}
    assert flags <= set(changes.FLAG_LABELS)


def test_methods_file_is_current():
    assert (ROOT / "methods" / "cba.md").read_text() == methods.text()


def test_methods_page_hard_codes_nothing_that_drifts():
    """No model id, dollar amount, number, or string or regex alternative from the digest's code on the page;
    one sentence, then one linked bullet per step, each link to a file that exists."""
    import re
    lit = set()
    for f in ["changes.py", "render.py", "run.py"]:
        for m in re.findall(r'r?"([^"\n]{8,})"', (ROOT / "cba_digest" / f).read_text(encoding="utf-8")):
            lit |= {m} | {part.strip("^$()?: ") for part in m.split("|")}
    lit = {x for x in lit if len(x) >= 10 and re.search(r"[\s\\(\[|?*+]", x)}
    md = methods.text()
    prose = re.sub(r"\]\([^)]*\)", "]", md)
    assert not checks.methods_problems(md)   # no model id, dollar amount or number
    hits = [x for x in lit if x.lower() in prose.lower()]
    assert not hits, hits
    first, rest = md.split("\n\n", 1)
    assert "\n" not in first
    for b in rest.strip().splitlines():
        assert b.startswith("- ") and ("](https://" in b or b.startswith("- Caveat: ")), b   # a caveat needs no link
    assert sum(b.startswith("- Caveat: ") for b in rest.splitlines()) <= 2
    for f in re.findall(r"/(?:blob|tree)/main/(\S+?)\)", md):
        assert (ROOT / f).exists(), f


def test_compare_finds_each_kind():
    old = {"a": row("a"), "b": row("b"), "c": row("c"), "d": row("d"), "e": row("e"), "f": row("f"),
           "g": row("g", in_current_listing="False"), "h": row("h")}
    new = {"b": row("b"),
           "a": row("a", in_current_listing="False"),                       # removed
           "c": row("c", termination_flag="confirmed", termination_sources="S01"),
           "d": row("d", expirationDate="2033-01-01"),
           "e": row("e", sha256="bbe"),
           "f": row("f", local="99", busCodes="1234;5678"),
           "g": row("g"),                                                   # returned
           "h": row("h", termination_flag="inferred"),
           "n": row("n")}                                                   # added
    found = changes.compare(old, new)
    kinds = [(c["kind"], c["row"]["id"]) for c in found]
    assert kinds == [("removed", "a"), ("flag_named", "c"), ("returned", "g"), ("added", "n"),
                     ("flag_other", "h"), ("file_replaced", "e"), ("expiration", "d"), ("field", "f")]
    assert next(c for c in found if c["kind"] == "field")["fields"] == ["local", "busCodes"]


def test_no_change_no_rows():
    t = {"a": row("a"), "z": row("z", in_current_listing="False")}
    t2 = {"a": row("a", download_status="ok"), "z": row("z", in_current_listing="False", local="5")}
    assert changes.compare(t, t2) == []      # bookkeeping fields and rows off the listing are ignored


def test_removed_row_missing_from_new_table_counts():
    assert [c["kind"] for c in changes.compare({"a": row("a")}, {})] == ["removed"]


def test_subject_has_no_counts_and_lead_wording():
    old = {"a": row("a"), "b": row("b")}
    new = {}
    found = changes.compare(old, new)
    s = render.subject(found, dt.date(2026, 11, 23))
    assert s == "Federal union contracts: agreements left OPM's database (week of Nov 23)"
    assert not re.search(r"\d", re.sub(r"\(week of [A-Z][a-z]{2} \d{1,2}\)$", "", s))   # no counts
    lead = render.lead(found, dt.date(2026, 11, 23))
    assert lead.startswith("OPM's collective bargaining agreement database no longer lists 2 agreements")


def test_flag_section_says_flags_are_not_opms():
    found = changes.compare({"c": row("c")}, {"c": row("c", termination_flag="confirmed", termination_sources="S01",
                                                         termination_basis="named")})
    src = {"S01": {"issuer": "Agency", "title_or_description": "Notice (copy)", "date": "2026-03-26",
                   "url": "https://example.gov/a b(1).pdf"}}
    b = render.body(found, src, {"rev": "1" * 40, "time": "2026-11-16T00:00:00Z"},
                    {"rev": "2" * 40, "time": "2026-11-23T00:00:00Z"}, dt.date(2026, 11, 25))
    assert render.FLAG_NOTE in b
    assert "OPM's database marks" not in b
    assert "(https://example.gov/a%20b%281%29.pdf)" in b
    assert ("Flag was: Covered by the orders, but no termination source found. "
            "Now: Confirmed by an agency document or court record naming the agency and union.") in b
    assert not b.startswith("---")
    assert not checks.footer_problems(b, f"https://data-stories.abigailhaddad.com/{methods.SLUG}/#how", methods.REPO,
                                      claude=False)   # the footer, alone, last
    last = b.rstrip().splitlines()
    assert last[-2] == "" and last[-3].startswith("Compared: this archive's table as of")


def test_overflow_is_counted_and_linked():
    old = {f"r{i:03}": row(f"r{i:03}") for i in range(30)}
    found = changes.compare(old, {})
    b = render.body(found, {}, {"rev": "1" * 40, "time": "2026-11-16"}, {"rev": "2" * 40, "time": "2026-11-23"},
                    dt.date(2026, 11, 25))
    assert b.count("\n- **") == render.MAX_BULLETS
    assert f"- And {30 - render.MAX_BULLETS} more" in b


def test_simulate_on_real_table_makes_one_of_each():
    t = changes.read_csv_text((ROOT / "data" / "cba_agreements.csv").read_text())
    old, new = run.simulate(t)
    kinds = sorted(c["kind"] for c in changes.compare(old, new))
    assert kinds == ["added", "expiration", "flag_named", "removed"]


def _git(repo, *a, date=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, env=env)


def _write(repo, rows):
    p = repo / changes.TABLE
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, quoting=csv.QUOTE_NONNUMERIC)
        w.writeheader()
        w.writerows(rows)


def test_run_compares_git_history_window(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    _write(repo, [row("a"), row("b")])
    _git(repo, "add", "-A"); _git(repo, "commit", "-qm", "1", date="2026-11-09T12:00:00+00:00")
    _write(repo, [row("a"), row("b", expirationDate="2031-05-05")])
    _git(repo, "add", "-A"); _git(repo, "commit", "-qm", "2", date="2026-11-16T22:00:00+00:00")
    _write(repo, [row("a"), row("b", expirationDate="2031-05-05"), row("c")])
    _git(repo, "add", "-A"); _git(repo, "commit", "-qm", "3", date="2026-11-23T22:00:00+00:00")
    out = tmp_path / "out"
    # Week of Nov 16: cutoff Wed Nov 18 16:00, start Nov 11 -> only commit 2's change.
    assert run.main(["--week", "2026-11-16", "--root", str(repo), "--out", str(out)]) == 0
    s = json.loads((out / "2026-11-16_cba.json").read_text())
    assert [c["kind"] for c in s["changes"]] == ["expiration"]
    # Week of Nov 23 with a post sent Nov 18 17:00: start there -> only commit 3's addition.
    posts.write_post(repo, run.TOPIC, methods.SLUG, "2026-11-16", "x", "y", sent_at="2026-11-18T17:00:00Z")
    assert not checks.post_problems(repo, {methods.SLUG: run.TOPIC})
    assert run.main(["--week", "2026-11-23", "--root", str(repo), "--out", str(out)]) == 0
    s = json.loads((out / "2026-11-23_cba.json").read_text())
    assert [c["kind"] for c in s["changes"]] == ["added"]
    assert (out / "2026-11-23_cba.md").read_text().startswith("Federal union contracts: a new agreement in OPM's database")
    # An already-posted week does nothing.
    assert run.main(["--week", "2026-11-16", "--root", str(repo), "--out", str(tmp_path / "o2")]) == 0
    assert not (tmp_path / "o2").exists()


def test_send_refused_for_example_and_old_week():
    import pytest
    with pytest.raises(SystemExit):
        run.main(["--mode", "send", "--example"])
    with pytest.raises(SystemExit):
        run.main(["--mode", "send", "--week", "2020-01-06"])


def test_flags_are_shown_by_their_words_never_their_codes():
    """2026-11-29: the email said 'Flag changed from not_flagged_no_source_found to confirmed'."""
    old = {"c": row("c"), "h": row("h")}
    new = {"c": row("c", termination_flag="confirmed", termination_sources="S01"),
           "h": row("h", termination_flag="inferred")}
    found = changes.compare(old, new)
    b = render.body(found, {}, {"rev": "1" * 40, "time": "2026-11-16T00:00:00Z"},
                    {"rev": "2" * 40, "time": "2026-11-23T00:00:00Z"}, dt.date(2026, 11, 25))
    for code in changes.FLAG_LABELS:
        assert code not in b, code
    assert "`" not in b
    # flag_other leads with its words too
    lead = render.lead(changes.compare({"h": row("h")}, {"h": row("h", termination_flag="inferred")}),
                       dt.date(2026, 11, 25))
    assert "not_flagged" not in lead and "inferred" not in lead.split("Now:")[0]
    assert lead.endswith("Was: Covered by the orders, but no termination source found. Now: "
                         + changes.FLAG_LABELS["inferred"] + ".")
