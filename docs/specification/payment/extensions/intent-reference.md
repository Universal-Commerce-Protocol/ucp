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

# Intent Reference Extension

* **Capability Name:** `dev.ucp.common.payment.intent_reference`

## Overview

When an agent places an order for a buyer, the buyer's side usually keeps a
record of what the agent was allowed to buy: a spending limit, an approval, a
signed instruction. If the order is later disputed, the Business needs to show
which authorization the order was placed under.

The Intent Reference extension lets the Platform attach a reference to that
record. The Business stores it on the Order, may pass it to its payment
provider, and may include it in dispute evidence. Only the reference travels.
The authorization record stays with the buyer's side until the buyer chooses to
produce it, and anyone holding the record can check that it matches the
reference.

This extension adds one property, `intent_reference`, to Checkout and to Order:

* `scheme` — a reverse-domain identifier naming the evidence format.
* `value` — the reference itself, typically a digest of the record: 1 to 512
  visible ASCII characters (`0x21` to `0x7E`), with no spaces or control
  characters.

Authorization, capture and settlement are unchanged. A Platform that does not
send `intent_reference`, and a Business that does not support this extension,
are unaffected.

## Relationship to AP2 Mandates

The [AP2 Mandates Extension](ap2-mandates.md) delivers the buyer's signed
checkout mandate to the Business at completion, and an AP2 mandate chain
already references its parent authorizations, including broader ones such as a
spending limit that covers several purchases. A Platform that presents an AP2
mandate for a purchase does not send `intent_reference` for that purchase;
anything more about the buyer's authorization goes into the mandate. An Order
therefore carries one pointer to the buyer's authorization.

The Intent Reference extension is for a Business that does not adopt AP2 and
keeps a reference it can produce later. A Platform that creates and keeps a
Checkout Mandate without presenting it to the Business may carry a digest of
that mandate as `intent_reference`, and reveal the mandate when a dispute needs
it. The scheme used for this names exactly which bytes of the mandate are
hashed, so a reference made from the right mandate always matches it.

## Schemes

`scheme` names the format of the authorization record and how `value` is
derived from it, so a verifier knows how to check one against the other. Whoever
defines an evidence format chooses its scheme identifier under a domain they
control, following [Namespace Governance](../../overview/index.md#namespace-governance).
Identifiers under `dev.ucp.*` are reserved for formats UCP itself defines; this
extension defines none.

A scheme identifier names one format. A change to that format that existing
verifiers cannot check takes a new identifier, so a reference is always read
under the format it was created with.

A Business does not need to recognize a scheme to store and forward the
reference.

## Discovery

Businesses advertise intent reference support in their profile:

<!-- ucp:example skip reason="capability declaration fragment" -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.payment.intent_reference": [
        {
          "version": "{{ ucp_version }}",
          "extends": [
            "dev.ucp.shopping.checkout",
            "dev.ucp.shopping.order"
          ],
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/payment/extensions/intent-reference",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/payment_intent_reference.json"
        }
      ]
    }
  }
}
```

## Schema

### Intent Reference

{{ extension_schema_fields('payment_intent_reference.json#/$defs/intent_reference', 'payment/extensions/intent-reference') }}

## Examples

### Setting the reference at completion

The Platform sends the reference with `complete_checkout`. It may also send it
earlier, on `create_checkout` or `update_checkout`; the value in effect when the
Checkout completes is the one that travels to the Order.

Because `update_checkout` replaces the Checkout, an update that leaves out
`intent_reference` clears it. A Platform that wants the reference kept sends it
again on each update and on `complete_checkout`.

<!-- ucp:example schema=common/payment_intent_reference def=intent_reference op=complete direction=request extract=$.intent_reference -->
```json
{
  "intent_reference": {
    "scheme": "com.example.authorization.sha256",
    "value": "9f2c4e1ab7d03586c1e2f40b5a6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f"
  }
}
```

### Reference on the Order

The Business carries the reference onto the Order unchanged:

<!-- ucp:example schema=common/payment_intent_reference def=dev.ucp.shopping.order op=read direction=response -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "{{ ucp_version }}"}],
      "dev.ucp.common.payment.intent_reference": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "order_4b8",
  "checkout_id": "checkout_2e6",
  "permalink_url": "https://shop.example.com/orders/4b8",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_toner",
      "item": {
        "id": "toner_black_xl",
        "title": "Toner cartridge, black, high yield",
        "price": 8900
      },
      "quantity": { "original": 2, "total": 2, "fulfilled": 0 },
      "totals": [
        { "type": "subtotal", "amount": 17800 },
        { "type": "total", "amount": 17800 }
      ],
      "status": "processing"
    }
  ],
  "fulfillment": { "expectations": [] },
  "totals": [
    { "type": "subtotal", "amount": 17800 },
    { "type": "total", "amount": 17800 }
  ],
  "intent_reference": {
    "scheme": "com.example.authorization.sha256",
    "value": "9f2c4e1ab7d03586c1e2f40b5a6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f"
  }
}
```

## Platform responsibilities

Platforms **MUST**:

* Set `value` as the named scheme defines, so that the authorization record can
  later be checked against it.
* Keep personal data and the contents of the authorization record out of
  `value`.
* Not send `intent_reference` for a purchase for which it presents an AP2
  mandate.

Platforms **SHOULD**:

* Send `intent_reference` no later than `complete_checkout`.
* Send it again on every `update_checkout` and on `complete_checkout` for as
  long as it should be kept.
* Use a scheme whose `value` is a digest, so the reference reveals nothing about
  the authorization record.

A scheme that needs characters outside visible ASCII encodes them, for example
as hexadecimal or base64url.

## Business responsibilities

Businesses **MUST**:

* Echo the `intent_reference` they hold, unchanged, on every Checkout response
  while it is set.
* Treat an `update_checkout` that leaves out `intent_reference` as clearing it.
* Carry the `intent_reference` in effect at completion onto the Order, and not
  change it for the life of the Order.
* Accept a reference whose scheme they do not recognize.
* Reject a request whose `intent_reference.value` is not 1 to 512 visible ASCII
  characters, as a whole, rather than accept the request without the reference.

Businesses **SHOULD**:

* Pass the reference to their payment provider as payment metadata, where the
  provider supports it.

Businesses **MAY**:

* Include the reference in dispute evidence.

## Reading a reference

`value` is opaque data. People and software that read a reference, including in
order records, payment metadata and dispute evidence, **MUST** compare or check
it and **MUST NOT** treat it as text to interpret or follow. The pattern on
`value` keeps out spaces and control characters; it cannot keep out words
written without spaces, so this rule applies to every value.

A matching value identifies the record the Order points to. Before relying on
that record, a reader **MUST** verify it under its scheme's rules, including any
signatures, since a record changed or signed by the wrong key can still carry a
matching value.

## Out of scope

This extension does not define any evidence format, how an authorization record
is created or signed, or how a dispute is decided. A reference alone is not
proof of authorization: it lets a party who later receives the record confirm
that it is the record the order was placed under. For schemes that support
verification, a matching reference identifies the authorization record the
Platform referenced at checkout completion. It does not establish that the
authorization was still in force, or that it covered the order, at that time;
that must be established from the record or from separate evidence of its
status. Equally, an Order with no `intent_reference`, or with a scheme the
reader does not recognize, says nothing either way about whether the buyer
authorized the purchase.
