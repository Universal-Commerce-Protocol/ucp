#!/usr/bin/env python3
"""Check that REST examples only show statuses their operation declares.

Run: uv run python scripts/test_example_status_codes.py

A REST example shows a request in one tab and the response in a sibling tab
of the same tab group. The response status must be one that the REST service
definition declares for the requested operation. Success and redirect
statuses are always checked. Error statuses are checked only for operations
that declare an error response in the same class (4xx or 5xx).

Requests that match no operation (MCP, webhooks, OAuth, well-known
resources) are skipped. So are responses outside a tab group, because a
standalone response does not say which request it answers.
"""

import json
import re
import unittest
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SPECIFICATION = DOCS / "specification"
SOURCE = ROOT / "source"

METHODS = ("get", "put", "post", "delete", "patch")
FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})")
TAB_RE = re.compile(r'^(\s*)===[!+]? "')
REQUEST_RE = re.compile(
  r"^(GET|PUT|POST|DELETE|PATCH)\s+(\S+)(?:\s+HTTP/[\d.]+)?\s*$"
)
STATUS_RE = re.compile(r"^HTTP/[\d.]+\s+(\d{3})\b")


@dataclass(frozen=True)
class Operation:
  """One REST operation and the response statuses it declares."""

  service: str
  vertical: str | None
  method: str
  template: str
  operation_id: str
  statuses: frozenset[str]

  @property
  def literal_segments(self) -> int:
    """Count the path segments that are not template expressions."""
    return sum(
      1 for part in self.template.split("/") if part and "{" not in part
    )

  def matches(self, method: str, path: str) -> bool:
    """Whether a request with this method and path selects the operation."""
    if method.lower() != self.method:
      return False
    pattern = re.sub(
      r"\\\{[^}]*\\\}", "[^/]+", re.escape(self.template.rstrip("/"))
    )
    return re.fullmatch(pattern or "", path.rstrip("/")) is not None

  def declares(self, status: str) -> bool:
    """Whether the status is declared, directly or through a range."""
    return bool({status, f"{status[0]}XX", "default"} & self.statuses)

  def checks(self, status: str) -> bool:
    """Whether examples of this operation are held to the status."""
    if status[0] in "23":
      return True
    return any(code[0] == status[0] for code in self.statuses)


@dataclass(frozen=True)
class Example:
  """The request or status line that opens a fenced block."""

  line: int
  groups: tuple[int, ...]
  method: str | None = None
  path: str | None = None
  status: str | None = None


def operations_from(
  document: dict, service: str, vertical: str | None
) -> list[Operation]:
  """Read the operations of one OpenAPI document."""
  operations = []
  for template, item in document.get("paths", {}).items():
    for method in METHODS:
      if method in item:
        operation = item[method]
        operations.append(
          Operation(
            service=service,
            vertical=vertical,
            method=method,
            template=template,
            operation_id=operation.get("operationId", ""),
            statuses=frozenset(operation.get("responses", {})),
          )
        )
  return operations


def load_operations(source: Path = SOURCE) -> list[Operation]:
  """Read every REST operation defined under `source/`."""
  operations = []
  for path in sorted(source.rglob("*.json")):
    document = json.loads(path.read_text(encoding="utf-8"))
    if "openapi" not in document:
      continue
    relative = path.relative_to(source)
    vertical = relative.parts[1] if relative.parts[0] == "services" else None
    operations += operations_from(document, relative.as_posix(), vertical)
  return operations


def request_path(target: str) -> str:
  """Reduce a request target to its path: no scheme, host or query."""
  if "://" in target:
    return urlsplit(target).path or "/"
  return re.split(r"[?#]", target, maxsplit=1)[0]


def http_examples(text: str) -> list[Example]:
  """Find fenced blocks that open with a request line or a status line.

  Each block records the MkDocs tab groups that enclose it. A tab group is a
  run of `=== "..."` markers at one indent. It ends at the first non-blank
  line outside a fence that is indented no deeper than its markers and is
  not another marker at that indent.
  """
  examples = []
  groups: list[tuple[int, int]] = []  # (marker indent, group id)
  next_group = 0
  fence = None  # (closing marker, line of the first content line or None)
  for number, line in enumerate(text.splitlines(), start=1):
    stripped = line.strip()
    if fence is not None:
      marker, seen_first = fence
      if stripped.startswith(marker) and not stripped.strip(marker[0]):
        fence = None
        continue
      if seen_first or not stripped:
        continue
      fence = (marker, True)
      ids = tuple(group for _, group in groups)
      if request := REQUEST_RE.match(stripped):
        examples.append(
          Example(
            number,
            ids,
            method=request.group(1),
            path=request_path(request.group(2)),
          )
        )
      elif status := STATUS_RE.match(stripped):
        examples.append(Example(number, ids, status=status.group(1)))
      continue
    if not stripped:
      continue
    indent = len(line) - len(line.lstrip())
    tab = TAB_RE.match(line)
    while groups and (
      indent < groups[-1][0] or (indent == groups[-1][0] and not tab)
    ):
      groups.pop()
    if tab and not (groups and groups[-1][0] == indent):
      groups.append((indent, next_group))
      next_group += 1
    if opening := FENCE_RE.match(line):
      fence = (opening.group(2), False)
  return examples


