"""Regression checks for the Anthropic auth guard in the Claude review workflows."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
WORKFLOWS = ["claude-link-review.yml", "claude-model-check.yml", "claude-pr-review.yml"]
pytestmark = pytest.mark.skipif(BASH is None, reason="Workflow run scripts require Bash")


def load_steps(workflow: str) -> list[dict]:
    path = ROOT / ".github" / "workflows" / workflow
    (job,) = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values()
    return job["steps"]


@pytest.mark.parametrize("workflow", WORKFLOWS)
@pytest.mark.parametrize(
    ("owner", "api_key", "method"),
    [
        ("anthropics", "", "wif"),
        ("anthropics", "test-key", "wif"),
        ("a-fork", "test-key", "api-key"),
        ("a-fork", "", "none"),
    ],
)
def test_auth_method_follows_available_credentials(workflow, owner, api_key, method, tmp_path):
    (step,) = [s for s in load_steps(workflow) if s.get("id") == "anthropic-auth"]
    output = tmp_path / "github_output"
    # Only the fixed run script from the repository's own workflow is run here.
    result = subprocess.run(  # noqa: S603
        [BASH, "-e", "-c", step["run"]],
        env={
            "GITHUB_REPOSITORY_OWNER": owner,
            "GITHUB_REPOSITORY": f"{owner}/claude-cookbooks",
            "GITHUB_OUTPUT": str(output),
            "ANTHROPIC_API_KEY": api_key,
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert output.read_text() == f"method={method}\n"
    assert ("::warning::" in result.stdout) == (method == "none")


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_claude_steps_depend_on_resolved_auth(workflow):
    claude_steps = [s for s in load_steps(workflow) if "claude-code-action" in s.get("uses", "")]
    assert claude_steps
    for step in claude_steps:
        assert "steps.anthropic-auth.outputs.method" in step.get("if", "")
