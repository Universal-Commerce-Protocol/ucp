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

<!-- cspell:ignore Ashby -->

# Multi-Order Extension

* **Capability Name:** `dev.ucp.shopping.multi_order`
* **Extends:** `dev.ucp.shopping.checkout`

## Overview

Some checkouts complete into more than one order. A Business may split one
basket because its items settle to different merchant accounts, are fulfilled
by different systems, or are sold by different sellers the Business operates.
Core checkout returns a single `order` on completion, so without this
extension a Platform cannot show the Buyer the split before payment, or refer
to each order afterwards.

The Multi-Order extension lets one Business complete one checkout into several
orders. It adds three response-only fields to the checkout:

* `order_groups[]`: the partition Complete Checkout will produce. Each group
    becomes one order, and one charge on each instrument that funds it. A group
    lists the checkout line items and quantities it contains, and its own
    `totals`.
* `orders[]`: one order confirmation per group, each with the `group_id` it
    materializes. Present only when `status` is `completed`.
* `order_group_id` on a message: the group the message concerns. On a
    `payment_failed` error, the group whose charge failed.

The Business computes the partition from its own rules. The Platform does not
choose or edit it: the extension makes the partition visible before completion
and binding at completion.

## Scope

This extension covers one Business completing one checkout into several
orders. The following are out of scope:

* sellers that are independent Businesses, each with its own checkout;
* payouts and settlement;
* assigning a specific payment instrument to a specific group;
* seller identity. A seller attribute is one way a Business can derive the
    groups, but it does not define them. `basis` is informational only.

## Discovery

