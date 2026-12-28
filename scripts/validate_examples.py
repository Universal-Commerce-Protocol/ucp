#!/usr/bin/env python3
# cspell:ignore shema directon skiped
"""Validate JSON examples in UCP specification documentation.

UCP doc examples use a bespoke JSON capability set: strict JSON plus
authoring conveniences that are reduced to canonical JSON before
validation. This module owns that reduction and the validation that
follows.

The author-facing contract lives in docs/documentation/schema-authoring.md
under "Documenting JSON Examples". This docstring is the implementation
contract: a precise, normative description of what the code enforces.
The two MUST stay in sync.

================================================================
THE ANNOTATION CONTRACT
================================================================

Every ```json fenced block in the spec docs MUST be preceded by an
annotation comment:

    <!-- ucp:example schema=PATH [op=OP] [direction=DIR]
                     [extract=JSONPATH] [target=JSONPATH]
                     [def=NAME] -->
    <!-- ucp:example skip reason="..." -->

Defaults: op=read, direction=response.

Recognized attribute keys: schema, op, direction, extract, target,
def, skip, reason. Unknown keys are rejected (typo guard).

At most one annotation per block; multiple stacked annotations
before a fence are rejected. The annotation MUST appear on its own
line preceding the ```json fence; blank lines between are allowed,
any other intervening line clears the pending annotation.

Annotation comments inside any ``` ... ``` fenced block are ignored
(they are documentation of the contract, not real annotations).

Unannotated ```json blocks are hard failures.

================================================================
THE THREE LAYERS
================================================================

Layer 1 — Surface syntax. What authors write. Strict JSON plus:

  (a) Line comments        // to end of line
  (b) Template variables   {{ ucp_version }}, {{ gpay_handler_version }},
                           {{ shop_pay_handler_version }}
  (c) HTTP envelope        request/status line + headers + blank
                           line + body — body is extracted
  (d) Elision markers      bare `...` inside [] or {}
                           string "..." as a value
                           list ["..."]
                           object {"...": "..."}

Not supported: trailing commas, block comments /* */, JSON5
features (single quotes, unquoted keys, NaN, hex), interior list
ellipsis [a, ..., b], template variables other than the three version
variables above, HTTP methods other than GET/POST/PUT/PATCH/DELETE.

Layer 2 — Canonical form. RFC 8259 JSON, produced by reducing
Layer 1 via these stages, in order:

  1. unwrap_http_envelope        (c) → body only
  2. expand_templates            (b) → date substitution
  3. strip_line_comments         (a) → stripped
  4. lower_ellipsis_to_sentinels (d) → bare `...` becomes string
                                 "..." inside containers

The output is parsable by json.loads. Sentinels survive into
Layer 3.

Layer 3 — Semantic interpretation. Operates on the parsed tree:

  - If extract= is present, the indicated subtree is selected from
    the parsed displayed example before semantic validation.
    When extract= ends with the same path as target=, the displayed
    object around that path is also merged into the scaffold, so
    values shown next to the target are validated.

  JSONPath subset used by extract= and target=: dot-separated bare
  names with an optional array index (`$.a.b[0]`), plus bracket-quoted
  names for keys that are not bare-legal (`$.a['dev.ucp.common.x'][0]`).
  The quoted form is required for UCP's reverse-domain keys and scope
  tokens, whose dots and colons are otherwise read as separators.
  - Ellipsis sentinels are recorded as elided JSON Pointer paths,
    then removed from the tree.
  - Complete examples are deep-merged with scaffold values only for
    authored top-level fields. With target=, the example replaces a
    subtree in the full scaffold (a fixture per schema/op/direction).
  - Coverage walk: for each object in the example, verify every
    schema-required field is either present or elision-acknowledged;
    required-key anyOf alternatives must have at least one branch
    represented by authored keys before scaffold merge.
  - Direction walk: for response examples checked against a
    capability's root schema, any key the response view omits but a
    request view (create, update or complete) declares is a failure.
    Schemas are open, so `ucp-schema validate` accepts such keys; this
    catches a response that echoes a request-only field such as a
    payment instrument's `credential`.
  - Empty objects only bypass body validation for unscoped read/cancel
    requests, whose operations have no request body.
  - The merged payload is validated by `ucp-schema validate`.
  - Extension fields: if the payload carries a top-level field that
    the annotated capability does not declare but an extension
    composes onto it (under the extension's $defs/<capability name>,
    e.g. checkout `fulfillment`), the payload is also validated
    against that extension's composed schema. Capability schemas are
    open, so without this such fields would go unchecked.
  - Validation errors whose path is an elided path (or descendant)
    are suppressed.

================================================================
KNOWN LIMITATIONS
================================================================

  - The literal three-character string "..." cannot appear in an
    example as actual data — it is reserved as the elision sentinel.

================================================================
CLI
================================================================

  validate_examples.py --schema-base source/schemas/
  validate_examples.py --schema-base source/schemas/ --file FILE
  validate_examples.py --schema-base source/schemas/ --jobs 8
  validate_examples.py --schema-base source/schemas/ --audit

Exit codes: 0 if all pass or skip; 1 if any block fails or errors.

Block validation is independent per example, and each one shells out to
ucp-schema. They are therefore validated concurrently, with results
reassembled in document order so reporting and exit codes are unchanged
for any --jobs value.
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import date
from pathlib import Path

# -----------------------------------------------------------
# Constants
# -----------------------------------------------------------

# any valid YYYY-MM-DD satisfies the pattern
UCP_VERSION_PLACEHOLDER = "2026-08-25"

ANNOTATION_RE = re.compile(r"^(\s*)<!--\s*ucp:example\s+(.*?)\s*-->")
# The language is the first word of the info string. Anything after it
# (for example the attribute list in ```json {.yaml .no-copy}) does not
# change what the block is, so it must not hide the fence.
FENCE_OPEN_RE = re.compile(r"^(\s*)```json(?:\s+[^`]*)?$")
FENCE_CLOSE_RE = re.compile(r"^(\s*)```\s*$")
# Any fenced code block (json or otherwise). Annotations inside such
# blocks are documentation of the contract, not real annotations. An info
# string cannot contain a backtick, so a line that starts with an inline
# code span (```x``` and then prose) does not open a fence.
FENCE_ANY_OPEN_RE = re.compile(r"^(\s*)```([^\s`]*)(?:\s+[^`]*)?$")

# Recognized annotation attribute keys. Unknown keys are rejected at
# parse time to catch typos like `shema=` or `directon=`.
_KNOWN_ATTRS = frozenset(
  {"schema", "op", "direction", "extract", "target", "def"}
)

# `skip` must appear as a whole word. A prefix match would let a typo such as
# `skiped` or `skip_the_check` silently disable validation for that example.
_SKIP_RE = re.compile(r"skip\b")

# -----------------------------------------------------------
# Annotation parsing
# -----------------------------------------------------------


def parse_annotation(text: str) -> dict:
  """Parse annotation attributes from the comment body.

  Returns a dict of attribute key/values. Defaults op=read,
  direction=response are applied. Unknown attribute keys are
  reported via a reserved "_error" key (consumed by process_block).
  """
  text = text.strip()
  if _SKIP_RE.match(text):
    reason_match = re.search(r'reason="([^"]+)"', text)
    if reason_match is None:
      return {
        "_error": (
          'skip annotation requires a non-empty reason="..." '
          "so every skipped example stays auditable"
        )
      }
    return {
      "skip": True,
      "reason": reason_match.group(1),
    }
  attrs: dict = {}
  unknown: list[str] = []
  for m in re.finditer(r'(\w+)=(?:"([^"]+)"|(\S+))', text):
    key = m.group(1)
    value = m.group(2) if m.group(2) is not None else m.group(3)
    if key in _KNOWN_ATTRS:
      attrs[key] = value
    else:
      unknown.append(key)
  if unknown:
    attrs["_error"] = (
      f"unknown annotation attribute(s): {', '.join(sorted(set(unknown)))}"
      f" — recognized keys: {', '.join(sorted(_KNOWN_ATTRS))}"
    )
  attrs.setdefault("op", "read")
  attrs.setdefault("direction", "response")
  return attrs


# -----------------------------------------------------------
# Markdown extraction
# -----------------------------------------------------------


def extract_blocks(filepath: Path) -> list[dict]:
  """Extract ```json blocks with their annotations.

  Tracks non-json fence state so annotation comments inside other
  fenced blocks (e.g. the contract documentation in schema-authoring.md)
  are not parsed as real annotations.

  Detects stacked annotations — two ucp:example comments before a
  fence with no intervening fence — and emits an error block for the
  second one. Per contract, at most one annotation per block.
  """
  lines = filepath.read_text(encoding="utf-8").splitlines()
  blocks: list[dict] = []
  i = 0
  pending_annotation = None
  pending_annotation_line = 0

  while i < len(lines):
    line = lines[i]

    # JSON fence opening — collect content until matching close
    json_match = FENCE_OPEN_RE.match(line)
    if json_match:
      fence_indent = json_match.group(1)
      content_lines: list[str] = []
      start_line = i + 1
      i += 1
      while i < len(lines):
        close_match = FENCE_CLOSE_RE.match(lines[i])
        if close_match and len(close_match.group(1)) <= len(fence_indent):
          break
        # Strip indent prefix from content
        content_line = lines[i]
        if fence_indent and content_line.startswith(fence_indent):
          content_line = content_line[len(fence_indent) :]
        content_lines.append(content_line)
        i += 1

      blocks.append(
        {
          "file": str(filepath),
          "line": start_line,
          "content": "\n".join(content_lines),
          "annotation": pending_annotation,
        }
      )
      pending_annotation = None
      pending_annotation_line = 0
      i += 1
      continue

    # Non-JSON fence — skip its contents entirely. Annotations inside
    # are documentation, not directives. Any pending annotation is
    # cleared because a fence isn't a valid carrier for it.
    any_fence_match = FENCE_ANY_OPEN_RE.match(line)
    if any_fence_match:
      fence_indent = any_fence_match.group(1)
      pending_annotation = None
      pending_annotation_line = 0
      i += 1
      while i < len(lines):
        close_match = FENCE_CLOSE_RE.match(lines[i])
        if close_match and len(close_match.group(1)) <= len(fence_indent):
          i += 1  # consume the close
          break
        i += 1
      continue

    # Annotation comment (only outside fences — fence cases handled above)
    ann_match = ANNOTATION_RE.match(line)
    if ann_match:
      if pending_annotation is not None:
        # Stacked annotation: emit an error block for the second one.
        blocks.append(
          {
            "file": str(filepath),
            "line": i + 1,
            "content": "",
            "annotation": None,
            "error": (
              f"multiple stacked annotations before fence "
              f"(previous at line {pending_annotation_line})"
            ),
          }
        )
      pending_annotation = parse_annotation(ann_match.group(2))
      pending_annotation_line = i + 1
      i += 1
      continue

    # Non-blank, non-annotation, non-fence line clears pending
    if pending_annotation and line.strip():
      pending_annotation = None
      pending_annotation_line = 0

    i += 1

  return blocks


# -----------------------------------------------------------
# Layer 1 → Layer 2: text reduction stages
# -----------------------------------------------------------

# Recognized HTTP methods for envelope detection. Other methods
# (OPTIONS, HEAD, CONNECT, TRACE) are not recognized — a block
# starting with one would parse as JSON and fail.
HTTP_METHOD_RE = re.compile(r"^(GET|POST|PUT|PATCH|DELETE)\s|^HTTP/")


def unwrap_http_envelope(content: str) -> str:
  """Stage 1. Extract JSON body after blank line in HTTP blocks."""
  first_line = content.lstrip().split("\n")[0]
  if HTTP_METHOD_RE.match(first_line):
    parts = content.split("\n\n", 1)
    if len(parts) == 2:
      return parts[1].strip()
  return content


_HANDLER_VERSION_NAMES = ("gpay_handler_version", "shop_pay_handler_version")


def _handler_version(name: str, config_path: Path) -> str:
  """Read one quoted date scalar directly under mkdocs.yml's extra block.

  This deliberately supports only the provider-version declarations, not
  arbitrary YAML or template evaluation, keeping the validator stdlib-only.
  """
  in_extra = False
  values = []
  for line in config_path.read_text(encoding="utf-8").splitlines():
    if line == "extra:":
      in_extra = True
      continue
    if in_extra and line and not line.startswith((" ", "#")):
      in_extra = False
    if in_extra and line.startswith(f"  {name}:"):
      values.append(line.split(":", 1)[1].strip())
  if len(values) != 1:
    raise ValueError(f"{config_path}: extra.{name} must be defined once")
  match = re.fullmatch(r"([\"'])(\d{4}-\d{2}-\d{2})\1\s*(?:#.*)?", values[0])
  if match is None:
    raise ValueError(f"{config_path}: extra.{name} must be a quoted date")
  version = match[2]
  date.fromisoformat(version)
  return version


def expand_templates(content: str, config_path: Path | None = None) -> str:
  """Stage 2. Substitute the three allowlisted version variables.

  UCP uses a valid date placeholder. Provider versions come from mkdocs.yml,
  matching the rendered site without coupling them to the UCP version.
  Other template variables remain unchanged.
  """
  content = content.replace("{{ ucp_version }}", UCP_VERSION_PLACEHOLDER)
  config_path = (
    config_path or Path(__file__).resolve().parent.parent / "mkdocs.yml"
  )
  for name in _HANDLER_VERSION_NAMES:
    token = "{{ " + name + " }}"
    if token in content:
      content = content.replace(token, _handler_version(name, config_path))
  return content


# Match quoted strings first so authoring syntax never rewrites their contents.
_JSON_STRING_PATTERN = r'"(?:[^"\\\n]|\\[^\n])*"'
_LINE_COMMENT_RE = re.compile(rf"{_JSON_STRING_PATTERN}|//[^\n]*")


def strip_line_comments(content: str) -> str:
  """Stage 3. Strip // line comments outside string literals."""
  content = _LINE_COMMENT_RE.sub(
    lambda match: "" if match[0].startswith("//") else match[0], content
  )
  return "\n".join(line.rstrip() for line in content.split("\n"))


# Bare ... inside an otherwise-empty [] or {} container. Authors
# write `[ ... ]` and `{ ... }` to mean "non-empty container,
# contents elided." These are converted to string-sentinel form
# (`["..."]`, `{"...": "..."}`) so json.loads accepts them; the
# Layer 3 walker recognizes the sentinels as elision markers.
#
# The string-sentinel form is also accepted directly. Interior bare
# dots (e.g. `[1, ..., 3]`) are not supported — only whole-container
# bare-dot ellipsis. For partial elision use the string form
# (`[1, "...", 3]`).
_BARE_ELLIPSIS_RE = re.compile(
  rf"{_JSON_STRING_PATTERN}|(?P<array>\[\s*\.\.\.\s*\])"
  r"|(?P<object>\{\s*\.\.\.\s*\})"
)


def lower_ellipsis_to_sentinels(content: str) -> str:
  """Stage 4. Lower bare `...` outside strings to string-sentinel form."""

  def replace(match: re.Match) -> str:
    if match.group("array") is not None:
      return match[0].replace("...", '"..."', 1)
    if match.group("object") is not None:
      return match[0].replace("...", '"...": "..."', 1)
    return match[0]

  return _BARE_ELLIPSIS_RE.sub(replace, content)


def reduce_to_canonical_json(raw: str) -> str:
  """Layer 1 → Layer 2. Reduce authoring syntax to strict JSON.

  Applies the four authoring conveniences in order; provider version
  templates read their published dates from mkdocs.yml. Output is
  parsable by json.loads. String-sentinel "..." survives into
  Layer 3 and is interpreted there as an elision marker.
  """
  raw = unwrap_http_envelope(raw)
  raw = expand_templates(raw)
  raw = strip_line_comments(raw)
  raw = lower_ellipsis_to_sentinels(raw)
  return raw


def _is_ellipsis(value) -> bool:
  """Check if a value is a recognized ellipsis marker."""
  return (
    value == "..."
    or (isinstance(value, list) and len(value) == 1 and value[0] == "...")
    or (isinstance(value, dict) and value == {"...": "..."})
  )


def escape_pointer_token(token: str) -> str:
  """Escape one JSON Pointer reference token (RFC 6901, section 3).

  `~` becomes `~0` and `/` becomes `~1`, in that order. ucp-schema reports
  validation error paths in this form, so elision paths must match it.
  """
  return token.replace("~", "~0").replace("/", "~1")


def strip_ellipsis(obj, _path="", _paths=None):
  """Replace ellipsis markers with empty defaults.

  Returns (cleaned_obj, ellipsis_paths) where ellipsis_paths
  is a set of JSON Pointer paths that were ellipsis-marked.
  Validation errors at these paths are suppressed.
  """
  if _paths is None:
    _paths = set()

  if isinstance(obj, dict):
    result = {}
    for k, v in obj.items():
      child_path = f"{_path}/{escape_pointer_token(k)}"
      if v == "...":
        _paths.add(child_path)
        continue
      elif isinstance(v, list) and v == ["..."]:
        _paths.add(child_path)
        result[k] = []
      elif isinstance(v, dict) and v == {"...": "..."}:
        _paths.add(child_path)
        result[k] = {}
      else:
        result[k] = strip_ellipsis(v, child_path, _paths)
    return result if _path else (result, _paths)
  elif isinstance(obj, list):
    # Child paths use the post-strip index — the position the item
    # occupies in the payload the validator sees. Removed sentinels
    # shift later items left, so the source index would point at the
    # wrong element (or suppress a real error on a shifted sibling).
    items = []
    for item in obj:
      if item == "...":
        continue
      items.append(strip_ellipsis(item, f"{_path}/{len(items)}", _paths))
    return items if _path else (items, _paths)
  return obj if _path else (obj, _paths)


# -----------------------------------------------------------
# JSONPath navigation (minimal subset)
# -----------------------------------------------------------

_BARE_SEGMENT_RE = re.compile(r"\w+")
_QUOTED_SEGMENT_RE = re.compile(r"\[(['\"])(.*?)\1\]")
_INDEX_RE = re.compile(r"\[(\d+)\]")


def split_path(path: str) -> list[tuple[str, str | None]]:
  """Tokenize the supported JSONPath subset into (name, index) pairs.

  Bare names are dot-separated (`$.a.b`) and may carry a single array
  index (`$.a[0]`). Names that are not bare-legal are written in
  bracket-quoted form (`$.a['x.y'][0]`), required for the
  reverse-domain identifiers and scope tokens UCP uses as object keys,
  such as `dev.ucp.common.identity_linking` and
  `dev.ucp.shopping.order:read`, whose dots and colons would otherwise
  be read as path separators or fail to match.

  Raises KeyError on an unparsable segment.
  """
  segments: list[tuple[str, str | None]] = []
  pos = 1 if path.startswith("$") else 0
  while pos < len(path):
    if path[pos] == ".":
      pos += 1
      continue
    quoted = _QUOTED_SEGMENT_RE.match(path, pos)
    if quoted:
      name = quoted.group(2)
      pos = quoted.end()
    else:
      bare = _BARE_SEGMENT_RE.match(path, pos)
      if not bare:
        raise KeyError(path[pos:])
      name = bare.group(0)
      pos = bare.end()
    index = None
    indexed = _INDEX_RE.match(path, pos)
    if indexed:
      index = indexed.group(1)
      pos = indexed.end()
    segments.append((name, index))
  return segments


def jsonpath_to_pointer(path: str) -> str:
  """Convert the supported JSONPath subset to a JSON Pointer prefix."""
  if path == "$":
    return ""
  try:
    segments = split_path(path)
  except KeyError:
    return ""
  pointer_parts: list[str] = []
  for name, idx in segments:
    pointer_parts.append(escape_pointer_token(name))
    if idx is not None:
      pointer_parts.append(idx)
  return "".join(f"/{part}" for part in pointer_parts)


def jsonpath_get(obj, path: str):
  """Get a value from an object using the supported JSONPath subset."""
  if path == "$":
    return obj
  current = obj
  for name, idx in split_path(path):
    current = current[name]
    if idx is not None:
      current = current[int(idx)]
  return current


def enclosing_object(obj, extract_path: str, target_path: str | None):
  """Return the displayed object that target= is relative to, if any."""
  if not target_path:
    return None
  ext, tgt = split_path(extract_path), split_path(target_path)
  if not tgt or len(ext) < len(tgt) or ext[-len(tgt) :] != tgt:
    return None
  host = obj
  for name, idx in ext[: -len(tgt)]:
    host = host[name]
    if idx is not None:
      host = host[int(idx)]
  return host if isinstance(host, dict) else None


def jsonpath_set(obj: dict, path: str, value):
  """Set a value at a JSONPath. Mutates obj."""
  segments = split_path(path)
  current = obj
  for name, idx in segments[:-1]:
    current = current[name]
    if idx is not None:
      current = current[int(idx)]
  name, idx = segments[-1]
  if idx is not None:
    current[name][int(idx)] = value
  else:
    current[name] = value


def jsonpath_get_schema(schema: dict, path: str) -> dict:
  """Navigate a JSON Schema to the sub-schema at path."""
  current = schema
  for name, idx in split_path(path):
    # Resolve through allOf to find properties
    current = _get_property_schema(current, name)
    if current is None:
      return {}
    if idx is not None:
      current = current.get("items", {})
  return current


# -----------------------------------------------------------
# Deep merge
# -----------------------------------------------------------


def deep_merge(scaffold: dict, example: dict) -> dict:
  """Merge example into scaffold.

  Example fields win. Objects recurse, arrays replace.
  """
  if isinstance(scaffold, dict) and isinstance(example, dict):
    result = dict(scaffold)
    for key, value in example.items():
      if (
        key in result
        and isinstance(result[key], dict)
        and isinstance(value, dict)
      ):
        result[key] = deep_merge(result[key], value)
      else:
        result[key] = value
    return result
  return example


# -----------------------------------------------------------
# Coverage walker
# -----------------------------------------------------------


def _collect_required(schema: dict) -> set[str]:
  """Collect required fields recursively through allOf branches."""
  required = set(schema.get("required", []))
  for branch in schema.get("allOf", []):
    if isinstance(branch, dict):
      required |= _collect_required(branch)
  return required


def _collect_required_alternatives(schema: dict) -> list[list[set[str]]]:
  """Collect required-key anyOf alternatives through nested allOf."""
  alternatives = []
  if "anyOf" in schema:
    alternatives.append(
      [
        _collect_required(branch) if isinstance(branch, dict) else set()
        for branch in schema["anyOf"]
        if branch is not False
      ]
    )
  for branch in schema.get("allOf", []):
    if isinstance(branch, dict):
      alternatives.extend(_collect_required_alternatives(branch))
  return alternatives


def _collect_properties(schema: dict) -> dict:
  """Collect properties recursively through allOf branches."""
  props = dict(schema.get("properties", {}))
  for branch in schema.get("allOf", []):
    if isinstance(branch, dict):
      props.update(_collect_properties(branch))
  return props


def _get_property_schema(schema: dict, key: str) -> dict | None:
  """Get schema for a property, resolving allOf."""
  props = _collect_properties(schema)
  return props.get(key)


def _resolve_discriminator(schema: dict, value) -> dict:
  """Select matching oneOf branch via discriminator."""
  if not isinstance(value, dict):
    return schema
  disc = schema.get("discriminator", {})
  disc_key = disc.get("propertyName")
  if not disc_key or disc_key not in value:
    return schema
  disc_val = value[disc_key]
  for branch in schema.get("oneOf", []):
    branch_props = _collect_properties(branch)
    const = branch_props.get(disc_key, {}).get("const")
    if const == disc_val:
      return branch
  return schema


def check_coverage(example, schema: dict, path: str = "$") -> list[str]:
  """Verify required fields are present or elided."""
  errors: list[str] = []

  # Guard: skip self-references
  if "$ref" in schema and schema["$ref"] == "#":
    return errors

  # Object coverage
  if isinstance(example, dict):
    obj_type = schema.get("type")
    # Schemas without explicit "type" but with properties or required-key
    # alternatives are still objects for authored-key coverage.
    has_object_shape = (
      obj_type == "object"
      or "properties" in schema
      or bool(_collect_properties(schema))
      or bool(_collect_required(schema))
      or bool(_collect_required_alternatives(schema))
    )
    if has_object_shape:
      required = _collect_required(schema)
      present = set(example.keys())
      missing = required - present
      for field in sorted(missing):
        errors.append(f'{path}: missing required field "{field}"')

      for alternatives in _collect_required_alternatives(schema):
        # A branch without required keys imposes no authored-key coverage
        # constraint (as in non-create operation projections).
        if any(not required_keys for required_keys in alternatives):
          continue
        if not any(required_keys <= present for required_keys in alternatives):
          choices = " or ".join(
            "+".join(sorted(required_keys)) for required_keys in alternatives
          )
          errors.append(
            f"{path}: missing required field alternative ({choices})"
          )

      # Recurse into non-ellipsis fields
      for key, value in example.items():
        if _is_ellipsis(value):
          continue
        prop_schema = _get_property_schema(schema, key)
        if prop_schema is None:
          continue
        # Handle oneOf with discriminator
        if "oneOf" in prop_schema:
          prop_schema = _resolve_discriminator(prop_schema, value)
        errors += check_coverage(
          value,
          prop_schema,
          f"{path}.{key}",
        )

  # Array coverage: check each real element
  elif isinstance(example, list):
    items_schema = schema.get("items", {})
    # Also check allOf for items
    for branch in schema.get("allOf", []):
      if "items" in branch:
        items_schema = branch["items"]
        break
    for i, item in enumerate(example):
      if _is_ellipsis(item):
        continue
      item_schema = items_schema
      # Handle oneOf discriminator on items
      if "oneOf" in item_schema:
        item_schema = _resolve_discriminator(item_schema, item)
      errors += check_coverage(
        item,
        item_schema,
        f"{path}[{i}]",
      )

  return errors


# -----------------------------------------------------------
# Direction-omitted field check
# -----------------------------------------------------------

# Operations whose request view carries a body. A field a response example
# shows that no request view declares is not a direction leak; only fields
# the request view declares and the response view omits are.
REQUEST_BODY_OPS = ("create", "update", "complete")


def _items_schema(schema: dict) -> dict:
  """Return the items schema of an array schema, looking through allOf."""
  if "items" in schema:
    return schema["items"]
  for branch in schema.get("allOf", []):
    if isinstance(branch, dict) and "items" in branch:
      return branch["items"]
  return {}


def check_direction_omits(
  example,
  schema: dict,
  opposite: dict,
  direction: str,
  path: str = "$",
) -> list[str]:
  """Flag keys the example's direction omits but the opposite declares.

  `ucp_request`/`ucp_response: "omit"` removes a field from one direction's
  view. Open schemas (additionalProperties: true) still accept the field, so
  schema validation alone lets an example carry it, e.g. a response that
  echoes a payment credential. This walks the example alongside both
  resolved views and reports such keys.
  """
  errors: list[str] = []
  if not isinstance(schema, dict) or not isinstance(opposite, dict):
    return errors
  if "oneOf" in schema:
    schema = _resolve_discriminator(schema, example)
  if "oneOf" in opposite:
    opposite = _resolve_discriminator(opposite, example)

  if isinstance(example, dict):
    props = _collect_properties(schema)
    opposite_props = _collect_properties(opposite)
    if not props and not opposite_props:
      return errors
    other = "request" if direction == "response" else "response"
    for key, value in example.items():
      if _is_ellipsis(value):
        continue
      if key not in props:
        if key in opposite_props:
          errors.append(
            f'{path}.{key}: "{key}" is omitted from {direction}s'
            f" (declared only in {other}s)"
          )
        continue
      if key in opposite_props:
        errors += check_direction_omits(
          value, props[key], opposite_props[key], direction, f"{path}.{key}"
        )
  elif isinstance(example, list):
    items = _items_schema(schema)
    opposite_items = _items_schema(opposite)
    for i, item in enumerate(example):
      if _is_ellipsis(item):
        continue
      errors += check_direction_omits(
        item, items, opposite_items, direction, f"{path}[{i}]"
      )
  return errors


def has_undeclared_keys(example, schema: dict) -> bool:
  """Whether the example carries a key the schema does not declare.

  Lets the direction check skip resolving request views for the common
  case where every authored key is declared by the response view.
  """
  if not isinstance(schema, dict):
    return False
  if "oneOf" in schema:
    schema = _resolve_discriminator(schema, example)
  if isinstance(example, dict):
    props = _collect_properties(schema)
    if not props:
      return False
    for key, value in example.items():
      if _is_ellipsis(value):
        continue
      if key not in props or has_undeclared_keys(value, props[key]):
        return True
  elif isinstance(example, list):
    items = _items_schema(schema)
    return any(
      has_undeclared_keys(item, items)
      for item in example
      if not _is_ellipsis(item)
    )
  return False


def resolve_request_views(schema_path: str, schema_base: Path) -> list[dict]:
  """Resolve the request view of every operation that has a request body."""
  views = []
  for op in REQUEST_BODY_OPS:
    try:
      views.append(resolve_schema(schema_path, "request", op, schema_base))
    except RuntimeError:
      continue
  return views


# -----------------------------------------------------------
# Schema resolution (cached)
# -----------------------------------------------------------

_schema_cache: dict[tuple, dict] = {}
_schema_cache_lock = threading.Lock()
_schema_key_locks: dict[tuple, threading.Lock] = {}

UCP_SCHEMA_MISSING = (
  "ucp-schema not found on PATH. Install it with"
  " `cargo install ucp-schema` (see AGENTS.md)."
)


def run_ucp_schema(args: list[str], **kwargs) -> subprocess.CompletedProcess:
  """Run the ucp-schema binary, or explain how to get it.

  Without this, a contributor who has not installed the binary sees a
  FileNotFoundError traceback rather than the install line that AGENTS.md
  already documents.

  ucp-schema always writes UTF-8, so decode it as UTF-8 rather than by the
  locale: schemas under source/schemas/ carry em dashes and section signs,
  and a cp1252 machine would otherwise fail on the bytes that carry them.
  """
  if kwargs.get("text"):
    kwargs.setdefault("encoding", "utf-8")
  try:
    return subprocess.run(["ucp-schema", *args], **kwargs)
  except FileNotFoundError:
    raise RuntimeError(UCP_SCHEMA_MISSING) from None


def resolve_schema(
  schema_path: str,
  direction: str,
  op: str,
  schema_base: Path,
) -> dict:
  """Resolve a schema via ucp-schema, with caching."""
  key = (schema_base.resolve(), schema_path, direction, op)
  with _schema_cache_lock:
    if key in _schema_cache:
      return _schema_cache[key]
    key_lock = _schema_key_locks.setdefault(key, threading.Lock())

  # Only equal keys share an in-flight resolver; unrelated schemas may
  # resolve concurrently and cached reads never wait for their subprocesses.
  with key_lock:
    with _schema_cache_lock:
      if key in _schema_cache:
        return _schema_cache[key]

    full_path = schema_base / f"{schema_path}.json"
    result = run_ucp_schema(
      [
        "resolve",
        str(full_path),
        f"--{direction}",
        "--op",
        op,
        "--bundle",
        "--pretty",
      ],
      capture_output=True,
      text=True,
      cwd=str(schema_base.parent),
    )
    if result.returncode != 0:
      raise RuntimeError(
        f"ucp-schema resolve failed for"
        f" {schema_path} ({direction}/{op}):"
        f" {result.stderr.strip()}"
      )
    schema = json.loads(result.stdout)
    with _schema_cache_lock:
      _schema_cache[key] = schema
    return schema


# -----------------------------------------------------------
# Payload validation via ucp-schema
# -----------------------------------------------------------


def validate_payload(
  payload: dict,
  schema_path: str,
  direction: str,
  op: str,
  schema_base: Path,
  schema_def: str | None = None,
) -> tuple[bool, list[dict]]:
  """Validate a payload via ucp-schema validate."""
  full_schema = schema_base / f"{schema_path}.json"
  with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
    json.dump(payload, f)
    tmp_path = f.name

  try:
    args = [
      "validate",
      tmp_path,
      "--schema",
      str(full_schema),
      f"--{direction}",
      "--op",
      op,
    ]
    if schema_def:
      args.extend(["--def", schema_def])
    args.append("--json")
    result = run_ucp_schema(
      args,
      capture_output=True,
      text=True,
      cwd=str(schema_base.parent),
    )
    if result.stdout.strip():
      output = json.loads(result.stdout)
      return (
        output.get("valid", False),
        output.get("errors", []),
      )
    # No JSON output — non-zero exit is an error
    if result.returncode != 0:
      return False, [
        {
          "path": "",
          "message": result.stderr.strip(),
        }
      ]
    return True, []
  finally:
    Path(tmp_path).unlink()


# -----------------------------------------------------------
# Extension validation
# -----------------------------------------------------------

_extension_cache: dict[Path, tuple[dict, dict]] = {}
_extension_cache_lock = threading.Lock()


def load_extensions(schema_base: Path) -> tuple[dict, dict]:
  """Index capabilities and the extensions that compose onto them.

  Returns (capabilities, extensions). capabilities maps a capability
  name (e.g. dev.ucp.shopping.checkout) to its schema path. extensions
  maps a capability name to (schema path, added fields) for every other
  schema that composes onto it under $defs/<capability name>, where
  added fields are the properties the extension's own allOf branches
  declare.
  """
  key = schema_base.resolve()
  with _extension_cache_lock:
    if key in _extension_cache:
      return _extension_cache[key]

    schemas = {}
    for path in sorted(schema_base.rglob("*.json")):
      rel = path.relative_to(schema_base).with_suffix("").as_posix()
      schemas[rel] = json.loads(path.read_text(encoding="utf-8"))

    capabilities = {
      schema["name"]: rel
      for rel, schema in schemas.items()
      if str(schema.get("name", "")).startswith("dev.ucp.")
    }
    extensions: dict[str, list[tuple[str, frozenset[str]]]] = {}
    for rel, schema in schemas.items():
      for name, composed in schema.get("$defs", {}).items():
        if name not in capabilities or capabilities[name] == rel:
          continue
        added = set(composed.get("properties", {}))
        for branch in composed.get("allOf", []):
          if "$ref" not in branch:
            added.update(branch.get("properties", {}))
        if added:
          extensions.setdefault(name, []).append((rel, frozenset(added)))

    _extension_cache[key] = (capabilities, extensions)
    return capabilities, extensions


def validate_extensions(
  payload: dict,
  schema_path: str,
  schema_def: str | None,
  resolved: dict,
  direction: str,
  op: str,
  schema_base: Path,
) -> list[tuple[str, list[dict]]]:
  """Validate a payload against each extension whose fields it carries.

  Capability schemas are open, so a field that only an extension
  declares (e.g. checkout `fulfillment`) passes validation against the
  capability unchecked. When the payload carries such a field, it is
  also validated against that extension's composed schema. Fields the
  capability itself declares (e.g. `payment`, `buyer`) do not trigger
  this, since the capability already validates them.

  Returns (extension schema path, errors) for each failing extension.
  """
  if not isinstance(payload, dict):
    return []
  capabilities, extensions = load_extensions(schema_base)
  if schema_def:
    capability = schema_def if schema_def in capabilities else None
  else:
    capability = resolved.get("name")
  if capability not in extensions:
    return []

  base = resolve_schema(capabilities[capability], direction, op, schema_base)
  declared = set(base.get("properties", {}))

  failures = []
  for ext_path, added in extensions[capability]:
    if ext_path == schema_path and schema_def == capability:
      continue
    if not (added - declared) & payload.keys():
      continue
    valid, errors = validate_payload(
      payload,
      ext_path,
      direction,
      op,
      schema_base,
      schema_def=capability,
    )
    if not valid:
      failures.append((ext_path, errors))
  return failures


# -----------------------------------------------------------
# Scaffold loading
# -----------------------------------------------------------


def load_scaffold(
  schema_path: str,
  direction: str,
  op: str,
  scaffolds_dir: Path,
) -> dict | None:
  """Load scaffold fixture for a schema+direction+op."""
  # Try specific: checkout_request_create.json
  name = schema_path.replace("/", "_")
  specific = scaffolds_dir / f"{name}_{direction}_{op}.json"
  if specific.exists():
    return json.loads(specific.read_text(encoding="utf-8"))

  # Try direction-only: checkout_response.json
  dir_only = scaffolds_dir / f"{name}_{direction}.json"
  if dir_only.exists():
    return json.loads(dir_only.read_text(encoding="utf-8"))

  # Try generic: checkout.json
  generic = scaffolds_dir / f"{name}.json"
  if generic.exists():
    return json.loads(generic.read_text(encoding="utf-8"))

  return None


# -----------------------------------------------------------
# Main pipeline
# -----------------------------------------------------------


class Result:
  """Outcome of validating a single JSON block."""

  def __init__(
    self,
    file: str,
    line: int,
    status: str,
    message: str = "",
    annotation: dict | None = None,
  ) -> None:
    """Initialize a validation result."""
    self.file = file
    self.line = line
    self.status = status
    self.message = message
    self.annotation = annotation or {}

  def __str__(self) -> str:
    """Format result as a human-readable line."""
    rel = self.file
    schema_info = ""
    if self.annotation:
      parts: list[str] = []
      if "schema" in self.annotation:
        parts.append(f"schema={self.annotation['schema']}")
      if self.annotation.get("extract"):
        parts.append(f"extract={self.annotation['extract']}")
      if self.annotation.get("target"):
        parts.append(f"target={self.annotation['target']}")
      parts.append(f"op={self.annotation.get('op', 'read')}")
      schema_info = f"  [{' '.join(parts)}]"

    prefix = {
      "ok": "OK   ",
      "fail": "FAIL ",
      "skip": "SKIP ",
      "error": "ERR  ",
    }[self.status]

    line = f"{prefix} {rel}:{self.line}{schema_info}"
    if self.message:
      line += f"\n       {self.message}"
    return line


def parse_example(raw: str):
  """Layer 2 boundary. Reduce text to JSON, parse to a tree.

  The returned tree still contains string-sentinel "..." markers
  where the source had ellipsis. Layer 3 walkers (check_coverage,
  strip_ellipsis) interpret the sentinels in semantic order:
  coverage first (sentinels signal acknowledged-but-elided fields),
  then strip (sentinels are removed for scaffold merge + validate).

  May raise json.JSONDecodeError if the reduced text isn't valid JSON,
  or OSError/ValueError if a provider-version declaration is unavailable
  or invalid.
  """
  canonical = reduce_to_canonical_json(raw)
  return json.loads(canonical)


def process_block(
  block: dict,
  schema_base: Path,
  scaffolds_dir: Path,
) -> Result:
  """Run the validation pipeline on one block.

  Three layers, in order:
    Layer 1→2: reduce_to_canonical_json (text → strict JSON)
    Layer 2→3: parse_example (JSON → tree + elided paths)
    Layer 3:    coverage + scaffold merge + schema validate
  """
  file, line = block["file"], block["line"]
  annotation = block["annotation"]

  # Structural errors from extract_blocks (stacked annotations etc.)
  if block.get("error"):
    return Result(file, line, "error", block["error"])

  # Unannotated block
  if annotation is None:
    return Result(file, line, "error", "unannotated JSON block")

  # Annotation parse error (unknown attribute, etc.)
  if annotation.get("_error"):
    return Result(file, line, "error", annotation["_error"], annotation)

  # Skip
  if annotation.get("skip"):
    reason = annotation.get("reason", "")
    return Result(file, line, "skip", reason, annotation)

  # Must have schema
  schema_path = annotation.get("schema")
  if not schema_path:
    return Result(
      file,
      line,
      "error",
      'annotation missing "schema" attribute',
      annotation,
    )

  op = annotation["op"]
  direction = annotation["direction"]
  extract_path = annotation.get("extract", "$")
  target_path = annotation.get("target")
  schema_def = annotation.get("def")

  # Layers 1→2: reduce text to JSON, parse to tree (with sentinels),
  # then select the authored payload if the displayed block is an envelope.
  try:
    parsed_example = parse_example(block["content"])
  except json.JSONDecodeError as e:
    return Result(file, line, "fail", f"invalid JSON: {e}", annotation)
  except (OSError, ValueError) as e:
    return Result(
      file, line, "error", f"invalid version template: {e}", annotation
    )

  try:
    example = jsonpath_get(parsed_example, extract_path)
  except (
    KeyError,
    IndexError,
    TypeError,
  ) as e:
    return Result(
      file,
      line,
      "error",
      f"extract path not found: {extract_path}: {e}",
      annotation,
    )

  # Read and cancel requests have no body. Keep their authored empty-object
  # notation lightweight, but never bypass an explicitly selected shape.
  if (
    example == {}
    and direction == "request"
    and op in ("read", "cancel")
    and schema_def is None
    and target_path is None
  ):
    return Result(file, line, "ok", annotation=annotation)

  # Layer 3: resolve schema
  try:
    resolved = resolve_schema(schema_path, direction, op, schema_base)
  except RuntimeError as e:
    return Result(file, line, "error", str(e), annotation)

  # 6. Coverage check — pick the schema the example is checked against.
  # Container capabilities (no root body; request/response shapes under
  # $defs/{op}_{direction}, e.g. catalog) derive the shape from op+direction,
  # matching what `ucp-schema validate` selects. def= remains the explicit
  # selector for shapes that aren't an operation+direction (a transport's
  # error_response, a profile's business_schema, a sub-type). target=
  # optionally narrows to a sub-schema for partial examples.
  defs = resolved.get("$defs", {})
  op_key = f"{op}_{direction}"
  if schema_def:
    if schema_def not in defs:
      return Result(
        file,
        line,
        "error",
        f"$defs/{schema_def} not found in schema",
        annotation,
      )
    validation_schema = defs[schema_def]
  elif "properties" not in resolved and op_key in defs:
    validation_schema = defs[op_key]
  else:
    validation_schema = resolved

  if target_path:
    coverage_schema = jsonpath_get_schema(validation_schema, target_path)
  else:
    coverage_schema = validation_schema

  coverage_errors = check_coverage(example, coverage_schema)

  # 6b. Direction check — a response example must not carry a field that
  # responses omit (e.g. a payment credential, which flows platform to
  # business only). Shapes picked by def= or $defs are not operation views,
  # so only root schemas are compared.
  direction_errors: list[str] = []
  if (
    direction == "response"
    and validation_schema is resolved
    and has_undeclared_keys(example, coverage_schema)
  ):
    try:
      request_views = resolve_request_views(schema_path, schema_base)
    except RuntimeError as e:
      return Result(file, line, "error", str(e), annotation)
    for request_view in request_views:
      opposite = (
        jsonpath_get_schema(request_view, target_path)
        if target_path
        else request_view
      )
      for err in check_direction_omits(
        example, coverage_schema, opposite, direction, target_path or "$"
      ):
        if err not in direction_errors:
          direction_errors.append(err)

  # 7. Strip ellipsis (track paths for error suppression). When the example
  # is inserted at target=, validation errors are reported against the merged
  # payload, so relative elision paths need the same target prefix.
  stripped, ellipsis_paths = strip_ellipsis(example)
  if target_path and ellipsis_paths:
    target_pointer = jsonpath_to_pointer(target_path)
    ellipsis_paths = {f"{target_pointer}{path}" for path in ellipsis_paths}

  # 8. Load scaffold and merge
  scaffold = load_scaffold(schema_path, direction, op, scaffolds_dir)
  if scaffold is None:
    if target_path:
      return Result(
        file,
        line,
        "error",
        f"no scaffold for {schema_path} ({direction}/{op})",
        annotation,
      )
    # Full examples do not need a seed object: coverage already checks the
    # displayed payload against required fields before validation. Scaffolds are
    # only mandatory when target= needs a concrete parent object to insert into.
    scaffold = {}

  if target_path:
    # Siblings of the target shown in the block are validated too.
    host = enclosing_object(parsed_example, extract_path, target_path)
    if host is not None:
      host, host_elided = strip_ellipsis(host)
      merged = deep_merge(scaffold, host)
      ellipsis_paths |= host_elided
    else:
      merged = json.loads(json.dumps(scaffold))
    try:
      jsonpath_set(merged, target_path, stripped)
    except (
      KeyError,
      IndexError,
      TypeError,
    ) as e:
      return Result(
        file,
        line,
        "error",
        f"scaffold navigation failed at {target_path}: {e}",
        annotation,
      )
  else:
    # A complete example chooses its own top-level fields; the scaffold only
    # fills values for fields the example actually includes or elides.
    if isinstance(example, dict) and isinstance(scaffold, dict):
      scaffold = {k: v for k, v in scaffold.items() if k in example}
      for key, value in example.items():
        if key != "..." and value == "..." and key not in scaffold:
          stripped[key] = None
    merged = deep_merge(scaffold, stripped)

  # 9. Validate — pass --def so ucp-schema keeps enclosing $defs in scope
  try:
    valid, val_errors = validate_payload(
      merged,
      schema_path,
      direction,
      op,
      schema_base,
      schema_def=schema_def,
    )
  except RuntimeError as e:
    return Result(file, line, "error", str(e), annotation)

  # 10. Validate fields contributed by extensions
  try:
    extension_errors = validate_extensions(
      merged, schema_path, schema_def, resolved, direction, op, schema_base
    )
  except RuntimeError as e:
    return Result(file, line, "error", str(e), annotation)

  def elided(err_path: str) -> bool:
    return any(
      err_path == ep or err_path.startswith(ep + "/") for ep in ellipsis_paths
    )

  # Collect all failures
  messages: list[str] = []
  for ce in coverage_errors:
    messages.append(f"coverage: {ce}")
  for de in direction_errors:
    messages.append(f"direction: {de}")
  for ve in val_errors:
    # Suppress errors at ellipsis-acknowledged paths
    err_path = ve.get("path", "")
    if elided(err_path):
      continue
    messages.append(f"validation: {err_path} \u2014 {ve.get('message', '')}")
  for ext_path, errors in extension_errors:
    for ve in errors:
      err_path = ve.get("path", "")
      if elided(err_path):
        continue
      messages.append(
        f"extension {ext_path}: {err_path} \u2014 {ve.get('message', '')}"
      )

  if messages:
    return Result(
      file,
      line,
      "fail",
      "\n       ".join(messages),
      annotation,
    )

  return Result(file, line, "ok", annotation=annotation)


# -----------------------------------------------------------
# CLI
# -----------------------------------------------------------


def main() -> int:
  """Run example validation across spec docs."""
  parser = argparse.ArgumentParser(
    description=__doc__,
    formatter_class=(argparse.RawDescriptionHelpFormatter),
  )
  parser.add_argument(
    "--schema-base",
    type=Path,
    required=True,
    help="Path to source/schemas/ directory",
  )
  parser.add_argument(
    "--scaffolds",
    type=Path,
    default=None,
    help=("Path to scaffolds directory (default: scripts/scaffolds/)"),
  )
  parser.add_argument(
    "--docs",
    type=Path,
    default=None,
    help=("Path to docs/ directory (default: docs/)"),
  )
  parser.add_argument(
    "--file",
    type=Path,
    nargs="+",
    default=None,
    help="Validate one or more files instead of the full corpus.",
  )
  parser.add_argument(
    "--audit",
    action="store_true",
    help="Just list blocks without validating",
  )
  parser.add_argument(
    "--jobs",
    type=int,
    default=min(8, os.cpu_count() or 1),
    help=(
      "Validate this many blocks concurrently (default: min(8, CPU count);"
      " use 1 for serial execution)."
    ),
  )
  args = parser.parse_args()

  # Resolve paths relative to script location
  script_dir = Path(__file__).parent
  repo_root = script_dir.parent

  schema_base = args.schema_base
  if not schema_base.is_absolute():
    schema_base = repo_root / schema_base

  scaffolds_dir = args.scaffolds or script_dir / "scaffolds"
  docs_dir = args.docs or repo_root / "docs"

  # Every block needs the binary, so a missing one is a single message
  # before any work rather than the same error repeated per block. --audit
  # only counts blocks and needs no binary.
  if not args.audit and shutil.which("ucp-schema") is None:
    print(UCP_SCHEMA_MISSING, file=sys.stderr)
    return 1

  # Collect markdown files
  md_files = args.file if args.file else sorted(docs_dir.rglob("*.md"))

  # Extract all blocks
  all_blocks: list[dict] = []
  for md_file in md_files:
    blocks = extract_blocks(md_file)
    all_blocks.extend(blocks)

  if args.audit:
    # Audit mode: just report what we found
    annotated = sum(1 for b in all_blocks if b["annotation"] is not None)
    skipped = sum(
      1 for b in all_blocks if b["annotation"] and b["annotation"].get("skip")
    )
    unannotated = sum(1 for b in all_blocks if b["annotation"] is None)
    print(f"Found {len(all_blocks)} JSON blocks across {len(md_files)} files")
    print(f"  annotated: {annotated} ({skipped} skip)")
    print(f"  unannotated: {unannotated}")
    if unannotated:
      print("\nUnannotated blocks:")
      for b in all_blocks:
        if b["annotation"] is None:
          print(f"  {b['file']}:{b['line']}")
    return 1 if unannotated else 0

  # Validate. Blocks are independent, so run them concurrently and keep the
  # executor's ordering: reporting and exit codes stay identical to serial
  # execution regardless of --jobs.
  if args.jobs < 1:
    parser.error("--jobs must be at least 1")
  if args.jobs == 1:
    results = [
      process_block(block, schema_base, scaffolds_dir) for block in all_blocks
    ]
  else:
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
      results = list(
        pool.map(
          lambda block: process_block(block, schema_base, scaffolds_dir),
          all_blocks,
        )
      )

  # Report
  passed = sum(1 for r in results if r.status == "ok")
  failed = sum(1 for r in results if r.status == "fail")
  errors = sum(1 for r in results if r.status == "error")
  skipped = sum(1 for r in results if r.status == "skip")

  # Print failures and errors first
  for r in results:
    if r.status in ("fail", "error"):
      print(r)
  for r in results:
    if r.status == "skip":
      print(r)

  print(
    f"\n{passed} passed, {failed} failed, {errors} errors, {skipped} skipped"
  )

  return 0 if (failed == 0 and errors == 0) else 1


if __name__ == "__main__":
  sys.exit(main())
