#!/usr/bin/env python3
"""Check UCP response discrimination and error contracts across services.

Run: uv run python scripts/test_service_responses.py

Validate the authored bindings, not generated or normalized schemas. Discovery
follows referenced methods and responses; notifications and non-JSON/redirect
responses have no result schema to check. All references resolve offline.
"""

import json
import shutil
import subprocess
import tempfile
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
CHECKOUT = {
  "ucp": {"version": "2026-08-25", "payment_handlers": {}},
  "id": "chk_1",
  "line_items": [],
  "status": "ready_for_complete",
  "currency": "USD",
  "totals": [
    {"type": "subtotal", "amount": 0},
    {"type": "total", "amount": 0},
  ],
  "links": [],
}
FOOD_CHECKOUT = {
  "ucp": {
    "version": "2026-08-25",
    "capabilities": {"dev.ucp.food.checkout": [{"version": "2026-08-25"}]},
    "payment_handlers": {},
  },
  "id": "chk_food_1",
  "food_establishment": {"id": "rest_1", "name": "Test Kitchen"},
  "line_items": [],
  "status": "ready_for_complete",
  "currency": "USD",
  "totals": [
    {"type": "subtotal", "amount": 0},
    {"type": "total", "amount": 0},
  ],
  "links": [],
}
LODGING_BOOKING = {
  "ucp": {
    "version": "2026-08-25",
    "capabilities": {"dev.ucp.lodging.booking": [{"version": "2026-08-25"}]},
    "payment_handlers": {},
  },
  "id": "booking_1",
  "status": "ready_for_complete",
  "property": {"id": "prop_1", "name": "Test Hotel"},
  "stays": [
    {
      "id": "stay_1",
      "accommodation_type": {"id": "room_1", "title": "Standard Room"},
      "rate_plan": {"id": "rp_1", "title": "Flexible Rate"},
      "stay_dates": {"start_date": "2026-06-01", "end_date": "2026-06-03"},
      "totals": [
        {"type": "subtotal", "amount": 20000},
        {"type": "total", "amount": 20000},
      ],
    }
  ],
  "booker": {
    "first_name": "Alex",
    "last_name": "Rivera",
    "email": "alex@example.com",
  },
  "currency": "USD",
  "totals": [
    {"type": "subtotal", "amount": 20000},
    {"type": "total", "amount": 20000},
  ],
  "links": [],
}
RECOVERABLE_ERROR = {
  "type": "error",
  "code": "missing",
  "path": "$.buyer.email",
  "content": "Buyer email is required.",
  "severity": "recoverable",
}
UNRECOVERABLE_ERROR = {
  "type": "error",
  "code": "item_unavailable",
  "content": "Item is no longer available.",
  "severity": "unrecoverable",
}
INFO_MESSAGE = {
  "type": "info",
  "content": "Complete verification to continue.",
}
WARNING_MESSAGE = {
  "type": "warning",
  "code": "final_sale",
  "content": "This item is final sale.",
}
VALID_ACTIONS = {
  "com.example.student_verify": [{"id": "act_1"}],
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

  def test_error_response_is_open(self):
    """ErrorResponse tolerates unknown top-level fields in default mode."""
    error_path = SOURCE / "schemas/common/types/error_response.json"
    error_validator = self.validator(error_path.as_uri())

    extended = {**ERROR, "retry_after": 30}
    self.assertTrue(error_validator.is_valid(extended))
    for _, label, ref in service_results(self.registry):
      with self.subTest(result=label):
        messages = [
          err.message for err in self.validator(ref).iter_errors(extended)
        ]
        self.assertFalse(messages, "; ".join(messages))

    # Required discriminator and messages invariants still hold.
    self.assertFalse(
      error_validator.is_valid(
        {**ERROR, "ucp": {"version": "2026-08-25", "status": "success"}}
      )
    )
    self.assertFalse(
      error_validator.is_valid({**ERROR, "ucp": {"version": "2026-08-25"}})
    )
    self.assertFalse(error_validator.is_valid({**ERROR, "messages": []}))

  @unittest.skipUnless(shutil.which("ucp-schema"), "ucp-schema not on PATH")
  def test_error_response_strict_mode_rejects_extra_fields(self):
    """Producer strictness remains available via ucp-schema --strict true."""
    error_path = SOURCE / "schemas/common/types/error_response.json"
    with tempfile.TemporaryDirectory() as tmp:
      for name, sample in (
        ("diagnostic_metadata", {**ERROR, "retry_after": 30}),
        ("id_only_error", {**ERROR, "id": "chk_1"}),
      ):
        with self.subTest(case=name):
          payload = Path(tmp) / f"{name}.json"
          payload.write_text(json.dumps(sample), encoding="utf-8")
          result = subprocess.run(
            [
              "ucp-schema",
              "validate",
              str(payload),
              "--schema",
              str(error_path),
              "--response",
              "--op",
              "read",
              "--strict",
              "true",
            ],
            capture_output=True,
            text=True,
            check=False,
          )
          self.assertEqual(
            result.returncode,
            1,
            f"Expected validation failure (exit 1), got {result.returncode}: "
            f"{result.stdout}{result.stderr}",
          )
          self.assertIn(
            "Additional properties are not allowed",
            result.stdout + result.stderr,
          )

  def test_response_metadata_constrains_status_to_success(self):
    """Every ucp.json response_* def allows omitted/'success', not error."""
    ucp_path = SOURCE / "schemas/ucp.json"
    ucp_doc = json.loads(ucp_path.read_text(encoding="utf-8"))
    ucp_uri = ucp_path.as_uri()
    response_defs = sorted(
      name for name in ucp_doc["$defs"] if name.startswith("response_")
    )
    self.assertGreaterEqual(
      len([n for n in response_defs if n != "response_base"]), 8
    )

    for name in response_defs:
      schema_ref = f"{ucp_uri}#/$defs/{name}"
      validator = self.validator(schema_ref)
      branches = ucp_doc["$defs"][name].get("allOf", [])
      needs_handlers = any(
        "payment_handlers" in branch.get("required", []) for branch in branches
      )
      base_ucp = {"version": "2026-08-25"}
      if needs_handlers:
        base_ucp["payment_handlers"] = {}

      with self.subTest(definition=name):
        self.assertTrue(validator.is_valid(base_ucp))
        self.assertTrue(validator.is_valid({**base_ucp, "status": "success"}))
        self.assertFalse(validator.is_valid({**base_ucp, "status": "error"}))

    # Explicit required-status envelopes remain symmetric.
    success_v = self.validator(f"{ucp_uri}#/$defs/success")
    self.assertTrue(
      success_v.is_valid({"version": "2026-08-25", "status": "success"})
    )
    self.assertFalse(success_v.is_valid({"version": "2026-08-25"}))
    self.assertFalse(
      success_v.is_valid({"version": "2026-08-25", "status": "error"})
    )

    error_v = self.validator(f"{ucp_uri}#/$defs/error")
    self.assertTrue(
      error_v.is_valid({"version": "2026-08-25", "status": "error"})
    )
    self.assertFalse(error_v.is_valid({"version": "2026-08-25"}))
    self.assertFalse(
      error_v.is_valid({"version": "2026-08-25", "status": "success"})
    )

  def test_profile_metadata_omits_operation_status(self):
    """Discovery profile schemas do not inherit operation status."""
    ucp_doc = json.loads(
      (SOURCE / "schemas/ucp.json").read_text(encoding="utf-8")
    )
    defs = ucp_doc["$defs"]

    def declared_properties(node: dict, seen: set[str]) -> set[str]:
      props = set(node.get("properties", {}))
      ref = node.get("$ref")
      if isinstance(ref, str) and ref.startswith("#/$defs/"):
        target = ref.removeprefix("#/$defs/")
        if target not in seen:
          seen.add(target)
          props |= declared_properties(defs[target], seen)
      for branch in node.get("allOf", []):
        props |= declared_properties(branch, seen)
      return props

    for name in ("base", "platform_schema", "business_schema"):
      with self.subTest(definition=name):
        self.assertNotIn("status", declared_properties(defs[name], {name}))

  def test_checkout_union_partitions_on_ucp_status(self):
    """Resource and ErrorResponse branches partition cleanly on ucp.status."""
    checkout_v = self.validator(
      (SOURCE / "schemas/shopping/checkout.json").as_uri()
    )
    error_v = self.validator(
      (SOURCE / "schemas/common/types/error_response.json").as_uri()
    )
    union_v = self.validator(
      (SOURCE / "services/shopping/rest.openapi.json").as_uri()
      + "#/components/schemas/checkout_response"
    )

    # Normal resource (omitted or explicit "success"): resource branch only.
    for payload in (
      CHECKOUT,
      {**CHECKOUT, "ucp": {**CHECKOUT["ucp"], "status": "success"}},
    ):
      self.assertTrue(checkout_v.is_valid(payload))
      self.assertFalse(error_v.is_valid(payload))
      self.assertTrue(union_v.is_valid(payload))

    # Resource payload carrying status "error" without valid messages: rejected.
    for payload in (
      {**CHECKOUT, "ucp": {**CHECKOUT["ucp"], "status": "error"}},
      {
        **CHECKOUT,
        "ucp": {**CHECKOUT["ucp"], "status": "error"},
        "messages": [],
      },
    ):
      self.assertFalse(checkout_v.is_valid(payload))
      self.assertFalse(error_v.is_valid(payload))
      self.assertFalse(union_v.is_valid(payload))

    # Error payloads carrying resource fields (id-only or full checkout) with
    # status "error" and messages match ONLY open ErrorResponse (never
    # Checkout), matching ucp.status-first dispatch.
    for name, payload in (
      ("id_only_error", {**ERROR, "id": "chk_1"}),
      (
        "full_checkout_hybrid",
        {
          **CHECKOUT,
          "ucp": {**CHECKOUT["ucp"], "status": "error"},
          "messages": ERROR["messages"],
        },
      ),
    ):
      with self.subTest(case=name):
        self.assertFalse(checkout_v.is_valid(payload))
        self.assertTrue(error_v.is_valid(payload))
        self.assertTrue(union_v.is_valid(payload))

  def test_incomplete_state_error_contract(self):
    """Incomplete responses require error, Action, or request_constraints."""
    targets = (
      ("shopping/checkout", "schemas/shopping/checkout.json", CHECKOUT),
      ("food/checkout", "schemas/food/checkout.json", FOOD_CHECKOUT),
      ("lodging/booking", "schemas/lodging/booking.json", LODGING_BOOKING),
    )
    for name, rel_path, ready_base in targets:
      validator = self.validator((SOURCE / rel_path).as_uri())

      with self.subTest(vertical=name, case="ready_for_complete_omitted"):
        errors = [err.message for err in validator.iter_errors(ready_base)]
        self.assertFalse(errors, "; ".join(errors))

      incomplete_base = {k: v for k, v in ready_base.items() if k != "booker"}
      incomplete_base["status"] = "incomplete"

      def with_constraints(constraints, base=incomplete_base):
        return {
          **base,
          "ucp": {**base["ucp"], "request_constraints": constraints},
        }

      rejected_cases = (
        ("omitted_messages_and_actions", incomplete_base),
        ("empty_messages", {**incomplete_base, "messages": []}),
        ("empty_actions", {**incomplete_base, "actions": {}}),
        ("info_only", {**incomplete_base, "messages": [INFO_MESSAGE]}),
        ("warning_only", {**incomplete_base, "messages": [WARNING_MESSAGE]}),
        (
          "unrecoverable_only",
          {**incomplete_base, "messages": [UNRECOVERABLE_ERROR]},
        ),
        (
          "empty_error_content",
          {
            **incomplete_base,
            "messages": [{**RECOVERABLE_ERROR, "content": ""}],
          },
        ),
        ("empty_request_constraints", with_constraints({})),
        ("path_only_request_constraints", with_constraints({"path": "$"})),
        (
          "empty_required_request_constraints",
          with_constraints({"required": []}),
        ),
        (
          "empty_properties_request_constraints",
          with_constraints({"properties": {}}),
        ),
        ("empty_anyof_request_constraints", with_constraints({"anyOf": []})),
      )
      for case, payload in rejected_cases:
        with self.subTest(vertical=name, case=f"reject_{case}"):
          self.assertFalse(
            validator.is_valid(payload),
            f"Expected {name} incomplete payload ({case}) to fail validation",
          )

      accepted_cases = (
        (
          "recoverable_error",
          {**incomplete_base, "messages": [RECOVERABLE_ERROR]},
        ),
        ("actions_only", {**incomplete_base, "actions": VALID_ACTIONS}),
        (
          "actions_with_info_only",
          {
            **incomplete_base,
            "messages": [INFO_MESSAGE],
            "actions": VALID_ACTIONS,
          },
        ),
        (
          "request_constraints_required",
          with_constraints({"required": ["buyer"]}),
        ),
        (
          "request_constraints_properties",
          with_constraints({"properties": {"buyer": {"required": ["email"]}}}),
        ),
        (
          "request_constraints_anyof",
          with_constraints({"anyOf": [{"required": ["buyer"]}]}),
        ),
      )
      for case, payload in accepted_cases:
        with self.subTest(vertical=name, case=f"accept_{case}"):
          errors = [err.message for err in validator.iter_errors(payload)]
          self.assertFalse(errors, "; ".join(errors))

    # Non-empty content is scoped to incomplete responses, not all error
    # messages (e.g., ErrorResponse remains unchanged).
    error_v = self.validator(
      (SOURCE / "schemas/common/types/error_response.json").as_uri()
    )
    empty_content_error = {
      **ERROR,
      "messages": [{**UNRECOVERABLE_ERROR, "content": ""}],
    }
    self.assertTrue(error_v.is_valid(empty_content_error))

  @unittest.skipUnless(shutil.which("ucp-schema"), "ucp-schema not on PATH")
  def test_incomplete_all_of_preserves_request_schemas(self):
    """Response-guarded incomplete allOf preserves create/update requests."""
    requests = (
      (
        "shopping/checkout",
        SOURCE / "schemas/shopping/checkout.json",
        {"line_items": [{"item": {"id": "item_1"}, "quantity": 1}]},
      ),
      (
        "food/checkout",
        SOURCE / "schemas/food/checkout.json",
        {"food_establishment": {"id": "rest_1"}, "line_items": []},
      ),
      (
        "lodging/booking",
        SOURCE / "schemas/lodging/booking.json",
        {
          "property": {"id": "prop_1"},
          "stays": [
            {
              "id": "stay_1",
              "stay_dates": {
                "start_date": "2026-06-01",
                "end_date": "2026-06-03",
              },
            }
          ],
        },
      ),
    )
    with tempfile.TemporaryDirectory() as tmp:
      for name, schema_path, payload in requests:
        req_file = Path(tmp) / f"{name.replace('/', '_')}_req.json"
        req_file.write_text(json.dumps(payload), encoding="utf-8")
        for op in ("create", "update"):
          with self.subTest(vertical=name, op=op):
            resolved_proc = subprocess.run(
              [
                "ucp-schema",
                "resolve",
                str(schema_path),
                "--op",
                op,
                "--request",
              ],
              capture_output=True,
              text=True,
              check=False,
            )
            self.assertEqual(
              resolved_proc.returncode,
              0,
              resolved_proc.stdout + resolved_proc.stderr,
            )
            resolved = json.loads(resolved_proc.stdout)
            for response_only in ("ucp", "status", "messages", "actions"):
              self.assertNotIn(response_only, resolved.get("properties", {}))
              self.assertNotIn(response_only, resolved.get("required", []))

            val_proc = subprocess.run(
              [
                "ucp-schema",
                "validate",
                str(req_file),
                "--schema",
                str(schema_path),
                "--request",
                "--op",
                op,
              ],
              capture_output=True,
              text=True,
              check=False,
            )
            self.assertEqual(
              val_proc.returncode,
              0,
              f"Expected {name} {op} request to pass: "
              f"{val_proc.stdout}{val_proc.stderr}",
            )


if __name__ == "__main__":
  unittest.main()
