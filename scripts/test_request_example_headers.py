"""Check that documented request examples carry the `UCP-Agent` header.

`ucp_agent` is `required: true` on every REST operation in the service
sources, each capability page renders that flag as a `UCP-Agent | Yes` row
through the `header_fields` macro, and the in-tree reference Business builds
its required-header list from the same flag. A request example that omits the
header shows an implementer a request the specification refuses.

Nothing else in CI reads example headers. `validate_examples.py` extracts the
JSON body after the first blank line and discards everything above it, so an
example missing a required header validates cleanly.

Scope comes from `validate_examples.extract_blocks`, so this check and the
example validator read the tree through the same parser and cannot come to
disagree about what an annotated example is. An example is governed when:

* its annotation says `direction=request`
* it is not `skip` marked, which is the opt-out the validator already defines
* it shows at least one header, so a block illustrating a payload alone is
  not asked to carry one
"""

from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from validate_examples import (  # noqa: E402
  HTTP_METHOD_RE,
  extract_blocks,
)

SPEC = ROOT / "docs" / "specification"
STATUS_LINE_RE = re.compile(r"^HTTP/")
HEADER_LINE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*:\s*\S")
UCP_AGENT_RE = re.compile(r'^UCP-Agent:\s*profile="https://\S+"\s*$')


def sends_ucp_agent(headers):
  """Report whether a header list carries a conformant `UCP-Agent`.

  One predicate, used by the tree-wide check and by the fixture test that
  pins its shape, so loosening it cannot pass the second while breaking the
  first.
  """
  return any(UCP_AGENT_RE.match(header) for header in headers)


def header_lines(content):
  """Return the header lines of a block, or None if it is not a request.

  Headers are the lines between the request line and the blank line that
  ends the header section, which is where `validate_examples.py` stops
  reading headers and starts reading the body.
  """
  body = content.splitlines()
  first = next((line for line in body if line.strip()), "")
  if not HTTP_METHOD_RE.match(first) or STATUS_LINE_RE.match(first):
    return None
  headers = []
  for line in body[body.index(first) + 1 :]:
    if not line.strip():
      break
    if HEADER_LINE_RE.match(line.strip()):
      headers.append(line.strip())
  return headers


def governed_examples(root=SPEC):
  """Return (file, line, headers) for each governed request example."""
  found = []
  for page in sorted(Path(root).rglob("*.md")):
    for block in extract_blocks(page):
      annotation = block.get("annotation")
      if not isinstance(annotation, dict):
        continue
      # Belt and braces. `parse_annotation` currently returns a skip
      # annotation as `{"skip": True, "reason": ...}` with no direction, so
      # the next clause already excludes it; this one keeps that true if a
      # skip annotation ever carries one.
      if annotation.get("skip"):
        continue
      if annotation.get("direction") != "request":
        continue
      headers = header_lines(block["content"])
      if headers:
        found.append((block["file"], block["line"], headers))
  return found


def offenders(root=SPEC):
  """Return the governed examples that omit a conformant `UCP-Agent`.

  One function, called by the tree-wide test and by the fixture test that
  pins it, so neither can be loosened while the other stays green.
  """
  return [
    f"{file}:{line} sends {', '.join(h.split(':')[0] for h in headers)}"
    for file, line, headers in governed_examples(root)
    if not sends_ucp_agent(headers)
  ]


