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

# Landed Cost Extension

## Overview

The landed cost extension lets a business declare, before checkout
completes, how cross-border import duties are handled. Duties may
already be included in the total under delivered duty paid (DDP) terms,
they may be estimated but not charged, or they may still be due from the
buyer on delivery under delivered duty unpaid (DDU) terms, and the
declaration makes clear which of these applies.

Today a checkout total shows subtotal, fulfillment, and tax, but duties
have no well-known totals type and no declared terms. An agent therefore
cannot tell the buyer the true cost of a cross-border order, cannot
compare totals across businesses on a like-for-like basis, and cannot
warn the buyer about a duties bill that may arrive on delivery, which is
a common cause of refused parcels and returns.

The same gap starts earlier, in the catalog, where a price does not say
whether duties are already included, so this proposal also follows the
`price_treatment` idea from #691, which scoped that idea to tax: a
catalog price can carry a `price_treatment` entry of type `duties` so
the price is self-describing before checkout begins. At checkout, the
extension then reports duties as a well-known `duties` entry in
`totals[]`, separate from `tax` and `fee`, and the entry declares the
terms behind the amount in a `price_treatment` sub-object: the delivery
terms, with well-known values `ddp` and `ddu`, whether the duties are
`included`, `estimated`, or `due_on_delivery`, and whether the amount is
guaranteed. Both `terms` and `status` are open strings with those
well-known values rather than closed enums, so a later terms value such
as `dap`, the Incoterms successor to DDU, can be added without breaking
strict validators; a platform that does not recognize a `terms` value
must not treat duties as included, and an unrecognized `status` is
treated as not included, because `status` governs whether duties are
part of the total. The sub-object carries
no `type` of its own, because the row's type is already
`duties`, and there is no separate block to keep in sync with the
totals, because the meaning travels with the price line it describes.

**Dependencies:**

- Checkout Capability

This extension is declaration only, so customs filing, tariff
classification, and duty calculation remain out of scope and the
business owns the number it declares.

## Discovery

