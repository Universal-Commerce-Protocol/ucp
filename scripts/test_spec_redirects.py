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

"""Tests for scripts/spec_redirects.py (the unversioned spec URL hook).

The string checks pin where the scripts go and that mkdocs-redirects stubs
are rewritten from the plugin's real template, so a plugin upgrade that
changes the template fails here. When node is on PATH, the scripts are also
run against simulated browser locations.

Run: python3 scripts/test_spec_redirects.py
Exit: 0 on all pass, 1 on any failure.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mkdocs_redirects.plugin import HTML_TEMPLATE

REPO_ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location(
  "spec_redirects", REPO_ROOT / "scripts" / "spec_redirects.py"
)
sr = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sr)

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


def _site(files: dict[str, str]) -> Path:
  """Write files under a temporary site directory and return it."""
  root = Path(tempfile.mkdtemp())
  for rel, text in files.items():
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
  return root


PAGE = '<!doctype html><html><head lang="en"><title>T</title></head></html>'
STUB = HTML_TEMPLATE.format(url="../shopping/checkout/")


def test_pages_and_stubs() -> None:
  """Pages get the script after <head>; stubs get a single replacement."""
  root = _site(
    {
      "specification/shopping/checkout/index.html": PAGE,
      "specification/checkout/index.html": STUB,
      "index.html": PAGE,
    }
  )
  try:
    pages, stubs = sr.process_site(root, "/", "overview/")
    _check("counts", (pages, stubs) == (1, 1), f"got {(pages, stubs)}")
    page = (root / "specification/shopping/checkout/index.html").read_text()
    _check(
      "page_script_after_head",
      page.startswith('<!doctype html><html><head lang="en">')
      and page.count(sr.page_script("/")) == 1,
      page,
    )
    stub = (root / "specification/checkout/index.html").read_text()
    _check(
      "stub_original_script_removed",
      "location.href=" not in stub and stub.count("location.replace") == 1,
      stub,
    )
    _check(
      "stub_meta_refresh_kept",
      'content="0; url=../shopping/checkout/"' in stub,
      stub,
    )
    _check(
      "pages_outside_specification_untouched",
      (root / "index.html").read_text() == PAGE,
    )
    index = (root / "specification/index.html").read_text()
    _check("index_written", 'url=overview/"' in index, index)
  finally:
    shutil.rmtree(root)


def test_existing_index_kept() -> None:
  """An existing specification/index.html is not overwritten."""
  root = _site({"specification/index.html": PAGE})
  try:
    sr.process_site(root, "/")
    text = (root / "specification/index.html").read_text()
    _check("existing_index_kept", text.startswith(PAGE[:30]), text)
  finally:
    shutil.rmtree(root)


def test_missing_head_raises() -> None:
  """A page without <head> fails the build instead of being skipped."""
  root = _site({"specification/broken/index.html": "<html><body></body>"})
  try:
    sr.process_site(root, "/")
    _check("missing_head_raises", False, "no error raised")
  except RuntimeError:
    _check("missing_head_raises", True)
  finally:
    shutil.rmtree(root)


def test_base_path() -> None:
  """base_path() follows SITE_URL and always ends with a slash."""
  saved = os.environ.get("SITE_URL")
  try:
    os.environ["SITE_URL"] = "https://example.github.io/ucp"
    _check("base_path_fork", sr.base_path() == "/ucp/", sr.base_path())
    os.environ.pop("SITE_URL")
    _check("base_path_default", sr.base_path() == "/", sr.base_path())
  finally:
    if saved is not None:
      os.environ["SITE_URL"] = saved


def test_overview_url() -> None:
  """The canonical overview URL joins site_url with or without a slash."""
  for site_url, want in (
    ("https://ucp.dev/draft", "https://ucp.dev/draft/specification/overview/"),
    ("https://ucp.dev/draft/", "https://ucp.dev/draft/specification/overview/"),
    (None, "overview/"),
  ):
    got = sr.overview_url(site_url)
    _check(f"overview_url[{site_url}]", got == want, f"got {got!r}")


_NODE_RUNNER = """
const [script, href] = JSON.parse(process.argv[1]);
const u = new URL(href);
let out = null;
const location = {
  href: u.href, pathname: u.pathname, search: u.search, hash: u.hash,
  replace: (to) => { out = to; },
};
new Function("location", script)(location);
process.stdout.write(JSON.stringify(out));
"""


def _run(html: str, href: str) -> str | None:
  """Run the page's script against a simulated location; return target."""
  script = html.split("<script>", 1)[1].split("</script>", 1)[0]
  result = subprocess.run(
    ["node", "-e", _NODE_RUNNER, json.dumps([script, href])],
    capture_output=True,
    text=True,
    check=True,
  )
  target = json.loads(result.stdout)
  return None if target is None else str(target)


def test_scripts_in_node() -> None:
  """The scripts redirect only unversioned URLs, keeping query and hash."""
  if shutil.which("node") is None:
    print("  SKIP  scripts_in_node (node not on PATH)")
    return
  site = "https://ucp.dev"
  cases = [
    (
      "page_unversioned",
      sr.page_script("/"),
      f"{site}/specification/shopping/checkout/?a=1#totals",
      "/latest/specification/shopping/checkout/?a=1#totals",
    ),
    (
      "page_latest_noop",
      sr.page_script("/"),
      f"{site}/latest/specification/shopping/checkout/",
      None,
    ),
    (
      "page_dated_noop",
      sr.page_script("/"),
      f"{site}/2026-08-25/specification/shopping/checkout/",
      None,
    ),
    (
      "page_fork_base",
      sr.page_script("/ucp/"),
      "https://example.github.io/ucp/specification/overview/",
      "/ucp/latest/specification/overview/",
    ),
    (
      "stub_unversioned_one_hop",
      sr.stub_script("/", "../shopping/checkout/"),
      f"{site}/specification/checkout/?a=1#b",
      f"{site}/latest/specification/shopping/checkout/?a=1#b",
    ),
    (
      "stub_versioned_stays",
      sr.stub_script("/", "../shopping/checkout/"),
      f"{site}/2026-08-25/specification/checkout/",
      f"{site}/2026-08-25/specification/shopping/checkout/",
    ),
    (
      "stub_keeps_target_fragment",
      sr.stub_script("/", "../overview/#versioning"),
      f"{site}/specification/versioning/",
      f"{site}/latest/specification/overview/#versioning",
    ),
    (
      "index_unversioned",
      sr.index_page("/", "overview/"),
      f"{site}/specification/?a=1",
      "/latest/specification/overview/?a=1",
    ),
    (
      "index_versioned",
      sr.index_page("/", "overview/"),
      f"{site}/2026-08-25/specification/",
      "overview/",
    ),
  ]
  for name, html, href, want in cases:
    got = _run(html, href)
    _check(f"node_{name}", got == want, f"got {got!r}, want {want!r}")


def main() -> int:
  """Run all tests and report."""
  test_pages_and_stubs()
  test_existing_index_kept()
  test_missing_head_raises()
  test_base_path()
  test_overview_url()
  test_scripts_in_node()
  return _report()


if __name__ == "__main__":
  sys.exit(main())
