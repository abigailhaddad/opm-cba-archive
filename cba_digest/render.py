"""The email, in Markdown, from changes.compare(). No numbers are computed here except counts of the changes."""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import quote

from .changes import FLAG_LABELS, OPM_FIELDS
from . import methods
from .methods import footer

REPO = methods.REPO   # written once, in methods.py
HF = "https://huggingface.co/datasets/abigailhaddad/opm-cba-agreements/blob/main/pdfs"
MAX_BULLETS = 25   # per section; the rest are counted and linked to the full comparison
FLAG_NOTE = ("OPM's database has no termination field. These flags are this archive's, each from the sources "
             "linked; they are leads to check, not findings.")
SIMULATED_NOTE = ("**Example built from a simulated week.** OPM's database has not changed since this archive "
                  "began on Nov 1, 2026, so the changes below were made up from real records to show the format. "
                  "The agreements, links and sources are real; the changes are not.")


def esc(s: str) -> str:
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", " ".join((s or "").split()))


def date_label(iso: str) -> str:
    try:
        d = dt.date.fromisoformat(iso[:10])
    except (TypeError, ValueError):
        return iso or "none"
    return f"{d:%b} {d.day}, {d.year}"


def url(u: str) -> str:
    return quote(u or "", safe=":/?=&%#~+,;@!$'")


def short_union(name: str) -> str:
    """'AFGE- American Federation of Government Employees' -> 'AFGE'. Otherwise OPM's text unchanged."""
    m = re.match(r"^([A-Z][A-Za-z&.]{1,11})\s*-\s+\S", name or "")
    return m.group(1) if m else (name or "an unnamed union")


def who(r: dict) -> str:
    """'the Department of Defense agreement with AFGE local 1234' for leads."""
    agency = r.get("agencyName") or "unnamed agency"
    s = f"the {esc(agency)} agreement with {esc(short_union(r.get('laborUnionName', '')))}"
    if r.get("local"):
        s += f" local {esc(r['local'])}"
    return s


def describe(r: dict) -> str:
    head = esc(r.get("agencyName") or "Unnamed agency")
    if r.get("subAgencyOrComponent"):
        head += f", {esc(r['subAgencyOrComponent'])}"
    parts = [f"**{head}**: {esc(r.get('laborUnionName') or 'union not named')}"
             + (f", local {esc(r['local'])}" if r.get("local") else "")]
    codes = [c for c in (r.get("busCodes") or "").split(";") if c]
    if codes:
        parts.append(f"bargaining unit (BUS) code{'s' if len(codes) > 1 else ''} {', '.join(codes)}")
    if r.get("activityOfficeRegion"):
        parts.append(esc(r["activityOfficeRegion"]))
    parts.append(f"expiration date {date_label(r.get('expirationDate', ''))}" if r.get("expirationDate")
                 else "no expiration date listed")
    links = []
    if r.get("fileUrl"):
        links.append(f"[OPM's file]({url(r['fileUrl'])})")
    if r.get("sha256"):
        links.append(f"[archived copy]({HF}/{r['id']}.pdf)")
    return "; ".join(parts) + (". " + " · ".join(links) if links else ".")


def source_links(ids: str, sources: dict) -> str:
    out = []
    for sid in [s for s in (ids or "").split(";") if s]:
        s = sources.get(sid)
        if not s:
            out.append(sid)
            continue
        label = f"{sid}: {s.get('issuer', '').strip()}, {s.get('title_or_description', '').strip()}, {s.get('date', '').strip()}"
        out.append(f"[{esc(label)}]({url(s['url'])})" if s.get("url") else esc(label))
    return "; ".join(out)


def flag_text(flag: str) -> str:
    return f"`{flag or 'none'}` ({FLAG_LABELS.get(flag, 'no label')})"


def bullet(c: dict, sources: dict) -> str:
    r, o = c["row"], c.get("old") or {}
    k = c["kind"]
    if k in ("removed", "added", "returned"):
        extra = " Back after being off OPM's listing." if k == "returned" else ""
        return f"- {describe(r)}{extra}"
    if k in ("flag_named", "flag_other"):
        s = f"- {describe(r)} Flag changed from {flag_text(c['from'])} to {flag_text(c['to'])}."
        if k == "flag_named" and r.get("termination_basis"):
            s += f" Basis: {esc(r['termination_basis'])}."
        if r.get("termination_sources"):
            s += f" Sources: {source_links(r['termination_sources'], sources)}."
        return s
    if k == "file_replaced":
        bits = []
        if "fileName" in c["fields"]:
            bits.append(f"file name {esc(o.get('fileName', ''))} → {esc(r.get('fileName', ''))}")
        elif "fileUrl" in c["fields"]:
            bits.append("file address changed")
        if c["sha_changed"]:
            bits.append("the file's contents differ (SHA-256)")
        return f"- {describe(r)} OPM now serves a different file: {'; '.join(bits)}."
    if k == "expiration":
        return (f"- {describe(r)} Expiration date changed from {date_label(c['from'])} to "
                f"{date_label(c['to'])}.")
    bits = [f"{OPM_FIELDS[f]} {esc(o.get(f, '')) or '(blank)'} → {esc(r.get(f, '')) or '(blank)'}" for f in c["fields"]]
    return f"- {describe(r)} Changed: {'; '.join(bits)}."


