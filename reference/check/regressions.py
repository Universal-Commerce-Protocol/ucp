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

"""Focused REST and MCP regressions for edge cases and invariants."""

import uuid
from unittest.mock import patch

from mcp import MCPError

from reference.business.store import DISCOUNT_CODES
from reference.check.harness import (
  BUSINESS,
  BUYER,
  PLATFORM,
  Bundle,
  Traced,
  expect,
  first_message,
  rejected,
  world,
)


async def check_idempotency(transport: str, bundle: Bundle):
  """Reject malformed retry keys before any cart is created."""
  async with world(transport, "core") as platform:
    body = {
      "line_items": [{"item": {"id": "var_poster_pack_digital"}, "quantity": 1}]
    }

    async def create(key, payload):
      # Bypass Platform.send, which replaces an empty key with a fresh UUID.
      if transport == "rest":
        headers = {
          "UCP-Agent": f'profile="{platform.profile_url}"',
          "Request-Id": str(uuid.uuid4()),
        }
        if key is not None:
          headers["Idempotency-Key"] = key
        response = await platform.http.post(
          platform.endpoint + platform.operations["create_cart"][1],
          headers=headers,
          json=payload,
        )
        return response.status_code, response.json()
      meta = {"ucp-agent": {"profile": platform.profile_url}}
      if key is not None:
        meta["idempotency-key"] = key
      try:
        result = await platform.mcp.call_tool(
          "create_cart", {"meta": meta, "cart": payload}
        )
      except MCPError as error:
        status = platform.network.log[-1][1].status_code
        expect(
          error.error.code == (-32000 if status == 409 else -32602),
          f"idempotency: wrong JSON-RPC error {error.error.code}",
        )
        return status, error.error.data
      return 200, result.structured_content

    invalid = ["", "   ", "not-a-uuid"]
    if transport == "rest":
      invalid.append(None)  # REST requires the header on create_cart.
    for key in invalid:
      status, _ = await create(key, body)
      expect(status == 400, f"idempotency: accepted key {key!r}")
    key = "98ef9b2d-2c60-4f48-a7ee-964c19aed2d9"
    status, first = await create(key, body)
    expect(status == (201 if transport == "rest" else 200), "valid key")
    expect(first["id"] == "cart_1", "invalid keys created a cart")
    status, again = await create(key, body)
    expect(again == first, "idempotency: raw replay differs")
    call = {"operation": "create_cart", "body": body, "reply": first}
    bundle.check_call(call, f"{transport}/idempotency")
    bundle.check_models(call, f"{transport}/idempotency")
    other = {"line_items": [{**body["line_items"][0], "quantity": 2}]}
    status, _ = await create(key, other)
    expect(status == 409, "idempotency: changed payload was not a conflict")
    if transport == "mcp":
      # OpenRPC leaves create_cart's key optional, but requires it on
      # complete_checkout. Preserve the binding's own requirements.
      status, without_key = await create(None, body)
      expect(status == 200, "idempotency: optional MCP key became required")
      expect(without_key["id"] != first["id"], "call without key was replayed")
      bundle.check_call(
        {**call, "reply": without_key}, "mcp/idempotency/optional"
      )
      try:
        await platform.mcp.call_tool(
          "complete_checkout",
          {
            "meta": {"ucp-agent": {"profile": platform.profile_url}},
            "id": "not-created",
            "checkout": {},
          },
        )
      except MCPError as error:
        expect(error.error.code == -32602, "missing key: JSON-RPC code")
        expect("idempotency-key" in error.error.message, "missing key")
      else:
        expect(False, "idempotency: required MCP key was accepted missing")


