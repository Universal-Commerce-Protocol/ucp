<!--
   Copyright 2026 UCP Authors

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
-->

# Order Capability

* **Capability Name:** `dev.ucp.shopping.order`

## Overview

Orders represent confirmed transactions resulting from a successful checkout
submission. They provide a complete record of what was purchased, how
it will be delivered, and what has happened since order placement.

### Key Concepts

Orders have three main components:

**Line Items** — what was purchased at checkout:

* Includes current quantity counts (total, fulfilled)
* Can change post-order (e.g. order edits, exchanges); **MUST** include all
  line items that ever existed on the order regardless of edits or alterations

**Fulfillment** — how items get delivered:

* **Expectations** — buyer-facing *promises* about when/how items will arrive
* **Events** (append-only log) — what actually happened (e.g. 👕 was shipped)

**Adjustments** — post-order events independent of fulfillment:

* Typically money movements (refunds, returns, credits, disputes, cancellations)
* Can be any post-order change
* Can happen before, during, or after fulfillment
* Businesses **SHOULD** append new entries rather than mutating existing ones;
  append-only ledger is preferred. Businesses that do not maintain adjustment
  history **MAY** perform in-place updates of existing entries
  (e.g. a single `return` adjustment can transition from `pending` to `completed`)

## Data Model

### Line Items

Line items reflect what was purchased at checkout and their current state:

* Item details (product, price, quantity ordered)
* Quantity counts and fulfillment status — `original`, `total`, and `fulfilled`
  are integer step counts of the item's inherited `quantity_unit` under the
  shared [quantities and units](../../overview/index.md#quantities-and-units) contract; an
  absent `quantity_unit` means the quantities count whole items (`each`) at
  `scale` 0

All order lifecycle arithmetic over quantities operates on sale-basis step
counts inherited from the item; other item characteristics do not enter that
arithmetic. Business-recorded quantities — fulfillment events, adjustments, and
revised totals — are bounded only by `scale`: a declared ordering
[`increment`](../../overview/index.md#ordering-increment) binds Platform requests at cart
and checkout and does not constrain what the Business records (a 0.25-lb
ordering increment does not prevent recording an actual picked weight of
1.90 lb).

**List price.** Businesses **MAY** surface a snapshot of the originating
Checkout's [`item.list_price`](../../overview/index.md#list-price) on Order
lines. This is the value captured at Checkout, not recomputed from live
Catalog; a Business that did not retain it omits it.

**Nested line items.** Order `line_items[]` follows the `parent_id` containment
and aggregate-exclusion contract in
[Checkout Nested Line Items](../checkout/index.md#nested-line-items):
Businesses **MUST** exclude line items carrying `parent_id` from Order
`totals[]` (`subtotal`, `items_discount`), and Platforms **MUST** exclude them
from aggregate verification sums. In `fulfillment.expectations[]`,
`fulfillment.events[]`, and `adjustments[]`, a Business **MAY** reference
either parent or component line item IDs (for example, component IDs for split
shipments), and **MUST NOT** reference both a parent and its components across
`fulfillment.expectations[]` or within a single event or adjustment. Post-order
derivation of a parent line's `quantity.fulfilled` and `status` from component
fulfillment is outside the scope of this contract.

### Fulfillment

Fulfillment tracks how items are delivered to the buyer.

#### Expectations

**Expectations** are buyer-facing groupings of items (e.g., "package 📦"). They represent:

* What items are grouped together
* Where they're going (`destination`)
* How they're being delivered (`method_type`)
* When they'll arrive (`description`, `fulfillable_on`)

Expectations can be split, merged, or adjusted post-order. For example:

* Group everything by delivery date: "what is coming when"
* Use a single expectation with a wide date range for flexibility
* The goal is **setting buyer expectations** - for the best buyer experience

#### Fulfillment Events

**Fulfillment Events** are an append-only log tracking physical shipments:

* Reference line items by ID and quantity
* Include tracking information
* Type is an open string with five
  [well-known values](#well-known-fulfillment-event-types)
* Businesses **MUST** use the corresponding well-known value when its semantics
  match; other values **MUST** include a non-empty, consumer-understandable
  `description`

### Attribution

Businesses MAY surface a snapshot of the originating checkout's
`attribution` on the order. Read-only on the order — agents do not write
`order.attribution`. See [Attribution](../../overview/index.md#attribution) for the
underlying contract.

### Policies

Businesses MAY surface a snapshot of the policies that applied at checkout on
the order. See [Policies](../../overview/index.md#policies) for the underlying contract.

### Adjustments

**Adjustments** are post-order events that exist independently of
fulfillment:

* Type is an open string field - businesses can use any values that make sense
  (typically money movements like `refund`, `return`, `credit`,
  `price_adjustment`, `dispute`, `cancellation`)
* Can be any post-order change
* Optionally link to line items (or order-level for things like shipping refunds)
* Quantities are signed step counts and amounts are signed—negative for
  reductions (returns, refunds), positive for additions (exchanges)
* Include totals breakdown when relevant
* Can happen at any time regardless of fulfillment status

## Schema

### Order

{{ schema_fields('order', 'shopping/order') }}

### Order Line Item

Line items reflect what was purchased at checkout and their current state.

{{ schema_fields('order_line_item', 'shopping/order') }}

**Quantity Structure:**

<!-- ucp:example schema=shopping/types/order_line_item target=$.quantity -->
```json
{
  "original": 3,   // Quantity from the original checkout
  "total": 3,      // Current total (may differ after edits/exchanges)
  "fulfilled": 2   // What has been fulfilled
}
```

When the item is measure-denominated these are step counts — for an
`item.quantity_unit` of
`{ "unit": "LBR", "scale": 2, "display_text": "lb" }`, `fulfilled: 50` means
0.50 lb fulfilled.

**Status Derivation:**

`total` and `fulfilled` are step counts in the same inherited
`item.quantity_unit`; the derivation operates on those counts:

```text
if (total == 0) → "removed"
else if (fulfilled == total) → "fulfilled"
else if (fulfilled > 0) → "partial"
else → "processing"
```

This status describes how much of a line item's active quantity has been
fulfilled. [Fulfillment Events](#fulfillment-event) describe what happened to
specified quantities during physical fulfillment. These fields **MUST NOT** be
treated as interchangeable state machines: `status: "fulfilled"` does not
necessarily mean that the buyer has received the goods.

Multiple events can describe successive stages for the same quantities.
Platforms **MUST NOT** sum event quantities to derive `quantity.fulfilled`.

### Expectation

Expectations are buyer-facing groupings representing when/how items will be
delivered. They represent the current promise to the buyer and can be
split, merged, or adjusted post-order.

{{ schema_fields('expectation', 'shopping/order') }}

### Fulfillment Event

Events are append-only records tracking facts in physical fulfillment. The
`type` field remains an open string in the schema and **MUST NOT** be represented
as a closed enum in generated SDKs.

{{ schema_fields('fulfillment_event', 'shopping/order') }}

#### Well-known Fulfillment Event Types

| Value | Normative meaning |
| :--- | :--- |
| `processing` | The Business is preparing the goods or package before handoff to a carrier or delivery network. |
| `shipped` | The goods or package have left the Business's control, normally through handoff to a carrier or delivery provider. A carrier-network movement scan is not required. |
| `in_transit` | The carrier or delivery network has confirmed that the package is moving through transportation or delivery. |
| `delivered` | The package was delivered to the buyer or the agreed delivery location. |
| `canceled` | This fulfillment was canceled and its current fulfillment flow is not expected to complete. This does not necessarily mean that the entire Order was canceled. |

Businesses **MUST** use these exact lowercase `snake_case` values whenever an
event matches the corresponding semantics. A custom value **MUST NOT** rename a
well-known semantic: an event meaning "delivered" **MUST** use `delivered`,
rather than `finished`, even if a `description` is provided.

Creating a shipping label while the goods remain under the Business's control
does not, by itself, mean `shipped`. Handoff can be reported as `shipped` before
the first movement confirmation; `in_transit` reports confirmation by the
carrier or delivery network.

For well-known values, `description` is optional. If provided, it **MUST** be
non-empty and **MUST NOT** change the value's normative meaning.

#### Custom Fulfillment Event Types

Businesses **MAY** use additional values for semantics outside the well-known
vocabulary, such as `failed_attempt`, `undeliverable`, or `returned_to_sender`.
These are examples of custom values, not additional well-known values.

Every custom event **MUST** include a non-empty, consumer-understandable
`description`. Whitespace alone does not provide a consumer-understandable
description, even though it satisfies the schema's `minLength` constraint.

#### Platform Presentation

Platforms **MUST** accept all five well-known values and **MUST NOT** reject an
Order solely because an event has an unknown `type`. When presenting an unknown
type, Platforms **MUST** use its `description` as the consumer-facing fallback.
This does not waive other schema validation requirements.

Platforms **SHOULD** provide presentation, notifications, filtering, or
analytics tailored to well-known values. Platforms **MUST** treat `description`
as untrusted Business-provided text and apply the same escaping and
content-safety controls used for other Business-provided text.

Orders can contain split shipments, partial fulfillment, multiple destinations,
and concurrent fulfillments with different line-item scopes. Platforms
**MUST NOT** infer a single global linear Order status from the latest event
alone. UCP does not define a single transition graph or a canonical order-level
fulfillment status.

#### Migration

The wire type remains a string, but producer validation is stricter. Businesses
using a custom synonym for a well-known semantic **MUST** migrate to the
corresponding well-known value. Genuinely custom events **MUST** add a non-empty,
consumer-understandable `description`. An explicitly empty `description` is
invalid even for a well-known value; it can be omitted for those values.

Since fulfillment events are append-only and Order responses contain the full
snapshot, Businesses migrating historical events **MUST** ensure the full
snapshot conforms to the schema version they advertise, including descriptions
for historical custom events.

#### Example: Standard Event

A standard event can omit `description`:

<!-- ucp:example schema=shopping/types/fulfillment_event op=read -->
```json
{
  "id": "evt_delivered",
  "occurred_at": "2026-08-14T10:00:00Z",
  "type": "delivered",
  "line_items": [{ "id": "li_shoes", "quantity": 1 }],
  "tracking_number": "123456789",
  "tracking_url": "https://carrier.example.com/track/123456789"
}
```

#### Example: Custom Event

An unsuccessful delivery attempt has semantics outside the well-known values.
The description allows Platforms to explain the event without a custom mapping:

<!-- ucp:example schema=shopping/types/fulfillment_event op=read -->
```json
{
  "id": "evt_attempt",
  "occurred_at": "2026-08-14T09:00:00Z",
  "type": "failed_attempt",
  "description": "Delivery could not be completed because no one was available.",
  "line_items": [{ "id": "li_shoes", "quantity": 1 }],
  "tracking_number": "123456789",
  "tracking_url": "https://carrier.example.com/track/123456789"
}
```

### Adjustment

Adjustments are polymorphic events that exist independently of fulfillment.
The `type` field is an open string - businesses can use any values that make
sense to them.

{{ schema_fields('adjustment', 'shopping/order') }}

Examples: `refund`, `return`, `credit`, `price_adjustment`, `dispute`,
`cancellation`, etc.

## Example

<!-- ucp:example schema=shopping/order op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "order_abc123",
  "checkout_id": "checkout_xyz789",
  "permalink_url": "https://business.example.com/orders/abc123",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_shoes",
      "item": { "id": "prod_shoes", "title": "Running Shoes", "price": 3000 },
      "quantity": { "original": 3, "total": 3, "fulfilled": 3 },
      "totals": [
        {"type": "subtotal", "amount": 9000},
        {"type": "total", "amount": 9000}
      ],
      "status": "fulfilled"
    },
    {
      "id": "li_shirts",
      "item": { "id": "prod_shirts", "title": "Cotton T-Shirt", "price": 2000 },
      "quantity": { "original": 2, "total": 2, "fulfilled": 0 },
      "totals": [
        {"type": "subtotal", "amount": 4000},
        {"type": "total", "amount": 4000}
      ],
      "status": "processing"
    }
  ],
  "fulfillment": {
    "expectations": [
      {
        "id": "exp_1",
        "line_items": [{ "id": "li_shoes", "quantity": 3 }],
        "method_type": "shipping",
        "destination": {
          "street_address": "123 Main St",
          "address_locality": "Austin",
          "address_region": "TX",
          "address_country": "US",
          "postal_code": "78701"
        },
        "description": "Arrives in 2-3 business days",
        "fulfillable_on": "now"
      },
      {
        "id": "exp_2",
        "line_items": [{ "id": "li_shirts", "quantity": 2 }],
        "method_type": "shipping",
        "destination": {
          "street_address": "123 Main St",
          "address_locality": "Austin",
          "address_region": "TX",
          "address_country": "US",
          "postal_code": "78701"
        },
        "description": "Backordered - ships Jan 15, arrives in 7-10 days",
        "fulfillable_on": "2025-01-15T00:00:00Z"
      }
    ],
    "events": [
      {
        "id": "evt_1",
        "occurred_at": "2025-01-08T10:30:00Z",
        "type": "delivered",
        "line_items": [{ "id": "li_shoes", "quantity": 3 }],
        "tracking_number": "123456789",
        "tracking_url": "https://fedex.com/track/123456789",
        "description": "Delivered to front door"
      }
    ]
  },
  "adjustments": [
    {
      "id": "adj_1",
      "type": "refund",
      "occurred_at": "2025-01-10T14:30:00Z",
      "status": "completed",
      "line_items": [{ "id": "li_shoes", "quantity": -1 }],
      "totals": [
        { "type": "total", "amount": -3000 }
      ],
      "description": "Defective item"
    }
  ],
  "totals": [
    { "type": "subtotal", "amount": 13000 },
    { "type": "fulfillment", "amount": 1200 },
    { "type": "tax", "amount": 1142 },
    { "type": "total", "amount": 15342 }
  ]
}
```

## Example: split shipments and partial fulfillment

Two pairs of shoes were ordered; one pair has been delivered and the other is
still being prepared. The line item is `partial` because one of its two units has
been fulfilled. The later `processing` event applies to the other unit and does
not undo the earlier delivery or establish a global Order status.

<!-- ucp:example schema=shopping/order op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "order_split",
  "checkout_id": "checkout_split",
  "permalink_url": "https://business.example.com/orders/split",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_shoes",
      "item": { "id": "prod_shoes", "title": "Running Shoes", "price": 3000 },
      "quantity": { "original": 2, "total": 2, "fulfilled": 1 },
      "totals": [
        { "type": "subtotal", "amount": 6000 },
        { "type": "total", "amount": 6000 }
      ],
      "status": "partial"
    }
  ],
  "fulfillment": {
    "events": [
      {
        "id": "evt_first_package",
        "occurred_at": "2026-08-14T10:00:00Z",
        "type": "delivered",
        "line_items": [{ "id": "li_shoes", "quantity": 1 }],
        "tracking_number": "123456789",
        "tracking_url": "https://carrier.example.com/track/123456789"
      },
      {
        "id": "evt_second_package",
        "occurred_at": "2026-08-14T11:00:00Z",
        "type": "processing",
        "line_items": [{ "id": "li_shoes", "quantity": 1 }],
        "description": "The remaining pair is being prepared in a second package."
      }
    ]
  },
  "totals": [
    { "type": "subtotal", "amount": 6000 },
    { "type": "total", "amount": 6000 }
  ]
}
```

## Example: goods sold by measure

An order for bananas sold by the pound (`item.quantity_unit`
`{ "unit": "LBR", "scale": 2, "display_text": "lb", "increment": 25 }`).
Quantities are step counts: the Buyer ordered 1.50 lb (`total: 150`), of which
0.50 lb has shipped (`fulfilled: 50`), so the line is `partial`. A later
return of 0.25 lb is recorded as an adjustment of `-25` steps. Amounts are
priced at $0.79/lb and rounded once — the line total is `79 × 1.50 = 118.5`,
rounded to `119`, and the return credits `79 × 0.25 = 19.75`, rounded to
`20`:

<!-- ucp:example schema=shopping/order op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": { "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}] }
  },
  "id": "order_bananas_1",
  "checkout_id": "chk_bananas_1",
  "permalink_url": "https://business.example.com/orders/bananas1",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_bananas",
      "item": {
        "id": "var_bananas",
        "title": "Bananas",
        "price": 79,
        "quantity_unit": { "unit": "LBR", "scale": 2, "display_text": "lb", "increment": 25 }
      },
      "quantity": { "original": 150, "total": 150, "fulfilled": 50 },
      "totals": [
        { "type": "subtotal", "amount": 119 },
        { "type": "total", "amount": 119 }
      ],
      "status": "partial"
    }
  ],
  "fulfillment": {
    "events": [
      {
        "id": "evt_1",
        "occurred_at": "2026-01-08T10:30:00Z",
        "type": "shipped",
        "line_items": [{ "id": "li_bananas", "quantity": 50 }],
        "tracking_number": "123456789",
        "tracking_url": "https://carrier.example/track/123456789",
        "description": "0.50 lb shipped"
      }
    ]
  },
  "adjustments": [
    {
      "id": "adj_1",
      "type": "return",
      "occurred_at": "2026-01-10T14:30:00Z",
      "status": "completed",
      "line_items": [{ "id": "li_bananas", "quantity": -25 }],
      "totals": [{ "type": "total", "amount": -20 }],
      "description": "Returned 0.25 lb"
    }
  ],
  "totals": [
    { "type": "subtotal", "amount": 119 },
    { "type": "total", "amount": 119 }
  ]
}
```

## Example: count-sold, measure-priced settlement

Some items are sold by count but priced by measurement — apples at $2.00/lb,
sold per `each`, with a nominal per-apple weight. Two bases are in play, and
both travel: the sale basis governs `quantity` (whole apples, lifecycle
arithmetic untouched), and the pricing basis — the line's echoed
[`unit_price`](../checkout/index.md#quantity-and-sale-basis) — carries the rate and
nominal measure the charge is computed from. When the price settles against an
actual measurement, the adjustment **MUST** carry the settled `measure`; its
unit identity **MUST** match the pricing basis (no conversion), and a pure
price settlement uses `quantity: 0` so the count is untouched. (A settled
`measure` is Business-recorded fact; Buyer-configured measurements that define
item identity are a separate negotiated extension.)

A Buyer orders 3 apples at $0.80 each (nominal 0.40 lb × $2.00/lb; line total
`240`). The picker weighs the three apples at 1.14 lb against the nominal
1.20 lb, and the settlement is fully verifiable from the order alone:
nominal steps `3 × 40 = 120`, settled `114`, delta `6` steps
`× 200 × 10^-2 = 12` — the `-12` adjustment checks out in integer arithmetic:

<!-- ucp:example schema=shopping/order op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": { "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}] }
  },
  "id": "order_apples_1",
  "checkout_id": "chk_apples_1",
  "permalink_url": "https://business.example.com/orders/apples1",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_apples",
      "item": {
        "id": "var_apple",
        "title": "Honeycrisp Apple",
        "price": 80,
        "unit_price": {
          "amount": 200,
          "currency": "USD",
          "measure": { "value": 40, "scale": 2, "unit": "LBR", "display_text": "lb" },
          "reference": { "value": 1, "unit": "LBR", "display_text": "lb" }
        }
      },
      "quantity": { "original": 3, "total": 3, "fulfilled": 3 },
      "totals": [
        { "type": "subtotal", "amount": 240 },
        { "type": "total", "amount": 240 }
      ],
      "status": "fulfilled"
    }
  ],
  "fulfillment": {
    "events": [
      {
        "id": "evt_1",
        "occurred_at": "2026-01-14T09:15:00Z",
        "type": "shipped",
        "line_items": [{ "id": "li_apples", "quantity": 3 }],
        "description": "Picked 3 apples, 1.14 lb total"
      }
    ]
  },
  "adjustments": [
    {
      "id": "adj_1",
      "type": "price_adjustment",
      "occurred_at": "2026-01-14T09:15:00Z",
      "status": "completed",
      "line_items": [
        {
          "id": "li_apples",
          "quantity": 0,
          "measure": { "value": 114, "scale": 2, "unit": "LBR", "display_text": "lb" }
        }
      ],
      "totals": [{ "type": "total", "amount": -12 }],
      "description": "Settled to actual picked weight of 1.14 lb"
    }
  ],
  "totals": [
    { "type": "subtotal", "amount": 240 },
    { "type": "total", "amount": 240 }
  ]
}
```

