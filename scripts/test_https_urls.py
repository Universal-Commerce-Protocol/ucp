"""Check shared HTTPS constraints and the allowed bare URI formats."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"
HTTPS_TYPE = "schemas/common/types/https_url.json#"

URI_FORMAT_ALLOWLIST = {
  # The shared primitive defines the format used by all HTTPS URL fields.
  HTTPS_TYPE: "uri",
  # Feed file locations may be relative to their manifest URL.
  "schemas/common/feed.json#/$defs/file/properties/url": "uri-reference",
  # Extension identifiers need not be dereferenceable URLs.
  "schemas/transports/a2a_message.json#/$defs/extension/properties/uri": "uri",
  # Browser redirect responses may carry relative references.
  (
    "services/shopping/permalink.openapi.json"
    "#/components/responses/permalink_redirect/headers/Location/schema"
  ): "uri-reference",
}

SCHEMA_MAPS = {
  "$defs",
  "definitions",
  "properties",
  "patternProperties",
  "dependentSchemas",
}
SCHEMA_CHILDREN = {
  "additionalProperties",
  "unevaluatedProperties",
  "propertyNames",
  "items",
  "additionalItems",
  "unevaluatedItems",
  "contains",
  "not",
  "if",
  "then",
  "else",
  "allOf",
  "anyOf",
  "oneOf",
  "prefixItems",
  "contentSchema",
}


def schema_nodes(value, pointer="", *, is_schema=True):
  """Visit schemas, including those embedded in OpenAPI/OpenRPC carriers."""
  if isinstance(value, list):
    for index, item in enumerate(value):
      yield from schema_nodes(item, f"{pointer}/{index}", is_schema=is_schema)
  elif isinstance(value, dict):
    if is_schema:
      yield pointer, value
    for key, child in value.items():
      token = key.replace("~", "~0").replace("/", "~1")
      child_pointer = f"{pointer}/{token}"
      schema_map = key in SCHEMA_MAPS or (not is_schema and key == "schemas")
      if schema_map and isinstance(child, dict):
        # Map keys are names, even when a property is named "examples".
        for name, schema in child.items():
          token = name.replace("~", "~0").replace("/", "~1")
          yield from schema_nodes(schema, f"{child_pointer}/{token}")
      elif key in SCHEMA_CHILDREN or (not is_schema and key == "schema"):
        yield from schema_nodes(child, child_pointer)
      elif not is_schema and key not in ("example", "examples"):
        # Service carriers include paths, methods, and default responses.
        # Within a schema, visit only schema-valued keywords, never data
        # under examples, default, const, enum, or custom annotations.
        yield from schema_nodes(child, child_pointer, is_schema=False)


def uri_formats(source):
  """Find every URI-formatted schema node in the source tree."""
  found = {}
  for file in sorted(source.rglob("*.json")):
    document = json.loads(file.read_text())
    service = "openapi" in document or "openrpc" in document
    for pointer, node in schema_nodes(document, is_schema=not service):
      if node.get("format") in ("uri", "uri-reference"):
        location = f"{file.relative_to(source).as_posix()}#{pointer}"
        found[location] = node["format"]
  return found


def node_at(location):
  """Read one schema node by file and JSON Pointer."""
  file, pointer = location.split("#", 1)
  path = SOURCE / file
  node = json.loads(path.read_text())
  for token in pointer.lstrip("/").split("/") if pointer else ():
    token = token.replace("~1", "/").replace("~0", "~")
    node = node[int(token)] if isinstance(node, list) else node[token]
  return path, node


class HttpsUrlTests(unittest.TestCase):
  """Prevent new bare URI formats and verify shared constraints."""

  def test_uri_formats_are_allowlisted(self):
    """Allow bare URI formats only at the explicitly reviewed locations."""
    self.assertEqual(
      uri_formats(SOURCE),
      URI_FORMAT_ALLOWLIST,
      "Use a $ref to common/types/https_url.json for HTTPS URL fields; "
      "only the explicit file#pointer exceptions may declare URI formats.",
    )

  def test_scanner_covers_schema_positions_not_instance_data(self):
    """Include new nested fields and service schemas, excluding example data."""
    documents = {
      "field.json": {
        "properties": {
          "resource": {"format": "uri"},
          "examples": {"format": "uri-reference"},
        },
        "additionalProperties": {"format": "uri"},
        "default": {"properties": {"ignored": {"format": "uri"}}},
        "examples": [{"format": "uri"}],
        "const": {"format": "uri"},
        "enum": [{"format": "uri"}],
      },
      "service.json": {
        "openapi": "3.1.0",
        "paths": {
          "/new": {
            "get": {
              "responses": {
                "default": {
                  "content": {
                    "application/json": {
                      "schema": {"format": "uri-reference"},
                      "examples": {"ignored": {"value": {"format": "uri"}}},
                    }
                  },
                }
              }
            }
          }
        },
      },
      "rpc.json": {
        "openrpc": "1.3.2",
        "methods": [{"params": [{"schema": {"format": "uri"}}]}],
      },
    }
    with tempfile.TemporaryDirectory() as directory:
      source = Path(directory)
      for name, document in documents.items():
        (source / name).write_text(json.dumps(document))
      self.assertEqual(
        uri_formats(source),
        {
          "field.json#/properties/resource": "uri",
          "field.json#/properties/examples": "uri-reference",
          "field.json#/additionalProperties": "uri",
          "service.json#/paths/~1new/get/responses/default/content/"
          "application~1json/schema": "uri-reference",
          "rpc.json#/methods/0/params/0/schema": "uri",
        },
      )

  def validate_node(self, location, value):
    """Validate an isolated node without losing its relative reference base."""
    path, node = node_at(location)
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema"}
    schema.update(node)
    schema["$id"] = path.as_uri()
    with tempfile.TemporaryDirectory() as directory:
      schema_file = Path(directory) / "schema.json"
      schema_file.write_text(json.dumps(schema))
      payload_file = Path(directory) / "payload.json"
      payload_file.write_text(json.dumps(value))
      result = subprocess.run(
        [
          "ucp-schema",
          "validate",
          str(payload_file),
          "--schema",
          str(schema_file),
          "--request",
          "--op",
          "read",
          "--json",
        ],
        text=True,
        capture_output=True,
        check=False,
      )
    self.assertIn(result.returncode, (0, 1), result.stdout + result.stderr)
    return json.loads(result.stdout)["valid"]

  def test_shared_https_constraint(self):
    """Accept HTTPS strings, not other schemes or relative references."""
    for value, valid in (
      ("https://example.com/resource", True),
      ("HTTPS://example.com/resource", True),
      ("hTtPs://example.com/resource", True),
      ("http://example.com/resource", False),
      ("//example.com/resource", False),
      ("javascript:alert(1)", False),
      ("/relative", False),
      (42, False),
    ):
      with self.subTest(value=value):
        self.assertEqual(self.validate_node(HTTPS_TYPE, value), valid)

  def test_stronger_permalink_constraint(self):
    """The shared ref must not replace existing endpoint restrictions."""
    location = "schemas/shopping/permalink.json#/$defs/endpoint"
    for value in (
      "https://example.com/resource",
      "HTTPS://example.com/resource",
      "hTtPs://example.com/resource",
    ):
      with self.subTest(value=value):
        self.assertTrue(self.validate_node(location, value))
    for value in (
      "https://example.com/",
      "https://user@example.com/resource",
      "https://example.com/resource?query=1",
      "https://example.com/resource#x",
    ):
      with self.subTest(value=value):
        self.assertFalse(self.validate_node(location, value))

  def test_feed_absolute_url_constraints(self):
    """Require absolute HTTPS URLs for feed endpoints and manifests."""
    for location in (
      "schemas/common/feed.json#/$defs/endpoint",
      "schemas/common/feed.json#/$defs/feed/properties/manifest",
    ):
      for value, valid in (
        ("hTtPs://example.com/feed.json", True),
        ("http://example.com/feed.json", False),
        ("//example.com/feed.json", False),
        ("feed.json", False),
      ):
        with self.subTest(location=location, value=value):
          self.assertEqual(self.validate_node(location, value), valid)

  def test_intentional_exceptions(self):
    """Identifiers and relative references keep their intended semantics."""
    for location, value in (
      (
        "schemas/common/feed.json#/$defs/file/properties/url",
        "part-00001.jsonl.gz",
      ),
      (
        "schemas/common/feed.json#/$defs/file/properties/url",
        "https://example.com/part-00001.jsonl.gz",
      ),
      (
        "schemas/transports/a2a_message.json#/$defs/extension/properties/uri",
        "urn:example:extension",
      ),
      (
        "services/shopping/permalink.openapi.json"
        "#/components/responses/permalink_redirect/headers/Location/schema",
        "/checkout-sessions/123",
      ),
    ):
      with self.subTest(location=location):
        self.assertTrue(self.validate_node(location, value))


if __name__ == "__main__":
  unittest.main()
