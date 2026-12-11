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

"""Tests for scripts/spec_redirects.py (unversioned spec URL redirects).

Standard library only. The string checks pin where the scripts go, how
meta-refresh redirect pages are rewritten, idempotency, and failures. The
scripts themselves are run against simulated browser locations with node;
node is required when CI is set, so CI cannot silently lose that coverage.

Run: python3 scripts/test_spec_redirects.py
Exit: 0 on all pass, 1 on any failure.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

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


def _tree(files: dict[str, str]) -> Path:
  """Write files under a temporary directory and return it."""
  root = Path(tempfile.mkdtemp())
  for rel, text in files.items():
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
  return root


PAGE = '<!doctype html><html><head lang="en"><title>T</title></head></html>'
# A redirect page copied from the published site (written by
# mkdocs-redirects): a location script plus a meta refresh.
_STUB_SCRIPT = (
  "<script>var anchor=window.location.hash.substr(1);"
  'location.href="../shopping/checkout/"+(anchor?"#"+anchor:"")</script>'
)
STUB = f"""
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Redirecting...</title>
    <link rel="canonical" href="../shopping/checkout/">
    {_STUB_SCRIPT}
    <meta http-equiv="refresh" content="0; url=../shopping/checkout/">
</head>
<body>
Redirecting to <a href="../shopping/checkout/">new destination</a>.
</body>
</html>
"""
CANONICAL = "https://ucp.dev/2026-08-25/specification/overview/"


def test_pages_and_redirect_pages() -> None:
  """Pages get the script; redirect pages get one replacement script."""
  root = _tree(
    {
      "v/specification/shopping/checkout/index.html": PAGE,
      "v/specification/checkout/index.html": STUB,
      "v/index.html": PAGE,
    }
  )
  try:
    counts = sr.process_version(root / "v", "/", CANONICAL)
    _check(
      "counts",
      counts == {"pages": 1, "redirects": 1, "unchanged": 0},
      str(counts),
    )
    page = (root / "v/specification/shopping/checkout/index.html").read_text()
    _check(
      "page_script_after_head",
      page.startswith('<!doctype html><html><head lang="en">')
      and page.count(sr.page_script("/")) == 1,
      page,
    )
    stub = (root / "v/specification/checkout/index.html").read_text()
    _check(
      "redirect_page_single_script",
      "location.href=" not in stub and stub.count("location.replace") == 1,
      stub,
    )
    _check(
      "redirect_page_meta_refresh_kept",
      'content="0; url=../shopping/checkout/"' in stub,
      stub,
    )
    _check(
      "outside_specification_untouched",
      (root / "v/index.html").read_text() == PAGE,
    )
    index = (root / "v/specification/index.html").read_text()
    _check(
      "index_written_with_canonical",
      f'href="{CANONICAL}"' in index and 'url=overview/"' in index,
      index,
    )
  finally:
    shutil.rmtree(root)


def test_idempotent() -> None:
  """A second run changes no file and reports everything as unchanged."""
  root = _tree(
    {
      "v/specification/a/index.html": PAGE,
      "v/specification/b/index.html": STUB,
    }
  )
  try:
    sr.process_version(root / "v", "/", CANONICAL)
    before = {p: p.read_bytes() for p in sorted((root / "v").rglob("*.html"))}
    counts = sr.process_version(root / "v", "/", CANONICAL)
    after = {p: p.read_bytes() for p in sorted((root / "v").rglob("*.html"))}
    _check("idempotent_files_unchanged", before == after)
    _check(
      "idempotent_counts",
      counts == {"pages": 0, "redirects": 0, "unchanged": 3},
      str(counts),
    )
  finally:
    shutil.rmtree(root)


def test_meta_refresh_variants() -> None:
  """Meta refresh is found whatever the attribute order or quoting."""
  for name, tag, want in (
    ("double", '<meta http-equiv="refresh" content="0; url=../x/">', "../x/"),
    ("single", "<meta http-equiv='refresh' content='0;URL=../y/'>", "../y/"),
    ("reorder", '<meta content="0; url=/z/" http-equiv="Refresh">', "/z/"),
    (
      "entity",
      '<meta http-equiv="refresh" content="0; url=/a?b=1&amp;c=2">',
      "/a?b=1&c=2",
    ),
    (
      "data_content_ignored",
      '<meta http-equiv="refresh" data-content="x" content="0; url=/d/">',
      "/d/",
    ),
    ("none", '<meta charset="utf-8">', None),
  ):
    got = sr.refresh_target(f"<head>{tag}</head>")
    _check(f"refresh_target_{name}", got == want, f"got {got!r}")


def test_failures() -> None:
  """Pages that cannot be patched fail loudly instead of being skipped."""
  for name, text in (
    ("missing_head", "<html><body></body></html>"),
    (
      "malformed_meta_refresh",
      '<head><meta http-equiv="refresh" content="0"></head>',
    ),
  ):
    root = _tree({f"v/specification/{name}/index.html": text})
    try:
      sr.process_version(root / "v", "/", CANONICAL)
      _check(f"fails_{name}", False, "no error raised")
    except ValueError as e:
      _check(f"fails_{name}", name in str(e), str(e))
    finally:
      shutil.rmtree(root)
  root = _tree({"v/other/index.html": PAGE})
  try:
    sr.process_version(root / "v", "/", CANONICAL)
    _check("fails_no_specification_dir", False, "no error raised")
  except FileNotFoundError:
    _check("fails_no_specification_dir", True)
  finally:
    shutil.rmtree(root)


def test_redirect_page_keeps_other_scripts() -> None:
  """Only the redirect script of a redirect page is replaced."""
  text = STUB.replace(
    "</head>", "<script>window.dataLayer=[]</script>\n</head>"
  )
  patched = sr.patch_page(text, "/")
  _check(
    "other_script_kept",
    "window.dataLayer=[]" in patched and "location.href=" not in patched,
    patched,
  )


def test_old_marker_replaced() -> None:
  """A script from an older marker version is replaced, not kept."""
  old = PAGE.replace(
    '<head lang="en">',
    '<head lang="en"><script data-ucp-spec-redirect="0">old()</script>',
  )
  patched = sr.patch_page(old, "/")
  _check(
    "old_marker_replaced",
    "old()" not in patched and patched.count(sr.MARKER) == 1,
    patched,
  )


def test_script_escaping() -> None:
  """Values inside the scripts cannot close or comment out the script."""
  script = sr.stub_script("/", "../x/<!--</script>")
  body = script.split(">", 1)[1].rsplit("</script>", 1)[0]
  _check("script_escapes_lt", "<" not in body, script)


def test_existing_index_kept() -> None:
  """An existing specification/index.html is not overwritten."""
  root = _tree({"v/specification/index.html": PAGE})
  try:
    sr.process_version(root / "v", "/", CANONICAL)
    text = (root / "v/specification/index.html").read_text()
    _check("existing_index_kept", sr.MARKER in text, text)
    _check("existing_index_patched_once", text.count(sr.MARKER) == 1, text)
  finally:
    shutil.rmtree(root)


def test_cli_resolves_symlink() -> None:
  """main() resolves latest and uses the real version in the canonical."""
  root = _tree({"2026-08-25/specification/a/index.html": PAGE})
  (root / "latest").symlink_to("2026-08-25")
  saved = os.environ.get("SITE_URL")
  try:
    os.environ["SITE_URL"] = "https://ucp.dev/"
    code = sr.main(["spec_redirects.py", str(root / "latest")])
    index = (root / "2026-08-25/specification/index.html").read_text()
    _check("cli_exit_zero", code == 0, str(code))
    _check("cli_canonical_uses_resolved_name", CANONICAL in index, index)
    _check("cli_usage_error", sr.main(["spec_redirects.py"]) == 1)
  finally:
    if saved is None:
      os.environ.pop("SITE_URL", None)
    else:
      os.environ["SITE_URL"] = saved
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


_NODE_RUNNER = """
const [script, href] = JSON.parse(process.argv[1]);
const u = new URL(href);
let out = null;
const location = {
  href: u.href, origin: u.origin, pathname: u.pathname,
  search: u.search, hash: u.hash,
  replace: (to) => { out = to; },
};
new Function("location", script)(location);
process.stdout.write(JSON.stringify(out));
"""


def _run(html: str, href: str) -> str | None:
  """Run the page's script against a simulated location; return target."""
  script = re.search(r"<script\b[^>]*>(.*?)</script>", html, re.S).group(1)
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
    if os.environ.get("CI"):
      _check("node_available_in_ci", False, "node is required when CI is set")
    else:
      print("  SKIP  scripts_in_node (node not on PATH)")
    return
  site = "https://ucp.dev"
  stub = sr.stub_script("/", "../shopping/checkout/")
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
      "redirect_unversioned_one_hop",
      stub,
      f"{site}/specification/checkout/?a=1#b",
      f"{site}/latest/specification/shopping/checkout/?a=1#b",
    ),
    (
      "redirect_versioned_stays",
      stub,
      f"{site}/2026-08-25/specification/checkout/",
      f"{site}/2026-08-25/specification/shopping/checkout/",
    ),
    (
      "redirect_fork_base",
      sr.stub_script("/ucp/", "../shopping/checkout/"),
      "https://example.github.io/ucp/specification/checkout/",
      "https://example.github.io/ucp/latest/specification/shopping/checkout/",
    ),
    (
      "redirect_keeps_target_fragment",
      sr.stub_script("/", "../overview/#versioning"),
      f"{site}/specification/versioning/",
      f"{site}/latest/specification/overview/#versioning",
    ),
    (
      "redirect_external_target_untouched",
      sr.stub_script("/", "https://example.com/specification/x/"),
      f"{site}/specification/old/",
      "https://example.com/specification/x/",
    ),
    (
      "redirect_external_keeps_its_query",
      sr.stub_script("/", "https://example.com/x/?q=1"),
      f"{site}/specification/old/?a=1#b",
      "https://example.com/x/?q=1",
    ),
    (
      "index_unversioned",
      sr.index_page("/", CANONICAL),
      f"{site}/specification/?a=1",
      "/latest/specification/overview/?a=1",
    ),
    (
      "index_versioned",
      sr.index_page("/", CANONICAL),
      f"{site}/2026-08-25/specification/",
      "overview/",
    ),
  ]
  for name, html, href, want in cases:
    got = _run(html, href)
    _check(f"node_{name}", got == want, f"got {got!r}, want {want!r}")


def main() -> int:
  """Run all tests and report."""
  test_pages_and_redirect_pages()
  test_idempotent()
  test_meta_refresh_variants()
  test_failures()
  test_redirect_page_keeps_other_scripts()
  test_old_marker_replaced()
  test_script_escaping()
  test_existing_index_kept()
  test_cli_resolves_symlink()
  test_base_path()
  test_scripts_in_node()
  return _report()


if __name__ == "__main__":
  sys.exit(main())
