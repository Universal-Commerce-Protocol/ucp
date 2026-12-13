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

"""Checks for generated artifacts, capability negotiation, and handlers."""

import copy
import json
import subprocess
import tempfile

from reference import build
from reference.business.negotiation import (
  ProtocolError,
  negotiate,
  payment_handlers,
  relevant,
)
from reference.check.harness import (
  CART,
  CHECKOUT,
  DISCOUNT,
  SEARCH,
  VERSION,
  Bundle,
  expect,
)


def check_generated() -> dict[str, Bundle]:
  """Check the generated 1 + N layers and the profiles they came from."""
  base = Bundle(build.OUT / "base")
  base.check_consistent("base")
  full = Bundle(build.OUT / "full", extensions=(DISCOUNT,))
  full.check_consistent("full")

  ext_root = build.OUT / "extensions"
  for ext_dir in sorted(ext_root.iterdir()):
    ext_bundle = Bundle(ext_dir, extensions=(ext_dir.name,))
    ext_bundle.check_consistent(f"extensions/{ext_dir.name}")
    delta = json.loads((ext_dir / "delta.json").read_text())["$defs"]
    for core_type in ("Cart", "Checkout", "Buyer", "LineItem"):
      expect(
        core_type not in delta,
        f"extensions/{ext_dir.name}: duplicated core type {core_type}",
      )

  # The types each sample Platform works with: `core` negotiates no
  # extension, `discount` negotiates the only one the Business declares.
  bundles = {"core": base, "discount": full}

  # Profiles are checked by the released validator against profile.json.
  served = {
    "business_schema": [build.load(build.ROOT / "business/profile.json")]
  }
  served["platform_schema"] = list(build.platform_profiles().values())
  for definition, profiles in served.items():
    for profile in profiles:
      with tempfile.NamedTemporaryFile("w", suffix=".json") as payload:
        json.dump(profile, payload)
        payload.flush()
        schema = build.REPO / "source/schemas/profile.json"
        result = subprocess.run(
          [build.ucp_schema(), "validate", payload.name, "--schema", schema]
          + ["--def", definition, "--op", "read", "--response", "--json"],
          capture_output=True,
          text=True,
        )
      expect(result.returncode == 0, f"{definition}: {result.stdout}")
  return bundles


def check_negotiation() -> None:
  """Check the intersection algorithm against cases worked out by hand."""
  business = build.load(build.ROOT / "business/profile.json")

  def platform(capabilities: dict, version: str = VERSION) -> dict:
    entries = {
      name: [{"version": v} for v in versions]
      for name, versions in capabilities.items()
    }
    return {"ucp": {"version": version, "capabilities": entries}}

  def active(capabilities: dict) -> set[str]:
    return set(negotiate(business, platform(capabilities)))

  everything = [SEARCH, CART, CHECKOUT, DISCOUNT]
  cases = {
    "all four": ({c: [VERSION] for c in everything}, set(everything)),
    "no discount": (
      {c: [VERSION] for c in everything[:3]},
      set(everything[:3]),
    ),
    # The extension extends cart and checkout. One parent is enough.
    "one parent": (
      {CHECKOUT: [VERSION], DISCOUNT: [VERSION]},
      {CHECKOUT, DISCOUNT},
    ),
    # With neither parent the extension is an orphan and is pruned.
    "orphan": ({SEARCH: [VERSION], DISCOUNT: [VERSION]}, {SEARCH}),
    # A capability with no version in common is left out.
    "no common version": (
      {CART: ["2025-01-01"], CHECKOUT: [VERSION]},
      {CHECKOUT},
    ),
    "highest common": ({CART: ["2025-01-01", VERSION]}, {CART}),
    "nothing shared": ({"com.example.loyalty": [VERSION]}, set()),
  }
  for label, (offered, wanted) in cases.items():
    got = active(offered)
    expect(got == wanted, f"negotiation, {label}: {sorted(got)}")

  try:
    negotiate(business, platform({}, version="2025-01-01"))
    expect(False, "negotiation: an unsupported protocol version was accepted")
  except ProtocolError as error:
    expect(error.code == "version_unsupported", f"negotiation: {error.code}")

  # A response lists the operation's own capability and its extensions only.
  full = negotiate(business, platform({c: [VERSION] for c in everything}))
  expect(set(relevant(full, CART)) == {CART, DISCOUNT}, "relevance: cart")
  expect(set(relevant(full, SEARCH)) == {SEARCH}, "relevance: catalog")

  # Discount stays active through Cart, but cannot stand in for Checkout.
  cart_active = negotiate(
    business, platform({CART: [VERSION], DISCOUNT: [VERSION]})
  )
  expect(
    set(relevant(cart_active, CART)) == {CART, DISCOUNT},
    "relevance: cart without checkout",
  )
  expect(
    relevant(cart_active, CHECKOUT) == {},
    "relevance: checkout was not negotiated",
  )


def check_payment_handlers() -> None:
  """Check instrument restrictions, including omission on either side."""
  name = "com.example.pay"
  entry = {
    "id": "business_handler",
    "version": VERSION,
    "config": {"merchant_id": "merchant_123"},
  }
  card = {
    "type": "card",
    "constraints": {"properties": {"brand": {"enum": ["visa"]}}},
  }
  gift_card = {"type": "gift_card"}
  finite = {"available_instruments": [gift_card, card]}
  cases = {
    "both omitted": ({}, [{}], [entry]),
    "business omitted": ({}, [finite], [{**entry, **finite}]),
    "platform omitted": (finite, [{}], [{**entry, **finite}]),
    "finite, business order": (
      finite,
      [{"available_instruments": [{"type": "card"}, gift_card]}],
      [{**entry, **finite}],
    ),
    "finite, overlap": (
      finite,
      [{"available_instruments": [{"type": "card"}]}],
      [{**entry, "available_instruments": [card]}],
    ),
    "finite, disjoint": (
      {"available_instruments": [gift_card]},
      [{"available_instruments": [card]}],
      [],
    ),
    "version mismatch": ({}, [{"version": "2025-01-01"}], []),
    "other version cannot remove restrictions": (
      finite,
      [
        {"available_instruments": [card]},
        {"version": "2025-01-01"},
      ],
      [{**entry, "available_instruments": [card]}],
    ),
    "other version cannot add instruments": (
      finite,
      [
        {"available_instruments": [card]},
        {"version": "2025-01-01", "available_instruments": [gift_card]},
      ],
      [{**entry, "available_instruments": [card]}],
    ),
  }
  for label, (ours, theirs, wanted) in cases.items():
    business = {"ucp": {"payment_handlers": {name: [{**entry, **ours}]}}}
    platform = {
      "ucp": {
        "payment_handlers": {
          name: [
            {"id": "platform_handler", "version": VERSION, **entry}
            for entry in theirs
          ]
        }
      }
    }
    before = copy.deepcopy((business, platform))
    got = payment_handlers(business, platform)
    expected = {name: wanted} if wanted else {}
    expect(got == expected, f"payment handlers, {label}: {got}")
    expect(
      (business, platform) == before,
      f"payment handlers, {label}: profile was mutated",
    )
