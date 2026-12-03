#!/usr/bin/env python3
#   Copyright 2026 UCP Authors
#
#   Licensed under the Apache License, Version 2.0 (the "License");
#   you may not use this file except in compliance with the License.
#   You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
#   Unless required by applicable law or agreed to in writing, software
#   distributed under the License is distributed on an "AS IS" BASIS,
#   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#   See the License for the specific language governing permissions and
#   limitations under the License.

"""Contract tests for generate_spec_redirects.py.

Run: python3 scripts/test_generate_spec_redirects.py
Exit: 0 on all pass, 1 on any failure. No external dependencies.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).parent / "generate_spec_redirects.py"
PAGES = ["overview/index.html", "shopping/checkout/index.html"]
CANONICAL = '<link rel="canonical" href="https://ucp.dev/2026-08-25/x/">'
REAL = f"<html><head>{CANONICAL}</head><body>spec text</body></html>"


def _run(root: Path) -> int:
  """Run the real generator over `root`; return its exit code."""
  return subprocess.run(
    [sys.executable, str(SCRIPT), str(root)], capture_output=True
  ).returncode


def _target(html: str) -> str:
  """Return the URL a page's redirect script points at."""
  url = re.search(r'location\.replace\("([^"]+)" \+ location\.search', html)
  return url.group(1)


def test_redirects() -> None:
  """Pages keep their content and send browsers to their /latest/ twin."""
  with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    spec = root / "2026-08-25/specification"
    for page in [*PAGES, "overview/index.md"]:
      (spec / page).parent.mkdir(parents=True, exist_ok=True)
      (spec / page).write_text(REAL, encoding="utf-8")
    # Shape of the published site: an alias plus the old symlink.
    (root / "latest").symlink_to("2026-08-25")
    (root / "specification").symlink_to("latest/specification")

    assert _run(root) == 0
    assert _run(root) == 0, "re-running over its own output must work"
    dest = root / "specification"
    assert not dest.is_symlink(), "symlink must be replaced"
    assert (spec / PAGES[0]).read_text("utf-8") == REAL, "source untouched"
    assert (dest / "overview/index.md").read_text("utf-8") == REAL

    for page in PAGES:
      html = (dest / page).read_text("utf-8")
      # Agents and crawlers: full content and the version's canonical link.
      assert "spec text" in html and CANONICAL in html, page
      assert "http-equiv" not in html, "no redirect for script-less clients"
      # Browsers: the redirect runs first and keeps query string and anchor.
      assert html.startswith("<html><head><script>location.replace("), page
      assert html.count("location.replace(") == 1, "injected exactly once"
      assert "+ location.search + location.hash" in html
      resolved = ((dest / page).parent / _target(html)).resolve()
      assert resolved == (spec / page).parent.resolve(), page

    landing = (dest / "index.html").read_text("utf-8")
    resolved = (dest / _target(landing)).resolve()
    assert resolved == (spec / "overview").resolve()
    assert 'rel="canonical"' in landing and "http-equiv" in landing


def test_missing_source() -> None:
  """Without /latest/ the script fails and leaves the destination alone."""
  with tempfile.TemporaryDirectory() as tmp:
    keep = Path(tmp) / "specification/keep.html"
    keep.parent.mkdir()
    keep.write_text("keep", encoding="utf-8")
    assert _run(Path(tmp)) != 0
    assert keep.exists()


if __name__ == "__main__":
  test_redirects()
  test_missing_source()
  print("2 passed, 0 failed")