def documented_responses(examples: list[Example]):
  """Pair each status line with the request in its tab group.

  A response pairs with the latest request in its innermost enclosing tab
  group that has one, so a response in a nested tab still finds the request
  in an outer tab.
  """
  latest: dict[int, Example] = {}
  for example in examples:
    if example.method:
      if example.groups:
        latest[example.groups[-1]] = example
      continue
    for group in reversed(example.groups):
      if group in latest:
        yield latest[group], example
        break


def candidates(
  request: Example, vertical: str | None, operations: list[Operation]
) -> list[Operation]:
  """Operations the request may address, preferring the page's vertical."""
  matching = [
    op for op in operations if op.matches(request.method, request.path)
  ]
  local = [op for op in matching if op.vertical == vertical]
  matching = local or matching
  if not matching:
    return []
  # A concrete path is matched before a templated one, as OpenAPI routes.
  best = max(op.literal_segments for op in matching)
  return [op for op in matching if op.literal_segments == best]


def page_vertical(relative: str) -> str | None:
  """Return the vertical a page documents, from its path under the docs."""
  parts = Path(relative).parts
  return parts[0] if len(parts) > 1 else None


def check_page(
  text: str, label: str, vertical: str | None, operations: list[Operation]
) -> tuple[int, list[str]]:
  """Count the checked responses on a page and describe each mismatch."""
  checked = 0
  problems = []
  for request, response in documented_responses(http_examples(text)):
    status = response.status
    for op in candidates(request, vertical, operations):
      if not op.checks(status):
        continue
      checked += 1
      if not op.declares(status):
        declared = ", ".join(sorted(op.statuses))
        problems.append(
          f"{label}:{response.line}: {request.method} {request.path} "
          f"shows {status}, but {op.operation_id} in {op.service} "
          f"declares {declared}"
        )
  return checked, problems


class DocumentedStatusTests(unittest.TestCase):
  """Hold REST examples to the statuses their operations declare."""

  def test_documented_statuses_are_declared(self):
    """Every paired example response has a declared status."""
    operations = load_operations()
    self.assertTrue(operations, "No REST operations discovered")
    checked = 0
    problems = []
    for path in sorted(DOCS.rglob("*.md")):
      label = path.relative_to(ROOT).as_posix()
      vertical = (
        page_vertical(path.relative_to(SPECIFICATION).as_posix())
        if path.is_relative_to(SPECIFICATION)
        else None
      )
      count, found = check_page(
        path.read_text(encoding="utf-8"), label, vertical, operations
      )
      checked += count
      problems += found
    self.assertGreater(checked, 20, "Too few documented responses found")
    self.assertFalse(problems, "\n" + "\n".join(problems))
    print(f"Checked {checked} documented REST responses.")