The count lifecycle never moves — `fulfilled == total` holds on whole apples —
while the money reconciles to the measured reality, and every number needed to
verify the credit is on the order itself.

## Example: catch-weight reconciliation

For weighed goods, the picked weight routinely differs from the ordered
weight. The difference is a commercial fact, not a numeric error: the Business
records the actual pick and reconciles the difference with an
[adjustment](#adjustments) that moves money together with quantity. No
tolerance comparison is involved; the status derivation operates on exact step
counts throughout.

A Buyer orders 2.00 lb of the same bananas at $0.79/lb, sold in quarter-pound
increments (`quantity` `200`, line total `79 × 2.00 = 158`). The picker weighs
out 1.90 lb — an off-increment fact, recorded as-is, because the
[`increment`](../../overview/index.md#ordering-increment) binds Platform ordering, not
Business records. The fulfillment event records the actual `190` steps, and a
`price_adjustment` of `-10` steps reconciles `total` to the actual pick with
its price delta (`79 × 0.10 = 7.9`, rounded once to `8`). `fulfilled == total`
then holds exactly (`190 == 190`) and the line derives `fulfilled`:

<!-- ucp:example schema=shopping/order op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": { "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}] }
  },
  "id": "order_bananas_2",
  "checkout_id": "chk_bananas_2",
  "permalink_url": "https://business.example.com/orders/bananas2",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_bananas",
      "item": {
        "id": "var_bananas",
        "title": "Bananas",
        "price": 79,
        "quantity_unit": { "unit": "LBR", "scale": 2, "display_text": "lb", "increment": 25 }
      },
      "quantity": { "original": 200, "total": 190, "fulfilled": 190 },
      "totals": [
        { "type": "subtotal", "amount": 158 },
        { "type": "total", "amount": 158 }
      ],
      "status": "fulfilled"
    }
  ],
  "fulfillment": {
    "events": [
      {
        "id": "evt_1",
        "occurred_at": "2026-01-12T09:15:00Z",
        "type": "shipped",
        "line_items": [{ "id": "li_bananas", "quantity": 190 }],
        "description": "Picked 1.90 lb"
      }
    ]
  },
  "adjustments": [
    {
      "id": "adj_1",
      "type": "price_adjustment",
      "occurred_at": "2026-01-12T09:15:00Z",
      "status": "completed",
      "line_items": [{ "id": "li_bananas", "quantity": -10 }],
      "totals": [{ "type": "total", "amount": -8 }],
      "description": "Adjusted to actual picked weight of 1.90 lb"
    }
  ],
  "totals": [
    { "type": "subtotal", "amount": 158 },
    { "type": "total", "amount": 158 }
  ]
}
```

## Scopes

The Order capability defines the following well-known scopes for
user-authenticated access:

| Scope | Description |
| :--- | :--- |
| `dev.ucp.shopping.order:read` | Read access to the user's orders — Get Order on resources owned by the authenticated user. |
| `dev.ucp.shopping.order:manage` | Post-purchase operations on the user's orders — cancellation, returns, and other modifications. |

Scope declaration, derivation, and rules for extending this set with
custom scopes are defined in [Identity Linking — Scopes](../../common/identity-linking/index.md#scopes).

## Operations

The order entity is a **current-state snapshot**: the authoritative latest
state of the order at the time of retrieval or delivery. Businesses **MUST**
return the full order entity on every response. The same schema is used
for both synchronous retrieval (this section) and asynchronous event
delivery (see [Events](#events)).

The `permalink_url` is the authoritative reference for the full order
experience - timeline, post-purchase operations, returns. The API provides
programmatic access to current state for conversational and operational use
cases.

| Operation                               | Method | Endpoint       | Description                             |
| :-------------------------------------- | :----- | :------------- | :-------------------------------------- |
| [Get Order](#get-order)                 | `GET`  | `/orders/{id}` | Platform retrieves current order state. |

For transport-specific details, see [REST Binding](rest.md), and
[MCP Binding](mcp.md)

### Get Order

Returns the current-state snapshot of an order.

#### Authorization

The business **MUST** authenticate requests to order data before returning a
response, using any supported UCP mechanism - API keys, OAuth 2.0, mutual
TLS, or HTTP Message Signatures (see
[Identity and Authentication](../checkout/rest.md#authentication)). The
authentication method determines which orders are accessible to the
caller:

| Authentication | Accessible Orders |
| :------------- | :----------------------- |
| Platform credentials | Orders originated by the platform |
| Buyer authorization | Orders owned by the buyer, subject to the granted OAuth scopes |

**Platform credentials** (API key, signatures, OAuth client credentials) -
businesses **MAY** allow access for orders the platform originated. The
platform provided buyer and payment information during the checkout flow,
observed the order confirmation, and is retrieving the latest state of an
order it already has context for.

**Buyer authorization** - the platform obtains buyer authorization via
[Identity Linking](../../common/identity-linking/index.md) with the necessary scopes, or a
similar mechanism. This grants access to the buyer's orders regardless of
which platform originated them.

Businesses **MAY** define additional access policies (e.g., trusted partner
agreements), enforce data availability constraints (e.g., retention
windows, regulatory erasure), and omit or redact optional fields from the response
based on context, business policy, or other requirements - independently
of authorization.

#### Error Responses

When the business cannot return an order, the response returns an error
that includes a `messages` array describing the outcome:

**Order not found:**

<!-- ucp:example schema=common/types/error_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "status": "error",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}]
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "not_found",
      "severity": "unrecoverable",
      "content": "Order not found."
    }
  ]
}
```

