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

# Split Payments Extension

* **Capability Name:** `dev.ucp.common.payment.split_payments`

> **Note on examples:** Instrument `type` strings used in this spec
> (`card`, `gift_card`, `store_credit`, `loyalty`) are illustrative.
> Only `card` and `benefit_card` have normative instrument schemas in the
> base spec (`card_payment_instrument.json`,
> `benefit_card_payment_instrument.json`); the others are handler-defined.
> Credential shapes shown in examples are similarly illustrative —
> real handlers MUST publish their credential schemas. Each usage
> example below assumes a business `allowed_combinations` config that
> admits the instrument set shown; the "Example Configuration" block
> later in this doc is one such config, not the only one.

## Overview

The Split Payments extension lets buyers pay with more than one payment
instrument in a single checkout. Businesses declare the instrument
combinations they support in `allowed_combinations`.

Each instrument is submitted in one of two modes:

* **Specified-amount** (`amount` present): the platform requests a
  specific contribution.
* **Open-amount** (`amount` omitted): the business determines the
  instrument's contribution at processing time (e.g., by querying a
  gift card's available balance).

On the response, the business reports the actual amount authorized or
charged for each successfully-processed instrument in the same `amount`
field. Response `amount` is informational only; see "Response: Actual
Charges" below.

All `amount` values are expressed in `checkout.currency` minor units
(ISO 4217). Handlers using foreign-currency-denominated instruments
(e.g., a CAD gift card in a USD checkout) or non-currency instruments
like loyalty points MUST convert each instrument's contribution to the
checkout currency.

