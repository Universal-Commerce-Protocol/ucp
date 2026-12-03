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

"""End-to-end shopping funnel and transcripted error flows."""

from reference.check.harness import (
  BUSINESS,
  BUYER,
  PLATFORM,
  Bundle,
  Traced,
  check_envelope,
  check_resolver,
  check_totals,
  check_wire,
  expect,
  first_message,
  rejected,
  world,
)
from reference.platform.client import shop


async def funnel(transport: str, name: str, bundle: Bundle):
  """Run the shopping funnel and check every call it made."""
  async with world(transport, name) as platform:
    business = platform.business
    await shop(platform, "field guide")
    log = platform.network.log
  done = platform.calls[-1]["reply"]

  what = f"{transport}/{name}"
  expect(done["status"] == "completed", f"{what}: ended {done['status']}")
  expect("order" in done, f"{what}: completed without an order")
  # Two copies at 18.00, and 10% off with the extension: worked out by hand.
  wanted = [("subtotal", 3600), ("total", 3600)]
  if name == "discount":
    wanted.insert(1, ("items_discount", -360))
    wanted[-1] = ("total", 3240)
  totals = [(total["type"], total["amount"]) for total in done["totals"]]
  expect(totals == wanted, f"{what}: totals are {totals}, not {wanted}")
  for index, call in enumerate(platform.calls, 1):
    label = f"{what} #{index} {call['operation']}"
    bundle.check_call(call, label)
    bundle.check_models(call, label)
    check_envelope(call, name, label)
    check_totals(call, label)
    check_resolver(call, business, label)
    # REST answers with the status the service definition gives; MCP
    # results are always 200.
    responses = bundle.operations[call["operation"]]["responses"]
    status = int(next(iter(responses))) if transport == "rest" else 200
    got = platform.statuses[index - 1]
    expect(got == status, f"{label}: HTTP {got}, not {status}")
    if call["operation"] == "create_checkout" and name == "discount":
      applied = call["reply"].get("discounts", {}).get("applied")
      expect(applied, f"{label}: the cart's discount did not carry forward")
  check_wire(log, what)
  return platform.calls, log


