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

Landed cost extension lets a business declare, before checkout completes,
how cross-border import duties are handled: included in the total
(delivered duty paid, DDP), estimated but not charged, or due from the
buyer on delivery (delivered duty unpaid, DDU).

Today a checkout total shows subtotal, fulfillment, and tax, but duties
have no well-known totals type and no declared terms. An agent therefore
cannot tell the buyer the true cost of a cross-border order, cannot
compare totals across businesses, and cannot warn the buyer about a
duties bill that arrives on delivery — a common cause of refused parcels
and returns.

**Key features:**

- Duties as a well-known `duties` entry in `totals[]`, separate from
  `tax` and `fee`
- Declared terms: `ddp` or `ddu`
- Duties status: `included`, `estimated`, or `due_on_delivery`
- Whether the duties amount is guaranteed
- Which party is importer of record

**Dependencies:**

- Checkout Capability

This extension is declaration only. Customs filing, tariff
classification, and duty calculation are out of scope.

## Discovery

Businesses advertise landed cost support in their profile. The
capability extends checkout and order:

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
`landed_cost` object. It is response-only: the business declares the
terms, the platform does not submit them. It SHOULD be present when the
order crosses a customs border or duties may apply, and MAY be omitted
for domestic orders.

### Landed Cost Object

{{ extension_schema_fields('landed_cost.json#/$defs/landed_cost_object', 'shopping/extensions/landed-cost') }}

## Totals

Duties that are part of the amount charged MUST be reported as a
`duties` entry in `totals[]`, separate from `tax`:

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
    "importer": "business",
    "duties_amount": 1250
  }
}
```

## Rules

**DDP (`terms: "ddp"`):** duties are included in the total. The
business MUST report a `duties` totals entry, `duties_status` MUST be
`included`, `importer` MUST be `business`, and the buyer MUST NOT be
charged duties on delivery. If `duties_guaranteed` is true, the buyer
MUST NOT be charged more for duties than the amount included, even if
the assessed duty is higher.

**DDU (`terms: "ddu"`):** duties are not included in the total and MUST
NOT be part of the amount charged. The business SHOULD provide
`duties_amount` as an estimate with `duties_status: "estimated"` when
it can; otherwise `duties_status` MUST be `due_on_delivery`. Platforms
MUST warn the buyer before completion that duties may be collected on
delivery, showing the estimate separately from the total when present.

**Estimated duties** are informational. An estimate MUST NOT be
included in `total` or in the amount authorized or captured.

**Order:** the business MUST copy the `landed_cost` object from the
completed checkout onto the order unchanged, so the terms agreed at
checkout remain the record if duties are later disputed.

**Refused delivery:** if a buyer refuses a DDU parcel over duties, the
return and refund handling follows the business's return policy; this
extension only requires that the DDU terms were declared before
completion.

## Open Questions

1. Should a business declare supported terms (DDP, DDU, or both) in its
   profile config, before a checkout exists?
2. Should `duties_amount` support a range for estimates, rather than a
   single amount?
3. Do restricted-destination errors need a dedicated message code, or
   does the existing error vocabulary cover them?