**Not authorized:**

<!-- ucp:example schema=common/types/error_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "status": "error",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}]
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "unauthorized",
      "severity": "unrecoverable",
      "content": "Not authorized to access this order."
    }
  ]
}
```

### Guidelines {: #operations-guidelines }

**Platform:**

* **MUST** include `UCP-Agent` header with profile URL on all requests
* **SHOULD** rely on webhooks (see [Events](#events)) as the primary order update channel
  and use Get Order for reconciliation or on-demand retrieval
* **SHOULD** treat order data as ephemeral and discard it when no longer needed
  for active commerce flows

**Business:**

* **MUST** authenticate requests to order data before returning a response
  (see [Authorization](#authorization))

## Events

Businesses push order lifecycle updates to the platform via webhooks. The
payload is the same **current-state snapshot** described in
[Operations](#operations) — the full order entity.

| Event                                       | Method | Endpoint              | Description                                            |
| :------------------------------------------ | :----- | :-------------------- | :----------------------------------------------------- |
| [Order Event Webhook](#order-event-webhook) | `POST` | Platform-provided URL | Business sends order lifecycle events to the platform. |

### Order Event Webhook

Businesses POST order events to a webhook URL provided by the platform
during partner onboarding. The URL format is platform-specific.

Headers follow **[Standard Webhooks](https://www.standardwebhooks.com/){ target="_blank" }**;
except for request signing, which follows [RFC 9421](https://www.rfc-editor.org/rfc/rfc9421).
See [Message Signatures](../../signatures.md) for more details.

**Required Headers:**

| Header               | Description                                 |
| :------------------- | :------------------------------------------ |
| `Webhook-Timestamp`  | Event occurrence timestamp (unix)           |
| `Webhook-Id`         | Event identifier; stable across retries     |

{{ method_fields('order_event_webhook', 'shopping/rest.openapi.json', 'shopping/order') }}

### Webhook URL Configuration

The platform provides its webhook URL in the order capability's `config` field
during capability negotiation. The business discovers this URL from the
platform's profile and uses it to send order lifecycle events.

{{ extension_schema_fields('order.json#/$defs/platform_schema', 'shopping/order') }}

**Example:**

<!-- ucp:example schema=profile def=platform_schema target=$.ucp.capabilities -->
```json
{
  "dev.ucp.shopping.order": [
    {
      "version": "{{ ucp_version }}",
      "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/order",
      "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/order.json",
      "config": {
        "webhook_url": "https://platform.example.com/webhooks/ucp/orders"
      }
    }
  ]
}
```

### Webhook Signature Verification

Webhook payloads **MUST** be signed by the business and verified by the platform
to ensure authenticity and integrity. Signatures follow the
[Message Signatures](../../signatures.md) specification using the REST binding
(RFC 9421).

**Required Headers:**

| Header           | Description                                |
| :--------------- | :----------------------------------------- |
| `UCP-Agent`      | Business profile URL (RFC 8941 Dictionary) |
| `Signature-Input`| Describes signed components                |
| `Signature`      | Contains the signature value               |
| `Content-Digest` | Body digest (RFC 9530)                     |

`Webhook-Id` and `Webhook-Timestamp` are required headers on this delivery, so
the covered-component rule in
[REST Request Signing](../../signatures.md#rest-request-signing) requires the
signature to cover them, and
[REST Request Verification](../../signatures.md#rest-request-verification) requires
platforms to reject a delivery whose signature omits either. Webhooks carry no
`Idempotency-Key`, so these two headers are the only per-event replay signal.

An order webhook carries the full current state of the order rather than a delta, so
a platform that applies deliveries in `Webhook-Timestamp` order, or reconciles
through `GET /orders/{id}`, converges on the current state without keeping
per-delivery state. Platforms **SHOULD** deduplicate on `Webhook-Id`, which
short-circuits retries and separates events that share a `Webhook-Timestamp`, whose
resolution is one second.

Businesses **MUST** send retries with the original `Webhook-Id` and
`Webhook-Timestamp`: a retry redelivers the same event, and the deduplication
and ordering above rely on both values staying constant.

**Example Webhook Request:**

```http
POST /webhooks/ucp/orders HTTP/1.1
Host: platform.example.com
Content-Type: application/json
UCP-Agent: profile="https://merchant.example/.well-known/ucp"
Webhook-Timestamp: 1737000000
Webhook-Id: 018f8c2a-7b3e-7c1d-9a2b-4e5f6a7b8c9d
Content-Digest: sha-256=:X48E9q...:
Signature-Input: sig1=("@method" "@authority" "@path" "ucp-agent" "content-digest" "content-type" "webhook-id" "webhook-timestamp");keyid="merchant-2026"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:

{"id":"order_abc123",...}
```

#### Signing (Business)

1. Compute SHA-256 digest of the raw request body and set `Content-Digest` header
2. Build signature base per [RFC 9421](https://www.rfc-editor.org/rfc/rfc9421),
   covering every component
   [REST Request Signing](../../signatures.md#rest-request-signing) requires
3. Sign using a key from `keys` in the business's UCP profile
4. Set `Signature-Input` and `Signature` headers

See [Message Signatures - REST Request Signing](../../signatures.md#rest-request-signing)
for complete algorithm.

#### Verification (Platform)

**Authentication** (signature verification):

1. Parse `Signature-Input` to extract `keyid` and signed components
2. Fetch business's UCP profile from `/.well-known/ucp` (cache as appropriate)
3. Locate key in `keys` with matching `kid`
4. Verify `Content-Digest` matches SHA-256 of raw body
5. Reconstruct signature base and verify signature
6. Confirm every component
   [REST Request Verification](../../signatures.md#rest-request-verification)
   requires is among the signed components, and reject the delivery otherwise

See [Message Signatures - REST Request Verification](../../signatures.md#rest-request-verification)
for complete algorithm.

**Authorization** (order ownership):

After verifying the signature, the platform **MUST** confirm the signer is
authorized to send events for the referenced order:

1. Extract the order ID from the webhook payload
2. Verify the order was created with this business (profile URL matches)
3. Reject webhooks where the signer's profile doesn't match the order's business

This prevents a malicious business from sending fake events for another
business's orders, even with a valid signature.

#### Key Rotation

See [Message Signatures - Key Rotation](../../signatures.md#key-rotation) for
zero-downtime key rotation procedures.

### Guidelines {: #events-guidelines }

**Platform:**

* **MUST** respond quickly with a 2xx HTTP status code to acknowledge webhook
  receipt; process events asynchronously after responding

**Business:**

* **MUST** include `UCP-Agent` header with profile URL for signer identification
* **MUST** sign all webhook payloads per the
  [Message Signatures](../../signatures.md) specification using RFC 9421 headers
  (`Signature`, `Signature-Input`, `Content-Digest`)
* **MUST** send "Order created" event with fully populated order entity
* **MUST** send full order entity on updates (not incremental deltas)
* **MUST** retry failed webhook deliveries
* **MUST** send retries with the original `Webhook-Id` and `Webhook-Timestamp`;
  a retry redelivers the same event, and platforms deduplicate on `Webhook-Id`
  and order deliveries by `Webhook-Timestamp`

## Entities

### Item

{{ schema_fields('types/item_resp', 'shopping/order') }}

### Postal Address

{{ schema_fields('postal_address', 'shopping/order') }}

### Response

{{ extension_schema_fields('capability.json#/$defs/response_schema', 'shopping/order') }}

### Total

{{ schema_fields('types/total_resp', 'shopping/order') }}

### UCP Response Order Schema <span id="ucp"></span> {: #ucp-response-order-schema }

{{ extension_schema_fields('ucp.json#/$defs/response_order_schema', 'shopping/order') }}