Instruments are submitted in **allocation priority order** — the first
instrument gets first claim on the [first charge](#later-charges), the second gets next
claim, and so on. The business MAY process payment authorizations in
any order for operational reasons (e.g., gift cards before open-loop
cards to minimize reversal costs); array order governs amount
allocation, not processing sequence.

## Schema

### Payment Instrument (Split Payments)

When this capability is active, each payment instrument in
`checkout.payment.instruments` gains an optional `amount` field.

{{ extension_schema_fields('payment_split_payments.json#/$defs/payment_instrument', 'payment/extensions/split-payments', direction='request') }}

## Configuration

Businesses declare split payments configuration in their profile.

### Business Profile

{{ schema_fields('types/business_split_payments_config', 'payment/extensions/split-payments') }}

#### `allowed_combinations`

An array of valid instrument combinations. Each combination is an array of
**instrument groups** -- constraints that together define one valid way to
split a payment.

A set of instruments is valid if it matches **any** combination in the array.

#### Instrument Group

Each group within a combination defines a "slot" that accepts certain
instrument types:

{{ schema_fields('types/instrument_group', 'payment/extensions/split-payments') }}

**Matching algorithm:** a submission matches a combination if there exists
an assignment of each submitted instrument to exactly one group such that

* the instrument's `type` is in the assigned group's `types`, and
* every group's instrument count falls within its `min` and `max`
  (inclusive).

The business MAY use any algorithm to find such an assignment;
if any valid assignment exists, the combination matches.

#### Schedule type

A group MAY carry `schedule_type`, in the vocabulary of a [payment
schedule](terms.md#timing-class)'s `type`. An instrument assigned to such a
group MUST NOT be charged against a schedule of any other type, and a
business MUST reject a submission whose allocation would do so. `immediate` is
the only value with defined meaning: an instrument assigned to an `immediate`
group can be charged at completion only. A group without `schedule_type`
carries no such restriction.

This is how a business offers an instrument it can charge only at completion
— a gift card without a balance hold, a voucher — on a checkout where part of
the payment is due later. The platform MAY state an `amount` on it, within
what is due at completion. Submitted without one, it contributes up to what
remains due at completion, and is never charged after completion; the rest
of the payment falls to the other instruments.

A type MAY be listed both in an `immediate` group and in a group without
`schedule_type`, in one combination or across several. Where the
combinations a submission could match list a type both ways, an instrument
of that type submitted without an `amount` MUST be assigned to a group
without `schedule_type`.

#### Example Configuration

A business that supports (a) a card with up to 2 redeemables, (b) up to 5
gift cards alone, and (c) two credit cards:

<!-- ucp:example schema=profile def=business_schema extract=$.capabilities target=$.ucp.capabilities -->
```json
{
  "capabilities": {
    "dev.ucp.common.payment.split_payments": [
      {
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/payment/extensions/split-payments",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/payment_split_payments.json",
        "extends": [
          "dev.ucp.shopping.checkout"
        ],
        "config": {
          "allowed_combinations": [
            [
              { "types": ["card"], "min": 1, "max": 1 },
              { "types": ["gift_card", "store_credit"], "max": 2 }
            ],
            [
              { "types": ["gift_card"], "min": 1, "max": 5 }
            ],
            [
              { "types": ["card"], "min": 2, "max": 2 }
            ]
          ]
        }
      }
    ]
  }
}
```

Reading each combination:

1. **Card + redeemables**: Exactly 1 card (required), plus up to 2 instruments
   that are either gift cards or store credit (optional). Valid payments: card
   alone, card + gift card, card + store credit, card + 2 gift cards, etc.
2. **Gift cards only**: 1 to 5 gift cards with no other instrument types.
3. **Two cards**: Exactly 2 credit/debit cards.

#### Per-checkout combinations

The combinations a business accepts can depend on the checkout: a selected
[payment term](terms.md) that defers part of the payment changes which
instruments the business accepts, and an extension may require an instrument
the business can charge after completion.
As a payment handler's response configuration is resolved for the checkout, a
business MAY return the split payments capability in a checkout response's
`ucp.capabilities` with a `config` whose `allowed_combinations` are resolved
for that checkout. When present, they are authoritative for that checkout in
place of the profile's, and admit only combinations the profile's also admits:
the profile remains the upper bound, and a checkout can only narrow it. The
platform MUST re-read them on every response.

A deposit-and-balance stay, for example, resolves to "up to two gift cards
toward today's deposit, and exactly one card":

<!-- ucp:example schema=shopping/checkout extract=$.ucp target=$.ucp -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "status": "success",
    "capabilities": {
      "dev.ucp.shopping.checkout": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.payment.split_payments": [
        {
          "version": "{{ ucp_version }}",
          "config": {
            "allowed_combinations": [
              [
                { "types": ["gift_card"], "max": 2, "schedule_type": "immediate" },
                { "types": ["card"], "min": 1, "max": 1 }
              ]
            ]
          }
        }
      ]
    },
    "payment_handlers": { ... }
  }
}
```

## Using Split Payments

### Instrument Processing Model

1. The platform submits instruments in the `payment.instruments` array
   in allocation priority order.
2. The business MUST derive a contribution for each instrument, in
   array order:
   * **Specified-amount**: the business MUST authorize for the stated
     `amount`, toward the first charge (see [Later charges](#later-charges)).
   * **Open-amount**: the business determines the
     contribution — typically the instrument's full available balance,
     up to the remaining first charge after all prior contributions.
     A zero available balance is a valid $0 contribution, not a failure.
3. Where an extension defines charges after the first, the business
   funds them as [Later charges](#later-charges) defines.

### Later charges

The **first charge** is what the checkout collects first: the checkout
total, or, where a [payment term](terms.md) is selected, everything due at
completion — the term's `immediate` schedules together. Where a term has no
`immediate` schedule, the first charge is its first schedule. An extension
can define charges that come after it — a payment term's remaining schedules,
or recurring orders that follow a purchase. The rules below apply only where
such a later charge exists; otherwise nothing here applies.

* A stated `amount` applies to the **first charge only**, and the sum of
  stated amounts MUST NOT exceed it. A stated amount never reaches a later
  charge. On a checkout whose total is 0 — a free trial period before a
  subscription's first recurring order — the first charge is 0, so no
  stated amount above 0 is valid: the recurring orders are later charges and
  are paid as the next rule states.
* Later charges are paid by the instruments submitted **without** an
  `amount` and not assigned to an [`immediate` group](#schedule-type), in
  array order, allocated as the first charge is: each takes up to what
  remains of the charge. A submission with no such instrument, where a later
  charge exists, MUST be rejected with `payment_failed` and `path` set to
  `$.payment.instruments`.

### Restricted Instruments

An instrument is **restricted** when its `program` appears in
`payment.eligible_amounts` (see
[Restricted Tender Programs](../tender-programs.md)). A restricted instrument
MUST NOT contribute more than its program's eligible amount, less any
contribution already allocated to earlier instruments of the same program.

* **Open-amount:** the business MUST cap the contribution at the lesser of the
  instrument's available balance and that remaining eligible amount.
* **Specified-amount:** an `amount` above that remaining eligible amount MUST
  fail with `payment_failed`, with `path` pointing at the instrument.

Unrestricted instruments are unaffected, so existing combinations behave as
before. A business that accepts EBT declares it in `allowed_combinations` as
usual, for example up to two EBT instruments (SNAP and cash) followed by an
optional card. EBT cannot be charged after completion, so the EBT group is an
[`immediate` group](#schedule-type) and any later charge falls to the card:

<!-- ucp:example schema=profile def=business_schema extract=$.capabilities target=$.ucp.capabilities -->
```json
{
  "capabilities": {
    "dev.ucp.common.payment.split_payments": [
      {
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/payment/extensions/split-payments",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/payment_split_payments.json",
        "extends": [
          "dev.ucp.shopping.checkout"
        ],
        "config": {
          "allowed_combinations": [
            [
              { "types": ["benefit_card"], "min": 1, "max": 2, "schedule_type": "immediate" },
              { "types": ["card"], "max": 1 }
            ]
          ]
        }
      }
    ]
  }
}
```

### Error Handling

A split payment either completes fully or has no financial effect. If
the business cannot process an instrument with a specified amount, or
cannot achieve the final total, the business MUST return
`payment_failed` in `messages[]` and MUST void or reverse any
authorizations it made. Reversal MAY retry transiently (e.g., to work
around acquirer rate limits or a failing void call), but the buyer
MUST NOT remain charged for an incomplete split.

At the protocol layer, each request is processed independently —
split-payments state does not persist between requests. The business
MUST process each request as a fresh, full submission, without
reference to prior requests or responses.

> [!NOTE]
> Each split payments submission is processed as a complete,
> self-contained request: a modified instrument set is a new submission,
> requiring a fresh [idempotency key](../../signatures.md#replay-protection).
> Split-payments state — including authorizations — does not persist
> between submissions; the unwind-on-failure requirement above
> enforces this.

**Per-instrument reporting:** when a split is incomplete or has failed,
the business MUST emit a `payment_failed` error for each failed
instrument, with `path` pointing at the instrument. Businesses MAY also
emit `info` messages for succeeded instruments to convey positive
context (e.g., "Gift card authorized for $10.00") that the platform can
surface to the buyer:

<!-- ucp:example schema=shopping/checkout extract=$.messages target=$.messages -->
```json
{
  "messages": [
    {
      "type": "info",
      "path": "$.payment.instruments[0]",
      "content": "Gift card authorized for $10.00."
    },
    {
      "type": "error",
      "code": "payment_failed",
      "path": "$.payment.instruments[1]",
      "severity": "recoverable",
      "content": "Card declined — insufficient funds."
    }
  ]
}
```

Severity is `recoverable` because the platform's API supports collecting
a replacement instrument and re-submitting. This contrasts with
`requires_buyer_input`, which is reserved for cases where the API cannot
programmatically collect what the merchant needs.

Error conditions:

* If any instrument cannot be processed (invalid credentials, fraud flag,
  hard decline, expired, insufficient funds), the business MUST return an error. For
  open-amount instruments, a zero available balance is not a failure.
* If the first charge cannot be reached after applying all submitted
  instruments, the business MUST return an error.
* If the sum of all specified `amount` values exceeds the
  [first charge](#later-charges), the business MUST return an error.
* If a later charge exists and no submitted instrument can pay it (see
  [Later charges](#later-charges)), the business MUST return an error.
* If the submitted instruments did not match any valid `allowed_combinations`
  — those resolved for the checkout where the business returns them, the
  profile's otherwise — the business MUST return an error.
* If a restricted instrument's specified `amount` exceeds its program's
  remaining eligible amount, the business MUST return an error.

### Response: Actual Charges

On the checkout response, the business MUST set `amount` on every
instrument that was authorized or charged, reflecting the actual
contribution to the [first charge](#later-charges). For open-amount
instruments (submitted without `amount`),
the business MUST derive and report the actual contribution. The
business MUST omit `amount` on all other instruments (e.g., a
provisional authorization that was voided when a later instrument
failed, or an instrument the business never attempted).

Response `amount` is informational. It conveys what the business
processed for buyer-facing UX and audit (e.g., "$10.00 charged to your
gift card"). The platform MUST NOT treat prior response `amount` values
as preserved state on subsequent requests, and the business MUST NOT
rely on the platform echoing them. Each request is fresh intent — the
platform sets `amount` to specify a contribution or omits it for
open-amount, independent of any prior response.

Instruments in the response identify what was processed by `id`,
`handler_id`, and `type`. Credentials flow from platform to business only, and
businesses do not echo them in responses; see
[Credential Flow & PCI Scope](../../overview/index.md#credential-flow-pci-scope).

## Examples

### Gift Card + Credit Card

> "Pay with my gift card first, credit card for the rest."

**Inbound (buyer's selection):**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "example_handler_1",
        "type": "gift_card",
        "credential": { "type": "gift_card", "token": "gc_abc123" }
      },
      {
        "id": "pi_card_1",
        "handler_id": "example_handler_1",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" }
      }
    ]
  }
}
```

