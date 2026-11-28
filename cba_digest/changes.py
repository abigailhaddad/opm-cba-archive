"""What changed in data/cba_agreements.csv between two versions of it.

Every change is one dict: {"kind", "rank", "row", "old", ...}. `rank` orders kinds by how notable they are; the
email leads with the lowest rank. Only fields that come from OPM's listing, the file OPM serves (its SHA-256) and
this archive's termination flag are compared; download and text-extraction bookkeeping is not.
"""
from __future__ import annotations

import csv
import io
import subprocess

TABLE = "data/cba_agreements.csv"
SOURCES = "data/terminations/sources.csv"

# The flags and their meanings, worded as in scripts/summary.py (tests check they match).
FLAG_LABELS = {
    "confirmed": "Confirmed by an agency document or court record naming the agency and union",
    "confirmed_secondary": "Confirmed by press reports only",
    "confirmed_then_reinstated": "Terminated, then reinstated by a court",
    "inferred": 'Inferred: covered by an order ending "all" of an agency\'s agreements',
    "uncertain_injunction": "Possibly protected by a court injunction",
    "uncertain_certification": "Possibly in a DoD subdivision certified as exempt",
    "not_flagged_exempt_psf": "DoD police, firefighter or guard unit (carved out)",
    "not_flagged_no_source_found": "Covered by the orders, but no termination source found",
    "not_flagged_agency_not_named": "At agencies the orders don't cover",
}
# Flags that say a termination source names this agreement's agency and union.
NAMED_FLAGS = {"confirmed", "confirmed_secondary", "confirmed_then_reinstated"}

# OPM listing fields compared, in the order shown, with the words the email uses.
OPM_FIELDS = {
    "expirationDate": "expiration date",
    "agencyName": "agency",
    "subAgencyOrComponent": "component",
    "activityOfficeRegion": "activity/office/region",
    "laborUnionName": "union",
    "local": "local",
    "busCodes": "bargaining unit (BUS) codes",
}

RANK = {
    "removed": 1,            # no longer in OPM's listing
    "flag_named": 2,         # flag changed to one naming the agency and union
    "added": 3,              # new in OPM's listing
    "returned": 3,           # back in OPM's listing after being removed
    "flag_other": 4,         # any other flag change
    "file_replaced": 5,      # OPM serves a different file (name, URL or SHA-256)
    "expiration": 6,         # expiration date changed
    "field": 7,              # other OPM field changed
}


def git(*args: str, root: str = ".") -> str:
    return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True, text=True).stdout


def rev_before(when_iso: str, root: str = ".", ref: str = "HEAD") -> str | None:
    """The newest first-parent commit on `ref` committed at or before `when_iso`, or None."""
    out = git("rev-list", "-1", "--first-parent", f"--before={when_iso}", ref, root=root).strip()
    return out or None


def commit_time(rev: str, root: str = ".") -> str:
    return git("show", "-s", "--format=%cI", rev, root=root).strip()


def read_csv_text(text: str) -> dict[str, dict]:
    return {r["id"]: r for r in csv.DictReader(io.StringIO(text))}


def table_at(rev: str, root: str = ".") -> dict[str, dict]:
    return read_csv_text(git("show", f"{rev}:{TABLE}", root=root))


def sources_at(rev: str, root: str = ".") -> dict[str, dict]:
    try:
        text = git("show", f"{rev}:{SOURCES}", root=root)
    except subprocess.CalledProcessError:
        return {}
    return {r["source_id"]: r for r in csv.DictReader(io.StringIO(text))}


def listed(r: dict | None) -> bool:
    return r is not None and r.get("in_current_listing", "True") != "False"


def compare(old: dict[str, dict], new: dict[str, dict]) -> list[dict]:
    """Every change from `old` to `new`, most notable first, then by agency, union, local and id."""
    out: list[dict] = []
    for rid in sorted(set(old) | set(new)):
        o, n = old.get(rid), new.get(rid)
        if listed(o) and not listed(n):
            out.append({"kind": "removed", "row": n or o, "old": o})
            continue
        if listed(n) and not listed(o):
            out.append({"kind": "returned" if o is not None else "added", "row": n, "old": o})
            continue
        if n is None or o is None or not listed(n):
            continue   # absent or off the listing in both
        of, nf = o.get("termination_flag", ""), n.get("termination_flag", "")
        if of != nf:
            out.append({"kind": "flag_named" if nf in NAMED_FLAGS else "flag_other", "row": n, "old": o,
                        "from": of, "to": nf})
        file_fields = [f for f in ("fileName", "fileUrl") if o.get(f, "") != n.get(f, "")]
        sha_changed = bool(o.get("sha256") and n.get("sha256") and o["sha256"] != n["sha256"])
        if file_fields or sha_changed:
            out.append({"kind": "file_replaced", "row": n, "old": o, "fields": file_fields,
                        "sha_changed": sha_changed})
        if o.get("expirationDate", "") != n.get("expirationDate", ""):
            out.append({"kind": "expiration", "row": n, "old": o,
                        "from": o.get("expirationDate", ""), "to": n.get("expirationDate", "")})
        fields = [f for f in OPM_FIELDS if f != "expirationDate" and o.get(f, "") != n.get(f, "")]
        if fields:
            out.append({"kind": "field", "row": n, "old": o, "fields": fields})
    for c in out:
        c["rank"] = RANK[c["kind"]]
    key = lambda c: (c["rank"], c["row"].get("agencyName", ""), c["row"].get("laborUnionName", ""),
                     c["row"].get("local", ""), c["row"]["id"])
    return sorted(out, key=key)
