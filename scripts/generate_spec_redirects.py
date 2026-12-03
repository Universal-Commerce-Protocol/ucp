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

"""Generate redirect pages from unversioned spec URLs to the latest version.

The published site keeps every specification version under its own prefix
(/draft/, /latest/, /YYYY-MM-DD/). Unversioned URLs such as
/specification/shopping/checkout/ have no content of their own; this script
writes one small HTML page per specification page that sends the browser to
the same path under /latest/, keeping the query string and #fragment.

GitHub Pages cannot issue server-side redirects, so the redirect is done in
the page (script first, <meta http-equiv="refresh"> as the no-JS fallback).
Redirect targets are relative, so the output works on forks and in a local
preview served from any base path.

Usage:
  python3 scripts/generate_spec_redirects.py <site_root>
  python3 scripts/generate_spec_redirects.py <site_root> \
      --site-url https://ucp.dev/

Exit: 0 on success, 1 if the source tree is missing or has no pages.

No external dependencies.
"""

import argparse
import html
import json
import os
import posixpath
import shutil
import sys
from pathlib import Path

DEFAULT_SOURCE = "latest/specification"
DEFAULT_DEST = "specification"
# Page a bare /specification/ lands on when the source has no index page.
DEFAULT_LANDING = "overview/index.html"

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Redirecting...</title>
{canonical}    <script>
      location.replace({js_url} + location.search + location.hash)
    </script>
    <meta http-equiv="refresh" content="0; url={attr_url}">
</head>
<body>
Redirecting to the <a href="{attr_url}">latest version of this page</a>.
</body>
</html>
"""


def _page_url(page: str) -> str:
  """Return the URL path for a built page (index.html collapses to its dir)."""
  if posixpath.basename(page) == "index.html":
    return posixpath.dirname(page) + "/"
  return page


def _render(stub: str, target: str, site_url: str | None) -> str:
  """Render the redirect page stored at `stub` that points at `target`.

  Both arguments are POSIX paths relative to the site root.
  """
  target_url = _page_url(target)
  rel_url = posixpath.relpath(
    target_url.rstrip("/"), posixpath.dirname(stub) or "."
  )
  if target_url.endswith("/"):
    rel_url += "/"
  canonical = ""
  if site_url:
    absolute = site_url.rstrip("/") + "/" + target_url
    canonical = f'    <link rel="canonical" href="{html.escape(absolute)}">\n'
  return _TEMPLATE.format(
    canonical=canonical,
    # "</" must not appear inside an inline script.
    js_url=json.dumps(rel_url).replace("</", "<\\/"),
    attr_url=html.escape(rel_url),
  )


def generate(
  site_root: Path,
  source: str = DEFAULT_SOURCE,
  dest: str = DEFAULT_DEST,
  site_url: str | None = None,
) -> int:
  """Replace <site_root>/<dest> with redirect pages into <site_root>/<source>.

  Returns the number of redirect pages written.
  """
  source_dir = site_root / source
  dest_dir = site_root / dest
  if not source_dir.is_dir():
    raise FileNotFoundError(f"{source_dir} is not a directory")

  # Collect before touching dest: dest may currently be a symlink to source.
  pages = []
  for dirpath, _, filenames in os.walk(source_dir):
    for name in filenames:
      if name.endswith(".html"):
        pages.append((Path(dirpath) / name).relative_to(source_dir).as_posix())
  if not pages:
    raise FileNotFoundError(f"no .html pages under {source_dir}")

  if dest_dir.is_symlink() or dest_dir.is_file():
    dest_dir.unlink()
  elif dest_dir.exists():
    shutil.rmtree(dest_dir)

  stubs = {page: f"{source}/{page}" for page in pages}
  if "index.html" not in stubs and DEFAULT_LANDING in stubs:
    stubs["index.html"] = f"{source}/{DEFAULT_LANDING}"

  for page, target in sorted(stubs.items()):
    out = dest_dir / page
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
      _render(f"{dest}/{page}", target, site_url), encoding="utf-8"
    )
  return len(stubs)


def main() -> int:
  """Parse arguments and generate the redirect pages."""
  parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
  parser.add_argument("site_root", type=Path, help="Root of the built site.")
  parser.add_argument(
    "--source",
    default=DEFAULT_SOURCE,
    help=f"Tree to redirect into (default: {DEFAULT_SOURCE}).",
  )
  parser.add_argument(
    "--dest",
    default=DEFAULT_DEST,
    help=f"Tree to fill with redirect pages (default: {DEFAULT_DEST}).",
  )
  parser.add_argument(
    "--site-url",
    default=os.environ.get("SITE_URL"),
    help="Public site URL for canonical links (default: $SITE_URL).",
  )
  args = parser.parse_args()
  try:
    count = generate(args.site_root, args.source, args.dest, args.site_url)
  except FileNotFoundError as e:
    print(f"Error: {e}", file=sys.stderr)
    return 1
  print(f"Wrote {count} redirect pages: /{args.dest}/ -> /{args.source}/")
  return 0


if __name__ == "__main__":
  sys.exit(main())