Neither instrument includes `amount` — the business determines both.

**Outbound (completed checkout, $50 order):**

<!-- ucp:example schema=shopping/checkout extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "example_handler_1",
        "type": "gift_card",
        "amount": 1000
      },
      {
        "id": "pi_card_1",
        "handler_id": "example_handler_1",
        "type": "card",
        "amount": 4000
      }
    ]
  }
}
```

The business queried the gift card's balance ($10), charged it in full,
and charged the credit card for the remaining $40.

### Loyalty Points + Credit Card

> "Use 500 of my 2000 loyalty points ($5 equivalent), credit card for the rest."

**Inbound (buyer's selection):**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_lp_1",
        "handler_id": "example_handler_1",
        "type": "loyalty",
        "credential": { "type": "loyalty", "token": "lp_abc123" },
        "amount": 500
      },
      {
        "id": "pi_card_1",
        "handler_id": "example_handler_1",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" }
      }
    ]
  }
}
```

The platform specifies `amount: 500` on the loyalty instrument (the
customer chose to redeem exactly 500 points). The credit card covers
the rest.

**Outbound (completed checkout, $50 order):**

<!-- ucp:example schema=shopping/checkout extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_lp_1",
        "handler_id": "example_handler_1",
        "type": "loyalty",
        "amount": 500
      },
      {
        "id": "pi_card_1",
        "handler_id": "example_handler_1",
        "type": "card",
        "amount": 4500
      }
    ]
  }
}
```

The business charged the loyalty points for $5 as requested, and the
credit card covers the remaining $45.

### Gift Card + Gift Card + Credit Card (mixed amounts)

> "Use both gift cards, credit card for the rest."

**Inbound:**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "handler_gc",
        "type": "gift_card",
        "credential": { "type": "gift_card", "token": "gc_abc123" }
      },
      {
        "id": "pi_gc_2",
        "handler_id": "handler_gc",
        "type": "gift_card",
        "credential": { "type": "gift_card", "token": "gc_def456" }
      },
      {
        "id": "pi_card_1",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" }
      }
    ]
  }
}
```

