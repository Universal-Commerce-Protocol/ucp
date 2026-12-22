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

# Discount Extension

## Overview

Discount extension allows businesses to indicate that they support discount
codes on cart and checkout sessions, and specifies how the discount codes are
to be shared between the platform and the business.

**Key features:**

- Submit one or more discount codes
- Receive applied discounts with human-readable titles and amounts
- Rejected codes communicated via `messages[]` with detailed error codes
- Rejected codes bound to a structured reason in `discounts.inapplicable`
- Automatic discounts surfaced alongside code-based discounts

**Dependencies:**

- Cart Capability or Checkout Capability

## Discovery

Businesses advertise discount support in their profile. The capability can
extend cart, checkout, or both:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.discount": [
        {
          "version": "{{ ucp_version }}",
          "extends": ["dev.ucp.shopping.cart", "dev.ucp.shopping.checkout"],
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/extensions/discount",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/discount.json"
        }
      ]
    }
  }
}
```

Businesses MAY advertise discount support for cart only, checkout only, or
both. Platforms SHOULD check which resources are extended before submitting
discount codes.

## Schema

When this capability is active, cart and/or checkout are extended with a
`discounts` object.

### Discounts Object

{{ extension_schema_fields('discount.json#/$defs/discounts_object', 'shopping/extensions/discount') }}

### Applied Discount

{{ extension_schema_fields('discount.json#/$defs/applied_discount', 'shopping/extensions/discount') }}

### Inapplicable Discount

{{ extension_schema_fields('discount.json#/$defs/inapplicable_discount', 'shopping/extensions/discount') }}

### Allocation

{{ extension_schema_fields('discount.json#/$defs/allocation', 'shopping/extensions/discount') }}

## Allocation Details

The `applied` array explains how discounts were calculated and distributed.
The `applied[].amount` describes the magnitude of the applied discount (always
positive); the corresponding `totals[]` entry amount represents its signed
effect on the receipt (negative for discounts).

### Allocation Method

The `method` field indicates how the discount was calculated:

| Method   | Meaning                                 | Example                                          |
| -------- | --------------------------------------- | ------------------------------------------------ |
| `each`   | Applied independently per eligible item | "10% off each item" → 10% × item price           |
| `across` | Split proportionally by value           | "$10 off order" → $6 to $60 item, $4 to $40 item |

### Stacking Order

When multiple discounts are applied, `priority` indicates the calculation order.
Lower numbers are applied first:

```text
Cart: $100
Discount A (priority: 1): 20% off → $100 × 0.8 = $80
Discount B (priority: 2): $10 off → $80 - $10 = $70
```

The order matters because percentage discounts compound differently depending on
when they're applied.

### Allocations Array

The `allocations` array breaks down where each discount dollar landed, using
JSONPath to identify targets:

| Path Pattern                         | Target            |
| ------------------------------------ | ----------------- |
| `$.line_items[0]`                    | First line item   |
| `$.line_items[1]`                    | Second line item  |
| `$.totals[?@.type == "fulfillment"]` | Fulfillment total |

This enables platforms to explain exactly how much each discount contributed to
each line item, even when multiple discounts stack.

**Invariant:** When `allocations` is present, the sum of `allocations[].amount`
equals `applied_discount.amount`. `allocations` is optional; a discount that
omits it is reported in `totals[]` as a single `discount` entry.

## Operations

Discount codes are submitted via standard cart or checkout create/update
operations. The same semantics apply to both resources.

**Request behavior:**

- **Replacement semantics**: Submitting `discounts.codes` replaces any previously submitted codes
- **Clear codes**: Send empty array `"codes": []` to remove all discount codes
- **Case-insensitive**: Codes are matched case-insensitively by business; a
  code that matches an earlier entry is evaluated once (see
  [Duplicate Codes](#duplicate-codes))

**Response behavior:**

- `discounts.applied` contains all active discounts (code-based + automatic)
- Rejected codes communicated via `messages[]` (see below)
- Rejected codes additionally listed in `discounts.inapplicable` (see
  [Inapplicable Discounts](#inapplicable-discounts))
- Discount amounts reflected in `totals[]` and `line_items[].totals[]`

**Cart-to-checkout continuity:** When a cart is converted to a checkout via the
cart capability's `cart_id` field, businesses MUST carry forward any discount
codes that were applied to the cart. Codes that are no longer valid at checkout
time (e.g., expired, ineligible) SHOULD be communicated via `messages[]` using
standard rejection codes, and SHOULD be listed in `discounts.inapplicable` with
the same reasons.

## Rejected Codes

When a submitted discount code cannot be applied, businesses communicate this
via the `messages[]` array:

<!-- ucp:example schema=shopping/cart target=$.messages -->
```json
[
  {
    "type": "warning",
    "code": "discount_code_expired",
    "path": "$.discounts.codes[0]",
    "content": "Code 'SUMMER20' expired on December 1st"
  }
]
```

> **Implementation guidance:** Operations that affect order totals, or the
> user's expectation of the total, **SHOULD** use `type: "warning"` to ensure
> they are surfaced to the user rather than silently handled by platforms.
> Rejected discounts are a prime example—the user expects a discount but won't
> receive it, so they should be informed.

**Error codes for rejected discounts:**

| Code                                   | Description                                 |
| -------------------------------------- | ------------------------------------------- |
| `discount_code_expired`                | Code has expired                            |
| `discount_code_invalid`                | Code not found or malformed                 |
| `discount_code_already_applied`        | Duplicates an earlier code in the request   |
| `discount_code_combination_disallowed` | Cannot combine with another active discount |
| `discount_code_user_not_logged_in`     | Code requires authenticated user            |
| `discount_code_user_ineligible`        | User does not meet eligibility criteria     |

## Inapplicable Discounts

`discounts.inapplicable` binds each rejected code to a machine-readable reason,
so platforms can tell which code failed and why without filtering `messages[]`
or parsing `path`. Together, `codes` (what the platform sent), `applied` (what
worked) and `inapplicable` (what did not) describe the full outcome of a
submission.

When a submitted code cannot be applied:

- Businesses **SHOULD** add one `inapplicable[]` entry for that code, using the
  most specific applicable rejection code from the table above as `reason`.
- Businesses **SHOULD** also add the corresponding `messages[]` warning (same
  `code` as `reason`, same `content`, `path` pointing at the code's index in
  `discounts.codes`), so platforms that do not read `inapplicable` keep
  working.
- The code **MUST** still be echoed in `discounts.codes` and **MUST NOT**
  appear in `discounts.applied`.
- `inapplicable[]` **MUST** only contain submitted codes. Automatic discounts,
  eligibility claims and loyalty benefits that do not apply continue to use
  `messages[]` only (e.g., `eligibility_invalid`).
- Each distinct code in `discounts.codes` **SHOULD** appear in exactly one of
  `applied[].code` or `inapplicable[].code`. Businesses **SHOULD NOT** drop a
  code without reporting it in one of the two.
- Entries **SHOULD** follow the order of `discounts.codes`.
- `totals[]`, `line_items[].totals[]` and `applied[]` reflect only discounts
  that were applied.

### Duplicate Codes

A code in `discounts.codes` that matches an earlier entry, compared
case-insensitively, is a duplicate:

- Businesses **MUST** evaluate each distinct code once. A duplicate **MUST
  NOT** add a second `applied[]` or `inapplicable[]` entry, and **MUST NOT** by
  itself cause a code to be reported as inapplicable.
- `discounts.codes` echoes the submitted array as received, duplicates
  included, so `messages[].path` indices stay valid.
- The outcome of a distinct code is reported once.
- When the first occurrence was applied, businesses **SHOULD** add a
  `messages[]` entry with code `discount_code_already_applied` and `path`
  pointing at the duplicate. Type `info` is **RECOMMENDED**, since the total
  matches what the buyer expects from the code applied once; businesses
  **MAY** use `warning`.
- When the first occurrence was rejected, its `inapplicable[]` entry and
  paired message already describe the outcome; businesses **MAY** omit a
  message for the duplicate.
- `discount_code_already_applied` is not used as an `inapplicable[].reason`:
  because `discounts.codes` replaces previously submitted codes, a code can
  only be "already applied" by appearing twice in the same request.
- Platforms **SHOULD** compare `applied[].code` and `inapplicable[].code` with
  the submitted codes case-insensitively.

## Automatic Discounts

Businesses may apply discounts automatically based on cart contents, customer
segment, or promotional rules:

- Appear in `discounts.applied` with `automatic: true` and no `code` field
- Applied without platform action
- Cannot be removed by the platform
- Surfaced for transparency (platform can explain to user why discount was applied)

## Eligibility Claims

Eligibility claims are buyer claims about eligible benefits (see
[Context](../checkout/index.md#context)) such as loyalty membership, payment instrument
perks, and similar. When the discount extension is active, Businesses that
choose to accept eligibility claims **MUST** surface their effect on pricing
as provisional discounts in the `applied` array. Platforms **MUST** display
provisional discounts to the buyer.

### Discount Behavior

Platforms send buyer claims via `context.eligibility` on cart or checkout
requests (see [Context](../checkout/index.md#context)). When a Business recognizes a
claim and it affects pricing, it **MUST** surface a corresponding provisional
discount in the `discounts.applied` array. This gives the Platform structured
attribution to display to the buyer.

Eligibility-triggered discounts use the following fields:

| Field         | Value                      | Purpose                                 |
| ------------- | -------------------------- | --------------------------------------- |
| `automatic`   | `true`                     | No code required                        |
| `provisional` | `true`                     | Requires verification at completion     |
| `eligibility` | `"com.example.store_card"` | The accepted claim                      |
| `code`        | *(omitted)*                | Not code-based                          |

Standard `priority`, `method`, and `allocations` fields apply for stacking with
other discounts.

### Verification at Checkout

Discounts from accepted but unverified claims carry `provisional: true`.
Provisional discounts remain until the claim is verified, rescinded, or
replaced during the session. At checkout completion, all remaining provisional
claims **MUST** be resolved (see
[Eligibility Verification at Completion](../checkout/index.md#eligibility-verification-at-completion)).

### Example: Provisional Discount with Attribution

Using the same claim-resolution pattern described in
[Eligibility Verification at Completion](../checkout/index.md#eligibility-verification-at-completion),
the discount extension provides structured attribution. The Platform claims a
store card benefit; the Business surfaces the provisional discount with full
stacking and allocation details:

=== "Request"

    <!-- ucp:example schema=shopping/cart op=create direction=request -->
    ```json
    {
      "context": {
        "eligibility": ["com.example.store_card"]
      },
      "line_items": [
        {
          "item": {
            "id": "prod_shirt"
          },
          "quantity": 2
        }
      ]
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/cart op=read -->
    ```json
    {
      "ucp": { ... },
      "id": "...",
      "currency": "...",
      "line_items": [ ... ],
      "discounts": {
        "applied": [
          {
            "title": "Store Card 5% Off",
            "amount": 250,
            "automatic": true,
            "provisional": true,
            "eligibility": "com.example.store_card",
            "priority": 1,
            "method": "each",
            "allocations": [
              {"path": "$.line_items[0]", "amount": 250}
            ]
          }
        ]
      },
      "totals": [
        {"type": "subtotal", "display_text": "Subtotal", "amount": 5000},
        {"type": "items_discount", "display_text": "Discounts", "amount": -250},
        {"type": "total", "display_text": "Total", "amount": 4750}
      ]
    }
    ```

The Platform can now render: "Store Card 5% Off: -$2.50 *(verified at
purchase)*" with full confidence in the attribution, amount, and allocation.

