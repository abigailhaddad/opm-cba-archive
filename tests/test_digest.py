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
    s = render.subject(found)
    assert s == "Federal union contracts: agreements left OPM's database"
    assert not re.search(r"\d", s)   # no counts, and no date (2026-11-30)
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
    assert b.count("\n- **") == 1 + render.MAX_BULLETS      # the top item, then a full section
    assert f"- And {30 - 1 - render.MAX_BULLETS} more" in b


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


def test_top_item_heading_and_lead_not_repeated():
    """2026-11-29: the lead agreement was also the first bullet of the list below."""
    old = {"a": row("a"), "b": row("b", agencyName="Department of the Interior"), "c": row("c")}
    new = {"c": row("c", expirationDate="2033-01-01")}
    found = changes.compare(old, new)
    b = render.body(found, {}, {"rev": "1" * 40, "time": "2026-11-16"}, {"rev": "2" * 40, "time": "2026-11-23"},
                    dt.date(2026, 11, 25))
    assert b.startswith("## Top item\n\n")
    top = render.lead_change(found, dt.date(2026, 11, 25))
    assert b.count(top["row"]["fileUrl"].split("/")[-1].replace(" ", "%20")) == 1   # its bullet appears once
    assert b.count("\n- **") == 3                                                # top + 1 removed + 1 changed
    assert b.index("## Top item") < b.index("## Removed from OPM's database")
    # A lone change: the section it would be in is left out, not shown empty.
    one = render.body(changes.compare({"a": row("a")}, {}), {}, {"rev": "1" * 40, "time": "2026-11-16"},
                      {"rev": "2" * 40, "time": "2026-11-23"}, dt.date(2026, 11, 25))
    assert "## Removed from OPM's database" not in one and one.count("\n- **") == 1


def test_source_link_text_is_short_never_the_title():
    """2026-11-29: a source's whole title (issuer, title, date) was the link text."""
    found = changes.compare({"c": row("c")}, {"c": row("c", termination_flag="confirmed", termination_sources="S01;S02;S09")})
    src = {"S01": {"issuer": "Secretary of Veterans Affairs", "title_or_description": "Notice of Termination of a Very Long Title",
                   "date": "2026-03-26", "url": "https://example.gov/a.pdf"},
           "S02": {"issuer": "DFAS", "title_or_description": "Notice", "url": "https://example.gov/b.pdf",
                   "date": "2026-04-17 (memo is misdated 'April 17, 2024')"}}
    b = render.body(found, src, {"rev": "1" * 40, "time": "2026-11-16"}, {"rev": "2" * 40, "time": "2026-11-23"},
                    dt.date(2026, 11, 25))
    assert "Very Long Title" not in b and "misdated" not in b and '"' not in b
    assert "Sources: Secretary of Veterans Affairs, Mar 26, 2026 ([source](https://example.gov/a.pdf)); " \
           "DFAS, Apr 17, 2026 ([source](https://example.gov/b.pdf)); S09." in b
    for text in re.findall(r"\[([^\]]+)\]\(", b):
        assert len(text.split()) <= 4, text


def _repo_with_history(tmp_path):
    """Table commits: Nov 9 (a, b), Nov 16 22:00 (b's date), Nov 18 16:30 (c added), Nov 23 22:00 (d added)."""
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    steps = [("2026-11-09T12:00:00+00:00", [row("a"), row("b")]),
             ("2026-11-16T22:00:00+00:00", [row("a"), row("b", expirationDate="2031-05-05")]),
             ("2026-11-18T16:30:00+00:00", [row("a"), row("b", expirationDate="2031-05-05"), row("c")]),
             ("2026-11-23T22:00:00+00:00", [row("a"), row("b", expirationDate="2031-05-05"), row("c"), row("d")])]
    revs = []
    for i, (when, rows) in enumerate(steps):
        _write(repo, rows)
        _git(repo, "add", "-A"); _git(repo, "commit", "-qm", str(i), date=when)
        revs.append(subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                                   check=True).stdout.strip())
    return repo, revs