**Outbound (completed checkout, $100 order):**

<!-- ucp:example schema=shopping/checkout extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "handler_gc",
        "type": "gift_card",
        "amount": 2500
      },
      {
        "id": "pi_gc_2",
        "handler_id": "handler_gc",
        "type": "gift_card",
        "amount": 0
      },
      {
        "id": "pi_card_1",
        "handler_id": "handler_card",
        "type": "card",
        "amount": 7500
      }
    ]
  }
}
```

The first gift card had a $25 balance (charged in full). The second gift
card had a $0 balance — this is not an error, it simply contributes
nothing. The credit card covers the remaining $75.

### Deposit Now, Balance Later: Gift Card Today, Card at Check-in

> "Put my gift card toward tonight's deposit; the card pays the rest at
> check-in."

A $100 stay under a [payment term](terms.md) of $25 due at completion and
$75 due at check-in. The business resolved the combinations for this checkout
as shown under [Per-checkout combinations](#per-checkout-combinations): gift
cards in an `immediate` group, exactly one card.

**Inbound:**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "handler_gc",
        "type": "gift_card",
        "credential": { "type": "gift_card", "token": "gc_abc123" },
        "amount": 2500
      },
      {
        "id": "pi_card_1",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" }
      }
    ]
  }
}
```

