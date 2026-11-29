"""Build (and optionally send) the CBA email for one week.

    python -m cba_digest.run --mode dry-run --out out/          # this week, files only
    python -m cba_digest.run --mode draft --example --simulate --preview-to you@example.org

The week is the Monday of the run's week (OPM's listing is refreshed Mondays; the job runs Wednesdays). The email
compares data/cba_agreements.csv at the newest commit on HEAD's first-parent line at or before the cutoff (now, or
Wednesday 16:00 UTC of --week) with the table the last sent email compared against: the commit recorded as
compared_head in the newest earlier post in posts/cba/. A post written before that key existed falls back to the table
at its sent_at; with no post at all (or a recorded commit that is not in this history) the comparison starts 7 days
before the cutoff. No change, no email.

Why the recorded commit and not a time: a time window (sent_at, or "7 days ago") is not the table the last email
compared. GitHub starts scheduled runs late by minutes to hours, so "7 days before this run" can begin before the last
run's table (its changes are reported twice) or after it (changes in the gap are never reported); and sent_at is later
than the moment the last run picked its table, so a commit landing between the two was in neither email. mode=send is refused for --example, --simulate, a week other
than the current one, and a week already posted.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import sys
from pathlib import Path

from topic_mail import posts

from . import changes, render
from .methods import SLUG

TOPIC = changes.TEXT["tag"]   # the Buttondown tag: config/cba.yaml


def log(x) -> None:
    print(json.dumps(x, default=str), file=sys.stderr)


def monday(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


def last_compared(root: Path, week: dt.date) -> tuple[str | None, dt.datetime | None]:
    """(compared_head, sent_at) of the newest post for a week before `week`; either may be None."""
    for w in reversed(posts.posted_weeks(root, SLUG)):
        if w >= week.isoformat():
            continue
        meta, _ = posts.read_post(posts.post_path(root, SLUG, w))
        sent = meta.get("sent_at")
        return (meta.get("compared_head") or None,
                dt.datetime.fromisoformat(sent.replace("Z", "+00:00")) if sent else None)
    return None, None


def comparison_base(root: Path, week: dt.date, cutoff: dt.datetime, head_rev: str | None) -> tuple[str | None, str, dt.datetime | None]:
    """(base commit, how it was chosen, last post's sent_at). The last sent email's compared_head when it is on this
    history at or before head_rev; else the table at that post's sent_at; else the table 7 days before the cutoff."""
    rec, sent = last_compared(root, week)
    r = str(root)
    if rec and head_rev and changes.is_ancestor(rec, head_rev, r):
        return rec, "compared_head", sent
    if sent and sent < cutoff:
        return changes.rev_before(sent.isoformat(), r), "sent_at", sent
    return changes.rev_before((cutoff - dt.timedelta(days=7)).isoformat(), r), "7_days", sent


def record_compared_head(path: Path, head_rev: str) -> None:
    """Add compared_head: <commit> to a post's front matter (the next email compares from it). The hub and
    topic-mail's post checks read only the keys they need, so the extra key is ignored there."""
    text = path.read_text(encoding="utf-8")
    meta, _ = posts.parse_front_matter(text)
    if meta.get("compared_head"):
        return
    path.write_text(text.replace("\n---\n", f"\ncompared_head: {head_rev}\n---\n", 1), encoding="utf-8")


def simulate(table: dict[str, dict]) -> tuple[dict, dict]:
    """(old, new) built from one real table, with one change of each main kind, for an --example run only."""
    new = copy.deepcopy(table)
    old = copy.deepcopy(table)
    rows = sorted((r for r in table.values() if changes.listed(r) and r.get("sha256")), key=lambda r: r["id"])
    live = [r for r in rows if (r.get("expirationDate") or "") >= "2027-01-01"]
    added = next(r for r in live if r["agencyName"] != "Department of Defense")
    removed = next(r for r in live if r["agencyName"] != added["agencyName"] and r["agencyName"] != "Department of Defense")
    flagged = next(r for r in rows if r.get("termination_flag") == "confirmed" and r.get("termination_sources"))
    exp = next(r for r in live if r["id"] not in {added["id"], removed["id"], flagged["id"]}
               and r["agencyName"] not in {added["agencyName"], removed["agencyName"]})
    del old[added["id"]]
    new[removed["id"]]["in_current_listing"] = "False"
    old[flagged["id"]]["termination_flag"] = "not_flagged_no_source_found"
    d = exp["expirationDate"]
    old[exp["id"]]["expirationDate"] = f"{int(d[:4]) - 3}{d[4:]}"
    return old, new


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cba-digest")
    ap.add_argument("--week", help="Monday of the week to build (default: this week)")
    ap.add_argument("--mode", choices=["dry-run", "draft", "send"], default="dry-run")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root (git work tree holding posts/)")
    ap.add_argument("--preview-to", action="append", default=[])
    ap.add_argument("--example", action="store_true", help="label the draft [Example], never counted as the real one")
    ap.add_argument("--simulate", action="store_true",
                    help="with --example: make up one change of each kind from real records (OPM rarely changes)")
    a = ap.parse_args(argv)
    if a.preview_to and a.mode != "draft":
        ap.error("--preview-to needs --mode draft (a test copy of a draft, never a send)")
    if (a.example or a.simulate) and a.mode == "send":
        ap.error("--example and --simulate never send; use --mode draft")
    if a.simulate and not a.example:
        ap.error("--simulate needs --example")

    now = dt.datetime.now(dt.timezone.utc)
    this_week = monday(now.date())
    week = dt.date.fromisoformat(a.week) if a.week else this_week
    if week.weekday() != 0:
        ap.error(f"--week {week} is not a Monday")
    if a.mode == "send" and week != this_week:
        ap.error(f"refusing to send {week}: only the current week ({this_week}) is ever sent")
    cutoff = min(now, dt.datetime.combine(week + dt.timedelta(days=2), dt.time(16, 0), dt.timezone.utc)) \
        if a.week else now
    if posts.post_path(a.root, SLUG, week.isoformat()).exists() and not a.example:
        log({"nothing_to_do": f"{week} already posted"})
        return 0

    root = str(a.root)
    head_rev = changes.rev_before(cutoff.isoformat(), root)
    base_rev, base_from, last = comparison_base(a.root, week, cutoff, head_rev)
    log({"week": week, "cutoff": cutoff, "base_from": base_from, "last_post_sent_at": last, "head": head_rev,
         "base": base_rev})
    if not head_rev or not base_rev:
        log({"nothing_to_do": "no table history before the comparison start"})
        return 0
    head = {"rev": head_rev, "time": changes.commit_time(head_rev, root)}
    base = {"rev": base_rev, "time": changes.commit_time(base_rev, root)}
    new = changes.table_at(head_rev, root)
    if a.simulate:
        old, new = simulate(new)
        base = head
    else:
        old = changes.table_at(base_rev, root)
    found = changes.compare(old, new)
    counts = {k: sum(1 for c in found if c["kind"] == k) for k in changes.RANK}
    a.out.mkdir(parents=True, exist_ok=True)
    summary = {"week": week, "base": base, "base_from": base_from, "head": head, "simulated": a.simulate, "counts": counts,
               "rows_old": len(old), "rows_new": len(new),
               "changes": [{"kind": c["kind"], "id": c["row"]["id"],
                            **{k: c[k] for k in ("from", "to", "fields") if k in c}} for c in found]}
    (a.out / f"{week}_cba.json").write_text(json.dumps(summary, indent=1, default=str))
    log({"counts": counts})
    if not found:
        log({"nothing_to_do": "no changes in the window; no email"})
        return 0

    sources = changes.sources_at(head_rev, root)
    subj = render.subject(found, week)
    text = render.body(found, sources, base, head, now.date(), simulated=a.simulate)
    (a.out / f"{week}_cba.md").write_text(subj + "\n\n" + text)
    log({"subject": subj, "file": str(a.out / f"{week}_cba.md")})
    if a.mode == "dry-run":
        return 0
    from topic_mail import send
    subject = (changes.TEXT["example_prefix"] if a.example else "") + subj
    edition = week.isoformat() + ("-example" if a.example else "")
    r = send(TOPIC, subject[:250], text, edition=edition, mode=a.mode, preview_to=a.preview_to or None)
    log({"topic": TOPIC, "edition": edition, **{x: r.get(x) for x in ("action", "id", "status")}})
    if a.mode == "send" and posts.was_sent(r):
        existed = posts.post_path(a.root, SLUG, week.isoformat()).exists()
        path = posts.write_post(a.root, TOPIC, SLUG, week.isoformat(), subj, text)
        if not existed:
            record_compared_head(path, head_rev)   # where the next email starts
        log({"post": str(path)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
