#!/usr/bin/env python3
# Copyright 2026 UCP Authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Smoke-test third-party extension schemas in extension-authoring.md.

Covers only what scripts/validate_examples.py cannot check: self-authored
third-party extension schemas and composed payloads staged against local
source/schemas/ without fetching fictional vendor URLs.

Run directly with:
    uv run python scripts/test_extension_authoring_examples.py
"""

import copy
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
GUIDE = ROOT / "docs/specification/extension-authoring.md"
VERSION = "2026-08-25"
PRODUCT = {
  "id": "P100",
  "title": "Oxford Shirt",
  "description": {"plain": "Cotton oxford shirt."},
  "price_range": {
    "min": {"amount": 4500, "currency": "USD"},
    "max": {"amount": 4500, "currency": "USD"},
  },
  "variants": [
    {
      "id": "V100",
      "title": "Medium",
      "description": {"plain": "Medium"},
      "price": {"amount": 4500, "currency": "USD"},
    }
  ],
}

_BLOCK_RE = re.compile(
  r"<!-- extension-authoring-example: ([a-z0-9-]+) -->\s*"
  r"(?:<!--.*?-->\s*)*```json\n(.*?)\n```",
  re.DOTALL,
)
BLOCKS = {
  m.group(1): m.group(2) for m in _BLOCK_RE.finditer(GUIDE.read_text("utf-8"))
}


def _example(name):
  return json.loads(BLOCKS[name].replace("{{ ucp_version }}", VERSION))


def _property_defined(value, name):
  if isinstance(value, dict):
    if name in value.get("properties", {}):
      return True
    return any(
      _property_defined(child, name)
      for key, child in value.items()
      if key not in ("$defs", "definitions", "examples", "default", "const")
    )
  if isinstance(value, list):
    return any(_property_defined(child, name) for child in value)
  return False


class ExtensionAuthoringExamples(unittest.TestCase):
  """Check the guide's third-party extension schemas and composed payloads."""

  def setUp(self):
    """Create a staged temp directory mapping ucp.dev URLs to local schemas."""
    tmp = tempfile.TemporaryDirectory(prefix="extension-authoring-")
    self.addCleanup(tmp.cleanup)
    self.directory = Path(tmp.name)
    (self.directory / "schemas").symlink_to(SOURCE / "schemas")

  def _write(self, rel, data):
    path = self.directory / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path

  def _stage(self, schema):
    return self._write(urlsplit(schema["$id"]).path.lstrip("/"), schema)

  def _cli(self, args, expected=0, *, map_base=True):
    extra = (
      [
        "--schema-remote-base",
        f"https://ucp.dev/{VERSION}",
        "--schema-local-base",
        str(self.directory),
      ]
      if map_base
      else []
    )
    result = subprocess.run(
      ["ucp-schema", *map(str, args), *extra],
      cwd=self.directory,
      capture_output=True,
      text=True,
      check=False,
      timeout=90,
    )
    self.assertEqual(
      result.returncode, expected, f"{args}\n{result.stdout}\n{result.stderr}"
    )
    return result

  def _assert_error(self, result, path, message):
    report = json.loads(result.stdout)
    self.assertFalse(report["valid"])
    self.assertTrue(
      any(
        e["path"] == path and message in e["message"] for e in report["errors"]
      ),
      result.stdout,
    )

  def test_third_party_schemas_lint_and_bind(self):
    """Complete third-party schemas pass strict lint and authority binding."""
    for name in ("carbon-schema", "feed-extension"):
      with self.subTest(schema=name):
        schema = _example(name)
        host = urlsplit(schema["$id"]).hostname
        authority = ".".join(reversed(host.split(".")))
        self.assertTrue(
          schema["name"] == authority
          or schema["name"].startswith(authority + ".")
        )
        self._cli(["lint", self._stage(schema), "--strict"], map_base=False)

  def test_carbon_walkthrough(self):
    """Walkthrough passes valid, fails negative, omits request field."""
    schema_path = self._stage(_example("carbon-schema"))
    response = _example("carbon-response")
    good = self._write("response.json", response)
    bad_data = copy.deepcopy(response)
    bad_data["acme_carbon_estimate"]["grams_co2e"] = -1
    bad = self._write("bad.json", bad_data)

    for extra in (
      [],
      ["--schema", schema_path, "--def", "dev.ucp.shopping.checkout"],
    ):
      self._cli(
        ["validate", good, *extra, "--op", "read", "--response", "--json"]
      )
      res = self._cli(
        ["validate", bad, *extra, "--op", "read", "--response", "--json"], 1
      )
      self._assert_error(
        res, "/acme_carbon_estimate/grams_co2e", "less than the minimum"
      )

    req = self._cli(["resolve", good, "--op", "create", "--request"])
    self.assertFalse(
      _property_defined(json.loads(req.stdout), "acme_carbon_estimate")
    )

  def test_feed_parent_keyed_composition(self):
    """Single-parent-keyed feed extension composes and enforces constraints."""
    schema = _example("feed-extension")
    self._stage(schema)
    record = {
      "ucp": {
        "version": VERSION,
        "capabilities": {
          "dev.ucp.common.feed": [
            {
              "version": VERSION,
              "schema": f"https://ucp.dev/{VERSION}/schemas/common/feed.json",
            }
          ],
          "dev.ucp.shopping.catalog.feed": [
            {
              "version": VERSION,
              "extends": "dev.ucp.common.feed",
              "schema": f"https://ucp.dev/{VERSION}/schemas/shopping/catalog_feed.json",
            }
          ],
          schema["name"]: [
            {
              "version": schema["version"],
              "extends": "dev.ucp.shopping.catalog.feed",
              "schema": schema["$id"],
            }
          ],
        },
      },
      **PRODUCT,
      "ads_eligible": True,
    }
    good = self._write("record.json", record)
    self._cli(
      [
        "validate",
        good,
        "--def",
        "record",
        "--op",
        "list",
        "--response",
        "--json",
      ]
    )
    bad = copy.deepcopy(record)
    bad["ads_eligible"] = "true"
    res = self._cli(
      [
        "validate",
        self._write("record-bad.json", bad),
        "--def",
        "record",
        "--op",
        "list",
        "--response",
        "--json",
      ],
      1,
    )
    self._assert_error(res, "/ads_eligible", "boolean")

  def test_container_pattern_applies_constraints(self):
    """Nested container pattern accepts valid products and rejects negatives."""
    schema = _example("container-pattern")
    schema.update(
      {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://acme.com/ucp/schemas/catalog-carbon.json",
        "name": "com.acme.shopping.carbon",
        "version": "2026-09-01",
      }
    )
    schema["$defs"]["acme_carbon_estimate"] = _example("carbon-schema")[
      "$defs"
    ]["acme_carbon_estimate"]
    schema["$defs"]["product_with_carbon"] = {
      "allOf": [
        {
          "$ref": f"https://ucp.dev/{VERSION}/schemas/shopping/types/product.json"
        },
        {
          "type": "object",
          "properties": {
            "acme_carbon_estimate": {"$ref": "#/$defs/acme_carbon_estimate"}
          },
        },
      ]
    }
    self._stage(schema)
    payload = {
      "ucp": {
        "version": VERSION,
        "capabilities": {
          "dev.ucp.shopping.catalog.search": [
            {
              "version": VERSION,
              "schema": f"https://ucp.dev/{VERSION}/schemas/shopping/catalog_search.json",
            }
          ],
          schema["name"]: [
            {
              "version": schema["version"],
              "schema": schema["$id"],
              "extends": "dev.ucp.shopping.catalog.search",
            }
          ],
        },
      },
      "products": [
        {
          **PRODUCT,
          "acme_carbon_estimate": {"grams_co2e": 120},
        }
      ],
    }
    good = self._write("search.json", payload)
    self._cli(["validate", good, "--op", "search", "--response", "--json"])
    payload["products"][0]["acme_carbon_estimate"]["grams_co2e"] = -1
    bad = self._write("search-bad.json", payload)
    res = self._cli(
      ["validate", bad, "--op", "search", "--response", "--json"], 1
    )
    self._assert_error(
      res,
      "/products/0/acme_carbon_estimate/grams_co2e",
      "less than the minimum",
    )


if __name__ == "__main__":
  unittest.main()
