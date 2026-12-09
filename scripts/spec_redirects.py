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

"""Send browsers on unversioned spec URLs (/specification/...) to /latest/.

The published site serves /specification/ through a symlink to
latest/specification, so /specification/<page>/ and
/latest/specification/<page>/ return the same file. The page's relative
asset paths only resolve under a version prefix, and GitHub Pages cannot
issue HTTP redirects. This post-processor patches one built version
directory in place:

1. Every HTML page under <version_dir>/specification gets a script right
   after <head> that, only when the URL has no version prefix, replaces it
   with the same path under /latest/ (keeping the query string and
   fragment). Versioned URLs are untouched. Clients that do not run scripts
   still get the full page and its versioned canonical link.
2. Redirect pages (any page with <meta http-equiv="refresh">) get one
   version-aware script in place of their own, so a legacy unversioned URL
   reaches its /latest/ target in one hop.
3. <version_dir>/specification/index.html is written if missing, sending
   /specification/ and /<version>/specification/ to the overview page.

It only uses the standard library and does not depend on the site
generator. It is idempotent: patched files carry a versioned marker and are
skipped, so running it again changes nothing. Bumping MARKER_VERSION makes
the next run replace scripts written by an older version.

Usage: python3 scripts/spec_redirects.py <version_dir>
  <version_dir> may be a symlink such as latest; it is resolved, and the
  canonical overview URL is built from SITE_URL and the resolved name.
Exit: 0 on success, 1 on a usage error or a page that cannot be patched.
"""

import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

MARKER = "data-ucp-spec-redirect"
MARKER_VERSION = "1"
_CURRENT = f'<script {MARKER}="{MARKER_VERSION}">'
_OLD_SCRIPT = re.compile(
  rf"<script {MARKER}\b[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL
)
_HEAD = re.compile(r"<head(?:\s[^>]*)?>", re.IGNORECASE)
_META = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_REFRESH = re.compile(r"""http-equiv\s*=\s*["']?refresh\b""", re.IGNORECASE)
_CONTENT = re.compile(
  r"""(?<![\w-])content\s*=\s*(["'])(.*?)\1""", re.IGNORECASE
)
_URL = re.compile(r"""url\s*=\s*["']?([^"'\s]+)""", re.IGNORECASE)
# The redirect script of a redirect page, e.g. the location.href script that
# mkdocs-redirects writes next to its meta refresh. Other scripts are kept.
_LOCATION_SCRIPT = re.compile(
  r"<script\b[^>]*>(?:(?!</script>).)*location(?:(?!</script>).)*</script>",
  re.IGNORECASE | re.DOTALL,
)


def base_path() -> str:
  """Return the site's root path (e.g. "/" or "/ucp/") from SITE_URL."""
  path = urlparse(os.environ.get("SITE_URL", "https://ucp.dev/")).path
  return path if path.endswith("/") else path + "/"


def _js(value: str) -> str:
  """Return value as a JS string literal that is safe inside <script>."""
  return json.dumps(value).replace("<", "\\u003c")


def page_script(base: str) -> str:
  """Return the script that moves unversioned visits to /latest/."""
  prefix = _js(f"{base}specification/")
  latest = _js(f"{base}latest/")
  return (
    f"{_CURRENT}var p=location.pathname;"
    f"if(p.indexOf({prefix})===0)"
    f"location.replace({latest}+p.slice({len(base)})"
    "+location.search+location.hash)</script>"
  )


def stub_script(base: str, target: str) -> str:
  """Return a one-hop, version-aware replacement for a redirect script."""
  prefix = _js(f"{base}specification/")
  latest = _js(f"{base}latest/")
  return (
    f"{_CURRENT}var u=new URL({_js(target)},location.href);"
    "if(u.origin===location.origin){"
    f"if(u.pathname.indexOf({prefix})===0)"
    f"u.pathname={latest}+u.pathname.slice({len(base)});"
    "if(location.search)u.search=location.search;"
    "if(location.hash)u.hash=location.hash}"
    "location.replace(u.href)</script>"
  )


