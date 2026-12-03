#!/usr/bin/env python3
"""Check that service JSON results admit the shared UCP error response.

Run: uv run python scripts/test_service_responses.py

Validate the authored bindings, not generated or normalized schemas. Discovery
follows referenced methods and responses; notifications and non-JSON/redirect
responses have no result schema to check. All references resolve offline.
"""

import json
import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

SOURCE = Path(__file__).resolve().parents[1] / "source"
ERROR = {
  "ucp": {"version": "2026-08-25", "status": "error", "capabilities": {}},
  "messages": [
    {
      "type": "error",
      "code": "capabilities_incompatible",
      "content": "The requested capability was not negotiated.",
      "severity": "unrecoverable",
    }
  ],
}


def child_ref(ref: str, *parts: str | int) -> str:
  """Append JSON Pointer segments to a document or nested schema reference."""
  pointer = "/".join(
    str(p).replace("~", "~0").replace("/", "~1") for p in parts
  )
  return ref + ("" if "#" in ref else "#") + "/" + pointer


def dereference(ref: str, registry: Registry) -> tuple[str, dict]:
  """Follow structural OpenAPI/OpenRPC references without losing their base."""
  seen = set()
  while ref not in seen:
    seen.add(ref)
    value = registry.resolver().lookup(ref).contents
    if "$ref" not in value:
      return ref, value
    ref = urljoin(ref, value["$ref"])
  raise ValueError(f"Cyclic service reference: {ref}")


def service_results(registry: Registry):
  """Yield transport, diagnostic label, and reference for each JSON result."""
  for path in sorted((SOURCE / "services").rglob("*.json")):
    doc_ref = path.as_uri()
    document = registry.resolver().lookup(doc_ref).contents
    service = path.relative_to(SOURCE).as_posix()
    for route in document.get("paths", {}):
      item_ref, item = dereference(child_ref(doc_ref, "paths", route), registry)
      for method in (
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
        "trace",
      ):
        if method not in item:
          continue
        operation = item[method]
        for status in operation.get("responses", {}):
          if not status.startswith("2"):
            continue
          response_ref, response = dereference(
            child_ref(item_ref, method, "responses", status), registry
          )
          content = response.get("content", {}).get("application/json", {})
          if "schema" in content:
            label = f"{service}: {method.upper()} {route} ({status})"
            yield (
              "REST",
              label,
              child_ref(response_ref, "content", "application/json", "schema"),
            )
    for index in range(len(document.get("methods", []))):
      method_ref, method = dereference(
        child_ref(doc_ref, "methods", index), registry
      )
      if "result" in method:
        result_ref, result = dereference(
          child_ref(method_ref, "result"), registry
        )
        if "schema" in result:
          label = f"{service}: {method['name']}"
          yield "OpenRPC", label, child_ref(result_ref, "schema")


class ServiceResponseTests(unittest.TestCase):
  """Enforce the error contract across all authored service results."""

  @classmethod
  def setUpClass(cls):
    """Register local and canonical source URIs without network fetching."""
    cls.registry = Registry()
    for path in sorted(SOURCE.rglob("*.json")):
      data = json.loads(path.read_text(encoding="utf-8"))
      resource = Resource.from_contents(data, default_specification=DRAFT202012)
      cls.registry = cls.registry.with_resource(path.as_uri(), resource)
      if "$id" in data:
        cls.registry = cls.registry.with_resource(data["$id"], resource)

  def validator(self, ref: str) -> Draft202012Validator:
    """Keep relative references scoped to their containing source document."""
    return Draft202012Validator({"$ref": ref}, registry=self.registry)

  def test_generic_error_is_accepted(self):
    """Every declared JSON result must accept an independently valid error."""
    error_ref = (SOURCE / "schemas/common/types/error_response.json").as_uri()
    self.validator(error_ref).validate(ERROR)
    counts = Counter()
    for transport, label, ref in service_results(self.registry):
      counts[transport] += 1
      with self.subTest(result=label):
        messages = [
          error.message for error in self.validator(ref).iter_errors(ERROR)
        ]
        self.assertFalse(messages, "; ".join(messages))
    for transport in ("REST", "OpenRPC"):
      self.assertGreater(
        counts[transport], 0, f"No {transport} results discovered"
      )
    print(
      f"Checked {counts['REST']} REST and {counts['OpenRPC']} OpenRPC results."
    )


if __name__ == "__main__":
  unittest.main()
