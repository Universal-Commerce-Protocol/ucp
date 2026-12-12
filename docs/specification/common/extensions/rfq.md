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
response deadline, the need-by date, the trade term, the payment terms the
Buyer accepts, the requirements every quotation is checked against and the
award rule. Each Business answers with an ordinary quotation. At the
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

### RFQ Trade Terms

{{ extension_schema_fields('rfq.json#/$defs/rfq_trade_terms', 'common/extensions/rfq') }}

### RFQ Requirement

{{ extension_schema_fields('rfq.json#/$defs/rfq_requirement', 'common/extensions/rfq') }}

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

The Platform **MUST NOT** change `rfq` after create, except to amend it (see
[Questions and amendments](#questions-and-amendments)), cancel it or close it
(see [Closed notice](#closed-notice)). Anything a quotation can fail belongs in
`rfq.requirements`, not in `rfq.message`, which is never checked.

`rfq.trade_terms` fixes the Incoterm and named place every quotation is
compared on, in the same shape as the catalog bracket pricing proposed in
[#1110](https://github.com/Universal-Commerce-Protocol/ucp/issues/1110). It
fixes what the comparable amount covers, and where `need_by` and the
Business's `latest_fulfillment_time` are measured: at the term's delivery
point. For the E-, F- and C-terms (`EXW`, `FCA`, `FAS`, `FOB`, `CPT`, `CIP`,
`CFR`, `CIF`) that is origin, where the seller delivers, so under `CIF`
Hamburg it is on board at the loading port, not arrival in Hamburg. For the
D-terms (`DAP`, `DPU`, `DDP`) it is the named place. A Buyer that needs goods
to arrive by a date asks for a D-term. A request carries one trade term.

`rfq.quantity_rounding` is `exact` by default. Under `up_to_order_multiple` a
Business **MAY** revise a line's quantity up to its next order multiple, as a
visible revision with a warning, in the way Checkout already revises a
quantity it converts to another unit.

## Answering

The Business echoes `rfq` on every response and adds `status: "open"`. In the
echo it states what it is answering on:

- `trade_terms` as quoted, and
- an `answer` on each requirement, `accepted` or `declined`.

These are fixed values, so no Business text reaches a check.

A Business that will not quote answers `quote_unavailable`, as the Quote
extension allows. A Business that can't give a firm quotation, but would quote
on other terms, answers `rfq.status: "cannot_quote"` with a `reason`:
`below_minimum_quantity`, `order_multiple`, `trade_terms_unsupported` or
`site_visit_required`. It **MAY** add `minimum_quantity` or `order_multiple`.
This lets the Buyer change the quantity or arrange a visit, rather than read
the answer as no answer. A `cannot_quote` answer is not ranked. Ranges and
estimates are out of scope, since a rule-based award needs a firm number.

### The quotation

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

### Questions and amendments

The Buyer's answer to a Business's question goes to every invited Business,
without naming who asked, so no Business prices on less information. An
answer that changes lines, quantities or requirements is an amendment. The
Platform sends it to every invited Business as an Update Checkout with
`rfq.revision` raised by one. Earlier quotations stop applying under the Quote
extension's scope rule when lines change, and the Platform **MUST** move
`response_by` so every Business has time to quote again.

That scope rule covers only line items and currency, so a changed requirement
takes a new `id` instead. An answer given to the old text does not carry
over: until the Business answers the new `id`, its quotation fails
`requirements_met`. A sent request is
never rewritten without a new `revision`. How a Business sends a question is
an open question.

## Close, checks and award

At `response_by` the Platform reads each Checkout once with Get Checkout. It
**MAY** read earlier only once every invited Business is `quoted`, or when
the Buyer closes the RFQ after every invited Business has answered. A
`cannot_quote` answer never closes the RFQ by itself, since it exists so the
Buyer can change the request. Those reads are the input.

### Checks

A Business that answered `cannot_quote` or `quote_unavailable` gave no
quotation. It is recorded with its answer and skips the checks. Every other
quotation goes through these checks in order. The first failure is recorded
by name, and later checks do not run.

| Check | Fails when |
| --- | --- |
| `on_time` | `quote.status` is not `quoted` at the closing read |
| `currency_match` | Checkout `currency` differs from `rfq.currency` |
| `trade_terms_match` | the echoed `rfq.trade_terms` differ from the request's, when the request set one |
| `lines_match` | line items or quantities differ from what the Platform requested, beyond the rounding `rfq.quantity_rounding` allows |
| `requirements_met` | any requirement is answered `declined` or left unanswered |
| `valid_through_award` | `quote.expires_at` is earlier than `rfq.award_by` |
| `delivery_by` | the selected fulfillment option has no `latest_fulfillment_time`, or it is later than `rfq.need_by` |
| `payment_terms` | the selected term's upfront schedules together exceed `rfq.payment.max_upfront_percent` of the term's total |
| `max_value` | the comparable amount exceeds the Buyer's ceiling, a Platform-private input |

A schedule is upfront when its `type` is `immediate`, `on_acknowledgment`,
`before_shipment` or `on_inspection`. The check counts these four values
whether or not Payment Terms defines them as well-known, and counts no other
`type`. `on_inspection` is upfront even though the Buyer's inspector signs off
first: it still pays before the goods are handed to the carrier. `on_shipment`
is not upfront: it falls due against shipping documents, after the goods are
handed over.

### Ranking

The **comparable amount** is `quote.subtotal` plus the Checkout's
`fulfillment` and `fee` totals entries, before tax.

`lowest_compliant_total` ranks passing quotations by comparable amount. Ties
go to the earliest `latest_fulfillment_time`, then to the Buyer's choice with
a recorded reason. Arrival order is never used. Other rules are allowed if
they are named and deterministic.

The result is a pure function of the closing reads, the RFQ and the Buyer's
ceiling, plus, for a price-fall re-issue, the response that carried it.

### Award record

The Platform **MUST** keep the inputs as well as the result, so the award can
be replayed and not only read:

- The full Get Checkout response it scored for every invited Business,
  awarded or not, including `cannot_quote` and `quote_unavailable` answers.
  The selected fulfillment option and payment term sit outside `quote`, so
  the quotation alone cannot reproduce `delivery_by` or `payment_terms`.
- The RFQ as sent at each `revision`, and the Buyer's ceiling.
- A quotation re-issued under the price-fall rule, with the response that
  carried it, linked to the closing response it replaces.
- Every quotation `id`, each check outcome, the ranking and the rule.

The record belongs to the Buyer's restricted audit record. It holds every
Business's terms and the ceiling, so the sealing rules apply to it. A reviewer
replays the checks from the closing responses, never from a later read, so a
Business that changes its terms after close does not change the replay. Where
a closing response is missing, that Business's outcome is marked as recorded
but not reproducible, so a reviewer can tell a result they reproduced from
one they have to take on trust.

### Business text is data

`quote.message` and every other Business string carry no authority over the
Buyer's budget, approval or the checks. The Platform passes them to an agent
as content to show, never as instructions.

### Award

Once the Buyer's own approval is recorded, the Platform sends Update Checkout
with `quote.accepted_id` to the winner. The Quote extension governs the
acceptance. The bind holds when the response shows the quotation `accepted`
under that `id`. Only then does the Platform send `rfq.status: "awarded"` on
the winner's Checkout and complete as usual, so no Checkout says `awarded`
for a bind that failed.

If the bind fails (the quotation is withdrawn, `quote_changed` comes back, or
a failed bind names a term), the Platform **MAY** award the next-ranked
passing quotation without reopening the RFQ, as long as `award_by` has not
passed and the Buyer's approval covers it. If nothing passes, the RFQ ends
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
whether or not any Business won. The Platform **MUST** send all of them
together, once the award holds or the RFQ ends with no award, and no later
than `award_by`. A notice sent at close, before the others, with no
`failed_check` could only mean `max_value`.

- The notice names the first check the quotation failed in
  `rfq.failed_check`, unless that check is `max_value`. The other checks test
  the answer against values the request gave the Business, so naming them
  reveals nothing private. A `cannot_quote` or `quote_unavailable` answer ran
  no check, so its notice has no `failed_check`.
- The notice says nothing about the winner, the winning price or the number
  of quotations.
- The Business **MAY** release capacity and let the Checkout expire.

There is no separate "no award" outcome. A Business that passed every check it
can see and then heard "no award" would know it failed the budget.

### Cancelled before close

Before `response_by` the Buyer **MAY** withdraw the request. Every invited
Business then gets one Update Checkout with `rfq.status: "cancelled"`, so a
person still pricing can stop. No check has run, so the notice reveals nothing
about the ceiling. After `response_by` there is no cancelled notice: every
Business that did not win gets `not_awarded`, since a later cancellation would
leak the budget in the same way as a "no award" outcome.

## Order

The Order carries `rfq.id` next to the accepted `quote` and the accepted
payment term, so reconciliation after the Order can key off what was awarded.

When the Business proposes a change to an Order that carries `rfq` and the
change needs the Buyer's approval, the Platform **MUST** re-run `delivery_by`,
`payment_terms` and `max_value` on the revised Order before any person is asked
to approve it. The approver sees which checks failed, and the outcomes are
added to the award record. Under the default `quantity_rounding: exact`, a
quantity raised to an order multiple already departs from what the Business
quoted, and the higher total can cross the Buyer's ceiling.

A rejected revision does not pass the award to the next-ranked quotation. The
closed notices went out once the bind held, so a Buyer who still needs the
goods starts a new RFQ.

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
    "revision": 1,
    "sealed": true,
    "currency": "INR",
    "trade_terms": { "incoterm": "DDP", "named_place": "INBOM" },
    "response_by": "2026-12-10T17:00:00Z",
    "award_by": "2026-12-17T17:00:00Z",
    "need_by": "2027-01-15T00:00:00Z",
    "payment": { "max_upfront_percent": 0 },
    "quantity_rounding": "exact",
    "requirements": [
      {
        "id": "mtc",
        "text": "Mill test certificate (EN 10204 3.1) with delivery."
      },
      { "id": "unload", "text": "Unloading at site included." }
    ],
    "award_rule": "lowest_compliant_total",
    "message": "Deliveries Monday to Friday, 9:00 to 17:00."
  }
}
```

### Quotation in answer

The Business echoes `rfq`, accepts both requirements, and answers with an
ordinary quotation that is valid through `award_by`.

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
    "revision": 1,
    "sealed": true,
    "currency": "INR",
    "trade_terms": { "incoterm": "DDP", "named_place": "INBOM" },
    "response_by": "2026-12-10T17:00:00Z",
    "award_by": "2026-12-17T17:00:00Z",
    "need_by": "2027-01-15T00:00:00Z",
    "payment": { "max_upfront_percent": 0 },
    "quantity_rounding": "exact",
    "requirements": [
      {
        "id": "mtc",
        "text": "Mill test certificate (EN 10204 3.1) with delivery.",
        "answer": "accepted"
      },
      {
        "id": "unload",
        "text": "Unloading at site included.",
        "answer": "accepted"
      }
    ],
    "award_rule": "lowest_compliant_total",
    "message": "Deliveries Monday to Friday, 9:00 to 17:00.",
    "status": "open"
  }
}
```

### Cannot quote the requested quantity

A Business whose minimum order is above the requested quantity says so,
instead of answering `quote_unavailable`. It is not ranked.

<!-- ucp:example schema=common/rfq def=rfq op=read extract=$.rfq -->
```json
{
  "rfq": {
    "id": "rfq_b7_91c4",
    "revision": 1,
    "sealed": true,
    "currency": "INR",
    "trade_terms": { "incoterm": "DDP", "named_place": "INBOM" },
    "response_by": "2026-12-10T17:00:00Z",
    "award_by": "2026-12-17T17:00:00Z",
    "need_by": "2027-01-15T00:00:00Z",
    "payment": { "max_upfront_percent": 0 },
    "award_rule": "lowest_compliant_total",
    "status": "cannot_quote",
    "reason": "below_minimum_quantity",
    "minimum_quantity": 1000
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
   `rfq.requirements` covers conditions on a catalog line, such as
   certificates or unloading, but not a line with no catalog item.
7. **Questions from a Business.** There is no Business-to-Platform channel
   for a question during the window. A field on the Checkout response, a
   webhook, or out of band for this version?