Businesses advertise landed cost support in their profile, where the
capability extends both checkout and order:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.landed_cost": [
        {
          "version": "{{ ucp_version }}",
          "extends": ["dev.ucp.shopping.checkout", "dev.ucp.shopping.order"],
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/extensions/landed-cost",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/landed_cost.json"
        }
      ]
    }
  }
}
```

## Schema

When this capability is active, a `duties` entry in checkout or order
`totals[]` carries a `price_treatment` sub-object with `terms`,
`status`, and `guaranteed`, alongside its `type` and `amount`. Unlike
the catalog `price_treatment` array, whose entries name their charge in
`type`, this sub-object has no `type` inside it, because the row itself
already says `duties`. The fields are
response-only, which means the business declares the terms and the
platform does not submit them. A duties entry SHOULD be present when the
order crosses a customs border or duties may apply, and it MAY be
omitted for domestic orders where duties do not arise. There MUST be at
most one duties entry in a `totals[]` array, so the terms for an order
are never stated twice or in conflict.

### Duties Totals Entry

{{ extension_schema_fields('landed_cost.json#/$defs/duties_total', 'shopping/extensions/landed-cost') }}

## Catalog Prices

Following #691, which proposed stating on the catalog price whether
tax is included instead of leaving the agent to infer it from the
buyer's country, a price can carry `price_treatment` entries that say
the same for duties. Each entry names its charge in `type` and states
`inclusion` with the well-known values `included`, `excluded`, or
`not_applicable`, and `price_treatment` is an array of these entries
rather than a single object, because a price often has to answer for
tax and duties at the same time and one object with one `type` could
only answer for one of them. A type MUST NOT appear more than once in
the array, an entry whose type or inclusion value is not recognized
is ignored, and when there is no duties entry the price makes no
statement about duties and behavior is unchanged, so this is optional
and backward-compatible.

A catalog price that includes tax but not duties, where duties may
still be owed on delivery:

<!-- ucp:example schema=common/types/price -->
```json
{
  "amount": 12000,
  "currency": "EUR",
  "price_treatment": [
    { "type": "tax", "inclusion": "included" },
    { "type": "duties", "inclusion": "excluded" }
  ]
}
```

A price with `excluded` tells the agent early that duties may still be
added downstream or due on delivery, so it can warn the buyer and
compare businesses before checkout rather than only at Complete. The
catalog statement is for display and comparison, though: the `duties`
entry in the checkout `totals` breakdown remains authoritative for what
is charged, and a business SHOULD keep the catalog inclusion consistent
with the terms it later declares at checkout.

## Totals

When duties are part of the amount charged, they MUST be reported as a
`duties` entry in `totals[]`, separate from `tax`, so the buyer and the
agent can see them as duties rather than as an unexplained fee, and the
entry carries its terms with it:

<!-- ucp:example schema=common/types/totals extract=$.totals -->
```json
{
  "totals": [
    { "type": "subtotal", "amount": 10000 },
    { "type": "fulfillment", "amount": 1500 },
    {
      "type": "duties",
      "amount": 1250,
      "price_treatment": { "terms": "ddp", "status": "included", "guaranteed": true }
    },
    { "type": "tax", "amount": 2000 },
    { "type": "total", "amount": 14750 }
  ]
}
```

Under DDU terms the estimate is information only, so the entry sits
after the `total` entry and its `display_text` says plainly that it is
not included, because it is not part of the amount the buyer pays at
checkout:

<!-- ucp:example schema=common/types/totals extract=$.totals -->
```json
{
  "totals": [
    { "type": "subtotal", "amount": 10000 },
    { "type": "fulfillment", "amount": 1500 },
    { "type": "total", "amount": 11500 },
    {
      "type": "duties",
      "amount": 1250,
      "display_text": "Estimated duties due on delivery (not included)",
      "price_treatment": { "terms": "ddu", "status": "estimated", "guaranteed": false }
    }
  ]
}
```

## Rules

Under DDP terms (`price_treatment.terms: "ddp"`), duties are included in the total, so
`price_treatment.status` MUST be `included`, the duties amount MUST count toward the
`total` entry like any other additive entry, and the buyer MUST NOT be
charged duties on delivery. If `price_treatment.guaranteed` is true, the buyer also
MUST NOT be charged more for duties than the amount already included,
even if the duty assessed later turns out to be higher.

Under DDU terms (`price_treatment.terms: "ddu"`), duties are not included in the total
and MUST NOT be part of the amount charged. Where it can, the business
SHOULD report the estimate as the duties entry `amount` with
`price_treatment.status: "estimated"`; where the amount is unknown at checkout, it MUST
use `price_treatment.status: "due_on_delivery"` with `amount: 0`, where the zero means
the amount is unknown and not that nothing is owed. Either way,
platforms MUST warn the buyer before completion that duties may be
collected on delivery.

An estimated or due-on-delivery duties entry is informational only, and
this is the one exception to the totals verification sum: platforms MUST
exclude a duties entry whose `price_treatment.status` is not `included` from the sum
they check against the `total` entry, and the amount MUST NOT be
included in `total` or in the amount authorized or captured. In other
words, verification sums every non-`total` entry except a
non-`included` duties entry, and a checkout MUST NOT be treated as
having mismatched totals, or blocked from autonomous completion, only
because such an entry is present. To keep the rendering contract
intact, the business MUST place a non-`included` duties entry after the
`total` entry, with `display_text` that states it is not included, so
platforms rendering entries in order show it as a separate warning
rather than as part of the price.

When checkout completes, the business MUST copy the duties entry onto
the order totals unchanged, so the terms agreed at checkout remain the
record if duties are later disputed. If a buyer then refuses a DDU
parcel over duties, the return and refund handling follows the
business's return policy, since this extension only requires that the
DDU terms were declared before completion.

## Open Questions

1. Should a business declare its supported terms, whether DDP, DDU, or
   both, in its profile config before a checkout exists?
2. Should an estimate support a range, rather than a single amount, and
   should `amount` be omittable when duties are due on delivery and
   unknown, instead of the `amount: 0` placeholder?
3. Should the importer of record be declared in a later version, once
   the duties terms themselves are settled?
4. Do restricted-destination errors need a dedicated message code, or
   does the existing error vocabulary already cover them?
