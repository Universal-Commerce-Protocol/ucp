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

# B2B Reconciliation Extension

!!! note "Draft - Work in Progress"
    This extension is a **Working Draft** for proposal
    [#1153](https://github.com/Universal-Commerce-Protocol/ucp/issues/1153),
    submitted as Phase 3 input to the B2B Procurement charter
    ([#947](https://github.com/Universal-Commerce-Protocol/ucp/issues/947)).
    Field names, placement and namespace are open for Technical Council
    review and may change.

- **Capability Name:** `dev.ucp.shopping.b2b_reconciliation`

## Overview

After a business-to-business Order is placed, the Buyer receives goods, the
Business invoices, and the two have to agree on what is owed before anyone
pays. Today each Platform decides this its own way: what counts as received,
what the Business may bill against it, and what happens when they disagree.
When agents act for either side, there is a further risk that the agent
becomes the one deciding whether an invoice is payable.

This extension adds one object, `reconciliation`, to the Order:

- `receipts[]`: what the Buyer accepted and rejected, per line, per delivery.
- `invoices[]`: what the Business bills, either Order lines or one schedule of
  the accepted [payment term](../../payment/extensions/terms.md).
- `invoices[].match`: the result of fixed, ordered checks of each invoice
  against the Order and its receipts, with a stated tolerance.
- `invoices[].hold`: when the match fails, what failed and what happens next.

A Business that does not advertise this extension behaves exactly as it does
today.

**Dependencies:**

- Order Capability, which this extension extends.
- [Payment Terms](../../payment/extensions/terms.md), optional. Needed only
  for invoices that bill a payment schedule.

### Relationship to other work

- **Order.** Receipts and invoices are records on the Order, not a new
  resource. They reference `line_items[].id`, `fulfillment.events[].id` and
  `payment.accepted_term.schedules[].id`, and reuse the Order `currency`.
- **Payment Terms.** The accepted term stays unchanged, as Terms requires.
  This extension states how much of a schedule can be billed once goods are
  received (see [Expected amount](#expected-amount)).
- **Failed bind ([#845](https://github.com/Universal-Commerce-Protocol/ucp/issues/845)).**
  The hold carries the same two parts agreed there for a failed bind: what
  failed, and what happens next. While it is active, payment is refused.
- **Moving money.** Out of scope. This extension stops at `payable`;
  instruments and pay-by-invoice belong to the Payment Terms work and
  [#957](https://github.com/Universal-Commerce-Protocol/ucp/issues/957).

## Discovery

Businesses advertise the extension in their profile:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.b2b_reconciliation": [
        {
          "version": "{{ ucp_version }}",
          "extends": ["dev.ucp.shopping.order"],
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/extensions/b2b-reconciliation",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/b2b_reconciliation.json"
        }
      ]
    }
  }
}
```

## Schema

### Reconciliation

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/reconciliation', 'shopping/extensions/b2b-reconciliation') }}

### Tolerance

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/tolerance', 'shopping/extensions/b2b-reconciliation') }}

### Goods Receipt

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/receipt', 'shopping/extensions/b2b-reconciliation') }}

### Receipt Line

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/receipt_line', 'shopping/extensions/b2b-reconciliation') }}

### Invoice

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/invoice', 'shopping/extensions/b2b-reconciliation') }}

### Invoice Line

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/invoice_line', 'shopping/extensions/b2b-reconciliation') }}

### Match Result

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/match_result', 'shopping/extensions/b2b-reconciliation') }}

### Invoice Hold

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/hold', 'shopping/extensions/b2b-reconciliation') }}

### Hold Resolution

{{ extension_schema_fields('b2b_reconciliation.json#/$defs/resolution', 'shopping/extensions/b2b-reconciliation') }}

## Receipts

A receipt records one delivery from the Buyer's side. The Buyer authors it.

- A Business **MUST NOT** create, change or remove a receipt. It reports
  receipts exactly as the Buyer recorded them.
- Accepted and rejected quantities add up across receipts. For each line, the
  sum of `accepted` and `rejected` over all receipts **MUST NOT** exceed the
  line's `quantity.fulfilled`.
- A line's **accepted quantity** is the sum of its `accepted` values. The
  Order's **accepted value** is the sum, over lines, of accepted quantity times
  the line's `item.price`, plus the line's settlement when it counts.
- A line's **settlement** is the `total` of each `completed` Order adjustment
  that settles only that line's price by measurement: one `line_items[]` entry
  for the line, with `quantity: 0` and a `measure` (catch weight, as in the
  Order capability). It counts only once the line's accepted quantity equals
  its `quantity.total`. Otherwise it is left out, and a Business that bills it
  gets a hold.
- Goods are **received in full** when, for every line with
  `quantity.total` above 0, accepted plus rejected equals `quantity.total`.

## Matching

The Business runs the match when it adds an invoice and again whenever the
Order's receipts change. The match uses only records on the Order: line items,
receipts, earlier invoices, the accepted payment term and the tolerance.

- The match **MUST** be computed by running the checks below. It **MUST NOT**
  be decided by an agent's judgment, on either side.
- A Platform **SHOULD** recompute the match from the same records. If its
  result differs from the Business's, the Platform **MUST** treat the invoice
  as held.

### Checks

Checks run in this order. The first failure is reported in
`match.failed_check`, and later checks do not run.

| Check | Fails when |
| --- | --- |
| `bill_target_exists` | `schedule_id` names no schedule of the accepted term, or a `line_items[].id` names no Order line |
| `trigger_occurred` | the billed goods or milestone are not yet due: a line invoice bills a line with no accepted quantity, or a schedule invoice comes before its trigger is on the Order (see [Schedule triggers](#schedule-triggers)) |
| `currency_match` | `currency` differs from the Order `currency` |
| `invoice_id_unique` | this Order already carries a non-void invoice with the same `id`. One invoice number MAY cover several Orders of the same Buyer, each Order carrying its share |
| `already_billed` | the schedule is already billed by an invoice that is not `void`. For an `on_shipment` schedule, only when earlier non-void invoices already add up to the schedule's `amount` |
| `quantity_match` | on any line, quantity billed by this and earlier non-void invoices exceeds accepted quantity by more than `tolerance.quantity` |
| `amount_match` | `amount` differs from the expected amount by more than `tolerance.amount` |

### Schedule triggers

A schedule invoice is due once the Order carries the record that opens its
trigger. Each record comes from the party that owns the event, and a record in
the other party's name opens nothing.

| Schedule `type` | Due once the Order carries | Recorded by |
| --- | --- | --- |
| `immediate` | nothing more: due from placement | |
| `on_acknowledgment` | the Business's acknowledgment of the Order | Business |
| `before_shipment` | a readiness record covering the billed lines | Business |
| `on_inspection` | an inspection record with `result: "passed"` covering the billed lines | Buyer |
| `on_shipment` | at least one `fulfillment.events[]` entry with `type: "shipped"` | Business |
| `on_goods_received` | receipts that accept the full ordered quantity of every line | Buyer |

- A failed inspection opens nothing. An inspection after rework is a new
  record with its own `id`.
- The acknowledgment, readiness and inspection records are proposed in
  [#1184](https://github.com/Universal-Commerce-Protocol/ucp/issues/1184).
  This extension only reads them.
- `immediate` is well-known in Payment Terms, and `on_shipment` is its example
  value. The other four are proposed as well-known values.
- For any other schedule `type`, `trigger_occurred` passes, because the Order
  has no record to check it against.

### Expected amount

All rounding is half to even, in minor units.

- **Line invoice.** For each line, the billed quantity in whole units times
  `item.price`, plus the line's settlement if no earlier non-void invoice
  already included it, summed over the invoice's lines. One cut at a nominal
  14 lb and $16.49/lb (`item.price` 23086) settled at 13.57 lb (adjustment
  `-709`) expects 22377.
- **Schedule invoice, before goods are received in full.** The schedule's
  `amount`, as accepted.
- **`on_shipment` schedule, before goods are received in full.** The
  schedule's `amount` times shipped value divided by ordered value, less the
  earlier non-void invoices on that schedule. Shipped value is the sum, over
  `shipped` events, of each line's `quantity` times `item.price`. The invoice
  that bills the last shipment takes the remainder, so the invoices add up
  exactly to the schedule's `amount`.
- **Schedule invoice, after goods are received in full.** The schedule's
  `amount` times accepted value divided by ordered value, where ordered value
  is the sum of `quantity.total` times `item.price`. The last schedule takes
  the remainder, so the schedules add up exactly to the scaled total.

### Tolerance

`reconciliation.tolerance` is agreed between Buyer and Business and applies to
every invoice on the Order. Both values default to 0. The Business **MUST**
report the tolerance it applied in each `match.tolerance`.

## Holds

An invoice whose match fails is `held`. A Business **MAY** also hold a matched
invoice for review, with `failed.check: "review"`.

- A held invoice is never payable. A Business **MUST** refuse payment against
  it, and a Platform **MUST NOT** start payment for it, whatever an agent
  decides.
- `hold.failed` says what failed. `hold.next_action` says what happens next,
  so an agent waits, or asks for a corrected invoice, instead of retrying.
- A hold ends only through a `resolution` that both Buyer and Business
  confirmed. An agent on either side **MAY** propose a resolution to its
  principal. It **MUST NOT** release a hold or mark a held invoice payable on
  its own.
- After an `upheld` resolution the invoice is `void`. The Business may issue
  a new invoice under a new `id`.

## Examples

### Partial deliveries and a matched invoice

Two deliveries of 300 and 200 sheets. The Buyer accepts 300, then 180 of the
second, rejecting 20 as short. The invoice bills the 480 accepted sheets and
matches.

<!-- ucp:example schema=shopping/b2b_reconciliation def=dev.ucp.shopping.order op=read direction=response -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}],
      "dev.ucp.shopping.b2b_reconciliation": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "ord_8f1",
  "checkout_id": "chk_8f1",
  "permalink_url": "https://supplier.example.com/orders/8f1",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_sheet",
      "item": { "id": "sheet_ss304_2mm", "title": "SS304 sheet, 2 mm", "price": 2200 },
      "quantity": { "original": 500, "total": 500, "fulfilled": 500 },
      "totals": [
        { "type": "subtotal", "amount": 1100000 },
        { "type": "total", "amount": 1100000 }
      ],
      "status": "fulfilled"
    }
  ],
  "fulfillment": { "expectations": [] },
  "totals": [
    { "type": "subtotal", "amount": 1100000 },
    { "type": "total", "amount": 1100000 }
  ],
  "reconciliation": {
    "tolerance": { "amount": 0, "quantity": 0 },
    "receipts": [
      {
        "id": "rcpt_01",
        "received_at": "2026-11-18T09:00:00Z",
        "line_items": [{ "id": "li_sheet", "accepted": 300, "rejected": 0 }]
      },
      {
        "id": "rcpt_02",
        "received_at": "2026-11-20T10:00:00Z",
        "line_items": [
          { "id": "li_sheet", "accepted": 180, "rejected": 20, "reason": "short_delivery" }
        ]
      }
    ],
    "invoices": [
      {
        "id": "INV-A-1042",
        "issued_at": "2026-11-21T08:00:00Z",
        "currency": "USD",
        "amount": 1056000,
        "line_items": [{ "id": "li_sheet", "quantity": 480, "amount": 1056000 }],
        "status": "payable",
        "match": {
          "result": "matched",
          "expected_amount": 1056000,
          "tolerance": { "amount": 0, "quantity": 0 },
          "matched_at": "2026-11-21T08:00:05Z"
        }
      }
    ]
  }
}
```

### Full-value invoice after a short delivery

Same Order, paid under a single accepted schedule due 30 days after receipt.
The Business bills the full schedule amount. Goods are received in full, so the
expected amount is scaled to the accepted value: 1,100,000 times 1,056,000
divided by 1,100,000 is 1,056,000. The invoice is held on `amount_match`.

<!-- ucp:example schema=shopping/b2b_reconciliation def=invoice -->
```json
{
  "id": "INV-A-1043",
  "issued_at": "2026-11-21T08:00:00Z",
  "currency": "USD",
  "amount": 1100000,
  "schedule_id": "sch_net30",
  "status": "held",
  "match": {
    "result": "failed",
    "failed_check": "amount_match",
    "expected_amount": 1056000,
    "tolerance": { "amount": 0, "quantity": 0 },
    "matched_at": "2026-11-21T08:00:05Z"
  },
  "hold": {
    "failed": { "check": "amount_match", "expected": 1056000, "actual": 1100000 },
    "next_action": "await_corrected_invoice",
    "description": {
      "plain": "Invoice bills the full schedule; 480 of 500 sheets were accepted. Expected $10,560.00."
    }
  }
}
```

### Invoice before the Buyer's inspection

A schedule pays 30% once the Buyer's inspector passes the goods before
shipment. The Business invoices it after its own readiness record, but before
any inspection record with `result: "passed"`. The invoice is held on
`trigger_occurred`.

<!-- ucp:example schema=shopping/b2b_reconciliation def=invoice -->
```json
{
  "id": "INV-A-1050",
  "issued_at": "2026-12-10T08:00:00Z",
  "currency": "USD",
  "amount": 330000,
  "schedule_id": "sch_psi",
  "status": "held",
  "match": {
    "result": "failed",
    "failed_check": "trigger_occurred",
    "expected_amount": 330000,
    "tolerance": { "amount": 0, "quantity": 0 },
    "matched_at": "2026-12-10T08:00:04Z"
  },
  "hold": {
    "failed": { "check": "trigger_occurred" },
    "next_action": "await_trigger",
    "description": {
      "plain": "This milestone pays after the buyer's inspection passes. No passed inspection is recorded yet."
    }
  }
}
```

### Hold resolved by both parties

The Business agrees the corrected amount and the Buyer confirms. The invoice
becomes payable at the adjusted amount.

<!-- ucp:example schema=shopping/b2b_reconciliation def=hold -->
```json
{
  "failed": { "check": "amount_match", "expected": 1056000, "actual": 1100000 },
  "next_action": "await_corrected_invoice",
  "resolution": {
    "outcome": "adjusted",
    "adjusted_amount": 1056000,
    "resolved_at": "2026-11-22T14:30:00Z",
    "confirmed_by": ["business", "buyer"]
  }
}
```

## Open questions for the Technical Council

1. **Namespace.** `dev.ucp.shopping`, or a namespace owned by the B2B
   Procurement Technical Council?
2. **Receipt write path.** Order has no write operations. Should the Buyer
   submit receipts through a new Order operation, a Platform-to-Business
   webhook, or a separate capability? Whichever path is chosen, the receipt
   `id` is the idempotency key: a retry with the same `id` and the same
   content changes nothing and returns the current Order, and the same `id`
   with different content is rejected, never written over what the Buyer
   recorded.
3. **Schedule triggers.** Should `on_acknowledgment`, `before_shipment`,
   `on_inspection` and `on_goods_received` become well-known Payment Terms
   `type` values, so `trigger_occurred` can be checked for every schedule? N
   days after another schedule (`after` with `due_days` in #1153) is still
   open.
4. **Tax and fees.** This draft matches amounts before tax and fees. Is that
   enough for Phase 3, or should the match cover tax lines too?
5. **Tolerance ownership.** Fixed per Order as here, or carried per Buyer
   account (for example from
   [#1047](https://github.com/Universal-Commerce-Protocol/ucp/issues/1047))?
6. **Returns.** Should a return after a payable invoice reopen the match, or
   stay in `adjustments[]`?
