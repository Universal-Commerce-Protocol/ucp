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

"""MkDocs hook: send browsers on unversioned spec URLs to /latest/.

The published site serves /specification/ through a symlink to
latest/specification, so /specification/<page>/ and
/latest/specification/<page>/ return the same file. The page's relative
asset paths only resolve under a version prefix, and GitHub Pages cannot
issue HTTP redirects, so in spec builds (DOCS_MODE=spec) this hook:

1. Adds a script right after <head> of every page under specification/
   that, only when the URL lacks a version prefix, replaces it with the
   same path under /latest/ (keeping the query string and fragment).
   Versioned URLs are untouched. Clients that do not run scripts still get
   the full page and its versioned canonical link.
2. Rewrites the mkdocs-redirects stubs under specification/ so a legacy
   unversioned URL reaches its /latest/ target in one hop, instead of
   racing two redirect scripts.
3. Writes specification/index.html, which sends /specification/ and
   /<version>/specification/ to the overview page.

It runs after the other on_post_build handlers (event_priority -100), so
the mkdocs-redirects stubs already exist.
"""

import json
import logging
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from mkdocs.plugins import event_priority

log = logging.getLogger("mkdocs.hooks.spec_redirects")

_HEAD = re.compile(r"<head(?:\s[^>]*)?>", re.IGNORECASE)
# The redirect script mkdocs-redirects writes into each stub page.
_STUB = re.compile(
  r"<script>var anchor=window\.location\.hash\.substr\(1\);"
  r'location\.href="([^"]*)"\+\(anchor\?"#"\+anchor:""\)</script>'
)


def base_path() -> str:
  """Return the site's root path (e.g. "/" or "/ucp/") from SITE_URL."""
  path = urlparse(os.environ.get("SITE_URL", "https://ucp.dev/")).path
  return path if path.endswith("/") else path + "/"


def page_script(base: str) -> str:
  """Return the script that moves unversioned visits to /latest/."""
  prefix = json.dumps(f"{base}specification/")
  latest = json.dumps(f"{base}latest/")
  return (
    f"<script>var p=location.pathname;if(p.indexOf({prefix})===0)"
    f"location.replace({latest}+p.slice({len(base)})"
    "+location.search+location.hash)</script>"
  )


def stub_script(base: str, target: str) -> str:
  """Return a one-hop replacement for a mkdocs-redirects stub script."""
  prefix = json.dumps(f"{base}specification/")
  latest = json.dumps(f"{base}latest/")
  return (
    f"<script>var u=new URL({json.dumps(target)},location.href);"
    f"if(u.pathname.indexOf({prefix})===0)"
    f"u.pathname={latest}+u.pathname.slice({len(base)});"
    "if(location.search)u.search=location.search;"
    "if(location.hash)u.hash=location.hash;"
    "location.replace(u.href)</script>"
  )


def index_page(base: str, canonical: str) -> str:
  """Return the page that sends a bare specification/ URL to overview/."""
  prefix = json.dumps(f"{base}specification/")
  latest = json.dumps(f"{base}latest/specification/")
  return (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    "<title>Redirecting...</title>"
    f'<link rel="canonical" href="{canonical}">'
    f"<script>location.replace((location.pathname.indexOf({prefix})===0"
    f'?{latest}:"")+"overview/"+location.search+location.hash)</script>'
    '<meta http-equiv="refresh" content="0; url=overview/">'
    '</head><body><a href="overview/">Specification overview</a>'
    "</body></html>"
  )


def overview_url(site_url: str | None) -> str:
  """Return the canonical overview URL for a build's site_url.

  mike sets site_url to the version's URL without a trailing slash (e.g.
  https://ucp.dev/draft), so the slash is added before joining.
  """
  if not site_url:
    return "overview/"
  return f"{site_url.rstrip('/')}/specification/overview/"


def process_site(
  site_dir: Path, base: str, canonical: str = "overview/"
) -> tuple[int, int]:
  """Add the redirects under site_dir/specification.

  Returns (pages given the script, redirect stubs rewritten).

  Raises:
    RuntimeError: When a page has no <head> to put the script in.

  """
  spec_dir = site_dir / "specification"
  pages = stubs = 0
  for html_file in sorted(spec_dir.rglob("*.html")):
    text = html_file.read_text(encoding="utf-8")
    stub = _STUB.search(text)
    if stub:
      script = stub_script(base, stub.group(1))
      text = text[: stub.start()] + script + text[stub.end() :]
      stubs += 1
    else:
      head = _HEAD.search(text)
      if head is None:
        raise RuntimeError(f"spec_redirects: no <head> in {html_file}")
      text = text[: head.end()] + page_script(base) + text[head.end() :]
      pages += 1
    html_file.write_text(text, encoding="utf-8")

  index = spec_dir / "index.html"
  if spec_dir.is_dir() and not index.exists():
    index.write_text(index_page(base, canonical), encoding="utf-8")
  return pages, stubs


@event_priority(-100)
def on_post_build(config, **kwargs):
  """Add the unversioned-URL redirects to a spec build."""
  if os.environ.get("DOCS_MODE", "root") != "spec":
    return
  canonical = overview_url(config.get("site_url"))
  pages, stubs = process_site(Path(config["site_dir"]), base_path(), canonical)
  log.info(f"spec_redirects: {pages} pages, {stubs} redirect stubs")