class ScannerTests(unittest.TestCase):
  """Fixtures for the scanner, the pairing and the status rules."""

  OPERATIONS = operations_from(
    {
      "paths": {
        "/things": {
          "post": {
            "operationId": "create_thing",
            "responses": {"201": {}, "200": {}},
          }
        },
        "/things/{id}": {
          "get": {"operationId": "get_thing", "responses": {"200": {}}},
          "put": {
            "operationId": "update_thing",
            "responses": {"200": {}, "4XX": {}, "409": {}},
          },
        },
        "/things/latest": {
          "get": {"operationId": "latest_thing", "responses": {"204": {}}}
        },
      }
    },
    "services/shop/rest.openapi.json",
    "shop",
  )

  def check(self, text: str, vertical: str | None = "shop", operations=None):
    """Check a fixture page against the fixture operations."""
    return check_page(text, "page.md", vertical, operations or self.OPERATIONS)

  @staticmethod
  def tabs(request: str, response: str) -> str:
    """Build a request tab and a response tab in one tab group."""
    return (
      '=== "Request"\n\n'
      f"    ```http\n    {request}\n    ```\n\n"
      '=== "Response"\n\n'
      f"    ```json\n    {response}\n\n    {{}}\n    ```\n"
    )

  def test_pairs_request_and_response_tabs(self):
    """A sibling response tab answers the request tab."""
    page = self.tabs("POST /things HTTP/1.1", "HTTP/1.1 202 Accepted")
    checked, problems = self.check(page)
    self.assertEqual(checked, 1)
    self.assertEqual(len(problems), 1)
    self.assertIn("page.md:10: POST /things shows 202", problems[0])

  def test_ignores_responses_outside_the_group(self):
    """A standalone response, or one under a new heading, is not paired."""
    page = (
      self.tabs("POST /things HTTP/1.1", "HTTP/1.1 201 Created")
      + "\nText after the tabs.\n\n```http\nHTTP/1.1 202 Accepted\n```\n"
      + "\n### Next\n\n"
      + '=== "Response"\n\n    ```http\n    HTTP/1.1 202 Accepted\n    ```\n'
    )
    self.assertEqual(self.check(page), (1, []))

  def test_nested_response_tab_pairs_with_outer_request(self):
    """A response nested in the response tab still finds the request."""
    page = (
      '=== "Request"\n\n    ```http\n    GET /things/abc\n    ```\n\n'
      '=== "Response"\n\n'
      '    === "Found"\n\n'
      "        ```http\n        HTTP/1.1 200 OK\n        ```\n\n"
      '    === "Error"\n\n'
      "        ```http\n        HTTP/1.1 202 Accepted\n        ```\n"
    )
    checked, problems = self.check(page)
    self.assertEqual(checked, 2)
    self.assertEqual(len(problems), 1)
    self.assertIn("GET /things/abc shows 202", problems[0])

  def test_request_target_is_reduced_to_its_path(self):
    """Scheme, host, query and HTTP version do not affect matching."""
    self.assertEqual(request_path("https://x.example/things?a=1"), "/things")
    self.assertEqual(request_path("/things/{id}#frag"), "/things/{id}")
    page = self.tabs(
      "PUT https://x.example/things/t_1?expand=all", "HTTP/1.1 201 Created"
    )
    checked, problems = self.check(page)
    self.assertEqual(checked, 1)
    self.assertIn("update_thing", problems[0])

  def test_error_statuses_are_checked_by_declared_class(self):
    """4xx is checked only where the operation declares some 4xx."""
    undeclared_class = self.tabs("GET /things/a", "HTTP/1.1 404 Not Found")
    self.assertEqual(self.check(undeclared_class), (0, []))
    by_range = self.tabs("PUT /things/a", "HTTP/1.1 422 Unprocessable")
    self.assertEqual(self.check(by_range), (1, []))
    server_error = self.tabs("PUT /things/a", "HTTP/1.1 503 Unavailable")
    self.assertEqual(self.check(server_error), (0, []))

  def test_redirect_statuses_are_always_checked(self):
    """A 3xx is held to the declared statuses like a 2xx."""
    checked, problems = self.check(
      self.tabs("GET /things/a", "HTTP/1.1 303 See Other")
    )
    self.assertEqual(checked, 1)
    self.assertEqual(len(problems), 1)

  def test_concrete_path_is_matched_before_template(self):
    """`/things/latest` selects its own operation, not `/things/{id}`."""
    page = self.tabs("GET /things/latest", "HTTP/1.1 204 No Content")
    self.assertEqual(self.check(page), (1, []))

  def test_page_vertical_selects_the_binding(self):
    """Shared paths resolve to the page's vertical, else to every binding."""
    other = operations_from(
      {
        "paths": {
          "/things": {
            "post": {"operationId": "create_thing", "responses": {"200": {}}}
          }
        }
      },
      "services/other/rest.openapi.json",
      "other",
    )
    operations = self.OPERATIONS + other
    created = self.tabs("POST /things", "HTTP/1.1 201 Created")
    self.assertEqual(self.check(created, "shop", operations), (1, []))
    checked, problems = self.check(created, None, operations)
    self.assertEqual(checked, 2)
    self.assertEqual(len(problems), 1)
    self.assertIn("services/other/rest.openapi.json", problems[0])

  def test_unknown_requests_are_skipped(self):
    """Requests that match no operation are not checked."""
    page = self.tabs("POST /mcp HTTP/1.1", "HTTP/1.1 202 Accepted")
    self.assertEqual(self.check(page), (0, []))

  def test_fence_content_does_not_end_a_tab_group(self):
    """Unindented lines inside a fence leave the tab group open."""
    page = (
      '=== "Request"\n\n    ```http\n    POST /things\n'
      "{}\n    ```\n\n"
      '=== "Response"\n\n    ```http\n    HTTP/1.1 202 Accepted\n    ```\n'
    )
    self.assertEqual(self.check(page)[0], 1)


if __name__ == "__main__":
  unittest.main()
