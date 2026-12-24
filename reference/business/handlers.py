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

"""One function per operation: typed objects in, typed objects out.

A handler knows nothing about HTTP, MCP or negotiation. `call.body` is the
request as its generated core model, and the handler returns the response as
a generated core model (`LineItem`, `Total`, `MessageError`, ...) plus any
negotiated extension objects from that extension's delta models.

What the Business keeps between calls is typed as well. A `StoredCart` or
`StoredCheckout` holds what the Platform set, as the objects it arrived
in, so the code reads `checkout.buyer.email`. The response is built from
the stored object on every call.

The generated models accept unknown properties, as the schemas do. So it
is the code here, not the models, that keeps an extension's fields out of
a response when the extension was not negotiated; see `_priced`.

Each handler is registered under its own name, and that name is an
operationId emitted by `ucp-schema generate-openapi`. Add a capability to
the profile and the Business refuses to start until the new operations
have handlers here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from pydantic import BaseModel

from reference import build
from reference.business.store import (
  CHECKOUT_EXPIRES_AT,
  CURRENCY,
  DISCOUNT_CODES,
  EACH,
  Store,
  StoredCart,
  StoredCheckout,
)
from reference.generated.base import models

CATALOG = "dev.ucp.shopping.catalog.search"
CART = "dev.ucp.shopping.cart"
CHECKOUT = "dev.ucp.shopping.checkout"
DISCOUNT = "dev.ucp.shopping.discount"

discount_models = build.extension_models(DISCOUNT)


@dataclass
class Call:
  """One operation invocation, after negotiation and request validation."""

  store: Store
  ucp: dict  # the `ucp` envelope every response to this call carries
  active: set[str]  # names of the capabilities negotiated for this call
  base_url: str  # where the Business is served, for links it hands out
  id: str | None = None  # the cart or checkout the operation targets
  body: Any = None  # the request, as its generated base model


class OutcomeError(Exception):
  """A business outcome with no resource to return, such as not found.

  `Business.call` turns it into an error response: `ucp.status` is "error"
  and `messages` says why.
  """

  def __init__(self, code: str, content: str):
    """Carry the code and text of one error message."""
    super().__init__(content)
    self.code = code


OPERATIONS: dict[str, tuple[str, Callable[[Call], BaseModel]]] = {}


def operation(capability: str):
  """Register a handler and name the capability its operation belongs to."""

  def register(handler: Callable[[Call], BaseModel]):
    OPERATIONS[handler.__name__] = (capability, handler)
    return handler

  return register


# --- shared pieces ----------------------------------------------------------


def _error(
  code: str, content: str, path: str | None = None
) -> models.MessageError:
  """Build a recoverable error message; `path` points into the response."""
  return models.MessageError(
    type="error", code=code, content=content, severity="recoverable", path=path
  )


def _stored(table: dict, id: str | None, noun: str):
  """Return a stored cart or checkout, or end the call with not found."""
  if id not in table:
    raise OutcomeError("not_found", f"{noun} not found or has expired.")
  return table[id]


def _previous(line, stored: dict, named: set):
  """Take the stored line that `line` updates: by its id, or by its item."""
  if line.id in stored:
    return stored.pop(line.id)
  for id, candidate in stored.items():
    if id not in named and candidate.item.id == line.item.id:
      return stored.pop(id)
  return None


def _check_units(call: Call, lines: list, before: list | None = None):
  """Return the lines to store, and an error for each line refused.

  The store sells by the piece and converts nothing, so it refuses a line
  whose `quantity_unit` asserts any other unit or scale. On update, a refused
  line stays as it was in `before`. `_priced` reports items not sold here.
  """
  kept, refused = [], []
  stored = {f"li_{n}": line for n, line in enumerate(before or [], 1)}
  named = {line.id for line in lines} if stored else set()
  for line in lines:
    previous = _previous(line, stored, named) if stored else None
    unit = line.item.quantity_unit
    if (
      unit is None
      or (unit.unit, unit.scale or 0) == EACH
      or not call.store.item(line.item.id)
    ):
      kept.append(line)
      continue
    if previous:
      kept.append(previous)
    refused.append(
      _error(
        "quantity_unit_mismatch",
        f"Item '{line.item.id}' is sold by the piece (unit C62, scale 0), "
        f"not in unit {unit.unit} at scale {unit.scale or 0}.",
      )
    )
  return kept, refused


def _requested(call: Call, kind: type[StoredCart] = StoredCart):
  """Read what the Platform set on a cart or checkout from the request."""
  body = call.body
  # Lines with `parent_id` on an update are bundle components: ignored.
  lines = [
    line
    for line in body.line_items or []
    if not isinstance(line, models.LineItemUpdateRequest)
    or line.parent_id is None
  ]
  requested = kind(
    line_items=lines,
    codes=[],
    buyer=body.buyer,
    context=body.context,
  )
  # `discounts` belongs to the discount extension. Without the extension it
  # is an unknown property of any shape, so it is not validated or read.
  raw = (body.model_extra or {}).get("discounts")
  if DISCOUNT in call.active and raw is not None:
    parsed = discount_models.DiscountsObjectCreateRequest.model_validate(raw)
    requested.codes = parsed.codes or []
  return requested


def _totals(kind: type, subtotal: int, discount: int) -> list:
  """Return totals of a given type: subtotal, discount if any, and total."""
  totals = [kind(type="subtotal", amount=subtotal)]
  if discount:
    totals.append(kind(type="items_discount", amount=-discount))
  return [*totals, kind(type="total", amount=subtotal - discount)]


@dataclass
class Priced:
  """A cart or checkout, priced: the parts of a response that cost money."""

  line_items: list[models.LineItem]
  totals: list[models.TotalsItem]
  discounts: Any
  warnings: list[models.MessageWarning]


def _priced(call: Call, cart: StoredCart) -> Priced:
  """Price a stored cart or checkout for the calling Platform.

  This is the store's own logic: look up each item, price the line, apply
  a discount code. A real Business would call its catalog and pricing here.
  """
  # Stored codes show only to a Platform that negotiated the extension.
  codes = cart.codes if DISCOUNT in call.active else []
  warnings, applied, offer, percent = [], None, "", 0
  for index, code in enumerate(codes):
    known = DISCOUNT_CODES.get(code.upper())  # codes match case-insensitively
    if known and not applied:
      applied, (offer, percent) = code, known
      continue
    # The store has one code, so a second valid code is the same one again.
    reason = "already_applied" if known else "invalid"
    warnings.append(
      models.MessageWarning(
        type="warning",
        code=f"discount_code_{reason}",
        path=f"$.discounts.codes[{index}]",
        content=f"Code '{code}' is {reason.replace('_', ' ')}.",
      )
    )

  line_items, allocations, subtotal, discount = [], [], 0, 0
  for index, line in enumerate(cart.line_items):
    item = call.store.item(line.item.id)
    if not item:
      raise OutcomeError(
        "item_unavailable", f"Item '{line.item.id}' is not sold here."
      )
    line_subtotal = item.price * line.quantity
    line_discount = line_subtotal * percent // 100
    line_items.append(
      models.LineItem(
        id=f"li_{index + 1}",
        item=models.Item(id=item.id, title=item.title, price=item.price),
        quantity=line.quantity,
        totals=_totals(models.Total, line_subtotal, line_discount),
      )
    )
    if line_discount:
      allocations.append(
        discount_models.Allocation(
          path=f"$.line_items[{index}]", amount=line_discount
        )
      )
    subtotal += line_subtotal
    discount += line_discount

  discounts = None
  if codes:
    discounts = discount_models.DiscountsObject(codes=codes)
  if discount:
    discounts.applied = [
      discount_models.AppliedDiscount(
        code=applied,
        title=offer,
        amount=discount,
        method="each",
        allocations=allocations,
      )
    ]
  totals = _totals(models.TotalsItem, subtotal, discount)
  return Priced(line_items, totals, discounts, warnings)


# --- catalog ----------------------------------------------------------------


@operation(CATALOG)
def search_catalog(call: Call) -> models.CatalogSearchResponse:
  """Find products by text; the variant ids returned are cart item ids."""
  body: models.CatalogSearchRequest = call.body
  query = (body.query or "").strip()
  if not query:
    # This store recognizes one search input, the query text.
    missing = _error("missing", "Provide a search query.")
    return models.CatalogSearchResponse(
      ucp=call.ucp, products=[], messages=[missing]
    )
  found = call.store.search(query)
  page = body.pagination
  start = int(page.cursor) if page and (page.cursor or "").isdigit() else 0
  end = start + (page and page.limit or 10)
  more = end < len(found)
  return models.CatalogSearchResponse(
    ucp=call.ucp,
    products=found[start:end],
    pagination=models.PaginationResponse(
      has_next_page=more, cursor=str(end) if more else None
    ),
  )


# --- cart -------------------------------------------------------------------


def _cart(
  call: Call, cart_id: str | None, *problems: models.MessageError
) -> models.Cart:
  """Return the cart resource, priced for the calling Platform.

  `problems` are errors to report when a request changed nothing.
  """
  cart = _stored(call.store.carts, cart_id, "Cart")
  priced = _priced(call, cart)
  return models.Cart(
    ucp=call.ucp,
    id=cart_id,
    line_items=priced.line_items,
    currency=CURRENCY,
    totals=priced.totals,
    **({"discounts": priced.discounts} if priced.discounts is not None else {}),
    buyer=cart.buyer,
    context=cart.context,
    messages=[*priced.warnings, *problems] or None,
    continue_url=f"{call.base_url}/cart/{cart_id}",
  )


@operation(CART)
def create_cart(call: Call) -> models.Cart:
  """Start a cart from line items."""
  cart = _requested(call)
  cart.line_items, refused = _check_units(call, cart.line_items)
  _priced(call, cart)  # raises for an unknown item; nothing is stored yet
  cart_id = call.store.new_id("cart")
  call.store.carts[cart_id] = cart
  return _cart(call, cart_id, *refused)


@operation(CART)
def get_cart(call: Call) -> models.Cart:
  """Return the current cart."""
  return _cart(call, call.id)


@operation(CART)
def update_cart(call: Call) -> models.Cart:
  """Replace the whole cart with what the Platform sent."""
  before = _stored(call.store.carts, call.id, "Cart")
  cart = _requested(call)
  cart.line_items, refused = _check_units(
    call, cart.line_items, before.line_items
  )
  try:
    _priced(call, cart)
  except OutcomeError as error:
    # The cart still exists, so this is a recoverable error on the cart as
    # it stands, not an error response.
    return _cart(call, call.id, _error(error.code, str(error)))
  call.store.carts[call.id] = cart
  return _cart(call, call.id, *refused)


@operation(CART)
def cancel_cart(call: Call) -> models.Cart:
  """Delete the cart and return its last state."""
  response = _cart(call, call.id)
  del call.store.carts[call.id]
  return response


# --- checkout ---------------------------------------------------------------


def _checkout(
  call: Call, checkout_id: str | None, *problems: models.MessageError
) -> models.Checkout:
  """Return the checkout resource, priced for the calling Platform.

  `problems` are errors to report when a request changed nothing.
  """
  checkout = _stored(call.store.checkouts, checkout_id, "Checkout")
  priced = _priced(call, checkout)
  errors = list(problems)
  status, expires_at, continue_url = checkout.status, None, None
  if checkout.status == "open":
    # `ready_for_complete` is returned exactly when Complete Checkout would
    # be accepted. This store needs an item, a Buyer email and a mutually
    # supported payment handler.
    if not (checkout.buyer and checkout.buyer.email):
      errors.append(
        _error("missing", "Buyer email is required.", "$.buyer.email")
      )
    if not checkout.line_items:
      errors.append(_error("missing", "Add at least one item.", "$.line_items"))
    if not call.ucp["payment_handlers"]:
      errors.append(
        _error(
          "payment_failed",
          "Platform profile must support a payment handler this store offers.",
          "$.ucp.payment_handlers",
        )
      )
    status = "incomplete" if errors else "ready_for_complete"
    expires_at = CHECKOUT_EXPIRES_AT
    continue_url = f"{call.base_url}/checkout/{checkout_id}"
  return models.Checkout(
    ucp=call.ucp,
    id=checkout_id,
    status=status,
    line_items=priced.line_items,
    currency=CURRENCY,
    totals=priced.totals,
    **({"discounts": priced.discounts} if priced.discounts is not None else {}),
    buyer=checkout.buyer,
    context=checkout.context,
    messages=[*priced.warnings, *errors] or None,
    links=[
      models.Link(type="terms_of_service", url=f"{call.base_url}/terms"),
      models.Link(type="privacy_policy", url=f"{call.base_url}/privacy"),
    ],
    expires_at=expires_at,
    continue_url=continue_url,
    order=checkout.order,
  )


def _open(call: Call) -> StoredCheckout:
  """Return the stored checkout if it can still change."""
  checkout = _stored(call.store.checkouts, call.id, "Checkout")
  if checkout.status != "open":
    raise OutcomeError(
      "not_allowed", f"Checkout is {checkout.status} and cannot be changed."
    )
  return checkout


def _offered(
  response: models.Checkout, payment: models.PaymentCompleteRequest
) -> bool:
  """Tell whether a payment is exactly one instrument the checkout offers.

  The instrument must name a payment handler the checkout lists and be of
  a type that handler takes. A handler that lists no types takes any.
  """
  sent = payment.instruments or []
  handlers = [h for hs in response.ucp.payment_handlers.values() for h in hs]
  return len(sent) == 1 and any(
    handler.id == sent[0].handler_id
    and (
      handler.available_instruments is None
      or sent[0].type in [i.type for i in handler.available_instruments]
    )
    for handler in handlers
  )


@operation(CHECKOUT)
def create_checkout(call: Call) -> models.Checkout:
  """Start a checkout from line items or from a cart."""
  refused = []
  cart_id = getattr(call.body, "cart_id", None)
  if cart_id is not None:
    if CART not in call.active:
      raise OutcomeError(
        "capabilities_incompatible",
        "cart_id needs the Cart capability, which was not negotiated.",
      )
    cart = _stored(call.store.carts, cart_id, "Cart")
    for checkout_id, existing in call.store.checkouts.items():
      if existing.cart_id == cart_id and existing.status == "open":
        return _checkout(call, checkout_id)  # converting twice is idempotent
    checkout = StoredCheckout(
      line_items=cart.line_items,
      codes=cart.codes,
      buyer=cart.buyer,
      context=cart.context,
      cart_id=cart_id,
    )
  else:
    checkout = _requested(call, StoredCheckout)
    checkout.line_items, refused = _check_units(call, checkout.line_items)
  _priced(call, checkout)
  checkout_id = call.store.new_id("chk")
  call.store.checkouts[checkout_id] = checkout
  return _checkout(call, checkout_id, *refused)


@operation(CHECKOUT)
def get_checkout(call: Call) -> models.Checkout:
  """Return the current checkout."""
  return _checkout(call, call.id)


@operation(CHECKOUT)
def update_checkout(call: Call) -> models.Checkout:
  """Replace the whole checkout with what the Platform sent."""
  before = _open(call)
  checkout = replace(_requested(call, StoredCheckout), cart_id=before.cart_id)
  checkout.line_items, refused = _check_units(
    call, checkout.line_items, before.line_items
  )
  try:
    _priced(call, checkout)
  except OutcomeError as error:
    return _checkout(call, call.id, _error(error.code, str(error)))
  call.store.checkouts[call.id] = checkout
  return _checkout(call, call.id, *refused)


@operation(CHECKOUT)
def complete_checkout(call: Call) -> models.Checkout:
  """Take payment and place the order."""
  body: models.CheckoutCompleteRequest = call.body
  checkout = _open(call)
  response = _checkout(call, call.id)
  if response.status != "ready_for_complete":
    return response  # still incomplete; its messages say what is missing

  if not _offered(response, body.payment):
    failed = _error(
      "payment_failed",
      "Send exactly one instrument that this checkout offers.",
      "$.payment.instruments",
    )
    return _checkout(call, call.id, failed)

  # A real Business would charge the instrument and email a confirmation
  # here. The mock payment handler always succeeds.
  order_id = call.store.new_id("order")
  checkout.status = "completed"
  checkout.order = models.OrderConfirmation(
    id=order_id, permalink_url=f"{call.base_url}/orders/{order_id}"
  )
  return _checkout(call, call.id)


@operation(CHECKOUT)
def cancel_checkout(call: Call) -> models.Checkout:
  """Cancel a checkout that has not completed."""
  _open(call).status = "canceled"
  return _checkout(call, call.id)
