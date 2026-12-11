#!/usr/bin/env python3
"""Validate purchase-option price presentation against the authored schemas.

Run: uv run --frozen python scripts/test_purchase_option_pricing.py

All references resolve offline. Currency and comparison-basis relationships
are producer obligations; structural validation does not enforce them.
"""

import json
import re
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "source/schemas"
OPTION = "https://ucp.dev/schemas/shopping/types/purchase_option.json"
EXTENSION = "https://ucp.dev/schemas/shopping/purchase_options.json"
SAVINGS = "https://ucp.dev/schemas/shopping/types/purchase_option_savings.json"


def money(amount, currency="EUR"):
  """Build a price in minor units."""
  return {"amount": amount, "currency": currency}


def option(amount=6498, currency="EUR"):
  """Build an option valid before these optional fields were introduced."""
  return {
    "id": "prepaid",
    "title": "Prepaid deliveries",
    "price": money(amount, currency),
  }


class PurchaseOptionPricingTests(unittest.TestCase):
  """Exercise backwards compatibility, price displays, and composed surfaces."""

  @classmethod
  def setUpClass(cls):
    """Use the real local and canonical schemas without network access."""
    cls.registry = Registry()
    for path in sorted(SCHEMAS.rglob("*.json")):
      data = json.loads(path.read_text(encoding="utf-8"))
      resource = Resource.from_contents(data, default_specification=DRAFT202012)
      cls.registry = cls.registry.with_resource(path.as_uri(), resource)
      if "$id" in data:
        cls.registry = cls.registry.with_resource(data["$id"], resource)

  def validator(self, ref=OPTION):
    """Resolve a source definition with its canonical base URI."""
    return Draft202012Validator({"$ref": ref}, registry=self.registry)

  def test_new_fields_are_declared(self):
    """Open-object validation alone must not disguise missing definitions."""
    schema = json.loads(
      (SCHEMAS / "shopping/types/purchase_option.json").read_text()
    )
    self.assertTrue(
      {"list_price", "per_delivery_price", "savings"}.issubset(
        schema["properties"]
      )
    )
    self.assertEqual(schema["required"], ["id", "title", "price"])
    Draft202012Validator.check_schema(schema)
    Draft202012Validator.check_schema(
      json.loads(
        (SCHEMAS / "shopping/types/purchase_option_savings.json").read_text()
      )
    )

  def test_existing_one_time_and_recurring_options_remain_valid(self):
    """Presentation metadata does not replace schedules or become mandatory."""
    self.validator().validate(option())
    recurring = {
      **option(16000, "USD"),
      "schedules": [
        {
          "description": {
            "plain": "USD 136 plus tax/shipping every 12 days until cancelled."
          },
          "interval": "P12D",
          "totals": [{"type": "total", "amount": 13600}],
        }
      ],
    }
    self.validator().validate(recurring)
    recurring["list_price"] = money(16000, "USD")
    recurring["per_delivery_price"] = money(16000, "USD")
    self.validator().validate(recurring)
    self.assertEqual(recurring["schedules"][0]["totals"][0]["amount"], 13600)

  def test_prepaid_price_examples(self):
    """Five observed pricing arrangements fit without synthetic orders."""
    examples = [
      (
        "roaster",
        "AUD",
        12255,
        12900,
        4085,
        {"type": "percentage", "basis_points": 500},
      ),
      (
        "gift",
        "AUD",
        7695,
        8100,
        2565,
        {"type": "percentage", "basis_points": 500},
      ),
      (
        "tea",
        "EUR",
        2835,
        2985,
        945,
        {"type": "percentage", "basis_points": 500},
      ),
      (
        "espresso",
        "EUR",
        14760,
        17370,
        2460,
        {"type": "percentage", "basis_points": 1500},
      ),
      (
        "rounded",
        "EUR",
        6498,
        9000,
        2166,
        {"type": "amount", "amount": money(2500)},
      ),
    ]
    for name, currency, price, reference, delivery, saving in examples:
      with self.subTest(example=name):
        value = {
          **option(price, currency),
          "list_price": money(reference, currency),
          "per_delivery_price": money(delivery, currency),
          "savings": saving,
        }
        self.validator().validate(value)
        self.assertNotIn("schedules", value)
        self.assertEqual(value["price"]["amount"], price)

  def test_presentation_fields_are_independently_optional(self):
    """A Business can state only the comparison it knows."""
    for field, value in {
      "list_price": money(9000),
      "per_delivery_price": money(2166),
      "savings": {"type": "amount", "amount": money(2500)},
    }.items():
      with self.subTest(field=field):
        self.validator().validate({**option(), field: value})

  def test_prices_validate_money(self):
    """Comparison fields use the existing Money contract, including zero."""
    for field in ("list_price", "per_delivery_price"):
      self.validator().validate({**option(0), field: money(0)})
      for value in (money(-1), money(1.5), money(100, "eur"), {"amount": 100}):
        with self.subTest(field=field, value=value):
          self.assertFalse(
            self.validator().is_valid({**option(), field: value})
          )

  def test_saving_discriminator_and_ranges(self):
    """Known types require their active positive value."""
    invalid = [
      {},
      {"type": "amount"},
      {"type": "percentage"},
      {"type": "percentage", "amount": money(100)},
      {"type": "amount", "basis_points": 500},
      {"type": "amount", "amount": money(0)},
      {"type": "amount", "amount": money(-1)},
      {"type": "amount", "amount": {"amount": 2500}},
      {"type": "percentage", "basis_points": 0},
      {"type": "percentage", "basis_points": 10001},
      {"type": "percentage", "basis_points": 12.5},
    ]
    for value in invalid:
      with self.subTest(value=value):
        self.assertFalse(self.validator(SAVINGS).is_valid(value))
    for points in (1, 500, 10000):
      self.validator(SAVINGS).validate(
        {"type": "percentage", "basis_points": points}
      )

  def test_unknown_types_and_fields_are_forward_compatible(self):
    """Unknown types remain valid; readers fall back to descriptive text."""
    self.validator().validate(
      {
        **option(),
        "future_metadata": "value",
        "savings": {"type": "points", "points": 100},
      }
    )
    self.validator(SAVINGS).validate(
      {
        "type": "amount",
        "amount": money(2500),
        "basis_points": 2500,
      }
    )

  def test_advertised_money_saving_is_not_recomputed(self):
    """A EUR 25 badge need not equal the EUR 25.02 rounded price difference."""
    value = {
      **option(),
      "list_price": money(9000),
      "per_delivery_price": money(2166),
      "savings": {"type": "amount", "amount": money(2500)},
    }
    self.validator().validate(value)
    self.assertEqual(
      value["list_price"]["amount"] - value["price"]["amount"], 2502
    )
    self.assertEqual(value["savings"]["amount"]["amount"], 2500)

  def test_catalog_and_transactional_line_composition(self):
    """The existing composition carries metadata without changing selection."""
    selected = {
      **option(),
      "list_price": money(9000),
      "per_delivery_price": money(2166),
      "savings": {"type": "amount", "amount": money(2500)},
    }
    variant = {
      "id": "tea",
      "title": "Tea",
      "description": {"plain": "Tea deliveries."},
      "price": selected["price"],
      "list_price": selected["list_price"],
      "purchase_options": [selected],
    }
    self.validator(EXTENSION + "#/$defs/purchase_options_variant").validate(
      variant
    )
    line = {
      "id": "line_1",
      "item": {"id": "tea", "title": "Tea", "price": 6498, "list_price": 9000},
      "quantity": 2,
      "totals": [{"type": "total", "amount": 12996}],
      "selected_purchase_option_id": "prepaid",
      "purchase_options": [selected],
    }
    self.validator(EXTENSION + "#/$defs/line_item").validate(line)
    self.assertEqual(
      line["purchase_options"][0]["per_delivery_price"]["amount"], 2166
    )
    order_line = {
      "id": line["id"],
      "item": line["item"],
      "totals": line["totals"],
      "quantity": {"original": 2, "total": 2, "fulfilled": 0},
      "status": "processing",
      "purchase_option": selected,
    }
    self.validator(EXTENSION + "#/$defs/order_line_item").validate(order_line)
    selected["per_delivery_price"] = money(-1)
    for definition, payload in (
      ("purchase_options_variant", variant),
      ("line_item", line),
      ("order_line_item", order_line),
    ):
      with self.subTest(definition=definition):
        self.assertFalse(
          self.validator(EXTENSION + "#/$defs/" + definition).is_valid(payload)
        )

  def test_documented_price_presentation_examples(self):
    """Validate the actual spec examples against their declared source types."""
    document = (
      ROOT / "docs/specification/shopping/extensions/purchase-options.md"
    ).read_text()
    section = document.split(
      "### Catalog: prepaid plans with different reference prices", 1
    )[1]
    section = section.split("### Checkout: the subscription selected", 1)[0]
    blocks = re.findall(
      r"<!-- ucp:example schema=(\S+)(?: def=(\S+))? -->\n```json\n(.*?)\n```",
      section,
      re.DOTALL,
    )
    self.assertEqual(len(blocks), 3)
    for schema, definition, payload in blocks:
      value = json.loads(payload)
      ref = f"https://ucp.dev/schemas/{schema}.json"
      if definition:
        ref += f"#/$defs/{definition}"
      with self.subTest(schema=ref):
        self.validator(ref).validate(value)
        options = value.get("purchase_options", [value])
        for entry in options:
          currency = entry["price"]["currency"]
          for field in ("list_price", "per_delivery_price"):
            self.assertEqual(entry[field]["currency"], currency)
          if entry["savings"]["type"] == "amount":
            self.assertEqual(entry["savings"]["amount"]["currency"], currency)


if __name__ == "__main__":
  unittest.main()