**Outbound (completed checkout):**

<!-- ucp:example schema=shopping/checkout extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "handler_gc",
        "type": "gift_card",
        "credential": { "type": "gift_card", "token": "gc_abc123" },
        "amount": 2500
      },
      {
        "id": "pi_card_1",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" },
        "amount": 0
      }
    ]
  }
}
```

The gift card pays the $25 due at completion and is never charged again.
The card contributes nothing today and is charged the $75 balance at
check-in. Had the platform stated `"amount": 5000` on the gift card, the
business would have rejected the submission (see [Schedule
type](#schedule-type)). Submitted without an `amount`, the gift card would
have contributed up to its balance toward the $25, and still never been
charged at check-in.

### Deposit Now, Balance Later: Two Cards

> "Put the deposit on this card; the other card covers the balance."

A $75 order under a [payment term](terms.md) of $25 due at completion and
$50 due on October 16. Both instruments are cards the business can charge on
either date, so neither is in an `immediate` group; the combination admits
two cards.

**Inbound:**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_card_1",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" },
        "amount": 2500
      },
      {
        "id": "pi_card_2",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_mc_yyyy" }
      }
    ]
  }
}
```

**Outbound (completed checkout):**

<!-- ucp:example schema=shopping/checkout extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_card_1",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" },
        "amount": 2500
      },
      {
        "id": "pi_card_2",
        "handler_id": "handler_card",
        "type": "card",
        "credential": { "type": "card", "token": "tok_mc_yyyy" },
        "amount": 0
      }
    ]
  }
}
```

The first card's stated amount pays the $25 due at completion. The balance
is a later charge, paid by the instruments submitted without an amount: the
second card, charged $50 on October 16. Had the platform stated `"amount": 3000` on the first
card, the business would have rejected the submission: a stated amount
applies to the first charge only, and $30 exceeds the $25 due at completion.

### Deposit Now, Balance Later: One Card Kept

> "Put $20 of the deposit on this card; the other card covers the rest."

The same $75 order and payment term as above, from a business that keeps
exactly one card for what is due later and accepts one more card toward what
is due at completion. It lists `card` in both an
[`immediate` group](#schedule-type) and a group without `schedule_type`:

<!-- ucp:example schema=common/types/business_split_payments_config -->
```json
{
  "allowed_combinations": [
    [
      { "types": ["card"], "max": 1, "schedule_type": "immediate" },
      { "types": ["card"], "min": 1, "max": 1 }
    ]
  ]
}
```

* **Two cards, neither with an `amount`**: rejected. Both must be assigned to
  the group without `schedule_type`, which admits one, so the submission
  matches no combination.
* **The first card with `"amount": 2000`, the second without one**: accepted.
  The first card is assigned to the `immediate` group and pays $20 at
  completion. The second pays the remaining $5 at completion and the $50 on
  October 16.

### EBT SNAP + Credit Card (low balance)

> "Pay for the eligible groceries with my EBT card, credit card for the rest."

The checkout total is $38.12 and the business reports
`eligible_amounts: [{ "program": "us_snap", "amount": 1375 }]`. The EBT card
holds only $10.00 of SNAP benefits.

**Inbound:**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_ebt",
        "handler_id": "ebt_tpp",
        "type": "benefit_card",
        "program": "us_snap",
        "credential": { "type": "ebt_pin_token", "token": "ebt_tok_7f3a" }
      },
      {
        "id": "pi_card",
        "handler_id": "card_psp",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" }
      }
    ]
  }
}
```