def test_next_email_starts_from_the_table_the_last_one_compared(tmp_path):
    """2026-11-29: the comparison started from a time (the last post's sent_at, or 7 days ago when no post), not
    from the table the last email compared. Here the last email (week of Nov 16) compared the Nov 16 table; c was
    added at 16:30 on Nov 18, after that run picked its table but before its post's sent_at (17:00). Starting from
    sent_at, c is in neither email; starting from the recorded table it is in the next one."""
    repo, revs = _repo_with_history(tmp_path)
    p = posts.write_post(repo, run.TOPIC, methods.SLUG, "2026-11-16", "x", "y", sent_at="2026-11-18T17:00:00Z")
    out = tmp_path / "out"
    # The old rule (sent_at): c is lost.
    assert run.main(["--week", "2026-11-23", "--root", str(repo), "--out", str(out)]) == 0
    s = json.loads((out / "2026-11-23_cba.json").read_text())
    assert s["base_from"] == "sent_at" and [c["id"] for c in s["changes"]] == ["d"]
    # With the table it compared recorded: c and d.
    run.record_compared_head(p, revs[1])
    assert not checks.post_problems(repo, {methods.SLUG: run.TOPIC})   # the extra key is allowed
    assert posts.read_post(p)[0]["compared_head"] == revs[1]
    assert run.main(["--week", "2026-11-23", "--root", str(repo), "--out", str(out)]) == 0
    s = json.loads((out / "2026-11-23_cba.json").read_text())
    assert s["base_from"] == "compared_head" and s["base"]["rev"] == revs[1]
    assert [c["id"] for c in s["changes"]] == ["c", "d"]


def test_seven_days_only_without_a_record(tmp_path):
    """No post: 7 days before the cutoff (Wed Nov 25 16:00 -> Nov 18 16:00), which here re-reports nothing but
    shows the fallback. A recorded commit not in this history (e.g. after a rewrite) also falls back."""
    repo, revs = _repo_with_history(tmp_path)
    out = tmp_path / "out"
    assert run.main(["--week", "2026-11-23", "--root", str(repo), "--out", str(out)]) == 0
    s = json.loads((out / "2026-11-23_cba.json").read_text())
    assert s["base_from"] == "7_days" and s["base"]["rev"] == revs[1]
    p = posts.write_post(repo, run.TOPIC, methods.SLUG, "2026-11-16", "x", "y", sent_at="2026-11-30T17:00:00Z")
    run.record_compared_head(p, "f" * 40)
    assert run.main(["--week", "2026-11-23", "--root", str(repo), "--out", str(out)]) == 0
    assert json.loads((out / "2026-11-23_cba.json").read_text())["base_from"] == "7_days"


def test_send_records_the_compared_table_in_the_post(tmp_path, monkeypatch):
    import topic_mail
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    now = dt.datetime.now(dt.timezone.utc)
    revs = []
    for days, rows in ((10, [row("a")]), (1, [row("a"), row("b")])):   # relative to now: a change in the window
        _write(repo, rows)
        _git(repo, "add", "-A"); _git(repo, "commit", "-qm", str(days), date=(now - dt.timedelta(days=days)).isoformat())
        revs.append(subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                                   check=True).stdout.strip())
    monkeypatch.setattr(topic_mail, "send", lambda *a, **k: {"action": "sent", "status": "sent", "id": "x"})
    monday = run.monday(now.date())
    assert run.main(["--mode", "send", "--root", str(repo), "--out", str(tmp_path / "out")]) == 0
    meta, _ = posts.read_post(posts.post_path(repo, methods.SLUG, monday.isoformat()))
    assert meta["compared_head"] == revs[-1]


MONTHS = r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b"


def test_no_subject_has_a_date_or_count_and_all_fit():
    # 2026-11-30: no dates in any subject; every kind, one change and several, under 70 characters (federal-ja's cap)
    from cba_digest.changes import RANK
    for kind in RANK:
        for k in (1, 2):
            s = render.subject([{"kind": kind}] * k)
            assert s.startswith(changes.TEXT["tag"] + ": ") and len(s) <= 70, s
            assert not re.search(r"\d|week of|" + MONTHS, s), s