class ScopeRules(unittest.TestCase):
  """Fixture tests pinning each scope rule and the header value shape.

  Without these, deleting any one rule leaves the tree-wide check green,
  because the tree happens to contain no example that the deleted rule was
  the only thing excluding.
  """

  def _page(self, body):
    """Write one markdown page to a temp dir and return its governed set."""
    directory = Path(tempfile.mkdtemp())
    (directory / "page.md").write_text(body, encoding="utf-8")
    return governed_examples(directory)

  REQUEST = (
    "<!-- ucp:example schema=shopping/checkout op=complete"
    " direction=request -->\n"
    "```json\n"
    "POST /checkout-sessions/x/complete\n"
    "Content-Type: application/json\n"
    "\n"
    '{"a": 1}\n'
    "```\n"
  )

  def test_an_annotated_request_with_headers_is_governed(self):
    """The control: the shape every other case is a variation of.

    Asserts the exact header list rather than a count, so a reader that
    picked up extra lines here would change this result. The blank-line
    boundary itself is pinned by the next test, whose body is header
    shaped; this body is not, so it would not notice.
    """
    governed = self._page(self.REQUEST)
    self.assertEqual(len(governed), 1)
    self.assertEqual(governed[0][2], ["Content-Type: application/json"])

  def test_the_header_section_stops_at_the_blank_line(self):
    """A header-shaped line in the body is body, not a header.

    `validate_examples.py` reads the body from the first blank line, so a
    request example may legitimately carry one below it.
    """
    # A header-shaped line below the blank line. The fixture is read by this
    # check, not by the validator, so it need not be valid JSON; the point is
    # that everything past the blank line is body.
    page = self.REQUEST.replace(
      '{"a": 1}', 'UCP-Agent: profile="https://platform.example/profile"'
    )
    governed = self._page(page)
    self.assertEqual(len(governed), 1)
    self.assertEqual(governed[0][2], ["Content-Type: application/json"])
    self.assertFalse(sends_ucp_agent(governed[0][2]))

  def test_a_response_example_is_not_governed(self):
    """`direction=response` is the default and must not be picked up."""
    page = self.REQUEST.replace("direction=request", "direction=response")
    self.assertEqual(self._page(page), [])

  def test_a_skip_marked_example_is_not_governed(self):
    """A skip annotation excludes the block from this check too."""
    page = (
      '<!-- ucp:example skip reason="a worked template" -->\n'
      + self.REQUEST.split("-->\n", 1)[1]
    )
    self.assertEqual(self._page(page), [])

  def test_an_attribute_value_containing_skip_is_still_governed(self):
    """A `skip` substring elsewhere must not disable the check.

    The validator matches the skip keyword rather than searching for it,
    and a looser test here would let an attribute value silently switch
    this check off for that example.
    """
    page = self.REQUEST.replace(
      "op=complete", "op=complete def=skip_reason_example"
    )
    self.assertEqual(len(self._page(page)), 1)

  def test_a_payload_only_block_is_not_governed(self):
    """A request line with no headers illustrates a payload."""
    page = self.REQUEST.replace("Content-Type: application/json\n", "")
    self.assertEqual(self._page(page), [])

  def test_a_request_line_without_an_http_version_is_governed(self):
    """Nine governed examples in the tree are written without one."""
    page = self.REQUEST.replace(
      "POST /checkout-sessions/x/complete",
      "POST /checkout-sessions/x/complete HTTP/1.1",
    )
    self.assertEqual(len(self._page(page)), 1)
    self.assertEqual(len(self._page(self.REQUEST)), 1)

  def test_a_response_block_is_not_governed(self):
    """A status line is not a request line, even when annotated."""
    page = self.REQUEST.replace(
      "POST /checkout-sessions/x/complete", "HTTP/1.1 200 OK"
    )
    self.assertEqual(self._page(page), [])

  def test_an_unannotated_block_is_not_governed(self):
    """Scope is the annotation, not the fence."""
    page = self.REQUEST.split("-->\n", 1)[1]
    self.assertEqual(self._page(page), [])

  def test_a_malformed_value_is_reported_as_an_offender(self):
    """The reporting path, not just the predicate, must notice a bad value.

    Without this, the filter that builds the offender list could be
    loosened, or disabled outright, with the suite still green.
    """
    page = self.REQUEST.replace(
      "Content-Type: application/json",
      "Content-Type: application/json\nUCP-Agent: nonsense",
    )
    directory = Path(tempfile.mkdtemp())
    (directory / "page.md").write_text(page, encoding="utf-8")
    found = offenders(directory)
    self.assertEqual(len(found), 1, found)

  def test_a_lookalike_header_name_does_not_count(self):
    """`X-UCP-Agent` is a different header and must not satisfy the rule."""
    page = self.REQUEST.replace(
      "Content-Type: application/json",
      "Content-Type: application/json\nX-UCP-Agent:"
      ' profile="https://platform.example/profile"',
    )
    governed = self._page(page)
    self.assertEqual(len(governed), 1)
    self.assertFalse(sends_ucp_agent(governed[0][2]))

  def test_a_body_line_is_not_read_as_a_header(self):
    """Only lines shaped like a header count, so a bare word does not.

    Without this, treating every non-blank line above the body as a header
    would pass, and a block whose first lines are prose would be read as
    carrying headers.
    """
    page = self.REQUEST.replace(
      "Content-Type: application/json", "Content-Type: application/json\nprose"
    )
    governed = self._page(page)
    self.assertEqual(len(governed), 1)
    self.assertEqual(governed[0][2], ["Content-Type: application/json"])

  def test_the_header_value_must_be_a_profile_url(self):
    """The macro documents `profile="https://..."`, so check the shape."""
    for value, acceptable in (
      ('profile="https://platform.example/profile"', True),
      ('profile="http://platform.example/profile"', False),
      ("profile=https://platform.example/profile", False),
      ('profile="https://platform.example/profile', False),
      ('profile="https://platform.example/profile" extra', False),
      ('"https://platform.example/profile"', False),
      ('agent="https://platform.example/profile"', False),
      ('profile="https://"', False),
      ("garbage", False),
    ):
      with self.subTest(value=value):
        page = self.REQUEST.replace(
          "Content-Type: application/json",
          f"Content-Type: application/json\nUCP-Agent: {value}",
        )
        governed = self._page(page)
        self.assertEqual(len(governed), 1)
        self.assertEqual(sends_ucp_agent(governed[0][2]), acceptable)


class RequestExampleHeaders(unittest.TestCase):
  """Every documented request example sends the header the spec requires."""

  def test_every_request_example_sends_ucp_agent(self):
    """A documented request must not be one the specification refuses."""
    found = offenders()
    self.assertEqual(
      found,
      [],
      "these request examples show headers but omit a conformant"
      " `UCP-Agent`, which every REST operation marks required:\n  "
      + "\n  ".join(found),
    )

  def test_the_scope_is_not_empty(self):
    """Discovery must not pass by finding nothing.

    If the annotation contract or the fence shape changes, this check would
    otherwise go green by examining no examples at all.
    """
    self.assertGreaterEqual(
      len(governed_examples()),
      25,
      "almost no annotated request examples were found, so this check is"
      " examining far less than the tree holds",
    )


if __name__ == "__main__":
  unittest.main()