async def edges(transport: str, bundles: dict[str, Bundle]):
  """Exercise protocol errors, error responses and the remaining operations."""
  line = {"item": {"id": "var_poster_pack_digital"}, "quantity": 1}
  calls, log = [], []

  def keep(platform: Traced, name: str, last: bool = True) -> None:
    for index, call in enumerate(platform.calls, 1):
      if "reply" in call:
        label = f"{transport}/errors/{name} #{index} {call['operation']}"
        bundles[name].check_call(call, label)
        bundles[name].check_models(call, label)
    calls.extend(platform.calls)
    if last:
      log.extend(platform.network.log)

  # --- protocol errors: the request never reaches a handler ---------------
  search = ("search_catalog", {"query": "poster"})
  async with world(transport, "core", "missing") as platform:
    await rejected(platform, 424, "profile_unreachable", *search)
    keep(platform, "core")
  async with world(transport, "core", "malformed") as platform:
    await rejected(platform, 422, "profile_malformed", *search)
    keep(platform, "core")
  async with world(transport, "core", "old") as platform:
    await rejected(platform, 422, "version_unsupported", *search)
    keep(platform, "core")
  async with world(transport, "core") as platform:
    platform.profile_url = "http://platform.example/profiles/core.json"
    await rejected(platform, 400, "invalid_profile_url", *search)
    keep(platform, "core")

  # --- no capability in common: a business outcome, HTTP 200 ---------------
  async with world(transport, "core", "stranger") as platform:
    reply = await platform.send("create_cart", {"line_items": [line]})
    expect(platform.status == 200, "incompatible: not HTTP 200")
    expect(reply["ucp"]["status"] == "error", "incompatible: status")
    expect(
      first_message(reply) == ("error", "capabilities_incompatible"),
      f"incompatible: {reply['messages']}",
    )
    keep(platform, "core")

  # --- the core Platform: no discount extension ----------------------------
  async with world(transport, "core") as platform:
    # A request that does not match the generated type is rejected.
    await rejected(platform, 400, None, "create_cart", {"line_items": "none"})

    # `discounts` means nothing without the extension, whatever its shape.
    # It is not validated, not applied and not echoed.
    body = {"line_items": [line], "discounts": {"codes": "WELCOME10"}}
    cart = await platform.send("create_cart", body)
    expect("discounts" not in cart, "core: discounts without the extension")
    expect(cart["totals"][-1]["amount"] == 900, "core: a discount was applied")

    # An update that cannot be applied leaves the cart as it was and says
    # why. The cart still exists, so this is not an error response.
    unknown = {"line_items": [{"item": {"id": "var_none"}, "quantity": 1}]}
    reply = await platform.send("update_cart", unknown, cart["id"])
    expect(reply["ucp"]["status"] == "success", "update: error response")
    expect(first_message(reply) == ("error", "item_unavailable"), "update")
    expect(reply["line_items"] == cart["line_items"], "update: cart changed")

    # Repeating a call with its idempotency key replays the first reply.
    key = "0e3c0b5e-7f9a-4d55-9d2e-3c1a5b7d9f10"
    new_cart = ("create_cart", {"line_items": [line]}, None, key)
    first = await platform.send(*new_cart)
    again = await platform.send(*new_cart)
    expect(first == again, "idempotency: the replay differs")
    other = {"line_items": [{**line, "quantity": 3}]}
    await rejected(platform, 409, None, "create_cart", other, None, key)

    # Cancel returns the cart as it was; afterwards the cart is gone.
    gone = await platform.send("cancel_cart", None, first["id"])
    expect(gone["id"] == first["id"], "cancel_cart: wrong cart returned")
    reply = await platform.send("get_cart", None, first["id"])
    expect(platform.status == 200, "not_found: not HTTP 200")
    expect(first_message(reply) == ("error", "not_found"), "get after cancel")

    # A checkout without a Buyer email is incomplete, and stays so when the
    # Platform tries to complete it anyway.
    checkout = await platform.send("create_checkout", {"line_items": [line]})
    expect(checkout["status"] == "incomplete", "checkout: not incomplete")
    expect(first_message(checkout) == ("error", "missing"), "checkout: message")
    paid = {"id": "i1", "handler_id": "mock_pay", "type": "mock_instrument"}
    payment = {"payment": {"instruments": [paid]}}
    reply = await platform.send("complete_checkout", payment, checkout["id"])
    expect(reply["status"] == "incomplete", "complete: accepted too early")

    # Once ready, payment fails with two instruments, and with an
    # instrument type the checkout did not offer. Both can be retried.
    ready = {"line_items": [line], "buyer": BUYER}
    reply = await platform.send("update_checkout", ready, checkout["id"])
    expect(reply["status"] == "ready_for_complete", "checkout: not ready")
    for wrong in ([paid, {**paid, "id": "i2"}], [{**paid, "type": "other"}]):
      attempt = {"payment": {"instruments": wrong}}
      reply = await platform.send("complete_checkout", attempt, checkout["id"])
      expect(first_message(reply) == ("error", "payment_failed"), "payment")

    # Cancel works once.
    reply = await platform.send("cancel_checkout", None, checkout["id"])
    expect(reply["status"] == "canceled", "cancel_checkout: not canceled")
    reply = await platform.send("cancel_checkout", None, checkout["id"])
    expect(first_message(reply) == ("error", "not_allowed"), "second cancel")

    # A search with no query, and a search paged one product at a time.
    reply = await platform.send("search_catalog", {})
    expect(first_message(reply) == ("error", "missing"), "empty search")
    paged = {"query": "of", "pagination": {"limit": 1}}
    page = await platform.send("search_catalog", paged)
    expect(page["pagination"]["has_next_page"], "search: no second page")
    cursor = {"limit": 1, "cursor": page["pagination"]["cursor"]}
    following = await platform.send(
      "search_catalog", {"query": "of", "pagination": cursor}
    )
    expect(following["products"] != page["products"], "search: same page twice")
    keep(platform, "core")

  # --- the discount Platform ------------------------------------------------
  async with world(transport, "discount") as platform:
    # An unknown code is reported and not applied.
    body = {"line_items": [line], "discounts": {"codes": ["FREE"]}}
    cart = await platform.send("create_cart", body)
    expect(
      first_message(cart) == ("warning", "discount_code_invalid"),
      f"unknown code: {cart.get('messages')}",
    )
    expect("applied" not in cart["discounts"], "unknown code was applied")

    # Converting the same cart twice returns the one open checkout.
    once = await platform.send("create_checkout", {"cart_id": cart["id"]})
    twice = await platform.send("create_checkout", {"cart_id": cart["id"]})
    expect(once["id"] == twice["id"], "a cart became two checkouts")

    # Idempotency keys belong to one Platform. Another Platform that sends
    # the same key and request gets its own cart, shaped by what it
    # negotiated.
    key = "7d1f4c2a-9b3e-4a61-8c5d-2e6f8a0b4c13"
    body = {"line_items": [line], "discounts": {"codes": ["WELCOME10"]}}
    mine = await platform.send("create_cart", body, None, key)
    url = f"{PLATFORM}/profiles/core.json"
    other = Traced(platform.network, platform.http, "core", url, transport)
    try:
      theirs = await (await other.connect(BUSINESS)).send(
        "create_cart", body, None, key
      )
    finally:
      await other.close()
    expect(mine["id"] != theirs["id"], "an idempotency key crossed Platforms")
    expect("discounts" not in theirs, "a reply crossed Platforms")
    keep(other, "core", last=False)
    keep(platform, "discount")
  return calls, log
