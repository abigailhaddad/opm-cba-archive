"""The email, in Markdown, from changes.compare(). No numbers are computed here except counts of the changes."""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import quote

from .changes import FLAG_LABELS, OPM_FIELDS, TEXT as T   # every word of the email: config/cba.yaml
from . import methods
from .methods import footer

REPO = methods.REPO   # written once, in methods.py
HF = "https://huggingface.co/datasets/abigailhaddad/opm-cba-agreements/blob/main/pdfs"
MAX_BULLETS = 25   # per section; the rest are counted and linked to the full comparison
FLAG_NOTE = T["flag_note"]
SIMULATED_NOTE = T["simulated_note"]


def esc(s: str) -> str:
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", " ".join((s or "").split()))


def date_label(iso: str) -> str:
    try:
        d = dt.date.fromisoformat(iso[:10])
    except (TypeError, ValueError):
        return iso or T["none"]
    return f"{d:%b} {d.day}, {d.year}"


def url(u: str) -> str:
    return quote(u or "", safe=":/?=&%#~+,;@!$'")


def short_union(name: str) -> str:
    """'AFGE- American Federation of Government Employees' -> 'AFGE'. Otherwise OPM's text unchanged."""
    m = re.match(r"^([A-Z][A-Za-z&.]{1,11})\s*-\s+\S", name or "")
    return m.group(1) if m else (name or T["who_no_union"])


def who(r: dict) -> str:
    """'the Department of Defense agreement with AFGE local 1234' for leads."""
    agency = r.get("agencyName") or T["who_no_agency"]
    s = T["who"].format(agency=esc(agency), union=esc(short_union(r.get("laborUnionName", ""))))
    if r.get("local"):
        s += T["who_local"].format(local=esc(r["local"]))
    return s


def describe(r: dict) -> str:
    head = esc(r.get("agencyName") or T["no_agency"])
    if r.get("subAgencyOrComponent"):
        head += f", {esc(r['subAgencyOrComponent'])}"
    parts = [f"**{head}**: {esc(r.get('laborUnionName') or T['no_union'])}"
             + (T["local"].format(local=esc(r["local"])) if r.get("local") else "")]
    codes = [c for c in (r.get("busCodes") or "").split(";") if c]
    if codes:
        parts.append((T["bus_codes"] if len(codes) > 1 else T["bus_code"]).format(codes=", ".join(codes)))
    if r.get("activityOfficeRegion"):
        parts.append(esc(r["activityOfficeRegion"]))
    parts.append(T["expiration"].format(date=date_label(r.get("expirationDate", ""))) if r.get("expirationDate")
                 else T["no_expiration"])
    links = []
    if r.get("fileUrl"):
        links.append(T["opm_file"].format(url=url(r["fileUrl"])))
    if r.get("sha256"):
        links.append(T["archived_copy"].format(url=f"{HF}/{r['id']}.pdf"))
    return "; ".join(parts) + (". " + " · ".join(links) if links else ".")


def source_links(ids: str, sources: dict) -> str:
    out = []
    for sid in [s for s in (ids or "").split(";") if s]:
        s = sources.get(sid)
        if not s:
            out.append(sid)
            continue
        # Who issued it and when, then a short link; never the document's whole title as link text.
        issuer = esc(s.get("issuer", "").strip()) or esc(sid)
        d = (s.get("date") or "").strip()[:10]
        label = T["source_dated"].format(issuer=issuer, date=date_label(d)) if _is_date(d) else issuer
        out.append(label + (T["source_link"].format(url=url(s["url"])) if s.get("url") else ""))
    return "; ".join(out)


def _is_date(s: str) -> bool:
    try:
        dt.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def flag_text(flag: str) -> str:
    """A flag in plain words (config/cba.yaml flag_labels), never its code. A code with no label (a test checks
    the table has none) shows as no_label."""
    if not flag:
        return T["none"]
    return FLAG_LABELS.get(flag, T["no_label"])


