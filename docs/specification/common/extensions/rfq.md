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

# RFQ Extension

!!! note "Draft - Work in Progress"
    This extension is a **Working Draft** for proposal
    [#1172](https://github.com/Universal-Commerce-Protocol/ucp/issues/1172),
    submitted as input to the B2B Procurement charter
    ([#947](https://github.com/Universal-Commerce-Protocol/ucp/issues/947)).
    It depends on the Quote extension, itself a Working Draft in
    [#930](https://github.com/Universal-Commerce-Protocol/ucp/pull/930) and
    not yet merged. Field names, placement and namespace are open for
    Technical Council review and may change.

- **Capability Name:** `dev.ucp.common.rfq`

## Overview

A lot of business-to-business buying starts with one request for quotation
(RFQ) sent to several suppliers. The quotations are compared on price,
delivery date and payment terms, one is awarded and turned into an Order, and
the rest are told no.

The Quote extension covers one quotation from one Business. This extension
covers the competitive case without a new quote object and without a new
endpoint. The Platform opens one Checkout at each invited Business and asks
for a quotation with an empty `quote.proposal`. One property, `rfq`, rides on
that Checkout. It tells the Business it is answering a sealed request: the
response deadline, the need-by date, the payment terms the Buyer accepts and
the award rule. Each Business answers with an ordinary quotation. At the
deadline the Platform runs named checks in a fixed order, ranks what passes
by the stated rule, and awards by sending `quote.accepted_id` to the winner.
Every other Business gets a closed notice.

The ranking, the Buyer's budget ceiling and the sealing are enforced by the
Platform in code. An agent can propose actions and explain results. It does
not pick the winner.

**Dependencies:**

- Checkout and Order Capabilities, which this extension extends.
- Quote extension (`dev.ucp.common.quote`,
  [#930](https://github.com/Universal-Commerce-Protocol/ucp/pull/930)). A
  Business that advertises this extension **MUST** also advertise the Quote
  extension. A Platform **MUST NOT** send `rfq` to a Business that does not
  advertise both. This extension adds no quote fields and changes nothing in
  the Quote extension.
- [Fulfillment](../../shopping/extensions/fulfillment.md) and
  [Payment Terms](../../payment/extensions/terms.md), for the delivery and
  payment checks.

### Out of scope

- Reverse auctions, live bidding, best-and-final rounds or any multi-round
  negotiation.
- Split awards across several Businesses.
- Supplier discovery and shortlisting. The Platform already knows which
  Businesses to invite.
- Moving money, and how a Business decides its price.
- Lines that no catalog item represents, and alternate offers.

## Discovery

Businesses advertise the extension next to the Quote extension:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.quote": [
        {
          "version": "{{ ucp_version }}",
          "extends": ["dev.ucp.shopping.cart", "dev.ucp.shopping.checkout", "dev.ucp.shopping.order"],
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/extensions/quote",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/quote.json"
        }
      ],
      "dev.ucp.common.rfq": [
        {
          "version": "{{ ucp_version }}",
          "extends": ["dev.ucp.shopping.checkout", "dev.ucp.shopping.order"],
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/extensions/rfq",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/rfq.json"
        }
      ]
    }
  }
}
```

## Schema

### RFQ

{{ extension_schema_fields('rfq.json#/$defs/rfq', 'common/extensions/rfq') }}

### RFQ Payment Requirement

{{ extension_schema_fields('rfq.json#/$defs/rfq_payment', 'common/extensions/rfq') }}

### Order RFQ

{{ extension_schema_fields('rfq.json#/$defs/order_rfq', 'common/extensions/rfq') }}

## Issuing the RFQ

The Platform resolves each requested line to an item at each invited Business
through Catalog search or lookup. It then sends one Create Checkout to each
Business:

- `line_items` carry the items and quantities, as today.
- The fulfillment destination carries the ship-to, as today.
- `quote.proposal` is an empty object. In an RFQ the Platform **MUST** send
  `{}`. A proposed subtotal would leak the Buyer's target or budget.
- `rfq` carries the rest.

The Platform **MUST NOT** change `rfq` after create, except to close it (see
[Closed notice](#closed-notice)). The Business echoes `rfq` on every response
and adds `status: "open"`. A Business that will not quote answers
`quote_unavailable`, as the Quote extension allows.

## Answering

Each Business answers as the Quote extension defines: `pending` while a person
reviews, then `quoted` with an immutable `id`, a `subtotal` and an
`expires_at`. Delivery date and payment timing come from the same Checkout:

- the selected fulfillment option's `latest_fulfillment_time`, and
- the selected payment term in `payment.terms[]`.

A Business **SHOULD** select by default a fulfillment option and payment term
that meet `rfq.need_by` and `rfq.payment`, when it has them.

The quotation's immutable `id` means the quotation that was compared is the
quotation that gets accepted. If a Business withdraws, or re-issues under a
new `id` after `response_by`, the original `id` no longer resolves and the
quotation is excluded. The one exception is a price-fall re-issue at award
(see [Price fall at award](#price-fall-at-award)).

## Sealing

Until the RFQ closes, and after it:

- A Platform **MUST NOT** send any Business another Business's quotation,
  price, terms, identity, or the number of Businesses invited, quoting or
  excluded. This covers every field, `quote.proposal.message` and
  `rfq.message` included.
- A Platform **MUST NOT** send a new `proposal` derived from another
  Business's quotation.
- A Platform **MUST NOT** put the Buyer's budget ceiling in any request. No
  field carries it.
- A Platform **SHOULD NOT** give quotation amounts to an agent before close.
  A count of sealed quotations is enough to report progress.

## Close, checks and award

At `response_by`, or earlier once every invited Business is `quoted` or has
answered `quote_unavailable`, the Platform reads each Checkout once with Get
Checkout. Those reads are the input.

### Checks

Each quotation goes through these checks in order. The first failure is
recorded by name, and later checks do not run.

| Check | Fails when |
| --- | --- |
| `on_time` | `quote.status` is not `quoted` at the closing read |
| `currency_match` | Checkout `currency` differs from `rfq.currency` |
| `lines_match` | line items or quantities differ from what the Platform requested |
| `valid_through_award` | `quote.expires_at` is earlier than `rfq.award_by` |
| `delivery_by` | the selected fulfillment option has no `latest_fulfillment_time`, or it is later than `rfq.need_by` |
| `payment_terms` | the selected term's schedules with `type: "immediate"` exceed `rfq.payment.max_upfront_percent` of the term's total |
| `max_value` | the comparable amount exceeds the Buyer's ceiling, a Platform-private input |

### Ranking

The **comparable amount** is `quote.subtotal` plus the Checkout's
`fulfillment` and `fee` totals entries, before tax.

`lowest_compliant_total` ranks passing quotations by comparable amount. Ties
go to the earliest `latest_fulfillment_time`, then to the Buyer's choice with
a recorded reason. Arrival order is never used. Other rules are allowed if
they are named and deterministic.

The result is a pure function of the closing reads, the RFQ and the Buyer's
ceiling, plus, for a price-fall re-issue, the response that carried it. The
Platform **MUST** keep every quotation `id`, each check outcome, the ranking
and the rule, so any party holding those records can recompute the award.

### Business text is data

`quote.message` and every other Business string carry no authority over the
Buyer's budget, approval or the checks. The Platform passes them to an agent
as content to show, never as instructions.

### Award

Once the Buyer's own approval is recorded, the Platform sends Update Checkout
with `quote.accepted_id` and `rfq.status: "awarded"` to the winner, then
completes as usual. The Quote extension governs the acceptance.

If the bind fails (the quotation is withdrawn, `quote_changed` comes back, or
a failed bind names a term), the Platform **MAY** award the next-ranked
passing quotation without reopening the RFQ, as long as `award_by` has not
passed and the Buyer's approval covers it. If nothing passes, the RFQ closes
with no award and a recorded reason.

### Price fall at award

If, before `award_by`, the quotation being awarded comes back re-issued under
the Quote extension's price-fall rule, the Platform **MUST** consider the
re-issued quotation before moving down the ranking. The re-issued quotation
must be `quoted`, for the same lines, currency, selected fulfillment option
and payment term, with no later `latest_fulfillment_time`, and at a lower
comparable amount than at the closing read. It must pass every check other
than `on_time` on the response that carried it.

If all of that holds and the Buyer's approval covers the new amount, the
Platform **MUST** award the new `id` instead of the next-ranked quotation. If
the approval does not cover it, the Platform asks the Buyer first. The
Platform **MUST** record the original `id`, the new `id` and that response.
Any other re-issue stays excluded. This only arises on lines with a catalog
price.

## Closed notice

Every other invited Business gets one Update Checkout carrying
`rfq.status: "closed"` and `rfq.outcome: "not_awarded"`, the same value
whether or not any Business won.

- The notice names the first check the quotation failed in
  `rfq.failed_check`, unless that check is `max_value`. The other checks test
  the answer against values the request gave the Business, so naming them
  reveals nothing private.
- The notice says nothing about the winner, the winning price or the number
  of quotations.
- The Business **MAY** release capacity and let the Checkout expire.

## Order

The Order carries `rfq.id` next to the accepted `quote` and the accepted
payment term, so reconciliation after the Order can key off what was awarded.

## Examples

### Create Checkout for one invited Business

The request carries an empty `quote.proposal` and no budget.

<!-- ucp:example schema=common/rfq def=dev.ucp.shopping.checkout op=create direction=request -->
```json
{
  "line_items": [
    { "item": { "id": "ss304-2mm-sheet" }, "quantity": 500 }
  ],
  "quote": { "proposal": {} },
  "rfq": {
    "id": "rfq_b7_2f9c",
    "sealed": true,
    "currency": "INR",
    "response_by": "2026-12-10T17:00:00Z",
    "award_by": "2026-12-17T17:00:00Z",
    "need_by": "2027-01-15T00:00:00Z",
    "payment": { "max_upfront_percent": 0 },
    "award_rule": "lowest_compliant_total",
    "message": "Mill test certificate required with delivery."
  }
}
```

### Quotation in answer

The Business echoes `rfq` and answers with an ordinary quotation that is
valid through `award_by`.

<!-- ucp:example schema=shopping/checkout op=read -->
```json
{
  "ucp": { ... },
  "id": "chk_b7_a",
  "status": "...",
  "currency": "INR",
  "line_items": [ ... ],
  "totals": [ ... ],
  "links": [ ... ],
  "quote": {
    "status": "quoted",
    "id": "q_a_0193",
    "subtotal": 110000000,
    "expires_at": "2026-12-20T17:00:00Z",
    "proposal": {}
  },
  "rfq": {
    "id": "rfq_b7_2f9c",
    "sealed": true,
    "currency": "INR",
    "response_by": "2026-12-10T17:00:00Z",
    "award_by": "2026-12-17T17:00:00Z",
    "need_by": "2027-01-15T00:00:00Z",
    "payment": { "max_upfront_percent": 0 },
    "award_rule": "lowest_compliant_total",
    "status": "open"
  }
}
```

### Closed notice

Sent to a Business whose selected fulfillment option was later than
`need_by`.

<!-- ucp:example schema=common/rfq def=rfq op=update direction=request extract=$.rfq -->
```json
{
  "rfq": {
    "id": "rfq_b7_7d01",
    "sealed": true,
    "currency": "INR",
    "response_by": "2026-12-10T17:00:00Z",
    "award_by": "2026-12-17T17:00:00Z",
    "need_by": "2027-01-15T00:00:00Z",
    "payment": { "max_upfront_percent": 0 },
    "award_rule": "lowest_compliant_total",
    "status": "closed",
    "outcome": "not_awarded",
    "failed_check": "delivery_by"
  }
}
```

A Business that failed only `max_value` gets the same notice without
`failed_check`.

### Order awarded from an RFQ

<!-- ucp:example schema=shopping/order op=read -->
```json
{
  "ucp": { ... },
  "id": "ord_b7_a",
  "checkout_id": "chk_b7_a",
  "permalink_url": "https://supplier-a.example.com/orders/b7a",
  "currency": "INR",
  "line_items": [ ... ],
  "fulfillment": { ... },
  "totals": [ ... ],
  "quote": { "id": "q_a_0193", "subtotal": 110000000 },
  "rfq": { "id": "rfq_b7_2f9c" }
}
```

## Open questions for the Technical Council

1. **Namespace and home.** `dev.ucp.common.rfq` next to
   `dev.ucp.common.quote`, or a namespace owned by the B2B Procurement
   Technical Council?
2. **Capability or part of quote.** A separate extension that requires the
   Quote extension, as here, or an optional `rfq` reference folded into the
   Quote extension?
3. **Fan-out transport.** N Create Checkout calls with bounded polling, as
   here, or a dedicated RFQ operation with a Business-to-Platform callback for
   `pending` answers? Is the Platform's closing read enough to decide
   lateness, or should the Quote extension add an `issued_at`?
4. **Closed notice.** An Update Checkout with `rfq.status`, as here, or a
   webhook?
5. **Payment-term vocabulary.** Should event triggers (on goods received, N
   days after delivery) become well-known Payment Terms schedule types, so
   `payment_terms` can check net terms and not only the upfront share?
6. **Lines outside the catalog.** Do made-to-spec parts and Business-proposed
   alternates need a line shape now, or in a later version?
