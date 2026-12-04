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

GitHub Pages has no server-side redirects. <site_root>/specification becomes
a copy of latest/specification whose HTML pages start with a script that moves
the browser to the same path under /latest/, keeping the query string and
#fragment. Clients that do not run scripts (agents, curl) still get the full
page, and each page keeps the canonical link of the version it was built from.

Usage: python3 scripts/generate_spec_redirects.py <site_root>
"""

import shutil
import sys
from pathlib import Path

REDIRECT = (
  '<script>location.replace("{url}" + location.search + location.hash)</script>'
)
# Bare /specification/ has no page of its own: point it at the overview.
LANDING = """<!doctype html>
<meta charset="utf-8">
<title>Redirecting...</title>
<link rel="canonical" href="{url}">
{redirect}
<meta http-equiv="refresh" content="0; url={url}">
<a href="{url}">Latest version of the specification</a>
"""


def generate(site_root: Path) -> int:
  """Rebuild <site_root>/specification; return the number of HTML pages."""
  source = site_root / "latest/specification"
  dest = site_root / "specification"
  if not source.is_dir():
    raise FileNotFoundError(f"{source} is not a directory")
  if dest.is_symlink():
    dest.unlink()
  else:
    shutil.rmtree(dest, ignore_errors=True)
  shutil.copytree(source, dest)

  pages = sorted(dest.rglob("*.html"))
  for page in pages:
    rel = page.relative_to(dest).as_posix()
    # Relative, so it also works on forks and previews with a base path.
    up = "../" * (rel.count("/") + 1)
    url = f"{up}latest/specification/{rel.removesuffix('index.html')}"
    html = page.read_text(encoding="utf-8")
    html = html.replace("<head>", "<head>" + REDIRECT.format(url=url), 1)
    page.write_text(html, encoding="utf-8")

  landing = dest / "index.html"
  if not landing.exists() and (dest / "overview/index.html").exists():
    url = "../latest/specification/overview/"
    landing.write_text(
      LANDING.format(url=url, redirect=REDIRECT.format(url=url)),
      encoding="utf-8",
    )
  return len(pages)


if __name__ == "__main__":
  print(f"Added the /latest/ redirect to {generate(Path(sys.argv[1]))} pages")