def bullet(c: dict, sources: dict) -> str:
    r, o = c["row"], c.get("old") or {}
    k = c["kind"]
    if k in ("removed", "added", "returned"):
        extra = T["returned_note"] if k == "returned" else ""
        return f"- {describe(r)}{extra}"
    if k in ("flag_named", "flag_other"):
        s = f"- {describe(r)}" + T["flag_changed"].format(from_flag=flag_text(c["from"]), to_flag=flag_text(c["to"]))
        if k == "flag_named" and r.get("termination_basis"):
            s += T["basis"].format(basis=esc(r["termination_basis"]))
        if r.get("termination_sources"):
            s += T["sources"].format(sources=source_links(r["termination_sources"], sources))
        return s
    if k == "file_replaced":
        bits = []
        if "fileName" in c["fields"]:
            bits.append(T["file_name_changed"].format(old=esc(o.get("fileName", "")), new=esc(r.get("fileName", ""))))
        elif "fileUrl" in c["fields"]:
            bits.append(T["file_address_changed"])
        if c["sha_changed"]:
            bits.append(T["file_contents_differ"])
        return f"- {describe(r)}" + T["file_replaced"].format(what="; ".join(bits))
    if k == "expiration":
        return f"- {describe(r)}" + T["expiration_changed"].format(from_date=date_label(c["from"]), to_date=date_label(c["to"]))
    bits = [f"{OPM_FIELDS[f]} {esc(o.get(f, '')) or T['blank']} → {esc(r.get(f, '')) or T['blank']}" for f in c["fields"]]
    return f"- {describe(r)}" + T["fields_changed"].format(what="; ".join(bits))


SECTIONS = (   # (title, kinds)
    (T["sections"]["removed"], ("removed",)),
    (T["sections"]["added"], ("added", "returned")),
    (T["sections"]["flags"], ("flag_named", "flag_other")),
    (T["sections"]["changed"], ("file_replaced", "expiration", "field")),
)


def pick(cs: list[dict], today: dt.date) -> dict:
    """Among changes of one kind, the one to name in the lead: an agreement not yet expired, then sort order."""
    live = [c for c in cs if (c["row"].get("expirationDate") or "") >= today.isoformat()]
    return (live or cs)[0]


def lead_change(changes: list[dict], today: dt.date) -> dict:
    """The change the lead names; it is shown under Top item and not again in the sections."""
    top = changes[0]["kind"]
    return pick([c for c in changes if c["kind"] == top], today)


def lead(changes: list[dict], today: dt.date) -> str:
    top = changes[0]["kind"]
    same = [c for c in changes if c["kind"] == top]
    c, k = lead_change(changes, today), len(same)
    w = who(c["row"])
    words = {"who": w, "Who": w[0].upper() + w[1:], "k": k}
    if top == "flag_named":
        words["to"] = flag_text(c["to"])
    if top == "flag_other":
        words.update(from_flag=flag_text(c["from"]), to_flag=flag_text(c["to"]))
    if top == "expiration":
        words["date"] = date_label(c["to"])
    one, several = T["leads"][top] if top in T["leads"] else T["leads"]["field"]
    return (one if k == 1 else several).format(**words)


SUBJECT_PHRASE = {kind: tuple(p) for kind, p in T["subject_phrases"].items()}   # lead kind -> (one, several)


def subject(changes: list[dict], week: dt.date) -> str:
    top = changes[0]["kind"]
    k = sum(1 for c in changes if c["kind"] == top)
    return T["subject"].format(tag=T["tag"], phrase=SUBJECT_PHRASE[top][k > 1], week=f"{week:%b} {week.day}")


def body(changes: list[dict], sources: dict, base: dict, head: dict, today: dt.date,
         simulated: bool = False) -> str:
    """base/head: {"rev", "time"} of the two table versions compared."""
    out = []
    if simulated:
        out += [SIMULATED_NOTE, ""]
    top = lead_change(changes, today)
    out += [T["top_item"], "", lead(changes, today), "", bullet(top, sources), ""]
    if top["kind"] in ("flag_named", "flag_other"):
        out += [f"_{FLAG_NOTE}_", ""]
    compare_url = f"{REPO}/compare/{base['rev'][:12]}...{head['rev'][:12]}"
    for title, kinds in SECTIONS:
        cs = [c for c in changes if c["kind"] in kinds and c is not top]   # the top item is not repeated
        if not cs:
            continue
        out += [f"**{title}**", ""]
        if kinds[0] == "flag_named" and top["kind"] not in kinds:   # said once, under the top item if it is a flag
            out += [f"_{FLAG_NOTE}_", ""]
        out += [bullet(c, sources) for c in cs[:MAX_BULLETS]]
        if len(cs) > MAX_BULLETS:
            out.append(T["more"].format(n=len(cs) - MAX_BULLETS, url=compare_url))
        out.append("")
    if simulated:
        out += [T["simulated_from"].format(date=date_label(head["time"])), ""]
    else:
        out += [T["compared"].format(base=date_label(base["time"]), head=date_label(head["time"]), url=compare_url), ""]
    out.append(footer())   # the last line, alone
    return "\n".join(out) + "\n"