async def check_mcp_metadata():
  """Advertise closed tool schemas and enforce the shared metadata types."""
  async with world("mcp", "core") as platform:
    for tool in platform.tools.values():
      for schema in (tool.input_schema, tool.output_schema):
        pending = [schema]
        while pending:
          node = pending.pop()
          if isinstance(node, dict):
            if "$ref" in node:
              ref = node["$ref"]
              expect(ref.startswith("#/$defs/"), f"external tool ref: {ref}")
              expect(
                ref.removeprefix("#/$defs/") in schema.get("$defs", {}),
                f"unresolved tool ref: {ref}",
              )
            pending.extend(node.values())
          elif isinstance(node, list):
            pending.extend(node)
    body = {
      "line_items": [{"item": {"id": "var_poster_pack_digital"}, "quantity": 1}]
    }
    try:
      await platform.mcp.call_tool(
        "create_cart",
        {
          "meta": {
            "ucp-agent": {
              "profile": platform.profile_url.replace("https:", "http:", 1)
            }
          },
          "cart": body,
        },
      )
    except MCPError as error:
      expect(error.error.code == -32001, "HTTP profile: wrong JSON-RPC code")
      expect(
        error.error.data.get("code") == "invalid_profile_url",
        "HTTP profile: wrong negotiation error",
      )
    else:
      expect(False, "HTTP profile was accepted")
    cart = await platform.send("create_cart", body)
    expect(cart["id"] == "cart_1", "invalid metadata created a cart")


async def check_payment_readiness(transport: str, bundle: Bundle):
  """Keep checkout incomplete until the Platform supports a handler."""
  async with world(transport, "core", "no_payment") as platform:
    body = {
      "line_items": [
        {"item": {"id": "var_poster_pack_digital"}, "quantity": 1}
      ],
      "buyer": BUYER,
    }
    checkout = await platform.send("create_checkout", body)
    payment = {
      "payment": {
        "instruments": [
          {"id": "i1", "handler_id": "mock_pay", "type": "mock_instrument"}
        ]
      }
    }
    replies = [checkout]
    replies.append(await platform.send("get_checkout", id=checkout["id"]))
    replies.append(
      await platform.send("complete_checkout", payment, checkout["id"])
    )
    for reply in replies:
      expect(reply["ucp"]["payment_handlers"] == {}, "payment: handler leaked")
      expect(reply["status"] == "incomplete", "payment: checkout is ready")
      expect(first_message(reply) == ("error", "payment_failed"), "payment")
      expect("order" not in reply, "payment: an order was placed")

    # The profile is part of the input on every call. A supported profile
    # can finish the same checkout without replacing it.
    platform.profile_url = f"{PLATFORM}/profiles/core.json"
    ready = await platform.send("get_checkout", id=checkout["id"])
    expect(ready["status"] == "ready_for_complete", "payment: not ready")
    done = await platform.send("complete_checkout", payment, checkout["id"])
    expect(done["status"] == "completed", "payment: could not recover")
    for index, call in enumerate(platform.calls, 1):
      label = f"{transport}/payment-readiness #{index} {call['operation']}"
      bundle.check_call(call, label)
      bundle.check_models(call, label)
    return platform.calls


async def check_empty_checkout(transport: str, bundle: Bundle):
  """Allow empty checkouts to exist, but require an item before completion."""
  line = {"item": {"id": "var_poster_pack_digital"}, "quantity": 1}
  empty = {"line_items": [], "buyer": BUYER}
  payment = {
    "payment": {
      "instruments": [
        {"id": "i1", "handler_id": "mock_pay", "type": "mock_instrument"}
      ]
    }
  }
  async with world(transport, "discount") as platform:
    for source in ("inline", "cart", "update"):
      if source == "cart":
        cart = await platform.send("create_cart", empty)
        checkout = await platform.send(
          "create_checkout", {"cart_id": cart["id"]}
        )
      elif source == "update":
        checkout = await platform.send(
          "create_checkout", {"line_items": [line], "buyer": BUYER}
        )
        checkout = await platform.send("update_checkout", empty, checkout["id"])
      else:
        checkout = await platform.send("create_checkout", empty)
      replies = [
        checkout,
        await platform.send("get_checkout", id=checkout["id"]),
        await platform.send("complete_checkout", payment, checkout["id"]),
      ]
      for reply in replies:
        expect(reply["status"] == "incomplete", f"{source}: empty is ready")
        expect(reply["line_items"] == [], f"{source}: empty items changed")
        expect(first_message(reply) == ("error", "missing"), "empty: message")
        expect(reply["messages"][0]["path"] == "$.line_items", "empty: path")
        expect("order" not in reply, "empty: an order was placed")

      # Zero total is not the policy boundary: a free order with an item
      # can complete. Give this fixture a full discount to prove it.
      with patch.dict(
        DISCOUNT_CODES, {"COMPLIMENTARY": ("Complimentary", 100)}
      ):
        filled = {
          "line_items": [line],
          "buyer": BUYER,
          "discounts": {"codes": ["COMPLIMENTARY"]},
        }
        ready = await platform.send("update_checkout", filled, checkout["id"])
        expect(ready["status"] == "ready_for_complete", "free: not ready")
        expect(ready["totals"][-1]["amount"] == 0, "free: total is not zero")
        done = await platform.send("complete_checkout", payment, checkout["id"])
        expect(done["status"] == "completed", "free: could not complete")
    for index, call in enumerate(platform.calls, 1):
      label = f"{transport}/empty-checkout #{index} {call['operation']}"
      bundle.check_call(call, label)
      bundle.check_models(call, label)
    return platform.calls


