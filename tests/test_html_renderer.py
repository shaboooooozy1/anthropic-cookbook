"""URL scheme filtering in claude_agent_sdk/utils/html_renderer.py.

The markdown library is an optional dependency of the renderer, so these tests are
skipped where it isn't installed.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("markdown")

RENDERER = Path(__file__).parent.parent / "claude_agent_sdk" / "utils" / "html_renderer.py"
spec = importlib.util.spec_from_file_location("html_renderer", RENDERER)
html_renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(html_renderer)
render = html_renderer._render_markdown_text


@pytest.mark.parametrize(
    "source",
    [
        "[x](javascript:alert(1))",
        "[x](JaVaScRiPt:alert(1))",
        "[x](java&#115;cript:alert(1))",
        # The backslash escape is a placeholder until Markdown's unescape step runs.
        r"[x](java&\#115;cript:alert(1))",
        r"![x](java&\#115;cript:alert(1))",
    ],
)
def test_unsafe_schemes_are_blocked(source):
    out = render(source)
    assert 'data-blocked-url="unsafe-scheme"' in out
    assert "cript:" not in out


@pytest.mark.parametrize(
    ("source", "href"),
    [
        ("[ok](https://example.com/a)", "https://example.com/a"),
        (r"[ok](https://example.com/\#frag)", "https://example.com/#frag"),
        ("[ok](#section)", "#section"),
    ],
)
def test_safe_links_are_kept(source, href):
    assert f'href="{href}"' in render(source)
