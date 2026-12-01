"""The email step is topic-mail's send-mode action (--simulate added by the caller, for an example only), and the
notify job is topic-mail's notify workflow: it opens an issue when a real run fails or is cancelled; dry-run and
example dispatches are tests and open none. topic-mail is pinned to one commit everywhere."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / ".github" / "workflows" / "cba_digest.yml").read_text()
WF = yaml.safe_load(TEXT)
NOTIFY = WF["jobs"]["notify"]
STEP = next(s for s in WF["jobs"]["digest"]["steps"] if s.get("name") == "Build the email")
PIN = "403906cd2f21644cdf8ec2ed8371ce395027fd9c"


def test_topic_mail_is_pinned_to_one_commit_everywhere():
    for f in ("requirements-digest.txt", "requirements.txt"):   # requirements.txt: weekly.yml runs tests/ too
        reqs = [ln.split("#")[0].strip() for ln in (ROOT / f).read_text().splitlines() if ln.startswith("topic-mail")]
        assert reqs == [f"topic-mail @ git+https://github.com/abigailhaddad/topic-mail@{PIN}"], f
    uses = re.findall(r"uses:\s*abigailhaddad/topic-mail/(\S+)", TEXT)
    assert len(uses) == 2 and all(u.endswith("@" + PIN) for u in uses), uses


def test_email_step_uses_send_mode():
    assert STEP["uses"].startswith("abigailhaddad/topic-mail/.github/actions/send-mode@")
    w = STEP["with"]
    assert "default-mode" not in w and "scheduled-args" not in w   # the action's defaults
    assert w["example"] == "${{ inputs.example }}" and w["mode"] == "${{ inputs.mode }}"
    assert w["send-enabled"] == "${{ vars.SEND_ENABLED }}"
    assert "${{" not in w["run"]   # inputs reach the command through env, not pasted into the script
    assert STEP["env"]["SIMULATE"] == "${{ inputs.example == true && inputs.simulate == true }}"
    assert STEP["env"]["WEEK"] == "${{ inputs.week }}" and '"$@"' in w["run"]


def test_notify_job_calls_topic_mail_with_only_issue_permission():
    assert NOTIFY["uses"].startswith("abigailhaddad/topic-mail/.github/workflows/notify.yml@")
    assert NOTIFY["needs"] == "digest" and NOTIFY["if"] == "always()"
    assert NOTIFY["permissions"] == {"issues": "write"}
    assert WF["permissions"]["contents"] == "write"          # the workflow's own permissions are unchanged
    w = NOTIFY["with"]
    assert w["result"] == "${{ needs.digest.result }}"
    assert w["title"] == "Federal union contracts email run failed"
    assert w["example"] == "${{ inputs.example == true }}" and w["mode"] == "${{ inputs.mode || '' }}"
    assert w["show_event"] is True


def test_a_scheduled_dispatch_acts_as_the_scheduled_run():
    # The newsletter-cron Worker (abigailhaddad/topic-mail cron-trigger/) starts both scheduled runs with a dispatch,
    # scheduled: true, because GitHub's schedule fired hours late or not at all. The email gets the scheduled run's
    # arguments and notify treats it as a real run; the refresh publishes instead of defaulting to a dry run.
    want = {"description": "Act as the scheduled run (used by the newsletter-cron Worker)", "type": "boolean", "default": False}
    assert list(WF[True]) == ["workflow_dispatch"]   # no GitHub schedule: only the Worker's dispatch starts the run
    assert WF[True]["workflow_dispatch"]["inputs"]["scheduled"] == want
    assert STEP["with"]["scheduled"] == "${{ inputs.scheduled }}"
    assert NOTIFY["with"]["scheduled"] == "${{ inputs.scheduled == true }}"
    assert "event_name" not in TEXT
    refresh_text = (ROOT / ".github" / "workflows" / "weekly.yml").read_text()
    refresh = yaml.safe_load(refresh_text)
    assert list(refresh[True]) == ["workflow_dispatch"]   # likewise for the refresh
    assert refresh[True]["workflow_dispatch"]["inputs"]["scheduled"] == want
    assert refresh[True]["workflow_dispatch"]["inputs"]["dry_run"]["default"] is True   # a plain manual run stays dry
    assert refresh["jobs"]["refresh"]["env"]["DRY_RUN"] == \
        "${{ inputs.dry_run == true && inputs.scheduled != true && 'true' || 'false' }}"
    assert "event_name" not in refresh_text