async def check_extension_layers(transport: str, bundle: Bundle):
  """Enforce active extension layers and share core models across profiles."""
  line = {"item": {"id": "var_poster_pack_digital"}, "quantity": 1}
  malformed = {"line_items": [line], "discounts": {"codes": "WELCOME10"}}
  async with world(transport, "discount") as platform:
    await rejected(platform, 400, None, "create_cart", malformed)
    # A cart created without the extension can still be read with it, because
    # core models are shared across all negotiated extension sets.
    core_url = f"{PLATFORM}/profiles/core.json"
    core = Traced(platform.network, platform.http, "core", core_url, transport)
    try:
      await core.connect(BUSINESS)
      created = await core.send(
        "create_cart", {"line_items": [line], "buyer": BUYER}
      )
    finally:
      await core.close()
    seen = await platform.send("get_cart", id=created["id"])
    expect(seen["buyer"] == BUYER, "layers: Buyer differed across profiles")
    bundle.check_call(platform.calls[-1], f"{transport}/layers")
    bundle.check_models(platform.calls[-1], f"{transport}/layers")


async def check_cart_conversion(transport: str, bundle: Bundle):
  """Exercise reference-only cart conversion, retries and cancellation."""
  line = {"item": {"id": "var_poster_pack_digital"}, "quantity": 1}
  inline = {
    "line_items": [{**line, "quantity": 2}],
    "buyer": BUYER,
    "context": {"address_country": "CA"},
    "discounts": {"codes": ["WELCOME10"]},
  }
  signals = {"dev.ucp.buyer_ip": "198.51.100.1"}
  calls = []
  async with world(transport, "discount") as platform:
    for index, items in enumerate(([line], []), 1):
      cart = await platform.send("create_cart", {"line_items": items})

      # Recognized checkout-state inputs (base and negotiated extensions) are
      # rejected alongside cart_id without creating a checkout.
      disallowed = [
        {"line_items": inline["line_items"]},
        {"line_items": []},
        {"buyer": BUYER},
        {"context": inline["context"]},
        {"payment": {}},
        {"discounts": inline["discounts"]},
      ]
      for extra in disallowed:
        await rejected(
          platform,
          400,
          None,
          "create_checkout",
          {"cart_id": cart["id"], **extra},
        )

      # Request-scoped signals, attribution and unknown properties may
      # accompany cart_id.
      body = {
        "cart_id": cart["id"],
        "signals": signals,
        "attribution": {"utm_source": "test"},
        "com.example.extra": "ignored",
      }
      key = str(uuid.uuid5(uuid.NAMESPACE_URL, cart["id"]))
      once = await platform.send("create_checkout", body, key=key)
      expect(
        once["id"] == f"chk_{index}",
        "conversion: rejected create_checkout created a checkout",
      )
      for field in ("buyer", "context", "discounts"):
        expect(field not in once, f"conversion: unexpected {field} in checkout")
      expect(
        once["line_items"] == cart["line_items"],
        "conversion: checkout items differ from cart contents",
      )
      expect(once["status"] == "incomplete", "conversion: unexpected status")

      # Distinct requests still resolve to the same active checkout.
      twice = await platform.send("create_checkout", {"cart_id": cart["id"]})
      expect(once == twice, "conversion: a cart became two checkouts")

      await platform.send("cancel_cart", id=cart["id"])
      missing = await platform.send("create_checkout", {"cart_id": cart["id"]})
      expect(platform.status == 200, "conversion: not_found is not HTTP 200")
      expect(missing["ucp"]["status"] == "error", "conversion: cart survived")
      expect(
        first_message(missing) == ("error", "not_found"),
        "conversion: a canceled cart reused its checkout",
      )

      # Deleting the cart neither deletes its checkout nor changes a replay
      # of the original request with the original idempotency key.
      existing = await platform.send("get_checkout", id=once["id"])
      expect(existing == once, "conversion: canceling cart changed checkout")
      replay = await platform.send("create_checkout", body, key=key)
      expect(replay == once, "conversion: idempotent replay changed")

    # The other branch still uses the inline inputs normally.
    checkout = await platform.send("create_checkout", inline)
    expect(checkout["buyer"] == BUYER, "inline checkout: Buyer differs")
    expect(
      checkout["context"] == inline["context"],
      "inline checkout: context differs",
    )
    expect(
      checkout["discounts"]["codes"] == inline["discounts"]["codes"],
      "inline checkout: discount codes differ",
    )
    expect(
      checkout["line_items"][0]["quantity"] == 2, "inline checkout: quantity"
    )
    expect(
      checkout["status"] == "ready_for_complete", "inline checkout: status"
    )
    for index, call in enumerate(platform.calls, 1):
      if "reply" in call:
        label = f"{transport}/cart-conversion #{index} {call['operation']}"
        bundle.check_call(call, label)
        bundle.check_models(call, label)
    calls.extend(platform.calls)

  # Without the discount extension, `discounts` is an unknown property and
  # remains tolerated alongside cart_id under open-schema rules.
  async with world(transport, "core") as platform:
    cart = await platform.send("create_cart", {"line_items": [line]})
    checkout = await platform.send(
      "create_checkout",
      {"cart_id": cart["id"], "discounts": inline["discounts"]},
    )
    expect("discounts" not in checkout, "core: discounts without the extension")
    expect(
      checkout["line_items"] == cart["line_items"],
      "core: cart items changed",
    )
    calls.extend(platform.calls)
  return calls