def index_page(base: str, canonical: str) -> str:
  """Return the page that sends a bare specification/ URL to overview/."""
  prefix = _js(f"{base}specification/")
  latest = _js(f"{base}latest/specification/")
  return (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    "<title>Redirecting...</title>"
    f'<link rel="canonical" href="{html.escape(canonical)}">'
    f"{_CURRENT}location.replace("
    f"(location.pathname.indexOf({prefix})===0"
    f'?{latest}:"")+"overview/"+location.search+location.hash)</script>'
    '<meta http-equiv="refresh" content="0; url=overview/">'
    '</head><body><a href="overview/">Specification overview</a>'
    "</body></html>"
  )


def refresh_target(text: str) -> str | None:
  """Return the url= of the page's meta refresh, or None if it has none.

  Raises:
    ValueError: When a meta refresh exists but its url= cannot be read.

  """
  for tag in _META.findall(text):
    if not _REFRESH.search(tag):
      continue
    content = _CONTENT.search(tag)
    url = _URL.search(content.group(2)) if content else None
    if url is None:
      raise ValueError(f"cannot read the url= of {tag}")
    return html.unescape(url.group(1))
  return None


def patch_page(text: str, base: str) -> str:
  """Return text with the redirect added; unchanged if already patched.

  Raises:
    ValueError: When the page has no <head> or an unreadable meta refresh.

  """
  if _CURRENT in text:
    return text
  text = _OLD_SCRIPT.sub("", text)
  target = refresh_target(text)
  if target is not None:
    text = _LOCATION_SCRIPT.sub("", text)
    script = stub_script(base, target)
  else:
    script = page_script(base)
  head = _HEAD.search(text)
  if head is None:
    raise ValueError("no <head> to add the redirect script to")
  return text[: head.end()] + script + text[head.end() :]


def process_version(
  version_dir: Path, base: str, canonical: str
) -> dict[str, int]:
  """Patch <version_dir>/specification in place; return counts.

  Raises:
    FileNotFoundError: When <version_dir>/specification does not exist.
    ValueError: When a page cannot be patched (the file path is included).

  """
  spec_dir = version_dir / "specification"
  if not spec_dir.is_dir():
    raise FileNotFoundError(f"{spec_dir} is not a directory")
  counts = {"pages": 0, "redirects": 0, "unchanged": 0}
  for html_file in sorted(spec_dir.rglob("*.html")):
    text = html_file.read_text(encoding="utf-8")
    try:
      new = patch_page(text, base)
    except ValueError as e:
      raise ValueError(f"{html_file}: {e}") from None
    if new == text:
      counts["unchanged"] += 1
      continue
    counts["redirects" if refresh_target(text) else "pages"] += 1
    html_file.write_text(new, encoding="utf-8")

  index = spec_dir / "index.html"
  if not index.exists():
    index.write_text(index_page(base, canonical), encoding="utf-8")
  return counts


def main(argv: list[str]) -> int:
  """Patch the version directory named on the command line."""
  if len(argv) != 2:
    print(__doc__.split("Usage:")[1].strip(), file=sys.stderr)
    return 1
  version_dir = Path(argv[1]).resolve()
  site_url = os.environ.get("SITE_URL", "https://ucp.dev/").rstrip("/")
  canonical = f"{site_url}/{version_dir.name}/specification/overview/"
  try:
    counts = process_version(version_dir, base_path(), canonical)
  except (FileNotFoundError, ValueError) as e:
    print(f"spec_redirects: {e}", file=sys.stderr)
    return 1
  print(
    f"spec_redirects: {version_dir.name}: {counts['pages']} pages, "
    f"{counts['redirects']} redirect pages patched, "
    f"{counts['unchanged']} already patched"
  )
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv))
