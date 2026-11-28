"""Save each sent edition as posts/cba/<Monday>.md for the Federal Data Stories site (data-stories.abigailhaddad.com,
repo abigailhaddad/data-stories), which reads this folder. Only real sends are saved: not dry runs, drafts or
examples. The body is exactly what was emailed. A week with a post here is never emailed again, and the newest
post's sent_at is where the next email's comparison starts.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .changes import TEXT

SENT = {"about_to_send", "in_flight", "sent", "scheduled", "imported"}
TOPIC = TEXT["tag"]   # the Buttondown tag: config/cba.yaml
SLUG = "cba"


def post_path(root: Path, week: str) -> Path:
    return root / "posts" / SLUG / f"{week}.md"


def write_post(root: Path, week: str, subject: str, body: str, sent_at: str | None = None) -> Path:
    sent_at = sent_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = post_path(root, week)
    path.parent.mkdir(parents=True, exist_ok=True)
    front = "\n".join(["---", f"topic: {json.dumps(TOPIC)}", f"slug: {SLUG}", f"week: {week}",
                       f"subject: {json.dumps(subject, ensure_ascii=False)}", f"sent_at: {sent_at}", "---"])
    path.write_text(front + "\n" + body.rstrip("\n") + "\n", encoding="utf-8")
    return path


def last_sent_at(root: Path) -> dt.datetime | None:
    """sent_at of the newest post, or None."""
    d = root / "posts" / SLUG
    files = sorted(d.glob("????-??-??.md")) if d.is_dir() else []
    for p in reversed(files):
        m = re.search(r"^sent_at:\s*(\S+)\s*$", p.read_text(encoding="utf-8"), re.M)
        if m:
            return dt.datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
    return None


def was_sent(result: dict) -> bool:
    """topic-mail's result for a send: true when Buttondown has it sent or scheduled (or it already was)."""
    return (result.get("status") in SENT) or str(result.get("action", "")).startswith("skipped: already sent")
