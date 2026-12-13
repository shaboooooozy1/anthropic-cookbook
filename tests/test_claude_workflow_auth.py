"""Regression checks for the Anthropic auth guard in the Claude review workflows."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
WORKFLOWS = ["claude-link-review.yml", "claude-model-check.yml", "claude-pr-review.yml"]
# Test double for the GitHub CLI: it only answers a lookup of pull request 7 in the fork.
GH_STUB = r"""
gh() {
  case "$*" in
    "pr view 7 --repo a-fork/claude-cookbooks "*) [ -n "$GH_ANSWER" ] && printf '%s\n' "$GH_ANSWER" ;;
    *) return 64 ;;
  esac
}
"""
NOT_SKIPPED = "steps.anthropic-auth.outputs.method != 'none'"
WIF_ONLY = re.compile(
    r"\$\{\{ steps\.anthropic-auth\.outputs\.method == 'wif' && '[\w-]+' \|\| '' \}\}"
)
API_KEY_ONLY = (
    "${{ steps.anthropic-auth.outputs.method == 'api-key' && secrets.ANTHROPIC_API_KEY || '' }}"
)
pytestmark = pytest.mark.skipif(BASH is None, reason="Workflow run scripts require Bash")


def load_steps(workflow: str) -> list[dict]:
    path = ROOT / ".github" / "workflows" / workflow
    (job,) = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values()
    return job["steps"]


@pytest.mark.parametrize("workflow", WORKFLOWS)
@pytest.mark.parametrize(
    ("owner", "has_key", "event", "gh_answer", "method"),
    [
        ("anthropics", "false", "pull_request", "", "wif"),
        ("anthropics", "true", "workflow_dispatch", "true", "wif"),
        ("a-fork", "false", "workflow_dispatch", "false", "none"),
        ("a-fork", "true", "pull_request", "", "api-key"),
        ("a-fork", "true", "workflow_dispatch", "false", "api-key"),
        # A manual run must not hand the API key to a pull request from another
        # repository, nor to one whose origin could not be looked up.
        ("a-fork", "true", "workflow_dispatch", "true", None),
        ("a-fork", "true", "workflow_dispatch", "", None),
    ],
)
def test_auth_method_follows_credentials_and_trust(
    workflow, owner, has_key, event, gh_answer, method, tmp_path
):
    (step,) = [s for s in load_steps(workflow) if s.get("id") == "anthropic-auth"]
    output = tmp_path / "github_output"
    output.touch()
    # Only the fixed run script from the repository's own workflow is run here.
    result = subprocess.run(  # noqa: S603
        [BASH, "-e", "-c", GH_STUB + step["run"]],
        env={
            "GITHUB_REPOSITORY_OWNER": owner,
            "GITHUB_REPOSITORY": f"{owner}/claude-cookbooks",
            "GITHUB_EVENT_NAME": event,
            "GITHUB_OUTPUT": str(output),
            "HAS_API_KEY": has_key,
            "PR_NUMBER": "7",
            "GH_ANSWER": gh_answer,
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == (1 if method is None else 0), result.stderr
    assert output.read_text() == (f"method={method}\n" if method else "")
    assert ("::warning::" in result.stdout) == (method == "none")
    assert ("::error::" in result.stdout) == (method is None)


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_claude_step_uses_only_the_resolved_auth(workflow):
    (step,) = [s for s in load_steps(workflow) if "claude-code-action" in s.get("uses", "")]
    assert "||" not in step["if"]
    assert step["if"].split(" && ")[-1] == NOT_SKIPPED
    inputs = step["with"]
    for name in (
        "anthropic_federation_rule_id",
        "anthropic_organization_id",
        "anthropic_service_account_id",
    ):
        assert WIF_ONLY.fullmatch(inputs[name]), name
    assert inputs["anthropic_api_key"] == API_KEY_ONLY