**Outbound (completed checkout):**

<!-- ucp:example schema=shopping/checkout extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "eligible_amounts": [
      { "program": "us_snap", "amount": 1375 }
    ],
    "instruments": [
      {
        "id": "pi_ebt",
        "handler_id": "ebt_tpp",
        "type": "benefit_card",
        "program": "us_snap",
        "credential": { "type": "ebt_pin_token", "token": "ebt_tok_7f3a" },
        "amount": 1000
      },
      {
        "id": "pi_card",
        "handler_id": "card_psp",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_xxxx" },
        "amount": 2843
      }
    ]
  }
}
```

The EBT card contributed its full $10.00 balance, below the $13.75 cap. The
card paid the rest: $28.12, plus $0.31 of sales tax (8.25%) on the $3.75 of
food that is now paid by card, which the business recomputed. Had the balance been $20.00,
the EBT card would have contributed only $13.75.

### Partial Failure with Recovery

> "Pay with my gift card first, credit card for the rest." — but the
> credit card declines. The business voids the gift card authorization
> and signals the platform that the checkout can be retried with a
> replacement card.

**Outbound (incomplete checkout, $50 order — gift card auth was voided
per the atomic invariant):**

<!-- ucp:example skip reason="illustrative full response combining status, payment, and messages; per-subtree validation shown elsewhere" -->
```json
{
  "status": "incomplete",
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "example_handler_1",
        "type": "gift_card"
      },
      {
        "id": "pi_card_1",
        "handler_id": "example_handler_1",
        "type": "card"
      }
    ]
  },
  "messages": [
    {
      "type": "info",
      "path": "$.payment.instruments[0]",
      "content": "Gift card has $10.00 available balance."
    },
    {
      "type": "error",
      "code": "payment_failed",
      "path": "$.payment.instruments[1]",
      "severity": "recoverable",
      "content": "Card declined — insufficient funds."
    }
  ]
}
```

Both instruments omit `amount` because neither contributed funds —
the gift card was provisionally authorized and then voided when the
card declined, and the card declined outright. The `info` message
conveys the discovered gift card balance so the platform can render
accurate buyer UX; the `payment_failed` error identifies the failing
instrument with `severity: recoverable`.

**Inbound (platform re-submits with a replacement card, $50 order):**

<!-- ucp:example schema=shopping/checkout op=complete direction=request extract=$.payment target=$.payment -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "pi_gc_1",
        "handler_id": "example_handler_1",
        "type": "gift_card",
        "credential": { "type": "gift_card", "token": "gc_abc123" }
      },
      {
        "id": "pi_card_2",
        "handler_id": "example_handler_1",
        "type": "card",
        "credential": { "type": "card", "token": "tok_visa_yyyy" }
      }
    ]
  }
}
```

The platform submits a new request — the gift card is re-submitted
as open-amount and the failing card is replaced. The business processes
this as new intent.
