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

An unversioned spec URL (/specification/<page>/) must send the reader to the
same page under /latest/. These tests pin that contract: every page gets a
redirect, each redirect resolves to a real page, the query string and
fragment survive, and the old symlink is replaced rather than written through.

The script is driven as a subprocess against a synthetic site, the same way
the build and deploy steps call it.

Run: python3 scripts/test_generate_spec_redirects.py
Exit: 0 on all pass, 1 on any failure.

No external dependencies.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).parent / "generate_spec_redirects.py"

_RESULTS: list[tuple[str, bool, str]] = []


def _check(name: str, condition: bool, detail: str = "") -> None:
  """Record a test result."""
  _RESULTS.append((name, condition, detail))


def _report() -> int:
  """Print results and return exit code."""
  passed = sum(1 for _, ok, _ in _RESULTS if ok)
  failed = [(n, d) for n, ok, d in _RESULTS if not ok]
  for name, ok, detail in _RESULTS:
    status = "PASS" if ok else "FAIL"
    suffix = f" — {detail}" if detail and not ok else ""
    print(f"  {status}  {name}{suffix}")
  print(f"\n{passed} passed, {len(failed)} failed")
  return 0 if not failed else 1


PAGES = [
  "overview/index.html",
  "shopping/checkout/index.html",
  "shopping/checkout/rest/index.html",
  "reference/index.html",
]
REAL_PAGE = "<html><body><h1>real spec page</h1></body></html>"


def _build_site(root: Path) -> None:
  """Create a site shaped like gh-pages: a version dir plus two symlinks."""
  for page in PAGES:
    path = root / "2026-08-25/specification" / page
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(REAL_PAGE, encoding="utf-8")
  image = root / "2026-08-25/specification/images/flow.png"
  image.parent.mkdir(parents=True)
  image.write_bytes(b"png")
  (root / "latest").symlink_to("2026-08-25")
  (root / "specification").symlink_to("latest/specification")


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
  """Run the real generator over `root`."""
  return subprocess.run(
    [sys.executable, str(SCRIPT), str(root), *args],
    capture_output=True,
    text=True,
    env={"PATH": "/usr/bin:/bin"},
  )


def _meta_target(stub: Path) -> str:
  """Return the meta-refresh URL of a redirect page."""
  match = re.search(r'content="0; url=([^"]+)"', stub.read_text("utf-8"))
  return match.group(1) if match else ""


def test_redirects() -> None:
  """Every spec page gets a redirect that resolves to its /latest/ twin."""
  with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    _build_site(root)
    proc = _run(root, "--site-url", "https://ucp.dev/")
    _check("exits 0", proc.returncode == 0, proc.stderr)

    dest = root / "specification"
    _check("symlink replaced by a directory", not dest.is_symlink())
    _check(
      "source pages untouched",
      all(
        (root / "2026-08-25/specification" / p).read_text("utf-8") == REAL_PAGE
        for p in PAGES
      ),
    )

    for page in PAGES:
      stub = dest / page
      target = _meta_target(stub) if stub.exists() else ""
      resolved = (stub.parent / target).resolve() if target else None
      expected = (root / "latest/specification" / page).parent.resolve()
      _check(
        f"{page} redirects to its latest twin",
        resolved == expected,
        f"target={target!r}",
      )

    checkout = (dest / "shopping/checkout/index.html").read_text("utf-8")
    _check(
      "target is relative (works under any base path)",
      'url=../../../latest/specification/shopping/checkout/"' in checkout,
    )
    _check(
      "query string and fragment are carried over",
      "+ location.search + location.hash" in checkout,
    )
    _check(
      "script runs before the meta refresh",
      checkout.index("<script>") < checkout.index("http-equiv"),
    )
    _check(
      "canonical is the absolute latest URL",
      '<link rel="canonical" '
      'href="https://ucp.dev/latest/specification/shopping/checkout/">'
      in checkout,
    )
    _check(
      "bare /specification/ lands on the overview",
      _meta_target(dest / "index.html") == "../latest/specification/overview/",
    )
    _check("non-HTML files are not copied", not (dest / "images").exists())

    # Re-running must replace the previous output, including stale pages.
    (dest / "removed/index.html").parent.mkdir()
    (dest / "removed/index.html").write_text("stale", encoding="utf-8")
    proc = _run(root)
    _check("re-run exits 0", proc.returncode == 0, proc.stderr)
    _check("re-run drops stale redirects", not (dest / "removed").exists())
    _check(
      "no canonical without a site URL",
      "canonical" not in (dest / "overview/index.html").read_text("utf-8"),
    )


def test_missing_source() -> None:
  """A missing source tree fails loudly and leaves the destination alone."""
  with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "specification").mkdir()
    (root / "specification/keep.html").write_text("keep", encoding="utf-8")
    proc = _run(root)
    _check("missing source exits 1", proc.returncode == 1)
    _check(
      "destination untouched on failure",
      (root / "specification/keep.html").exists(),
    )


if __name__ == "__main__":
  test_redirects()
  test_missing_source()
  sys.exit(_report())