## Impact on Line Items and Totals

Applied discounts are reflected in the core cart or checkout fields using two
distinct total types:

| Total Type       | When to Use                                                                          |
| ---------------- | ------------------------------------------------------------------------------------ |
| `items_discount` | Discounts allocated to top-level line items (`$.line_items[*]`, without `parent_id`) |
| `discount`       | Order-level discounts (shipping, fees, flat order amount)                            |

**Determining the type:** If a discount has `allocations` pointing to top-level
line items, it contributes to `items_discount`. Discounts without allocations,
or with allocations to shipping/fees, contribute to `discount`.

`discounts.applied[]` reflects discounts accounted for in top-level `totals[]`.
Businesses **MUST** target `discounts.applied[].allocations` to top-level line
items (lines without `parent_id`) or order-level totals only, and **MUST NOT**
include component-level discounts from a component's `totals[]` in
`discounts.applied[]` (those are already reflected in the parent's `subtotal`;
any checkout discount or code applying to a bundle allocates to the parent line
item).

| Discount Type        | Where Reflected                            |
| -------------------- | ------------------------------------------ |
| Line-item discount   | `line_items[].totals[type=items_discount]` |
| Order-level discount | `totals[type=discount]`                    |

**Invariant:** `totals[type=items_discount].amount` equals
`sum(line_items[].totals[type=items_discount].amount)`, summed over top-level
lines (lines without `parent_id`) only — because line items carrying
`parent_id` are a breakdown of their parent, Businesses and Platforms
**MUST NOT** count them in `totals[type=items_discount]` (see
[Nested Line Items](../checkout/index.md#nested-line-items)).

The `discounts.applied` array shows **what** was applied. The `totals[]` and
`line_items[].totals[]` show **where** and **how much**.

**Amount convention:** Discount amounts in `discounts.applied` are positive
integers (the value of the discount). Discount entries in `totals[]` are
negative (the effect on the receipt) — the sign is schema-enforced.

## Examples

### Cart with discount codes

Discount codes applied during cart exploration. The cart response includes
estimated discount amounts, giving the buyer visibility into savings before
proceeding to checkout.

=== "Request"

    <!-- ucp:example schema=shopping/cart op=create direction=request -->
    ```json
    {
      "line_items": [
        {
          "item": {
            "id": "prod_1"
          },
          "quantity": 2
        }
      ],
      "discounts": {
        "codes": ["SUMMER20"]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/cart op=read -->
    ```json
    {
      "ucp": { ... },
      "id": "cart_abc123",
      "currency": "USD",
      "line_items": [
        {
          "id": "li_1",
          "item": {
            "id": "prod_1",
            "title": "T-Shirt",
            "price": 2000
          },
          "quantity": 2,
          "totals": [
            {"type": "subtotal", "amount": 4000},
            {"type": "items_discount", "amount": -800},
            {"type": "total", "amount": 3200}
          ]
        }
      ],
      "discounts": {
        "codes": ["SUMMER20"],
        "applied": [
          {
            "code": "SUMMER20",
            "title": "Summer Sale 20% Off",
            "amount": 800,
            "method": "each",
            "allocations": [
              {"path": "$.line_items[0]", "amount": 800}
            ]
          }
        ]
      },
      "totals": [
        {"type": "subtotal", "display_text": "Subtotal", "amount": 4000},
        {"type": "items_discount", "display_text": "Item Discounts", "amount": -800},
        {"type": "total", "display_text": "Estimated Total", "amount": 3200}
      ]
    }
    ```

### Order-level discount

A flat discount applied to the order total. No allocations—the discount applies
to the order as a whole and uses `type: "discount"` in totals.

=== "Request"

    <!-- ucp:example schema=shopping/cart op=update direction=request -->
    ```json
    {
      "line_items": [ ... ],
      "discounts": {
        "codes": ["SAVE10"]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/cart op=read -->
    ```json
    {
      "ucp": { ... },
      "id": "...",
      "currency": "...",
      "line_items": [ ... ],
      "discounts": {
        "codes": ["SAVE10"],
        "applied": [
          {
            "code": "SAVE10",
            "title": "$10 Off Your Order",
            "amount": 1000
          }
        ]
      },
      "totals": [
        {"type": "subtotal", "display_text": "Subtotal", "amount": 5000},
        {"type": "discount", "display_text": "Order Discount", "amount": -1000},
        {"type": "total", "display_text": "Total", "amount": 4000}
      ]
    }
    ```

### Mixed discounts (item + order level)

This example shows both discount types: a per-item discount (20% off) allocated
to line items, and an automatic shipping discount at the order level.

=== "Request"

    <!-- ucp:example schema=shopping/cart op=update direction=request -->
    ```json
    {
      "line_items": [ ... ],
      "discounts": {
        "codes": ["SUMMER20"]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/cart op=read -->
    ```json
    {
      "ucp": { ... },
      "id": "...",
      "currency": "...",
      "line_items": [
        {
          "id": "li_1",
          "item": {
            "id": "prod_1",
            "title": "T-Shirt",
            "price": 2000
          },
          "quantity": 2,
          "totals": [
            {"type": "subtotal", "amount": 4000},
            {"type": "items_discount", "amount": -800},
            {"type": "total", "amount": 3200}
          ]
        }
      ],
      "discounts": {
        "codes": ["SUMMER20"],
        "applied": [
          {
            "code": "SUMMER20",
            "title": "Summer Sale 20% Off",
            "amount": 800,
            "allocations": [
              {"path": "$.line_items[0]", "amount": 800}
            ]
          },
          {
            "title": "Free shipping on orders over $30",
            "amount": 599,
            "automatic": true
          }
        ]
      },
      "totals": [
        {"type": "subtotal", "display_text": "Subtotal", "amount": 4000},
        {"type": "items_discount", "display_text": "Item Discounts", "amount": -800},
        {"type": "discount", "display_text": "Free shipping on orders over $30", "amount": -599},
        {"type": "fulfillment", "display_text": "Shipping", "amount": 599},
        {"type": "total", "display_text": "Total", "amount": 3200}
      ]
    }
    ```

### Rejected discount code

When a discount code cannot be applied, the rejection is listed in
`discounts.inapplicable` and communicated via the `messages[]` array. The code
still appears in `discounts.codes` (echoed back) but not in
`discounts.applied`.

=== "Request"

    <!-- ucp:example schema=shopping/cart op=update direction=request -->
    ```json
    {
      "line_items": [ ... ],
      "discounts": {
        "codes": ["SAVE10", "EXPIRED50"]
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/cart op=read -->
    ```json
    {
      "ucp": { ... },
      "id": "...",
      "currency": "...",
      "line_items": [ ... ],
      "discounts": {
        "codes": ["SAVE10", "EXPIRED50"],
        "applied": [
          {
            "code": "SAVE10",
            "title": "$10 Off Your Order",
            "amount": 1000
          }
        ],
        "inapplicable": [
          {
            "code": "EXPIRED50",
            "reason": "discount_code_expired",
            "content": "Code 'EXPIRED50' expired on December 1st"
          }
        ]
      },
      "totals": [
        {"type": "subtotal", "display_text": "Subtotal", "amount": 5000},
        {"type": "discount", "display_text": "Order Discount", "amount": -1000},
        {"type": "total", "display_text": "Total", "amount": 4000}
      ],
      "messages": [
        {
          "type": "warning",
          "code": "discount_code_expired",
          "path": "$.discounts.codes[1]",
          "content": "Code 'EXPIRED50' expired on December 1st"
        }
      ]
    }
    ```

An agent can report the outcome per code without parsing `messages[]`:
"SAVE10 applied (-$10.00). EXPIRED50 expired on December 1st."

### Combination conflict

Two codes that cannot be combined. One is applied; the other is reported with
`discount_code_combination_disallowed`, so an agent can offer to swap them.

<!-- ucp:example schema=shopping/cart op=read -->
```json
{
  "ucp": { ... },
  "id": "...",
  "currency": "...",
  "line_items": [ ... ],
  "discounts": {
    "codes": ["SECOND50", "FLAT20"],
    "applied": [
      {
        "code": "SECOND50",
        "title": "Buy One Get One 50% Off",
        "amount": 1500,
        "priority": 1
      }
    ],
    "inapplicable": [
      {
        "code": "FLAT20",
        "reason": "discount_code_combination_disallowed",
        "content": "FLAT20 cannot be combined with SECOND50. One promotional code per order."
      }
    ]
  },
  "totals": [
    {"type": "subtotal", "display_text": "Subtotal", "amount": 6000},
    {"type": "discount", "display_text": "Order Discount", "amount": -1500},
    {"type": "total", "display_text": "Total", "amount": 4500}
  ],
  "messages": [
    {
      "type": "warning",
      "code": "discount_code_combination_disallowed",
      "path": "$.discounts.codes[1]",
      "content": "FLAT20 cannot be combined with SECOND50. One promotional code per order."
    }
  ]
}
```

### All codes rejected

No submitted code applies. `applied` is empty and every code is listed in
`inapplicable`.

<!-- ucp:example schema=shopping/cart op=read -->
```json
{
  "ucp": { ... },
  "id": "...",
  "currency": "...",
  "line_items": [ ... ],
  "discounts": {
    "codes": ["NOPE", "VIP_ONLY"],
    "applied": [],
    "inapplicable": [
      {
        "code": "NOPE",
        "reason": "discount_code_invalid",
        "content": "Code 'NOPE' was not found"
      },
      {
        "code": "VIP_ONLY",
        "reason": "discount_code_user_not_logged_in",
        "content": "Sign in to use code 'VIP_ONLY'"
      }
    ]
  },
  "totals": [
    {"type": "subtotal", "display_text": "Subtotal", "amount": 5000},
    {"type": "total", "display_text": "Total", "amount": 5000}
  ],
  "messages": [
    {
      "type": "warning",
      "code": "discount_code_invalid",
      "path": "$.discounts.codes[0]",
      "content": "Code 'NOPE' was not found"
    },
    {
      "type": "warning",
      "code": "discount_code_user_not_logged_in",
      "path": "$.discounts.codes[1]",
      "content": "Sign in to use code 'VIP_ONLY'"
    }
  ]
}
```

### Duplicate code

The same code submitted twice with different casing. It is evaluated and
applied once; the duplicate is reported in `messages[]` only and does not
appear in `inapplicable`.

<!-- ucp:example schema=shopping/cart op=read -->
```json
{
  "ucp": { ... },
  "id": "...",
  "currency": "...",
  "line_items": [ ... ],
  "discounts": {
    "codes": ["SAVE10", "save10"],
    "applied": [
      {
        "code": "SAVE10",
        "title": "$10 Off Your Order",
        "amount": 1000
      }
    ]
  },
  "totals": [
    {"type": "subtotal", "display_text": "Subtotal", "amount": 5000},
    {"type": "discount", "display_text": "Order Discount", "amount": -1000},
    {"type": "total", "display_text": "Total", "amount": 4000}
  ],
  "messages": [
    {
      "type": "info",
      "code": "discount_code_already_applied",
      "path": "$.discounts.codes[1]",
      "content": "Duplicate code 'save10' was ignored. 'SAVE10' applied once."
    }
  ]
}
```

### Code invalidated between cart and checkout

A code applied on the cart expires before the checkout is created. The
carried-forward code is echoed in `codes` and reported in `inapplicable` and
`messages[]`.

<!-- ucp:example schema=shopping/checkout op=read -->
```json
{
  "ucp": { ... },
  "id": "...",
  "status": "incomplete",
  "currency": "...",
  "line_items": [ ... ],
  "discounts": {
    "codes": ["FLASH15"],
    "applied": [],
    "inapplicable": [
      {
        "code": "FLASH15",
        "reason": "discount_code_expired",
        "content": "Code 'FLASH15' expired before checkout"
      }
    ]
  },
  "totals": [
    {"type": "subtotal", "display_text": "Subtotal", "amount": 5000},
    {"type": "total", "display_text": "Total", "amount": 5000}
  ],
  "messages": [
    {
      "type": "warning",
      "code": "discount_code_expired",
      "path": "$.discounts.codes[0]",
      "content": "Code 'FLASH15' expired before checkout"
    }
  ],
  "links": [ ... ]
}
```

### Stacked discounts with allocations

Multiple discounts applied with full allocation breakdown:

=== "Response"

    <!-- ucp:example schema=shopping/cart op=read -->
    ```json
    {
      "ucp": { ... },
      "id": "...",
      "currency": "...",
      "line_items": [
        {
          "id": "li_1",
          "item": {
            "id": "prod_1",
            "title": "T-Shirt",
            "price": 6000
          },
          "quantity": 1,
          "totals": [
            {"type": "subtotal", "amount": 6000},
            {"type": "items_discount", "amount": -1500},
            {"type": "total", "amount": 4500}
          ]
        },
        {
          "id": "li_2",
          "item": {
            "id": "prod_2",
            "title": "Socks",
            "price": 4000
          },
          "quantity": 1,
          "totals": [
            {"type": "subtotal", "amount": 4000},
            {"type": "items_discount", "amount": -1000},
            {"type": "total", "amount": 3000}
          ]
        }
      ],
      "discounts": {
        "codes": ["SUMMER20", "LOYALTY5"],
        "applied": [
          {
            "code": "SUMMER20",
            "title": "Summer Sale 20% Off",
            "amount": 2000,
            "method": "each",
            "priority": 1,
            "allocations": [
              {"path": "$.line_items[0]", "amount": 1200},
              {"path": "$.line_items[1]", "amount": 800}
            ]
          },
          {
            "code": "LOYALTY5",
            "title": "$5 Loyalty Reward",
            "amount": 500,
            "method": "across",
            "priority": 2,
            "allocations": [
              {"path": "$.line_items[0]", "amount": 300},
              {"path": "$.line_items[1]", "amount": 200}
            ]
          }
        ]
      },
      "totals": [
        {"type": "subtotal", "display_text": "Subtotal", "amount": 10000},
        {"type": "items_discount", "display_text": "Item Discounts", "amount": -2500},
        {"type": "total", "display_text": "Total", "amount": 7500}
      ]
    }
    ```

With this data, an agent can explain:
> "Your T-Shirt ($60) got $12 off from the 20% summer sale, plus $3 from your
> loyalty reward (split proportionally). Total savings on this item: $15.