Businesses advertise support in their profile:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.multi_order": [
        {
          "version": "{{ ucp_version }}",
          "extends": "dev.ucp.shopping.checkout",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/extensions/multi-order",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/multi_order.json"
        }
      ]
    }
  }
}
```

## Schema Composition

When this extension is active, the checkout response carries:

* `checkout.order_groups[]`, an array of [Order Group](#order-group);
* `checkout.orders[]`, an array of
    [Order Confirmation (Multi-Order)](#order-confirmation-multi-order);
* `checkout.messages[].order_group_id`.

All three are response-only. A Platform never sends them.

## Schema

### Order Group

{{ extension_schema_fields('multi_order.json#/$defs/order_group', 'shopping/extensions/multi-order') }}

### Group Line Item

{{ extension_schema_fields('multi_order.json#/$defs/group_line_item', 'shopping/extensions/multi-order') }}

### Order Confirmation (Multi-Order)

{{ extension_schema_fields('multi_order.json#/$defs/order_confirmation', 'shopping/extensions/multi-order') }}

## Rules

### Negotiation

1. A Business **MUST NOT** return more than one group unless this extension is
    active for the session. Without it, a checkout that needs several orders
    **MUST NOT** reach `ready_for_complete`: the Business returns
    `requires_escalation` with `continue_url`, so a Platform that did not
    negotiate the extension never receives multi-order behavior silently.

### Partition

1. The Business **MUST** return `order_groups` whenever it can compute the
    partition. In every response that carries it:
    * every top-level line item's quantity is fully allocated across the
        groups. A group names top-level line items only: a line item carrying
        `parent_id` is not listed, and the bundle goes with its parent, since
        [Nested Line Items](../checkout/index.md#nested-line-items) counts
        top-level lines only. An item the Business charges on its own is a
        top-level line, not a component;
    * for each total type, the group entries add up to the sum of the
        checkout's entries of that type. This places each fee, tax or tip on
        exactly one charge;
    * each group becomes one order, and one charge on each instrument that
        funds it.
2. Complete Checkout **MUST** produce exactly the partition the Business last
    returned. The Business **MUST NOT** complete a checkout at a partition that
    differs in membership, quantities or group totals without first returning
    that partition. The Buyer is never charged in a shape the Platform did not
    show.
3. When Complete Checkout would produce a partition different from the last
    one returned, the Business **MUST NOT** complete. It returns the current
    checkout with the recomputed `order_groups` and an `order_groups_changed`
    warning with `presentation: "disclosure"` and `path: "$.order_groups"`. No
    orders are created and nothing is charged. The checkout stays
    `ready_for_complete` unless something else blocks it. The Platform renders
    the disclosure and **MAY** then send a new Complete Checkout with a fresh
    idempotency key, as
    [Complete Checkout](../checkout/index.md#complete-checkout) requires for a
    new operation. Rule 2 checks that request against the groups just returned.

Rule 2 compares a Complete Checkout with what the Business last returned. It
does not detect another write that lands between the Platform's last read and
its Complete Checkout. This extension does not add a partition fingerprint to
Complete Checkout: conditional writes on the checkout (`If-Match`, proposed in
[#628](https://github.com/Universal-Commerce-Protocol/ucp/pull/628)) cover the
whole checkout, groups included. #628 binds conditional writes for REST only
and is planned for the `2027-03-30` milestone. On other transports, and on REST
until #628 lands, rule 2 is the only guard.

### Completion and Payment

1. `completed` means every group's charge succeeded and every order is
    durably created. `orders` then holds exactly one entry per group.
2. If any group's charge fails, the Business:
    * reverses the charges that succeeded (void or refund) before answering;
    * returns the checkout without `orders`;
    * emits one `payment_failed` error per failed group, with `path` at the
        instrument and `order_group_id` at the group.

    The Business **SHOULD** authorize every group first and capture only after
    all authorizations succeed.
3. If a reversal cannot finish synchronously, the checkout stays
    `complete_in_progress` until it is reconciled. It **MUST NOT** report
    `completed` with a partial order set. Once every charge has failed or been
    reversed, no payment for the checkout can still succeed, and the Business
    returns it to `incomplete` with the errors of rule 2, as in the
    synchronous case. This is the recovery from `complete_in_progress` that
    [#1245](https://github.com/Universal-Commerce-Protocol/ucp/pull/1245)
    defines.
4. Replaying Complete Checkout with the same idempotency key returns the same
    order set. A partial internal failure **MUST NOT** recreate orders that
    already exist.

### Compatibility

1. `order` is present only when there is exactly one group, and then it equals
    `orders[0]`. With more than one group, `order` is absent.

### After Completion

1. Each Order carries `checkout_id`. Lifecycle events, cancellation, refunds
    and disputes are scoped to an `order.id`: canceling one order leaves the
    others untouched.
2. Checkout and order IDs are scoped to the Business, so a Platform correlates
    them with the Business identity plus the ID.

## Messages

* **`order_group_id`** names the group a message concerns. A Business **MUST**
    set it on every `payment_failed` error for a group's charge, and its value
    **MUST** be the `id` of a group in `order_groups`. A `payment_failed`
    raised before any group is charged, for example when the submitted
    instruments break
    [Instrument Cardinality](../../overview/index.md#payment-handlers),
    concerns no group and carries no `order_group_id`.
* **Separate charges.** A Business that wants the Buyer to expect several
    charges before Complete Checkout **SHOULD** say so in a warning with
    `presentation: "disclosure"` and `path: "$.order_groups"`, so the Platform
    renders it next to the groups. The `code` is the Business's choice.
* **Partition changed** (`order_groups_changed`): the partition changed after
    the Platform last saw it. Rule 3 of [Partition](#partition) defines when
    the Business returns it: a warning with `presentation: "disclosure"` and
    `path: "$.order_groups"`, returned with the recomputed `order_groups`. As
    with `totals_changed` in
    [Food Checkout](../../food/checkout/index.md#warning-presentation), it is a
    disclosure, not an error.

## Guidelines

### Platform

* **SHOULD** show the Buyer each group's label and charge before Complete
    Checkout whenever there is more than one group.
* **MUST** map `orders[]` to groups by `group_id`, not by array position.
* **MUST NOT** require `basis` or depend on its value.
* **MUST** render an `order_groups_changed` disclosure prominently, next to
    the groups, and **MUST NOT** auto-dismiss it. A new Complete Checkout after
    it uses a fresh idempotency key.

### Business

* **MUST** keep group IDs stable while a group's membership is unchanged.
* **MUST** keep `order_groups` consistent with `line_items` and `totals` in
    every response.
* **MUST NOT** surface a partial order set as `completed`.

## Examples

A donor buys a gala ticket and adds a gift. The ticket and the gift settle to
different merchant accounts, so the checkout completes into two orders. The
ticketing fee lands on the ticket's group only: the line items alone give
$150.00 and $100.00, while the charges are $154.50 and $100.00.

### Create: two groups

=== "Request"

    <!-- ucp:example schema=shopping/checkout op=create direction=request -->
    ```json
    POST /checkout-sessions HTTP/1.1
    UCP-Agent: profile="https://platform.example/profile"
    Content-Type: application/json

    {
      "line_items": [
        {
          "item": { "id": "gala_ticket" },
          "quantity": 1
        },
        {
          "item": { "id": "gala_gift_50" },
          "quantity": 1
        }
      ]
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/checkout op=read -->
    ```json
    HTTP/1.1 201 Created
    Content-Type: application/json

    {
      "ucp": {
        "version": "{{ ucp_version }}",
        "status": "success",
        "capabilities": {
          "dev.ucp.shopping.checkout": [
            {
              "version": "{{ ucp_version }}",
              "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/checkout.json"
            }
          ],
          "dev.ucp.shopping.multi_order": [
            {
              "version": "{{ ucp_version }}",
              "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/multi_order.json",
              "extends": "dev.ucp.shopping.checkout"
            }
          ]
        },
        "payment_handlers": {
          "dev.mock.payment_handler": [
            { "id": "mock_payment_handler", "version": "2026-04-08" }
          ]
        }
      },
      "id": "chk_gala_1",
      "status": "incomplete",
      "currency": "USD",
      "line_items": [
        {
          "id": "li_1",
          "item": {
            "id": "gala_ticket",
            "title": "Harbor Lights Gala: one ticket",
            "price": 15000
          },
          "quantity": 1,
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "total", "amount": 15000 }
          ]
        },
        {
          "id": "li_2",
          "item": {
            "id": "gala_gift_50",
            "title": "Gift to the gala fund: $50",
            "price": 5000
          },
          "quantity": 1,
          "totals": [
            { "type": "subtotal", "amount": 5000 },
            { "type": "total", "amount": 5000 }
          ]
        }
      ],
      "totals": [
        { "type": "subtotal", "amount": 20000 },
        { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
        { "type": "total", "amount": 20450 }
      ],
      "links": [
        { "type": "privacy_policy", "url": "https://gala.example/privacy" },
        { "type": "terms_of_service", "url": "https://gala.example/terms" }
      ],
      "order_groups": [
        {
          "id": "grp_sale",
          "label": "Gala ticket",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_1", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
            { "type": "total", "amount": 15450 }
          ]
        },
        {
          "id": "grp_gift",
          "label": "Donation",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_2", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 5000 },
            { "type": "total", "amount": 5000 }
          ]
        }
      ],
      "messages": [
        {
          "type": "error",
          "code": "missing",
          "path": "$.buyer.email",
          "content": "An email address is required to send the confirmation.",
          "severity": "recoverable"
        },
        {
          "type": "warning",
          "code": "separate_charges",
          "path": "$.order_groups",
          "content": "Your card will be charged twice: $154.50 for the gala ticket and $50.00 for the gift.",
          "presentation": "disclosure"
        }
      ],
      "expires_at": "2026-12-05T02:00:00Z",
      "continue_url": "https://gala.example/checkouts/chk_gala_1"
    }
    ```

### Update: gift raised to $100

The update moves `li_2` from the $50 gift item to the $100 gift item. Only
`grp_gift` changes, and the checkout is `ready_for_complete`.

=== "Request"

    <!-- ucp:example schema=shopping/checkout op=update direction=request -->
    ```json
    PUT /checkout-sessions/chk_gala_1 HTTP/1.1
    UCP-Agent: profile="https://platform.example/profile"
    Content-Type: application/json

    {
      "line_items": [
        {
          "id": "li_1",
          "item": { "id": "gala_ticket" },
          "quantity": 1
        },
        {
          "id": "li_2",
          "item": { "id": "gala_gift_100" },
          "quantity": 1
        }
      ],
      "buyer": {
        "first_name": "Robin",
        "last_name": "Ashby",
        "email": "robin.ashby@example.com"
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/checkout op=read -->
    ```json
    HTTP/1.1 200 OK
    Content-Type: application/json

    {
      "ucp": { ... },
      "id": "chk_gala_1",
      "status": "ready_for_complete",
      "currency": "USD",
      "line_items": [
        {
          "id": "li_1",
          "item": {
            "id": "gala_ticket",
            "title": "Harbor Lights Gala: one ticket",
            "price": 15000
          },
          "quantity": 1,
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "total", "amount": 15000 }
          ]
        },
        {
          "id": "li_2",
          "item": {
            "id": "gala_gift_100",
            "title": "Gift to the gala fund: $100",
            "price": 10000
          },
          "quantity": 1,
          "totals": [
            { "type": "subtotal", "amount": 10000 },
            { "type": "total", "amount": 10000 }
          ]
        }
      ],
      "totals": [
        { "type": "subtotal", "amount": 25000 },
        { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
        { "type": "total", "amount": 25450 }
      ],
      "buyer": {
        "first_name": "Robin",
        "last_name": "Ashby",
        "email": "robin.ashby@example.com"
      },
      "links": [ ... ],
      "order_groups": [
        {
          "id": "grp_sale",
          "label": "Gala ticket",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_1", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
            { "type": "total", "amount": 15450 }
          ]
        },
        {
          "id": "grp_gift",
          "label": "Donation",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_2", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 10000 },
            { "type": "total", "amount": 10000 }
          ]
        }
      ],
      "messages": [
        {
          "type": "warning",
          "code": "separate_charges",
          "path": "$.order_groups",
          "content": "Your card will be charged twice: $154.50 for the gala ticket and $100.00 for the gift.",
          "presentation": "disclosure"
        }
      ],
      "expires_at": "2026-12-05T02:00:00Z",
      "continue_url": "https://gala.example/checkouts/chk_gala_1"
    }
    ```

### Complete not taken: the partition changed

The Platform last saw the groups in the update above, with a $4.50 fee. Before
its Complete Checkout arrived, the Business changed the ticketing fee to $5.00,
which changes `grp_sale`'s totals. The Business does not complete, creates no
orders, and returns the new groups with an `order_groups_changed` disclosure.
The checkout stays `ready_for_complete`: once the Platform has shown the
disclosure, it can send a new Complete Checkout with a fresh idempotency key.

=== "Request"

    <!-- ucp:example schema=shopping/checkout op=complete direction=request -->
    ```json
    POST /checkout-sessions/chk_gala_1/complete HTTP/1.1
    UCP-Agent: profile="https://platform.example/profile"
    Content-Type: application/json

    {
      "payment": {
        "instruments": [
          {
            "id": "inst_1",
            "handler_id": "mock_payment_handler",
            "type": "card",
            "selected": true
          }
        ]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/checkout op=read -->
    ```json
    HTTP/1.1 200 OK
    Content-Type: application/json

    {
      "ucp": { ... },
      "id": "chk_gala_1",
      "status": "ready_for_complete",
      "currency": "USD",
      "line_items": [ ... ],
      "totals": [
        { "type": "subtotal", "amount": 25000 },
        { "type": "fee", "display_text": "Ticketing fee", "amount": 500 },
        { "type": "total", "amount": 25500 }
      ],
      "buyer": { ... },
      "links": [ ... ],
      "order_groups": [
        {
          "id": "grp_sale",
          "label": "Gala ticket",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_1", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "fee", "display_text": "Ticketing fee", "amount": 500 },
            { "type": "total", "amount": 15500 }
          ]
        },
        {
          "id": "grp_gift",
          "label": "Donation",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_2", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 10000 },
            { "type": "total", "amount": 10000 }
          ]
        }
      ],
      "messages": [
        {
          "type": "warning",
          "code": "order_groups_changed",
          "path": "$.order_groups",
          "content": "The ticketing fee changed, so the ticket charge is now $155.00. Nothing was charged. Review both charges and confirm again.",
          "presentation": "disclosure"
        },
        {
          "type": "warning",
          "code": "separate_charges",
          "path": "$.order_groups",
          "content": "Your card will be charged twice: $155.00 for the gala ticket and $100.00 for the gift.",
          "presentation": "disclosure"
        }
      ],
      "expires_at": "2026-12-05T02:00:00Z",
      "continue_url": "https://gala.example/checkouts/chk_gala_1"
    }
    ```

### Complete: one order per group

Following the update, Complete Checkout succeeds. `orders` holds one entry per
group and `order` is absent.

=== "Request"

    <!-- ucp:example schema=shopping/checkout op=complete direction=request -->
    ```json
    POST /checkout-sessions/chk_gala_1/complete HTTP/1.1
    UCP-Agent: profile="https://platform.example/profile"
    Content-Type: application/json

    {
      "payment": {
        "instruments": [
          {
            "id": "inst_1",
            "handler_id": "mock_payment_handler",
            "type": "card",
            "selected": true
          }
        ]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/checkout op=read -->
    ```json
    HTTP/1.1 200 OK
    Content-Type: application/json

    {
      "ucp": { ... },
      "id": "chk_gala_1",
      "status": "completed",
      "currency": "USD",
      "line_items": [ ... ],
      "totals": [
        { "type": "subtotal", "amount": 25000 },
        { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
        { "type": "total", "amount": 25450 }
      ],
      "buyer": { ... },
      "links": [ ... ],
      "order_groups": [
        {
          "id": "grp_sale",
          "label": "Gala ticket",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_1", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
            { "type": "total", "amount": 15450 }
          ]
        },
        {
          "id": "grp_gift",
          "label": "Donation",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_2", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 10000 },
            { "type": "total", "amount": 10000 }
          ]
        }
      ],
      "messages": [
        {
          "type": "warning",
          "code": "separate_charges",
          "path": "$.order_groups",
          "content": "Your card was charged twice: $154.50 for the gala ticket and $100.00 for the gift.",
          "presentation": "disclosure"
        }
      ],
      "expires_at": "2026-12-05T02:00:00Z",
      "orders": [
        {
          "id": "ord_7a1",
          "label": "Gala ticket",
          "group_id": "grp_sale",
          "permalink_url": "https://gala.example/orders/ord_7a1"
        },
        {
          "id": "ord_7a2",
          "label": "Donation",
          "group_id": "grp_gift",
          "permalink_url": "https://gala.example/orders/ord_7a2"
        }
      ]
    }
    ```

### Complete with one charge declined

Following the update, one card funds both charges and the gift charge is
declined. The Business voids the ticket authorization, creates no orders, and
returns `payment_failed` with `order_group_id`. Because one card funds both
charges, `path` points at the same instrument whichever charge fails; the
response carries `payment` so that `path` resolves.

=== "Request"

    <!-- ucp:example schema=shopping/checkout op=complete direction=request -->
    ```json
    POST /checkout-sessions/chk_gala_1/complete HTTP/1.1
    UCP-Agent: profile="https://platform.example/profile"
    Content-Type: application/json

    {
      "payment": {
        "instruments": [
          {
            "id": "inst_1",
            "handler_id": "mock_payment_handler",
            "type": "card",
            "selected": true
          }
        ]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/checkout op=read -->
    ```json
    HTTP/1.1 200 OK
    Content-Type: application/json

    {
      "ucp": { ... },
      "id": "chk_gala_1",
      "status": "incomplete",
      "currency": "USD",
      "line_items": [ ... ],
      "totals": [
        { "type": "subtotal", "amount": 25000 },
        { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
        { "type": "total", "amount": 25450 }
      ],
      "buyer": { ... },
      "links": [ ... ],
      "order_groups": [
        {
          "id": "grp_sale",
          "label": "Gala ticket",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_1", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 15000 },
            { "type": "fee", "display_text": "Ticketing fee", "amount": 450 },
            { "type": "total", "amount": 15450 }
          ]
        },
        {
          "id": "grp_gift",
          "label": "Donation",
          "basis": "merchant_account",
          "line_items": [
            { "id": "li_2", "quantity": 1 }
          ],
          "totals": [
            { "type": "subtotal", "amount": 10000 },
            { "type": "total", "amount": 10000 }
          ]
        }
      ],
      "messages": [
        {
          "type": "error",
          "code": "payment_failed",
          "path": "$.payment.instruments[0]",
          "order_group_id": "grp_gift",
          "content": "The donation charge was declined. The ticket authorization was voided, so you have not been charged.",
          "severity": "recoverable"
        },
        {
          "type": "warning",
          "code": "separate_charges",
          "path": "$.order_groups",
          "content": "Your card will be charged twice: $154.50 for the gala ticket and $100.00 for the gift.",
          "presentation": "disclosure"
        }
      ],
      "expires_at": "2026-12-05T02:00:00Z",
      "continue_url": "https://gala.example/checkouts/chk_gala_1",
      "payment": {
        "instruments": [
          {
            "id": "inst_1",
            "handler_id": "mock_payment_handler",
            "type": "card"
          }
        ]
      }
    }
    ```
