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
extension then reports duties as a well-known `duties`
entry in `totals[]`, separate from `tax` and `fee`, and declares the
terms behind the amount: whether they are `ddp` or `ddu`, whether the
duties are `included`, `estimated`, or `due_on_delivery`, whether the
amount is guaranteed.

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

When this capability is active, checkout and order are extended with a
`landed_cost` object. The object is response-only, which means the
business declares the terms and the platform does not submit them. It
SHOULD be present when the order crosses a customs border or duties may
apply, and it MAY be omitted for domestic orders where duties do not
arise.

### Landed Cost Object

{{ extension_schema_fields('landed_cost.json#/$defs/landed_cost_object', 'shopping/extensions/landed-cost') }}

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
catalog statement is for display and comparison, though: the itemized
checkout `totals` breakdown and the `landed_cost` block remain
authoritative, and a business SHOULD keep the catalog inclusion
consistent with the terms it later declares at checkout.

## Totals

When duties are part of the amount charged, they MUST be reported as a
`duties` entry in `totals[]`, separate from `tax`, so the buyer and the
agent can see them as duties rather than as an unexplained fee:

<!-- ucp:example skip reason="partial totals illustration" -->
```json
{
  "totals": [
    { "type": "subtotal", "amount": 10000 },
    { "type": "fulfillment", "amount": 1500 },
    { "type": "tax", "amount": 800 },
    { "type": "duties", "amount": 1250 },
    { "type": "total", "amount": 13550 }
  ],
  "landed_cost": {
    "terms": "ddp",
    "duties_status": "included",
    "duties_guaranteed": true,
    "duties_amount": 1250
  }
}
```

## Rules

Under DDP terms (`terms: "ddp"`), duties are included in the total, so
the business MUST report a `duties` totals entry, `duties_status` MUST
be `included`, and the buyer MUST NOT be charged duties on delivery. If `duties_guaranteed` is true, the buyer
also MUST NOT be charged more for duties than the amount already
included, even if the duty assessed later turns out to be higher.

Under DDU terms (`terms: "ddu"`), duties are not included in the total
and MUST NOT be part of the amount charged. Where it can, the business
SHOULD provide `duties_amount` as an estimate with
`duties_status: "estimated"`; otherwise `duties_status` MUST be
`due_on_delivery`. Either way, platforms MUST warn the buyer before
completion that duties may be collected on delivery, and when an
estimate is present they must show it separately from the total rather
than folding it into the price.

Estimated duties are informational only, so an estimate MUST NOT be
included in `total` or in the amount authorized or captured. When
checkout completes, the business MUST copy the `landed_cost` object onto
the order unchanged, so the terms agreed at checkout remain the record
if duties are later disputed. If a buyer then refuses a DDU parcel over
duties, the return and refund handling follows the business's return
policy, since this extension only requires that the DDU terms were
declared before completion.

## Open Questions

1. Should a business declare its supported terms, whether DDP, DDU, or
   both, in its profile config before a checkout exists?
2. Should `duties_amount` support a range for estimates, rather than a
   single amount?
3. Should the importer of record be declared in a later version, once
   the duties terms themselves are settled?
4. Do restricted-destination errors need a dedicated message code, or
   does the existing error vocabulary already cover them?