SECTIONS = (   # (title, kinds)
    ("Removed from OPM's database", ("removed",)),
    ("New in OPM's database", ("added", "returned")),
    ("Termination flags changed", ("flag_named", "flag_other")),
    ("Changed in OPM's records", ("file_replaced", "expiration", "field")),
)


def pick(cs: list[dict], today: dt.date) -> dict:
    """Among changes of one kind, the one to name in the lead: an agreement not yet expired, then sort order."""
    live = [c for c in cs if (c["row"].get("expirationDate") or "") >= today.isoformat()]
    return (live or cs)[0]


def lead(changes: list[dict], today: dt.date) -> str:
    top = changes[0]["kind"]
    same = [c for c in changes if c["kind"] == top]
    c, k = pick(same, today), len(same)
    w = who(c["row"])
    if top == "removed":
        return (f"OPM's collective bargaining agreement database no longer lists {w}." if k == 1 else
                f"OPM's collective bargaining agreement database no longer lists {k} agreements, among them {w}.")
    if top == "flag_named":
        return (f"This archive's termination flag for {w} is now {flag_text(c['to'])}." if k == 1 else
                f"This archive's termination flags for {k} agreements now name their agency and union, among them "
                f"{w}, now {flag_text(c['to'])}.")
    if top == "added":
        return (f"OPM added {w} to its database." if k == 1 else
                f"OPM added {k} agreements to its database, among them {w}.")
    if top == "returned":
        return (f"{w[0].upper() + w[1:]} is back in OPM's database." if k == 1 else
                f"{k} agreements are back in OPM's database, among them {w}.")
    if top == "flag_other":
        return (f"This archive's termination flag for {w} changed from `{c['from']}` to `{c['to']}`." if k == 1 else
                f"This archive's termination flags changed for {k} agreements, among them {w}.")
    if top == "file_replaced":
        return (f"OPM now serves a different file for {w}." if k == 1 else
                f"OPM now serves different files for {k} agreements, among them {w}.")
    if top == "expiration":
        return (f"OPM's database changed the expiration date of {w} to {date_label(c['to'])}." if k == 1 else
                f"OPM's database changed the expiration dates of {k} agreements, among them {w}.")
    return (f"OPM changed its record for {w}." if k == 1 else
            f"OPM changed its records for {k} agreements, among them {w}.")


SUBJECT_PHRASE = {   # lead kind -> (one, several); no counts in subjects
    "removed": ("an agreement left OPM's database", "agreements left OPM's database"),
    "flag_named": ("a new termination flag", "new termination flags"),
    "added": ("a new agreement in OPM's database", "new agreements in OPM's database"),
    "returned": ("an agreement back in OPM's database", "agreements back in OPM's database"),
    "flag_other": ("a termination flag changed", "termination flags changed"),
    "file_replaced": ("a replaced agreement file", "replaced agreement files"),
    "expiration": ("an expiration date changed", "expiration dates changed"),
    "field": ("a changed OPM record", "changed OPM records"),
}


def subject(changes: list[dict], week: dt.date) -> str:
    top = changes[0]["kind"]
    k = sum(1 for c in changes if c["kind"] == top)
    return f"Federal union contracts: {SUBJECT_PHRASE[top][k > 1]} (week of {week:%b} {week.day})"


def body(changes: list[dict], sources: dict, base: dict, head: dict, today: dt.date,
         simulated: bool = False) -> str:
    """base/head: {"rev", "time"} of the two table versions compared."""
    out = []
    if simulated:
        out += [SIMULATED_NOTE, ""]
    out += [lead(changes, today), ""]
    compare_url = f"{REPO}/compare/{base['rev'][:12]}...{head['rev'][:12]}"
    for title, kinds in SECTIONS:
        cs = [c for c in changes if c["kind"] in kinds]
        if not cs:
            continue
        out += [f"**{title}**", ""]
        if kinds[0] == "flag_named":
            out += [f"_{FLAG_NOTE}_", ""]
        out += [bullet(c, sources) for c in cs[:MAX_BULLETS]]
        if len(cs) > MAX_BULLETS:
            out.append(f"- And {len(cs) - MAX_BULLETS} more: [the full comparison]({compare_url}).")
        out.append("")
    if simulated:
        out += [f"Simulated from this archive's table as of {date_label(head['time'])}.", ""]
    else:
        out += [f"Compared: this archive's table as of {date_label(base['time'])} and as of "
                f"{date_label(head['time'])} ([the changes on GitHub]({compare_url})).", ""]
    out.append(footer())   # the last line, alone
    return "\n".join(out) + "\n"
