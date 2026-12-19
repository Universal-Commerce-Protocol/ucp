#!/usr/bin/env python3
# cspell:ignore shema directon skiped
"""Contract conformance tests for validate_examples.py.

Each test asserts one claim from the contract documented in
validate_examples.py's module docstring (and mirrored in the author
guide at docs/documentation/schema-authoring.md). Tests are
deliberately one-claim-each so a failure points at exactly which rule
broke.

Two layers of testing exist for the validator:

  - **The doc corpus is the integration test.** All annotated ```json
    blocks across the spec docs are validated on every CI run. This proves
    real-world examples conform to the contract.

  - **This file is the unit test layer.** It proves the contract is
    *enforced* (negative tests + edge cases). Without it, the corpus
    only proves "conformant examples pass" \u2014 not "non-conformant
    examples are rejected."

Run: python3 scripts/test_validate_examples.py
Exit: 0 on all pass, 1 on any failure.

No external dependencies. Tests that require the `ucp-schema` binary
are gated and skipped if the binary is missing.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

# Import the validator module under test
sys.path.insert(0, str(Path(__file__).parent))
import validate_examples as v  # noqa: E402

# -----------------------------------------------------------
# Test harness (minimal, no deps)
# -----------------------------------------------------------

_RESULTS: list[tuple[str, bool, str]] = []
_SKIPPED: list[tuple[str, str]] = []


def _check(name: str, condition: bool, detail: str = "") -> None:
  """Record a test result."""
  _RESULTS.append((name, condition, detail))


def _skip(name: str, reason: str) -> None:
  """Record a test that did not run; it neither passes nor fails."""
  _SKIPPED.append((name, reason))


def _report() -> int:
  """Print results and return exit code."""
  passed = sum(1 for _, ok, _ in _RESULTS if ok)
  failed = [(n, d) for n, ok, d in _RESULTS if not ok]
  for name, ok, detail in _RESULTS:
    status = "PASS" if ok else "FAIL"
    suffix = f" \u2014 {detail}" if detail and not ok else ""
    print(f"  {status}  {name}{suffix}")
  for name, reason in _SKIPPED:
    print(f"  SKIP  {name} \u2014 {reason}")
  print(f"\n{passed} passed, {len(failed)} failed, {len(_SKIPPED)} skipped")
  return 0 if not failed else 1


def _has_ucp_schema() -> bool:
  return shutil.which("ucp-schema") is not None


# -----------------------------------------------------------
# Layer 1\u21922: text reduction stages
# -----------------------------------------------------------


def test_layer1_to_layer2() -> None:
  """Text reduction: 4 stages applied in order, output is canonical JSON."""
  # HTTP envelope unwrap \u2014 each recognized method
  for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
    raw = f'{method} /foo HTTP/1.1\nHost: x\n\n{{"a": 1}}'
    out = v.unwrap_http_envelope(raw)
    _check(
      f"http_unwrap[{method}]",
      out == '{"a": 1}',
      f"got {out!r}",
    )

  # HTTP/ response line also unwraps
  raw = 'HTTP/1.1 200 OK\nContent-Type: application/json\n\n{"x": 2}'
  _check(
    "http_unwrap[response]",
    v.unwrap_http_envelope(raw) == '{"x": 2}',
  )

  # Unsupported HTTP methods are NOT unwrapped (parsed as JSON, will fail)
  for method in ("OPTIONS", "HEAD", "CONNECT", "TRACE"):
    raw = f'{method} /foo HTTP/1.1\n\n{{"a": 1}}'
    out = v.unwrap_http_envelope(raw)
    _check(
      f"http_unwrap_rejects[{method}]",
      out == raw,  # unchanged
      f"unexpectedly unwrapped: {out!r}",
    )

  # Template substitution \u2014 strict allowlist
  out = v.expand_templates('{"version": "{{ ucp_version }}"}')
  _check(
    "template_substituted[ucp_version]",
    "{{" not in out and "}}" not in out,
    f"got {out!r}",
  )

  # Other template vars are NOT substituted (will fail JSON parse)
  out = v.expand_templates('{"x": "{{ other_var }}"}')
  _check(
    "template_unknown_not_substituted",
    out == '{"x": "{{ other_var }}"}',
  )

  # Line comments stripped
  out = v.strip_line_comments('{"a": 1, // note\n"b": 2}')
  _check(
    "line_comment_stripped",
    "//" not in out and '"a"' in out and '"b"' in out,
    f"got {out!r}",
  )

  # Comments inside string literals are NOT stripped
  out = v.strip_line_comments('{"url": "http://example.com"}')
  _check(
    "line_comment_in_string_preserved",
    "http://example.com" in out,
    f"got {out!r}",
  )

  # Block comments are NOT stripped (will cause JSON parse failure \u2014
  # documented as unsupported)
  out = v.strip_line_comments('{"a": 1 /* block */}')
  _check(
    "block_comment_not_stripped",
    "/* block */" in out,
    f"got {out!r}",
  )

  # Bare ellipsis lowered to string-sentinel form
  out = v.lower_ellipsis_to_sentinels('{"x": [ ... ], "y": { ... }}')
  parsed = json.loads(out)
  _check(
    "bare_ellipsis_array_lowered",
    parsed["x"] == ["..."],
    f"got {parsed['x']!r}",
  )
  _check(
    "bare_ellipsis_object_lowered",
    parsed["y"] == {"...": "..."},
    f"got {parsed['y']!r}",
  )

  # End-to-end reduction: all 4 stages compose
  raw = 'POST /x HTTP/1.1\n\n{"v": "{{ ucp_version }}", "ids": [ ... ]} // c'
  out = v.reduce_to_canonical_json(raw)
  parsed = json.loads(out)
  _check(
    "reduce_to_canonical_json[end_to_end]",
    parsed["ids"] == ["..."] and "{{" not in out,
    f"got {out!r}",
  )


# -----------------------------------------------------------
# Layer 2\u21923: parse_example, ellipsis semantics
# -----------------------------------------------------------


def test_handler_version_templates() -> None:
  """Provider declarations use configured dates, not the UCP placeholder."""
  raw = json.dumps(
    {
      "google": {
        "version": "{{ gpay_handler_version }}",
        "spec": "https://pay.google.com/gp/p/ucp/{{ gpay_handler_version }}/",
        "schema": (
          "https://pay.google.com/gp/p/ucp/"
          "{{ gpay_handler_version }}/schemas/config.json"
        ),
      },
      "shop": {
        "version": "{{ shop_pay_handler_version }}",
        "spec": (
          "https://shopify.dev/ucp/shop-pay-handler/"
          "{{ shop_pay_handler_version }}/spec.md"
        ),
        "schema": (
          "https://shopify.dev/ucp/shop-pay-handler/"
          "{{ shop_pay_handler_version }}/schema.json"
        ),
      },
      "ucp": "{{ ucp_version }}",
      "unknown": "{{ other_var }}",
    }
  )
  with tempfile.TemporaryDirectory() as directory:
    config = Path(directory) / "mkdocs.yml"
    for google, shop in (
      ("2030-01-23", "2031-04-08"),
      ("2032-02-29", "2031-04-08"),
    ):
      config.write_text(
        'extra:\n  ucp_version: "draft"\n'
        f'  gpay_handler_version: "{google}" # provider release\n'
        f"  shop_pay_handler_version: '{shop}'\n"
        "theme:\n  name: material\n",
        encoding="utf-8",
      )
      result = json.loads(v.expand_templates(raw, config))
      for provider, version in (("google", google), ("shop", shop)):
        declaration = result[provider]
        _check(
          f"handler_template[{provider},{version}]",
          declaration["version"] == version
          and f"/{version}/" in declaration["spec"]
          and f"/{version}/" in declaration["schema"],
          repr(declaration),
        )
      _check(
        "handler_templates_keep_ucp_independent",
        result["ucp"] == v.UCP_VERSION_PLACEHOLDER,
      )
      _check(
        "handler_templates_keep_unknown_literal",
        result["unknown"] == "{{ other_var }}",
      )

    invalid_configs = {
      "missing": "extra:\n  ucp_version: draft\n",
      "outside_extra": 'theme:\n  gpay_handler_version: "2030-01-23"\n',
      "nested": 'extra:\n  nested:\n    gpay_handler_version: "2030-01-23"\n',
      "not_a_date": 'extra:\n  gpay_handler_version: "draft"\n',
      "invalid_calendar_date": 'extra:\n  gpay_handler_version: "2030-02-30"\n',
      "unquoted": "extra:\n  gpay_handler_version: 2030-01-23\n",
      "duplicate": (
        'extra:\n  gpay_handler_version: "2030-01-23"\n'
        '  gpay_handler_version: "2031-01-23"\n'
      ),
    }
    for name, text in invalid_configs.items():
      config.write_text(text, encoding="utf-8")
      try:
        v.expand_templates('"{{ gpay_handler_version }}"', config)
        rejected = False
      except ValueError:
        rejected = True
      _check(f"handler_template_rejects[{name}]", rejected)

    config.unlink()
    _check(
      "non_handler_templates_need_no_config",
      v.expand_templates('"{{ ucp_version }}"', config)
      == json.dumps(v.UCP_VERSION_PLACEHOLDER),
    )

  block = {
    "file": "example.md",
    "line": 1,
    "content": '{"version": "{{ gpay_handler_version }}"}',
    "annotation": v.parse_annotation("schema=profile"),
  }
  for error in (
    ValueError("invalid date"),
    FileNotFoundError("missing config"),
  ):
    with patch.object(v, "_handler_version", side_effect=error):
      result = v.process_block(block, Path(), Path())
    _check(
      f"handler_config_error_reported[{type(error).__name__}]",
      result.status == "error" and "invalid version template" in result.message,
      result.message,
    )


def test_text_reduction_preserves_strings() -> None:
  """Authoring conveniences only transform text outside JSON strings."""
  values = [
    "Size [...] guide",
    "Notes {...}",
    'Quoted "[...]" and // text',
    "Path " + "\\" * 2 + " // not a comment",
  ]
  values.extend("Path " + "\\" * count for count in range(1, 5))
  for index, value in enumerate(values):
    payload = {"title": value, "url": "https://example.com/help"}
    raw = json.dumps(payload)
    for transform in (v.strip_line_comments, v.lower_ellipsis_to_sentinels):
      _check(
        f"{transform.__name__}_preserves_string[{index}]",
        transform(raw) == raw,
      )
    try:
      parsed = v.parse_example(raw + " // author note\n")
      ok, detail = parsed == payload, repr(parsed)
    except json.JSONDecodeError as error:
      ok, detail = False, str(error)
    _check(f"parse_preserves_string[{index}]", ok, detail)

  raw = (
    '{"title": "[...] {...}", "items": [ ... ], // note\n "details": { ... }}'
  )
  try:
    parsed = v.parse_example(raw)
    ok = parsed == {
      "title": "[...] {...}",
      "items": ["..."],
      "details": {"...": "..."},
    }
    detail = repr(parsed)
  except json.JSONDecodeError as error:
    ok, detail = False, str(error)
  _check("strings_and_authoring_syntax_compose", ok, detail)

  for raw in (
    '{"title": "unterminated // note}',
    '{"title": "line\nbreak"}',
    '{"title": "bad\\q"}',
    '{"title": "text",}',
    '{"title": "text" /* note */}',
    '{"items": [1, ..., 2]}',
  ):
    try:
      v.parse_example(raw)
      rejected = False
    except json.JSONDecodeError:
      rejected = True
    _check(f"invalid_json_still_rejected[{raw!r}]", rejected)


def test_parse_example_keeps_sentinels() -> None:
  """parse_example returns the parsed tree with sentinels intact.

  Layer 3 walkers (check_coverage, strip_ellipsis) interpret them in
  semantic order \u2014 stripping happens AFTER coverage checks.
  """
  tree = v.parse_example('{"id": "...", "items": [ ... ]}')
  _check(
    "parse_example_keeps_sentinels",
    tree == {"id": "...", "items": ["..."]},
    f"got {tree!r}",
  )


def test_strip_ellipsis_records_paths() -> None:
  """strip_ellipsis returns (cleaned_tree, paths) with elided keys removed."""
  tree = {"id": "...", "items": ["..."], "real": 42}
  cleaned, paths = v.strip_ellipsis(tree)
  _check(
    "strip_ellipsis_removes_elided_keys",
    "id" not in cleaned and cleaned["real"] == 42,
    f"got {cleaned!r}",
  )
  _check(
    "strip_ellipsis_records_paths",
    "/id" in paths and "/items" in paths,
    f"got {paths!r}",
  )


def test_string_ellipsis_in_array() -> None:
  """`[1, "...", 3]` \u2014 middle item elided, others kept."""
  tree = [1, "...", 3]
  cleaned, paths = v.strip_ellipsis(tree)
  _check(
    "string_ellipsis_in_array_item",
    cleaned == [1, 3],
    f"got {cleaned!r}",
  )


def test_array_ellipsis_paths_use_stripped_indices() -> None:
  """Elision paths inside arrays reflect post-strip positions.

  Removing a `"..."` sentinel shifts later items left. Recorded paths
  must match the stripped payload the validator sees \u2014 recording the
  source index would fail to suppress the acknowledged elision (and
  could suppress a real error on the sibling that shifts into that
  index).
  """
  tree = {"items": ["...", {"price": "..."}]}
  cleaned, paths = v.strip_ellipsis(tree)
  _check(
    "array_sentinel_removed_items_shift",
    cleaned == {"items": [{}]},
    f"got {cleaned!r}",
  )
  _check(
    "array_ellipsis_paths_use_stripped_indices",
    "/items/0/price" in paths and "/items/1/price" not in paths,
    f"got {paths!r}",
  )


# -----------------------------------------------------------
# Annotation parsing
# -----------------------------------------------------------


def test_annotation_parsing() -> None:
  """parse_annotation: defaults, recognized keys, unknown key rejection."""
  ann = v.parse_annotation("schema=shopping/checkout")
  _check(
    "annotation_defaults_applied",
    ann.get("op") == "read" and ann.get("direction") == "response",
    f"got {ann!r}",
  )

  ann = v.parse_annotation('skip reason="because"')
  _check(
    "annotation_skip_with_reason",
    ann.get("skip") is True and ann.get("reason") == "because",
    f"got {ann!r}",
  )

  ann = v.parse_annotation("schema=x op=create direction=request")
  _check(
    "annotation_explicit_op_direction",
    ann.get("op") == "create" and ann.get("direction") == "request",
    f"got {ann!r}",
  )

  # Unknown attribute key rejected via reserved _error
  # skip must be a whole word. Each typo below carries a valid reason=, so
  # only a whole-word check can reject them — a reason-only guard cannot.
  for typo in (
    'skiped reason="oops"',
    'skip_the_check reason="oops"',
    'skipping validation reason="oops"',
  ):
    ann = v.parse_annotation(typo)
    _check(
      f"annotation_skip_typo_with_reason_not_skipped[{typo}]",
      ann.get("skip") is None,
      f"got {ann!r}",
    )

  # A bare or empty reason= is not auditable and must not skip.
  for bad in ("skip", 'skip reason=""'):
    ann = v.parse_annotation(bad)
    _check(
      f"annotation_skip_missing_reason_rejected[{bad}]",
      ann.get("_error") is not None and ann.get("skip") is None,
      f"got {ann!r}",
    )

  ann = v.parse_annotation("shema=foo")  # typo
  _check(
    "annotation_unknown_key_rejected",
    "_error" in ann and "shema" in ann["_error"],
    f"got {ann!r}",
  )

  # Extract, target, and def attributes recognized
  ann = v.parse_annotation(
    "schema=x extract=$.result.payload target=$.totals def=request_schema"
  )
  _check(
    "annotation_extract_target_and_def_recognized",
    "_error" not in ann
    and ann.get("extract") == "$.result.payload"
    and ann.get("target") == "$.totals"
    and ann.get("def") == "request_schema",
    f"got {ann!r}",
  )

  # Legacy path= is intentionally not recognized in the final contract.
  ann = v.parse_annotation("schema=x path=$.totals")
  _check(
    "annotation_legacy_path_rejected",
    "_error" in ann and "path" in ann["_error"],
    f"got {ann!r}",
  )


# -----------------------------------------------------------
# extract_blocks: fence tracking, stacked-annotation detection
# -----------------------------------------------------------


def _write_md(content: str) -> Path:
  """Write a temporary markdown file."""
  with tempfile.NamedTemporaryFile(
    mode="w",
    suffix=".md",
    delete=False,
    encoding="utf-8",
  ) as f:
    f.write(content)
    return Path(f.name)


def test_extract_blocks() -> None:
  """extract_blocks: pending annotation, fence state, stacked detection."""
  # Annotation immediately before fence
  md = "# h\n\n<!-- ucp:example schema=foo op=read -->\n```json\n{}\n```\n"
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_basic_annotation",
    len(blocks) == 1 and blocks[0]["annotation"]["schema"] == "foo",
    f"got {blocks!r}",
  )

  # Annotation with blank lines between is still valid
  md = "<!-- ucp:example schema=foo -->\n\n\n```json\n{}\n```\n"
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_blank_lines_between_ok",
    len(blocks) == 1 and blocks[0]["annotation"] is not None,
    f"got {blocks!r}",
  )

  # Intervening prose clears the pending annotation
  md = "<!-- ucp:example schema=foo -->\nSome prose here.\n```json\n{}\n```\n"
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_prose_clears_pending",
    len(blocks) == 1 and blocks[0]["annotation"] is None,
    f"got {blocks!r}",
  )

  # Stacked annotations \u2014 second one emits an error
  md = (
    "<!-- ucp:example schema=a -->\n"
    "<!-- ucp:example schema=b -->\n"
    "```json\n{}\n```\n"
  )
  blocks = v.extract_blocks(_write_md(md))
  errors = [b for b in blocks if b.get("error")]
  _check(
    "extract_stacked_annotations_rejected",
    len(errors) == 1 and "stacked" in errors[0]["error"],
    f"got {blocks!r}",
  )

  # Annotation inside a non-json fence is ignored (it's documentation)
  md = (
    "```\n"
    "<!-- ucp:example schema=ignored -->\n"
    "```\n"
    "\n"
    '<!-- ucp:example skip reason="x" -->\n'
    "```json\n{}\n```\n"
  )
  blocks = v.extract_blocks(_write_md(md))
  real = [b for b in blocks if not b.get("error")]
  _check(
    "extract_annotation_inside_other_fence_ignored",
    len(real) == 1 and real[0]["annotation"].get("skip") is True,
    f"got {real!r}",
  )

  # Nothing yielded for unannotated json blocks (handled at process_block)
  md = "```json\n{}\n```\n"
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_unannotated_block_yielded_with_no_annotation",
    len(blocks) == 1 and blocks[0]["annotation"] is None,
    f"got {blocks!r}",
  )

  # Attributes after the language do not hide a json fence
  md = "```json {.yaml .no-copy}\n{}\n```\n"
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_json_fence_with_attributes_yielded",
    len(blocks) == 1 and blocks[0]["annotation"] is None,
    f"got {blocks!r}",
  )

  # ...and the fence's close is not read as the opening of a new fence,
  # which would swallow the block that follows
  md = (
    '<!-- ucp:example skip reason="x" -->\n'
    "```json {.yaml .no-copy}\n{}\n```\n"
    "\n"
    "<!-- ucp:example schema=foo -->\n"
    "```json\n{}\n```\n"
  )
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_block_after_attribute_fence_yielded",
    len(blocks) == 2
    and blocks[0]["annotation"].get("skip") is True
    and blocks[1]["annotation"]["schema"] == "foo",
    f"got {blocks!r}",
  )

  # Attributes on a non-json fence leave it a non-json fence
  md = (
    "```text {.no-copy}\n"
    "<!-- ucp:example schema=ignored -->\n"
    "```\n"
    "\n"
    '<!-- ucp:example skip reason="x" -->\n'
    "```json\n{}\n```\n"
  )
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_annotation_inside_attribute_fence_ignored",
    len(blocks) == 1 and blocks[0]["annotation"].get("skip") is True,
    f"got {blocks!r}",
  )

  # A line that starts with an inline code span is prose, not a fence
  md = (
    "```x``` is an inline code span.\n"
    "\n"
    '<!-- ucp:example skip reason="x" -->\n'
    "```json\n{}\n```\n"
  )
  blocks = v.extract_blocks(_write_md(md))
  _check(
    "extract_inline_code_span_line_is_not_a_fence",
    len(blocks) == 1 and blocks[0]["annotation"].get("skip") is True,
    f"got {blocks!r}",
  )


def test_reads_are_utf8() -> None:
  """Docs are UTF-8 whatever the locale of the machine reading them."""
  with tempfile.TemporaryDirectory() as td:
    path = Path(td) / "doc.md"
    # Written as bytes on purpose: this is what is in the repository, and it
    # must be read the same way on a machine whose locale is not UTF-8.
    path.write_bytes(
      (
        "<!-- ucp:example schema=foo -->\n```json\n"
        '{"note": "an em dash \u2014 and a quote \u201cx\u201d"}\n'
        "```\n"
      ).encode()
    )
    try:
      blocks = v.extract_blocks(path)
      ok = len(blocks) == 1 and "\u2014" in blocks[0]["content"]
      detail = f"got {blocks!r}"
    except UnicodeDecodeError as error:
      ok, detail = False, f"read with the locale encoding: {error}"
  _check("extract_blocks_reads_utf8", ok, detail)


def test_missing_binary_says_how_to_install() -> None:
  """A missing ucp-schema is an install instruction, not a traceback."""
  original = v.subprocess.run

  def absent(*args, **kwargs):
    raise FileNotFoundError(2, "No such file or directory")

  v.subprocess.run = absent
  try:
    v.run_ucp_schema(["resolve", "x"], capture_output=True, text=True)
    ok, detail = False, "no error raised"
  except RuntimeError as error:
    ok = "cargo install ucp-schema" in str(error)
    detail = f"got {error!r}"
  except FileNotFoundError as error:
    ok, detail = False, f"raw FileNotFoundError reached the caller: {error}"
  finally:
    v.subprocess.run = original
  _check("missing_ucp_schema_explains_itself", ok, detail)


# -----------------------------------------------------------
# Coverage walker
# -----------------------------------------------------------


def test_required_anyof_coverage() -> None:
  """Authored keys satisfy one required-key alternative per anyOf layer."""
  source_alternatives = {
    "type": "object",
    "anyOf": [
      {"required": ["line_items"]},
      {"required": ["cart_id"]},
    ],
  }
  for name, example, expected in (
    ("inline", {"line_items": []}, True),
    ("cart", {"cart_id": "cart_123"}, True),
    ("neither", {"buyer": {}}, False),
    ("both", {"line_items": [], "cart_id": "cart_123"}, True),
    ("elided_inline", {"line_items": "..."}, True),
  ):
    errors = v.check_coverage(example, source_alternatives)
    _check(
      f"coverage_required_anyof[{name}]",
      bool(errors) is not expected,
      f"got {errors!r}",
    )

  neutral = {
    "type": "object",
    "anyOf": [{}, {"required": ["line_items"]}],
  }
  _check(
    "coverage_required_anyof_neutral_branch",
    not v.check_coverage({}, neutral),
  )
  true_neutral = {
    "type": "object",
    "anyOf": [True, {"required": ["line_items"]}],
  }
  _check(
    "coverage_required_anyof_true_branch_is_neutral",
    not v.check_coverage({}, true_neutral),
  )
  false_alternative = {
    "type": "object",
    "anyOf": [False, {"required": ["line_items"]}],
  }
  _check(
    "coverage_required_anyof_false_branch_rejects_neither",
    bool(v.check_coverage({}, false_alternative)),
  )
  _check(
    "coverage_required_anyof_false_branch_accepts_inline",
    not v.check_coverage({"line_items": []}, false_alternative),
  )

  pure_alternatives = {
    "anyOf": [
      {"required": ["line_items"]},
      {"required": ["cart_id"]},
    ],
  }
  _check(
    "coverage_required_pure_anyof_rejects_neither",
    bool(v.check_coverage({}, pure_alternatives)),
  )
  _check(
    "coverage_required_pure_anyof_accepts_either",
    not v.check_coverage({"cart_id": "cart_123"}, pure_alternatives),
  )

  layered = {
    "allOf": [
      {
        "anyOf": [
          {"required": ["line_items"]},
          {"required": ["cart_id"]},
        ]
      }
    ],
  }
  _check(
    "coverage_required_anyof_in_allof_layer",
    bool(v.check_coverage({"buyer": {}}, layered)),
  )
  _check(
    "coverage_required_anyof_in_allof_layer_satisfied",
    not v.check_coverage({"cart_id": "cart_123"}, layered),
  )


def test_nested_allof_coverage() -> None:
  """Required fields and child schemas survive nested allOf composition."""
  schema = {
    "required": ["child"],
    "properties": {
      "child": {"type": "object", "required": ["id"]},
    },
    "anyOf": [{"required": ["line_items"]}, {"required": ["cart_id"]}],
  }
  for depth in range(3):
    complete = {"child": {"id": "c1"}, "cart_id": "cart_1"}
    for name, example, expected in (
      ("complete", complete, True),
      ("missing_child", {"cart_id": "cart_1"}, False),
      ("missing_child_id", {"child": {}, "cart_id": "cart_1"}, False),
      ("missing_alternative", {"child": {"id": "c1"}}, False),
      ("elided_child", {"child": "...", "cart_id": "cart_1"}, True),
    ):
      errors = v.check_coverage(example, schema)
      _check(
        f"nested_allof_coverage[{depth}/{name}]",
        bool(errors) is not expected,
        f"got {errors!r}",
      )
    schema = {"allOf": [schema]}

  _check(
    "nested_allof_required_only",
    bool(v.check_coverage({}, {"allOf": [{"required": ["id"]}]})),
  )


def test_nested_allof_scaffold_coverage() -> None:
  """Scaffolds cannot hide missing inherited fields in a real composition."""
  if not _has_ucp_schema():
    _check("nested_allof_scaffold_coverage", False, "ucp-schema not on PATH")
    return
  seed = v.load_scaffold(
    "shopping/purchase_options", "response", "get_product", _SCAFFOLDS_DIR
  )
  for field in (None, "id", "title", "price_range", "variants"):
    payload = json.loads(json.dumps(seed))
    if field:
      del payload["product"][field]
    result = _process(
      "<!-- ucp:example schema=shopping/purchase_options "
      "def=get_product_response op=get_product -->\n"
      f"```json\n{json.dumps(payload)}\n```\n"
    )
    _check(
      f"nested_allof_scaffold[{field or 'complete'}]",
      result.status == "ok"
      if field is None
      else result.status == "fail"
      and f'coverage: $.product: missing required field "{field}"'
      in result.message,
      f"got {result.status}: {result.message}",
    )

  seed["product"]["title"] = "..."
  result = _process(
    "<!-- ucp:example schema=shopping/purchase_options "
    "def=get_product_response op=get_product -->\n"
    f"```json\n{json.dumps(seed)}\n```\n"
  )
  _check(
    "nested_allof_scaffold_elided_field",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )


# -----------------------------------------------------------
# process_block: integration tests requiring ucp-schema
# -----------------------------------------------------------


_REPO_ROOT = Path(__file__).parent.parent
_SCHEMA_BASE = _REPO_ROOT / "source" / "schemas"
_SCAFFOLDS_DIR = _REPO_ROOT / "scripts" / "scaffolds"


def _process(md: str) -> v.Result:
  """Extract one block from `md` and run process_block on it."""
  path = _write_md(md)
  blocks = v.extract_blocks(path)
  assert len(blocks) == 1, f"expected 1 block, got {len(blocks)}"
  return v.process_block(blocks[0], _SCHEMA_BASE, _SCAFFOLDS_DIR)


def test_scaffold_resolution() -> None:
  """Scaffold lookup prefers op-specific fixtures over direction fallbacks.

  get_product shares catalog_lookup.json with the lookup op but has a
  different payload shape (id/product vs ids/products). Without
  op-specific fixtures, the direction-only fallback merges lookup
  boilerplate into every get_product example, so validation runs
  against a payload carrying both shapes at once.
  """
  # Unit: the op-specific file wins over the direction-only file.
  with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    (d / "x_request.json").write_text('{"fallback": true}')
    (d / "x_request_special.json").write_text('{"specific": true}')
    _check(
      "scaffold_prefers_op_specific",
      v.load_scaffold("x", "request", "special", d) == {"specific": True},
    )
    _check(
      "scaffold_direction_fallback",
      v.load_scaffold("x", "request", "other", d) == {"fallback": True},
    )

  # Repo fixtures: get_product must not inherit lookup's payload shape.
  req = v.load_scaffold(
    "shopping/catalog_lookup", "request", "get_product", _SCAFFOLDS_DIR
  )
  _check(
    "get_product_request_scaffold_shape",
    req is not None and "id" in req and "ids" not in req,
    f"got {req}",
  )
  res = v.load_scaffold(
    "shopping/catalog_lookup", "response", "get_product", _SCAFFOLDS_DIR
  )
  _check(
    "get_product_response_scaffold_shape",
    res is not None and "product" in res and "products" not in res,
    f"got {res}",
  )

  # E2E: a fully-elided get_product response validates via the scaffold
  # alone, proving the fixture itself is a valid payload seed.
  if not _has_ucp_schema():
    _check(
      "get_product_scaffold_seed_valid",
      False,
      "SKIPPED: ucp-schema binary not on PATH",
    )
    return
  md = (
    "<!-- ucp:example schema=shopping/catalog_lookup op=get_product -->\n"
    "```json\n"
    "{\n"
    '  "ucp": { "version": "{{ ucp_version }}", "...": "..." },\n'
    '  "product": { "...": "..." }\n'
    "}\n"
    "```\n"
  )
  result = _process(md)
  _check(
    "get_product_scaffold_seed_valid",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )


def test_process_block_integration() -> None:
  """End-to-end through process_block. Requires ucp-schema on PATH."""
  if not _has_ucp_schema():
    _check(
      "process_block_integration",
      False,
      "SKIPPED: ucp-schema binary not on PATH",
    )
    return

  # Trailing comma is now rejected (was tolerated before). Assert on the
  # validator's "invalid JSON:" prefix; Python's JSONDecodeError text isn't
  # stable across versions.
  md = (
    "<!-- ucp:example schema=shopping/checkout op=read -->\n"
    '```json\n{ "a": 1, }\n```\n'
  )
  result = _process(md)
  _check(
    "process_trailing_comma_rejected",
    result.status == "fail" and result.message.startswith("invalid JSON:"),
    f"got {result.status}: {result.message}",
  )

  # Block comment leaves invalid JSON \u2014 fails parse
  md = (
    "<!-- ucp:example schema=shopping/checkout op=read -->\n"
    '```json\n{ "a": 1 /* block */ }\n```\n'
  )
  result = _process(md)
  _check(
    "process_block_comment_rejected",
    result.status == "fail" and "invalid JSON" in result.message,
    f"got {result.status}: {result.message}",
  )

  # NOTE: "unknown template variable not substituted" is covered by the
  # unit test template_unknown_not_substituted above. The integration
  # version is omitted because {{ unknown }} inside a string literal IS
  # valid JSON; failure occurs downstream at schema validation, not parse.

  # Unknown annotation attribute \u2192 ERR
  md = (
    "<!-- ucp:example schema=shopping/checkout shema=typo op=read -->\n"
    "```json\n{}\n```\n"
  )
  result = _process(md)
  _check(
    "process_unknown_annotation_attribute",
    result.status == "error" and "shema" in result.message,
    f"got {result.status}: {result.message}",
  )

  # def= selects a schema variant; target= selects a sub-schema within it.
  md = (
    "<!-- ucp:example schema=profile def=business_schema target=$.ucp.capabilities -->\n"  # noqa: E501
    '```json\n{ "dev.ucp.shopping.checkout": [{ "version": "{{ ucp_version }}", "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/checkout.json" }] }\n```\n'  # noqa: E501
  )
  result = _process(md)
  _check(
    "process_def_and_target_compose",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  # Complete examples validate without a scaffold. Scaffolds are only required
  # when target= needs a parent object to insert the displayed fragment into.
  md = (
    "<!-- ucp:example schema=common/identity_linking def=scope_policy -->\n"
    '```json\n{ "description": { "plain": "Manage orders" } }\n```\n'
  )
  path = _write_md(md)
  blocks = v.extract_blocks(path)
  with tempfile.TemporaryDirectory() as empty_scaffolds:
    result = v.process_block(blocks[0], _SCHEMA_BASE, Path(empty_scaffolds))
  _check(
    "process_full_example_no_scaffold_ok",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  # extract= reads a payload subtree from the displayed JSON block before
  # normal target/scaffold validation.
  md = (
    "<!-- ucp:example schema=profile def=business_schema extract=$.ucp.payment_handlers target=$.ucp.payment_handlers -->\n"  # noqa: E501
    '```json\n{ "ucp": { "payment_handlers": { "com.example.handler": [{ "id": "h1", "version": "{{ ucp_version }}" }] } } }\n```\n'  # noqa: E501
  )
  result = _process(md)
  _check(
    "process_extract_then_target_ok",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  # When extract= ends with target=, values shown next to the target are
  # validated too, while the rest of the fragment still comes from the scaffold.
  sibling_md = (
    "<!-- ucp:example schema=profile def=business_schema extract=$.ucp.payment_handlers target=$.ucp.payment_handlers -->\n"  # noqa: E501
    '```json\n{ "ucp": { "version": VERSION, "payment_handlers": { "com.example.handler": [{ "id": "h1", "version": "{{ ucp_version }}" }] }, "...": "..." } }\n```\n'  # noqa: E501
  )
  result = _process(sibling_md.replace("VERSION", '"2026-13"'))
  _check(
    "process_extract_target_invalid_sibling_fails",
    result.status == "fail" and "/ucp/version" in result.message,
    f"got {result.status}: {result.message}",
  )
  result = _process(sibling_md.replace("VERSION", '"{{ ucp_version }}"'))
  _check(
    "process_extract_target_valid_sibling_fragment_ok",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  # def= without target= still validates only the extracted subtree.
  md = (
    "<!-- ucp:example schema=common/identity_linking def=scope_policy extract=$.policy -->\n"  # noqa: E501
    '```json\n{ "note": 42, "policy": { "description": { "plain": "Manage orders" } } }\n```\n'  # noqa: E501
  )
  result = _process(md)
  _check(
    "process_extract_def_without_target_ignores_siblings",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  # Missing extract= path is a hard annotation/runtime error, not skip/fail.
  md = (
    "<!-- ucp:example schema=profile def=business_schema extract=$.missing target=$.ucp.payment_handlers -->\n"  # noqa: E501
    "```json\n{}\n```\n"
  )
  result = _process(md)
  _check(
    "process_extract_missing_path_errors",
    result.status == "error" and "extract path not found" in result.message,
    f"got {result.status}: {result.message}",
  )

  # Ellipsis paths inside a target= fragment are reported by validators at
  # their merged payload path, so suppression must include the target prefix.
  md = (
    "<!-- ucp:example schema=profile def=business_schema target=$.ucp.payment_handlers -->\n"  # noqa: E501
    '```json\n{ "com.example.handler": [{ "id": "h1", "version": "{{ ucp_version }}", "available_instruments": [ ... ] }] }\n```\n'  # noqa: E501
  )
  result = _process(md)
  _check(
    "process_target_ellipsis_paths_prefixed",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  # Only no-body read/cancel requests retain the empty-body shortcut.
  for op in ("read", "cancel"):
    md = (
      "<!-- ucp:example schema=shopping/checkout "
      f"op={op} direction=request -->\n"
      "```json\n{}\n```\n"
    )
    result = _process(md)
    _check(
      f"process_empty_no_body_request_ok[{op}]",
      result.status == "ok",
      f"got {result.status}: {result.message}",
    )

  # Responses are authored payloads, even when empty, and must not bypass
  # coverage merely because a scaffold could fill the missing fields.
  md = (
    "<!-- ucp:example schema=shopping/checkout op=read direction=response -->\n"
    "```json\n{}\n```\n"
  )
  result = _process(md)
  _check(
    "process_empty_response_not_blindly_accepted",
    result.status == "fail" and "coverage:" in result.message,
    f"got {result.status}: {result.message}",
  )

  # Explicit def=/target= validation is never hidden by the request shortcut.
  scoped_examples = (
    (
      "def",
      "schema=shopping/cart def=checkout op=read direction=request",
    ),
    (
      "target",
      "schema=shopping/checkout target=$.line_items op=read direction=request",
    ),
  )
  for scope, annotation in scoped_examples:
    result = _process(
      f"<!-- ucp:example {annotation} -->\n```json\n{{}}\n```\n"
    )
    _check(
      f"process_empty_explicit_{scope}_not_shortcut",
      result.status != "ok",
      f"got {result.status}: {result.message}",
    )


def test_extension_validation() -> None:
  """Fields an extension adds are validated against that extension.

  Capability schemas are open, so a checkout example carrying
  `fulfillment` passes the checkout schema whatever `fulfillment`
  contains. The validator must also check it against the fulfillment
  extension's composition of checkout.
  """
  capabilities, extensions = v.load_extensions(_SCHEMA_BASE)
  checkout_exts = dict(extensions.get("dev.ucp.shopping.checkout", []))
  _check(
    "extensions_index_capability_path",
    capabilities.get("dev.ucp.shopping.checkout") == "shopping/checkout",
    f"got {capabilities.get('dev.ucp.shopping.checkout')!r}",
  )
  _check(
    "extensions_index_fulfillment_fields",
    "fulfillment" in checkout_exts.get("shopping/fulfillment", ()),
    f"got {sorted(checkout_exts)}",
  )
  _check(
    "extensions_index_excludes_capability_itself",
    "shopping/checkout" not in checkout_exts,
  )

  if not _has_ucp_schema():
    _check(
      "extension_validation_integration",
      False,
      "SKIPPED: ucp-schema binary not on PATH",
    )
    return

  def option(description: str) -> str:
    return (
      "<!-- ucp:example schema=shopping/checkout op=read target=$.fulfillment -->\n"  # noqa: E501
      "```json\n"
      '{ "methods": [ { "id": "m1", "type": "shipping", "line_item_ids": ["li_1"], '  # noqa: E501
      '"groups": [ { "id": "g1", "line_item_ids": ["li_1"], "options": [ '
      f'{{ "id": "o1", "title": "Standard", "description": {description}, '
      '"totals": [ { "type": "total", "amount": 500 } ] } ] } ] } ] }\n'
      "```\n"
    )

  result = _process(option('"Arrives soon"'))
  _check(
    "extension_field_type_error_fails",
    result.status == "fail"
    and "extension shopping/fulfillment:" in result.message
    and "/description" in result.message,
    f"got {result.status}: {result.message}",
  )

  result = _process(option('{ "plain": "Arrives soon" }'))
  _check(
    "extension_field_valid_ok",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )

  md = (
    "<!-- ucp:example schema=shopping/checkout op=read target=$.fulfillment -->\n"  # noqa: E501
    '```json\n{ "methods": [ { "id": "m1", "type": "shipping" } ] }\n```\n'
  )
  result = _process(md)
  _check(
    "extension_missing_required_fails",
    result.status == "fail" and '"line_item_ids"' in result.message,
    f"got {result.status}: {result.message}",
  )

  md = (
    "<!-- ucp:example schema=shopping/checkout op=read target=$.fulfillment -->\n"  # noqa: E501
    "```json\n"
    '{ "methods": [ { "id": "m1", "type": "shipping", "line_item_ids": ["li_1"], "groups": [ ... ] } ] }\n'  # noqa: E501
    "```\n"
  )
  result = _process(md)
  _check(
    "extension_elided_paths_suppressed",
    result.status == "ok",
    f"got {result.status}: {result.message}",
  )


def test_checkout_item_source_process_block() -> None:
  """Authored checkout create examples provide an item source before merge."""
  if not _has_ucp_schema():
    _check(
      "checkout_item_source_process_block",
      False,
      "SKIPPED: ucp-schema binary not on PATH",
    )
    return

  annotations = (
    "schema=shopping/checkout op=create direction=request",
    "schema=shopping/cart def=checkout op=create direction=request",
  )
  examples = (
    ("buyer_only", '{"buyer": {"email": "buyer@example.com"}}', False),
    ("empty", "{}", False),
    ("cart_only", '{"cart_id": "cart_abc123"}', True),
    ("inline", '{"line_items": []}', True),
    (
      "both",
      '{"cart_id": "cart_abc123", "line_items": []}',
      True,
    ),
    ("elided_source", '{"line_items": "..."}', True),
  )
  for annotation in annotations:
    schema_name = "cart_def" if "def=" in annotation else "base"
    for example_name, payload, expected in examples:
      md = f"<!-- ucp:example {annotation} -->\n```json\n{payload}\n```\n"
      result = _process(md)
      _check(
        f"process_checkout_create_source[{schema_name}/{example_name}]",
        (result.status == "ok") == expected,
        f"got {result.status}: {result.message}",
      )


def test_checkout_item_source() -> None:
  """Checkout owns the create-only line_items or cart_id requirement."""
  if not _has_ucp_schema():
    _check(
      "checkout_item_source", False, "SKIPPED: ucp-schema binary not on PATH"
    )
    return

  items = [{"item": {"id": "item_123"}, "quantity": 1}]
  for schema_path, schema_def in (
    ("shopping/checkout", None),
    ("shopping/cart", "checkout"),
  ):
    resolved = v.resolve_schema(schema_path, "request", "create", _SCHEMA_BASE)
    schema = resolved if schema_def is None else resolved["$defs"][schema_def]
    body = schema if schema_def is None else schema["allOf"][0]
    _check(
      f"checkout_create_source_disjunction[{schema_path}]",
      [branch.get("required", []) for branch in body.get("anyOf", [])]
      == [["line_items"], ["cart_id"]],
    )
    # Validate complete resolved schemas directly, without process_block's
    # empty-body shortcut or scaffold merge masking absent item sources.
    for name, payload, expected in (
      ("empty", {}, False),
      ("buyer_only", {"buyer": {"email": "buyer@example.com"}}, False),
      ("unknown_source_only", {"unknown_source": "source_123"}, False),
      ("cart_id_only", {"cart_id": "cart_abc123"}, True),
      ("inline_items", {"line_items": items}, True),
      ("inline_empty_items", {"line_items": []}, True),
      (
        "legacy_empty_items",
        {"cart_id": "cart_abc123", "line_items": []},
        True,
      ),
      (
        "overlapping_items",
        {"cart_id": "cart_abc123", "line_items": items},
        True,
      ),
      (
        "extension_items",
        {"line_items": items, "unknown_source": "source_123"},
        True,
      ),
      ("null_items", {"cart_id": "cart_abc123", "line_items": None}, False),
      ("non_array_items", {"cart_id": "cart_abc123", "line_items": {}}, False),
      (
        "malformed_item",
        {"cart_id": "cart_abc123", "line_items": [None]},
        False,
      ),
      ("null_cart_id", {"cart_id": None, "line_items": items}, False),
      ("non_string_cart_id", {"cart_id": 123, "line_items": items}, False),
    ):
      valid, errors = v.validate_payload(
        payload,
        schema_path,
        "request",
        "create",
        _SCHEMA_BASE,
        schema_def=schema_def,
      )
      _check(
        f"checkout_create[{schema_path}/{name}]",
        valid == expected,
        f"valid={valid}, errors={errors}",
      )

  complete = v.load_scaffold(
    "shopping/checkout", "request", "complete", _SCAFFOLDS_DIR
  )
  assert complete is not None and set(complete) == {"payment"}
  for op in ("create", "update", "complete", "read"):
    base = v.resolve_schema("shopping/checkout", "request", op, _SCHEMA_BASE)
    cart = v.resolve_schema("shopping/cart", "request", op, _SCHEMA_BASE)
    for name, schema_path, schema_def, schema in (
      ("base", "shopping/checkout", None, base),
      ("cart_composed", "shopping/cart", "checkout", cart["$defs"]["checkout"]),
    ):
      bodies = [schema] if name == "base" else schema["allOf"]
      body = bodies[0]
      properties = body.get("properties", {})
      required = body.get("required", [])
      _check(
        f"checkout_{op}_line_items_projection[{name}]",
        ("line_items" in properties) == (op != "complete")
        and ("line_items" in required) == (op in ("update", "read")),
        f"properties={list(properties)}, required={required}",
      )
      _check(
        f"checkout_{op}_cart_id_projection[{name}]",
        ("cart_id" in properties) == (op == "create")
        and any("cart_id" in b.get("properties", {}) for b in bodies)
        == (op == "create"),
      )
      if op != "create":
        _check(
          f"checkout_{op}_source_unconstrained[{name}]",
          all(
            not b.get("required") and not b.get("properties")
            for b in body.get("anyOf", [])
          ),
        )
        # Read retains the shared schema's existing item requirement
        # and line IDs; the new source branches must not add constraints.
        op_items = [{"id": "line_123", **items[0]}] if op == "read" else items
        for label, payload, expected in (
          ("seed", complete if op == "complete" else {}, op == "complete"),
          ("items", {"line_items": op_items}, op != "complete"),
          ("cart_only", {"cart_id": "cart_abc123"}, False),
        ):
          valid, errors = v.validate_payload(
            payload,
            schema_path,
            "request",
            op,
            _SCHEMA_BASE,
            schema_def=schema_def,
          )
          _check(
            f"checkout_{op}[{name}/{label}]",
            valid == expected,
            f"valid={valid}, errors={errors}",
          )

  for op in ("create", "update"):
    cart = v.resolve_schema("shopping/cart", "request", op, _SCHEMA_BASE)
    _check(
      f"cart_{op}_line_items_required",
      "line_items" in cart.get("required", []),
    )
    valid, errors = v.validate_payload(
      {}, "shopping/cart", "request", op, _SCHEMA_BASE
    )
    _check(f"cart_{op}_missing_items_rejected", not valid, str(errors))

  response = v.load_scaffold(
    "shopping/checkout", "response", "read", _SCAFFOLDS_DIR
  )
  assert response is not None
  for op in ("create", "read", "update", "complete", "cancel"):
    base = v.resolve_schema("shopping/checkout", "response", op, _SCHEMA_BASE)
    cart = v.resolve_schema("shopping/cart", "response", op, _SCHEMA_BASE)
    for name, schema_path, schema_def, schema in (
      ("base", "shopping/checkout", None, base),
      ("cart_composed", "shopping/cart", "checkout", cart["$defs"]["checkout"]),
    ):
      body = schema if name == "base" else schema["allOf"][0]
      bodies = [schema] if name == "base" else schema["allOf"]
      _check(
        f"checkout_{op}_response_cart_id_projection[{name}]",
        all("cart_id" not in b.get("properties", {}) for b in bodies),
      )
      # Omitted contract fields remain tolerated as unknown extra properties.
      for cart_id in ("cart_abc123", None, 123):
        valid, errors = v.validate_payload(
          {**response, "cart_id": cart_id},
          schema_path,
          "response",
          op,
          _SCHEMA_BASE,
          schema_def=schema_def,
        )
        _check(
          f"checkout_{op}_response_unknown_cart_id[{name}/{cart_id!r}]",
          valid,
          str(errors),
        )
      _check(
        f"checkout_{op}_response_items_required[{name}]",
        "line_items" in body.get("required", []),
      )
      valid, errors = v.validate_payload(
        response,
        schema_path,
        "response",
        op,
        _SCHEMA_BASE,
        schema_def=schema_def,
      )
      _check(f"checkout_{op}_response_seed_valid[{name}]", valid, str(errors))
      missing_items = {
        k: value for k, value in response.items() if k != "line_items"
      }
      valid, errors = v.validate_payload(
        missing_items,
        schema_path,
        "response",
        op,
        _SCHEMA_BASE,
        schema_def=schema_def,
      )
      _check(
        f"checkout_{op}_response_missing_items_rejected[{name}]",
        not valid,
        str(errors),
      )


def test_totals_grand_total_non_negative() -> None:
  """Buyer-pays grand total must be >= 0; adjustments stay signed."""
  if not _has_ucp_schema():
    _skip("totals_grand_total_non_negative", "ucp-schema binary not on PATH")
    return

  checkout = v.load_scaffold(
    "shopping/checkout", "response", "read", _SCAFFOLDS_DIR
  )
  assert checkout is not None
  for name, totals, expected in (
    (
      "over_applied_discount",
      [
        {"type": "subtotal", "amount": 1500},
        {"type": "discount", "amount": -2000},
        {"type": "total", "amount": -500},
      ],
      False,
    ),
    (
      "zero_total",
      [
        {"type": "subtotal", "amount": 2500},
        {"type": "discount", "amount": -2500},
        {"type": "total", "amount": 0},
      ],
      True,
    ),
    (
      "normal_total",
      [
        {"type": "subtotal", "amount": 1500},
        {"type": "tax", "amount": 200},
        {"type": "total", "amount": 1700},
      ],
      True,
    ),
    (
      "custom_credit_overshoot",
      [
        {"type": "subtotal", "amount": 1500},
        {
          "type": "account_credit",
          "display_text": "Account Credit",
          "amount": -2000,
        },
        {"type": "total", "amount": -500},
      ],
      False,
    ),
  ):
    valid, errors = v.validate_payload(
      {**checkout, "totals": totals},
      "shopping/checkout",
      "response",
      "read",
      _SCHEMA_BASE,
    )
    _check(
      f"checkout_totals[{name}]",
      valid == expected,
      f"valid={valid}, errors={errors}",
    )

  order = v.load_scaffold("shopping/order", "response", "read", _SCAFFOLDS_DIR)
  assert order is not None
  valid, errors = v.validate_payload(
    {
      **order,
      "adjustments": [
        {
          "id": "adj_1",
          "type": "refund",
          "occurred_at": "2026-01-10T14:30:00Z",
          "status": "completed",
          "totals": [{"type": "total", "amount": -3000}],
        }
      ],
    },
    "shopping/order",
    "response",
    "read",
    _SCHEMA_BASE,
  )
  _check("order_adjustment_negative_total_valid", valid, str(errors))

  valid, errors = v.validate_payload(
    {
      **order,
      "totals": [
        {"type": "subtotal", "amount": 1500},
        {"type": "discount", "amount": -2000},
        {"type": "total", "amount": -500},
      ],
    },
    "shopping/order",
    "response",
    "read",
    _SCHEMA_BASE,
  )
  _check("order_totals_negative_total_rejected", not valid, str(errors))

  # totals.json is common, so every context that composes it gets the bound.
  negative = [
    {"type": "subtotal", "amount": 1500},
    {"type": "discount", "amount": -2000},
    {"type": "total", "amount": -500},
  ]
  zero = [
    {"type": "subtotal", "amount": 2500},
    {"type": "discount", "amount": -2500},
    {"type": "total", "amount": 0},
  ]
  for schema, place in (
    ("shopping/cart", "totals"),
    ("food/checkout", "totals"),
    ("lodging/booking", "totals"),
    ("lodging/booking", "stays[0].totals"),
  ):
    scaffold = v.load_scaffold(schema, "response", "read", _SCAFFOLDS_DIR)
    assert scaffold is not None
    for case, totals, expected in (
      ("negative_total_rejected", negative, False),
      ("zero_total_valid", zero, True),
    ):
      payload = json.loads(json.dumps(scaffold))
      if place == "totals":
        payload["totals"] = totals
      else:
        payload["stays"][0]["totals"] = totals
      valid, errors = v.validate_payload(
        payload, schema, "response", "read", _SCHEMA_BASE
      )
      _check(
        f"{schema}:{place}[{case}]",
        valid == expected,
        f"valid={valid}, errors={errors}",
      )


def test_resolve_schema_cache_key() -> None:
  """Resolved schemas are cached per schema root as well as schema identity."""
  original_run = v.subprocess.run
  calls: list[Path] = []

  def fake_run(*args: object, **kwargs: object) -> object:
    cwd = Path(str(kwargs["cwd"]))
    calls.append(cwd)
    return v.subprocess.CompletedProcess(
      args[0], 0, stdout=json.dumps({"schema_root": cwd.name}), stderr=""
    )

  v._schema_cache.clear()
  v.subprocess.run = fake_run
  try:
    with tempfile.TemporaryDirectory() as tmp:
      base_a = Path(tmp, "a", "schemas")
      base_b = Path(tmp, "b", "schemas")
      base_a.mkdir(parents=True)
      base_b.mkdir(parents=True)

      first = v.resolve_schema("shopping/checkout", "response", "read", base_a)
      cached = v.resolve_schema("shopping/checkout", "response", "read", base_a)
      second = v.resolve_schema("shopping/checkout", "response", "read", base_b)

    _check("schema_cache_same_base_hits", first == cached and len(calls) == 2)
    _check("schema_cache_separates_bases", first != second, f"got {second!r}")
  finally:
    v.subprocess.run = original_run
    v._schema_cache.clear()


def test_validate_payload_passes_def_flag() -> None:
  """def= and extension validation pass --def against the source schema file.

  Slicing a single entry out of a bundled schema's $defs strips sibling
  embedded resources (such as hoisted cyclic schemas in Draft 2020-12
  compound documents). Passing --def to `ucp-schema validate --schema`
  keeps the enclosing $defs in scope.
  """
  original_run = v.run_ucp_schema
  calls: list[list[str]] = []

  def fake_run(args: list[str], **kwargs: object) -> object:
    calls.append(args)
    if args[0] == "resolve":
      payload = {
        "name": "dev.ucp.shopping.checkout",
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "$defs": {"checkout": {"type": "object"}},
      }
      return v.subprocess.CompletedProcess(
        args, 0, stdout=json.dumps(payload), stderr=""
      )
    return v.subprocess.CompletedProcess(
      args, 0, stdout=json.dumps({"valid": True, "errors": []}), stderr=""
    )

  v._schema_cache.clear()
  v.run_ucp_schema = fake_run
  try:
    valid, errors = v.validate_payload(
      {"id": "c1"},
      "shopping/cart",
      "request",
      "create",
      _SCHEMA_BASE,
      schema_def="checkout",
    )
    _check("validate_payload_def_ok", valid and not errors, str(errors))
    _check(
      "validate_payload_def_uses_source_schema_and_flag",
      len(calls) == 1
      and calls[0][0] == "validate"
      and "--schema" in calls[0]
      and calls[0][calls[0].index("--schema") + 1]
      == str(_SCHEMA_BASE / "shopping/cart.json")
      and "--def" in calls[0]
      and calls[0][calls[0].index("--def") + 1] == "checkout",
      f"got {calls!r}",
    )

    calls.clear()
    ext_failures = v.validate_extensions(
      {"fulfillment": {}},
      "shopping/checkout",
      None,
      {"name": "dev.ucp.shopping.checkout"},
      "response",
      "read",
      _SCHEMA_BASE,
    )
    validate_calls = [c for c in calls if c[0] == "validate"]
    _check("validate_extensions_def_ok", not ext_failures, str(ext_failures))
    _check(
      "validate_extensions_passes_capability_def_flag",
      len(validate_calls) == 1
      and validate_calls[0][validate_calls[0].index("--schema") + 1]
      == str(_SCHEMA_BASE / "shopping/fulfillment.json")
      and "--def" in validate_calls[0]
      and validate_calls[0][validate_calls[0].index("--def") + 1]
      == "dev.ucp.shopping.checkout",
      f"got {calls!r}",
    )
  finally:
    v.run_ucp_schema = original_run
    v._schema_cache.clear()


def test_parallel_validation_keeps_order_and_single_resolve() -> None:
  """Concurrent blocks preserve document order and resolve once per key.

  Block results are reassembled in document order, so a failing block must
  still be reported at its authored position rather than at whatever time
  a worker finished. Resolution is shared across workers, so N blocks that
  name the same schema must still spawn exactly one resolve.
  """
  original_run = v.run_ucp_schema
  resolve_calls: list[str] = []
  import time

  def fake_run(args: list[str], **kwargs: object) -> object:
    if args[0] == "resolve":
      resolve_calls.append(args[1])
      # Widen the miss window: without a per-key lock every worker that
      # checked the cache before the first result landed resolves again.
      time.sleep(0.05)
      payload: dict = {"title": "Checkout", "type": "object"}
      return v.subprocess.CompletedProcess(
        args, 0, stdout=json.dumps(payload), stderr=""
      )
    return v.subprocess.CompletedProcess(
      args, 0, stdout=json.dumps({"valid": True, "errors": []}), stderr=""
    )

  def block(line: int) -> dict:
    return {
      "file": "docs/specification/x.md",
      "line": line,
      "content": "{}",
      "annotation": {
        "schema": "shopping/checkout",
        "direction": "response",
        "op": "read",
      },
      "error": None,
    }

  v._schema_cache.clear()
  v.run_ucp_schema = fake_run
  try:
    import concurrent.futures

    blocks = [block(line) for line in range(1, 17)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
      results = list(
        pool.map(
          lambda b: v.process_block(
            b, Path("source/schemas"), Path("scaffolds")
          ),
          blocks,
        )
      )

    _check(
      "parallel_resolve_once_per_key",
      len(resolve_calls) == 1,
      f"resolve spawned {len(resolve_calls)} times",
    )
    _check(
      "parallel_preserves_block_order",
      [r.line for r in results] == [b["line"] for b in blocks]
      and all(r.status == "ok" for r in results),
      f"got {[r.status for r in results]}",
    )
  finally:
    v.run_ucp_schema = original_run
    v._schema_cache.clear()


def test_schema_cache_independent_keys() -> None:
  """Different cold keys enter the resolver before either one completes."""
  import concurrent.futures
  import threading

  original_run = v.run_ucp_schema
  first_started = threading.Event()
  second_started = threading.Event()
  release_first = threading.Event()
  calls: list[str] = []

  def fake_run(args: list[str], **kwargs: object) -> object:
    calls.append(args[1])
    if args[1].endswith("first.json"):
      first_started.set()
      release_first.wait()
    else:
      second_started.set()
    return v.subprocess.CompletedProcess(
      args, 0, stdout='{"type": "object"}', stderr=""
    )

  v._schema_cache.clear()
  v.run_ucp_schema = fake_run
  try:
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
      first = pool.submit(
        v.resolve_schema, "first", "response", "read", Path("source/schemas")
      )
      try:
        _check("schema_cache_first_started", first_started.wait(timeout=10))
        second = pool.submit(
          v.resolve_schema, "second", "response", "read", Path("source/schemas")
        )
        _check(
          "schema_cache_independent_keys_overlap",
          second_started.wait(timeout=10),
        )
      finally:
        release_first.set()
      _check(
        "schema_cache_independent_results", first.result() == second.result()
      )
    _check("schema_cache_independent_calls", len(calls) == 2)
  finally:
    v.run_ucp_schema = original_run
    v._schema_cache.clear()


def test_schema_cache_hit_during_other_resolve() -> None:
  """Cached reads complete while a different key is still resolving."""
  import concurrent.futures
  import threading

  original_run = v.run_ucp_schema
  cold_started = threading.Event()
  release_cold = threading.Event()
  calls = []

  def fake_run(args: list[str], **kwargs: object) -> object:
    calls.append(args[1])
    if args[1].endswith("cold.json"):
      cold_started.set()
      release_cold.wait()
    return v.subprocess.CompletedProcess(
      args, 0, stdout='{"type": "object"}', stderr=""
    )

  v._schema_cache.clear()
  v.run_ucp_schema = fake_run
  try:
    base = Path("source/schemas")
    cached = v.resolve_schema("warm", "response", "read", base)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
      cold = pool.submit(v.resolve_schema, "cold", "response", "read", base)
      try:
        _check("schema_cache_cold_started", cold_started.wait(timeout=10))
        hit = pool.submit(v.resolve_schema, "warm", "response", "read", base)
        try:
          _check(
            "schema_cache_hit_not_blocked", hit.result(timeout=10) is cached
          )
        except concurrent.futures.TimeoutError:
          _check("schema_cache_hit_not_blocked", False)
      finally:
        release_cold.set()
      _check("schema_cache_cold_completed", cold.result() == cached)
    _check("schema_cache_hit_no_extra_resolve", len(calls) == 2)
  finally:
    release_cold.set()
    v.run_ucp_schema = original_run
    v._schema_cache.clear()


def test_schema_cache_failure_can_retry() -> None:
  """Failed resolves neither cache an error nor leave the key blocked."""
  original_run = v.run_ucp_schema
  calls = []

  def fake_run(args: list[str], **kwargs: object) -> object:
    calls.append(args)
    return v.subprocess.CompletedProcess(
      args,
      1 if len(calls) == 1 else 0,
      stdout='{"type": "object"}',
      stderr="failed",
    )

  v._schema_cache.clear()
  v.run_ucp_schema = fake_run
  try:
    try:
      v.resolve_schema("retry", "response", "read", Path("source/schemas"))
      _check("schema_cache_error_propagates", False)
    except RuntimeError as error:
      _check("schema_cache_error_propagates", "failed" in str(error))
    result = v.resolve_schema(
      "retry", "response", "read", Path("source/schemas")
    )
    _check(
      "schema_cache_failure_retry",
      result == {"type": "object"} and len(calls) == 2,
    )
    v.resolve_schema("retry", "response", "read", Path("source/schemas"))
    _check("schema_cache_retry_cached", len(calls) == 2)
  finally:
    v.run_ucp_schema = original_run
    v._schema_cache.clear()


# -----------------------------------------------------------
# JSONPath subset: bare, indexed and bracket-quoted segments
# -----------------------------------------------------------


def test_jsonpath_quoted_keys() -> None:
  """Keys that are not bare-legal are reachable in bracket-quoted form.

  UCP uses reverse-domain identifiers and scope tokens as object keys
  (`dev.ucp.common.identity_linking`, `dev.ucp.shopping.order:read`).
  Their dots and colons cannot appear in a bare segment, so extract=
  and target= must accept the quoted form to address them at all.
  """
  doc = {
    "capabilities": {
      "dev.ucp.common.identity_linking": [{"config": {"scopes": {}}}]
    },
    "config": {
      "scopes": {"dev.ucp.shopping.order:read": {"description": "d"}},
      "providers": {"com.example.attestor": [{"type": "wallet_attestation"}]},
    },
    "messages": [{"code": "identity_optional"}],
  }

  # Bare and indexed paths are unchanged.
  _check(
    "jsonpath_bare_unchanged",
    v.jsonpath_get(doc, "$.messages")[0]["code"] == "identity_optional",
  )
  _check(
    "jsonpath_index_unchanged",
    v.jsonpath_get(doc, "$.messages[0]")["code"] == "identity_optional",
  )
  _check("jsonpath_root_unchanged", v.jsonpath_get(doc, "$") is doc)

  # Dotted key, with and without a trailing index.
  _check(
    "jsonpath_quoted_dotted_key",
    v.jsonpath_get(doc, "$.config.providers['com.example.attestor'][0]")["type"]
    == "wallet_attestation",
  )
  _check(
    "jsonpath_quoted_capability_name",
    v.jsonpath_get(doc, "$.capabilities['dev.ucp.common.identity_linking'][0]")[
      "config"
    ]
    == {"scopes": {}},
  )

  # Colon-bearing scope token, and the double-quoted spelling.
  _check(
    "jsonpath_quoted_scope_token",
    v.jsonpath_get(doc, "$.config.scopes['dev.ucp.shopping.order:read']")[
      "description"
    ]
    == "d",
  )
  _check(
    "jsonpath_quoted_double_quotes",
    v.jsonpath_get(doc, '$.config.scopes["dev.ucp.shopping.order:read"]')[
      "description"
    ]
    == "d",
  )

  # target= writes through the same parser.
  target = {
    "config": {"providers": {"com.example.attestor": [{"type": "oauth2"}]}}
  }
  v.jsonpath_set(
    target,
    "$.config.providers['com.example.attestor'][0]",
    {"type": "wallet_attestation"},
  )
  _check(
    "jsonpath_set_quoted_key",
    target["config"]["providers"]["com.example.attestor"][0]["type"]
    == "wallet_attestation",
  )

  # Elision paths are reported as JSON Pointers against the same subset.
  _check(
    "jsonpath_pointer_quoted_key",
    v.jsonpath_to_pointer("$.config.providers['com.example.attestor'][0]")
    == "/config/providers/com.example.attestor/0",
  )

  # Unparsable segments still raise rather than silently mis-navigating.
  try:
    v.jsonpath_get(doc, "$.config.providers.com.example.attestor")
    _check("jsonpath_unquoted_dotted_key_raises", False, "expected KeyError")
  except KeyError:
    _check("jsonpath_unquoted_dotted_key_raises", True)


def test_pointer_escaping() -> None:
  """Quoted keys may hold `/` or `~`; pointers escape them per RFC 6901.

  ucp-schema reports error paths with `~` as `~0` and `/` as `~1`
  (`{"a/b": {"n": "x"}}` failing on `n` is reported at `/a~1b/n`), so
  elision paths built from target= and from elided keys must use the same
  form, or a suppressed error would be reported and vice versa.
  """
  _check(
    "pointer_escapes_slash",
    v.jsonpath_to_pointer("$.x['a/b'][0]") == "/x/a~1b/0",
  )
  _check(
    "pointer_escapes_tilde",
    v.jsonpath_to_pointer("$.x['c~d']") == "/x/c~0d",
  )
  # `~` first, so a literal `~1` in a key is not read back as `/`.
  _check(
    "pointer_escapes_tilde_before_slash",
    v.jsonpath_to_pointer("$['~1']") == "/~01",
  )
  _check(
    "pointer_leaves_dots_and_colons",
    v.jsonpath_to_pointer("$['dev.ucp.shopping.order:read']")
    == "/dev.ucp.shopping.order:read",
  )

  _, paths = v.strip_ellipsis({"a/b": "...", "c~d": {"n": "..."}})
  _check(
    "strip_ellipsis_escapes_keys",
    paths == {"/a~1b", "/c~0d/n"},
    f"got {sorted(paths)}",
  )

  # The two halves joined, as process_block does for target=, give the
  # path ucp-schema itself reports.
  target_pointer = v.jsonpath_to_pointer("$['a/b']")
  _, rel = v.strip_ellipsis({"n": "..."})
  _check(
    "pointer_joined_matches_validator_form",
    {f"{target_pointer}{r}" for r in rel} == {"/a~1b/n"},
  )


# -----------------------------------------------------------
# Main
# -----------------------------------------------------------


def main() -> int:
  """Run all contract tests and report. Exit 0 on pass, 1 on failure."""
  print("Running validate_examples contract tests...\n")
  test_layer1_to_layer2()
  test_handler_version_templates()
  test_text_reduction_preserves_strings()
  test_parse_example_keeps_sentinels()
  test_strip_ellipsis_records_paths()
  test_string_ellipsis_in_array()
  test_array_ellipsis_paths_use_stripped_indices()
  test_annotation_parsing()
  test_extract_blocks()
  test_reads_are_utf8()
  test_missing_binary_says_how_to_install()
  test_required_anyof_coverage()
  test_nested_allof_coverage()
  test_nested_allof_scaffold_coverage()
  test_scaffold_resolution()
  test_jsonpath_quoted_keys()
  test_pointer_escaping()
  test_resolve_schema_cache_key()
  test_validate_payload_passes_def_flag()
  test_parallel_validation_keeps_order_and_single_resolve()
  test_schema_cache_independent_keys()
  test_schema_cache_hit_during_other_resolve()
  test_schema_cache_failure_can_retry()
  test_process_block_integration()
  test_extension_validation()
  test_checkout_item_source_process_block()
  test_checkout_item_source()
  test_totals_grand_total_non_negative()
  return _report()


if __name__ == "__main__":
  sys.exit(main())