async def check_search_filters(transport: str, bundle: Bundle):
  """Apply every search filter, or say in a message that it was dropped."""
  usd = {"currency": "USD"}
  dropped = "unsupported_filter"
  standard, annotated = "var_field_guide_standard", "var_field_guide_annotated"
  # (query, filters, context, ids of all variants returned, codes)
  cases = [
    ("poster", {"price": {"max": 900}}, usd, ["var_poster_pack_digital"], []),
    ("poster", {"price": {"max": 899}}, usd, [], []),
    ("guide", {}, usd, [standard, annotated], []),
    # Variants that do not match are left out, not only moved down.
    ("guide", {"price": {"min": 2400}}, usd, [annotated], []),
    ("guide", {"price": {"min": 1801, "max": 2399}}, usd, [], []),
    (
      "guide",
      {"categories": ["shoes", "Books"]},
      usd,
      [standard, annotated],
      [],
    ),
    ("guide", {"categories": ["shoes"]}, usd, [], []),
    ("poster", {"categories": ["Books"]}, usd, [], []),
    ("guide", {"condition": ["used", "new"]}, usd, [annotated], []),
    ("guide", {"condition": ["refurbished"]}, usd, [], []),
    # Price and condition each match a variant here, but not the same one.
    ("guide", {"condition": ["new"], "price": {"max": 1800}}, usd, [], []),
    (
      "poster",
      {"price": {"max": 1}},
      {"currency": "EUR"},
      ["var_poster_pack_digital"],
      [dropped],
    ),
    (
      "poster",
      {"price": {"max": 1}},
      {},
      ["var_poster_pack_digital"],
      [dropped],
    ),
    (
      "poster",
      {"com.example.color": ["red"]},
      usd,
      ["var_poster_pack_digital"],
      [dropped],
    ),
    # A dropped filter does not stop the others from being applied.
    (
      "poster",
      {"com.example.color": ["red"], "price": {"max": 1}},
      usd,
      [],
      [dropped],
    ),
  ]
  async with world(transport, "core") as platform:
    for query, filters, context, ids, codes in cases:
      body = {"query": query, "filters": filters, "context": context}
      reply = await platform.send("search_catalog", body)
      what = f"{transport}/filters {filters} {context}"
      found = [v["id"] for p in reply["products"] for v in p["variants"]]
      expect(found == ids, f"{what}: returned {found}")
      messages = reply.get("messages", [])
      expect([m["code"] for m in messages] == codes, f"{what}: {messages}")
    for index, call in enumerate(platform.calls, 1):
      label = f"{transport}/filters #{index}"
      bundle.check_call(call, label)
      bundle.check_models(call, label)
    return platform.calls
