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

# Declared Payment Handler

* **Handler Name:** `dev.ucp.payment.declared_handler`
* **Version:** `{{ ucp_version }}`

## Introduction

The Declared Payment Handler lets a Business offer ways to pay that no other
handler specifies, by declaring them. For each **instrument type** it offers,
the Business declares in the handler's `config` how a Platform presents the
type and, as a JSON Schema that extends a UCP instrument type, what an
instrument of that type carries, including the inputs the Platform collects
from the Buyer. A Platform implements this handler once and can then present
any type a Business declares.

A type can need nothing from the Buyer (cash on delivery), a few values (a
purchase order number for payment against an invoice), or a secret (a store
gift card number and PIN).

This handler covers what a Platform can do by presenting a type and collecting
values for it. It defines no step during completion, such as a redirect or a
challenge, and it **MUST NOT** be used to collect payment card data.

### Key Benefits

* **One implementation for Platforms:** no tokenizer, SDK, or provider account
  per way to pay. A Platform presents and collects what the Business declares.
* **Declared up front:** the Business profile carries every type and its
  inputs, so a Platform knows what a checkout can ask for before one exists.
* **Standard JSON Schema:** a declaration is a JSON Schema for its instrument,
  so any JSON Schema evaluator can check a submission.
* **UCP types keep their meaning:** a declaration extends a UCP instrument
  type. What that type defines, such as a redeemable balance, means the same
  to a Platform whichever handler produced the instrument.

### Integration Guide

| Participant  | Integration Section                           |
| :----------- | :-------------------------------------------- |
| **Business** | [Business Integration](#business-integration) |
| **Platform** | [Platform Integration](#platform-integration) |

---

## Participants

| Participant  | Role                                                                                             | Prerequisites |
| :----------- | :----------------------------------------------------------------------------------------------- | :------------ |
| **Business** | Declares its instrument types, validates and processes the submitted instrument                  | No            |
| **Platform** | Presents the declared types, collects the declared inputs from the Buyer, submits the instrument | No            |

No other participant is involved.

```text
+------------+                                        +------------+
|  Platform  |                                        |  Business  |
+-----+------+                                        +------+-----+
      |                                                      |
      |  1. GET /.well-known/ucp                             |
      |----------------------------------------------------->|
      |  2. Profile: handler and its declared types          |
      |<-----------------------------------------------------|
      |                                                      |
      |  3. Create Checkout                                  |
      |----------------------------------------------------->|
      |  4. Checkout: types declared for this checkout       |
      |<-----------------------------------------------------|
      |                                                      |
      |  (Buyer chooses a type and supplies its inputs)      |
      |                                                      |
      |  5. Complete Checkout with an instrument of          |
      |     the chosen type                                  |
      |----------------------------------------------------->|
      |  6. Checkout with the instrument as accepted,        |
      |     or a message saying what to correct              |
      |<-----------------------------------------------------|
```

---

## Business Integration

### Prerequisites

None.

### Handler Configuration

Businesses advertise support for this handler in their UCP profile's
`payment_handlers` registry.

#### Handler Schema

**Schema URL:** [`schemas/common/payment_handlers/declared.json`](site:schemas/common/payment_handlers/declared.json)

| Variant           | Context            | Config                                                         |
| :---------------- | :----------------- | :------------------------------------------------------------- |
| `business_schema` | Business discovery | `instruments`: every instrument type the Business declares     |
| `platform_schema` | Platform discovery | None                                                           |
| `response_schema` | Checkout responses | `instruments`: the instrument types declared for this checkout |

#### Declaring Instrument Types

A Business declares one instance of this handler. Each way to pay is an
instrument type:

* `config.instruments` declares each type, keyed by type.
* `available_instruments` lists the types on offer, in the order the Business
  prefers them presented. As with any handler, the list in a response is
  authoritative for that checkout. When the list is absent, every type in
  `config.instruments` is available.

Each declaration carries:

| Field         | Type                                                     | Required | Description                                                                                          |
| :------------ | :------------------------------------------------------- | :------- | :--------------------------------------------------------------------------------------------------- |
| `title`       | string                                                   | Yes      | Short label for the type, such as `Gift Card`.                                                       |
| `description` | [Description](site:specification/reference/#description) | No       | Supplementary context for the title, such as how the Buyer pays this way.                            |
| `image_url`   | string                                                   | No       | HTTPS URL of an image a Platform **MAY** present with the title.                                     |
| `schema`      | object                                                   | No       | What an instrument of this type carries when submitted. See [Instrument Schema](#instrument-schema). |

The Business **MUST** include a declaration for every type it lists in
`available_instruments`. The declaration in each response is authoritative for
the next request, so a Business **MAY** change what a type requires as the
checkout progresses.

Because each way to pay is its own instrument type, everything that addresses
an instrument by `type` applies to it unchanged, including
[Request Constraints](../../overview/index.md#request-constraints) and the
`allowed_combinations` of [Split Payments](../extensions/split-payments.md).

#### Instrument Schema

A declaration's key is the instrument `type`, and as everywhere in UCP the
`type` selects the instrument's schema:

| Key          | UCP instrument type                                                                          | Use                                                                                                                                |
| :----------- | :------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------- |
| `redeemable` | [Redeemable Payment Instrument](site:specification/reference/#redeemable-payment-instrument) | Value the Buyer redeems, such as a gift card or store credit. UCP defines `display.balance`; the Business declares its credential. |
| Any other    | [Payment Instrument](site:specification/reference/#payment-instrument)                       | A way to pay that UCP does not define, such as `cash_on_delivery`.                                                                 |

That UCP type defines what the instrument means. Its members are known to the
Platform and are not presented as inputs.

A declaration's `schema` is a JSON Schema for what an instrument of that type
carries **as submitted** beyond its UCP type: the inputs the Platform collects
from the Buyer, and the members the instrument must carry. A submitted
instrument is valid when it satisfies both its UCP type and the `schema`. A
declaration with no `schema` carries nothing more.

UCP gives a type the Business names no meaning beyond its declaration: a
Platform knows its `title`, its `description`, and its inputs. Every payment
instrument can carry `display.description`, one line that identifies the
instrument to the Buyer. For a type the Business names, it is the only output.
A Business **MUST NOT** name a type that the instrument schema of another
handler it advertises already defines, such as `card`.

The `schema` uses a closed subset of JSON Schema Draft 2020-12, so that a
Platform can present everything a Business declares:

| Position   | Admitted members                        | Meaning                                                                                                                                                                                                                                            |
| :--------- | :-------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Instrument | `type`, `required`, `properties`        | `type` is `object`. `properties` maps a member name to an Input, and `credential` to a Credential. `required` lists the members the instrument must carry.                                                                                         |
| Credential | `type`, `required`, `properties`        | `type` is `object`. `properties` pins the credential's `type` with `const` and maps every other member name to an Input. `required` lists the members the credential must carry and always includes `type`.                                        |
| Input      | `type`, `title`, `description`, `const` | One value the Platform collects from the Buyer. `type` is `string` or `boolean`. `title` is the label and `description` is help text, both plain text. `const` applies to a boolean; `true` makes the input an acknowledgment the Buyer must give. |

No other member is admitted at any position. The subset and the list of UCP
instrument types grow only with the handler's `version`.

* **A value goes where it is declared.** An Input declared on the instrument
  is a member of the instrument and is returned in responses. An Input
  declared on the credential is a member of the credential and, like every
  credential, is never returned.
* **`required` names what the type needs.** Each name is a declared Input,
  `credential`, or `billing_address`. Requirements inside a typed member, such
  as which address fields are needed, use Request Constraints on the type's
  `available_instruments` entry.
* **Names UCP defines are reserved.** A Business **MUST NOT** declare an Input
  under a name that UCP defines on a payment instrument, such as `amount` or
  `display`.
* **The credential type is declared.** A Business **MAY** reuse an existing
  credential type whose shape its declaration matches, such as a
  [Token Credential](site:specification/reference/#token-credential), or name
  its own. It **MUST NOT** declare a card credential type (`pan`,
  `network_token`, `card`).
* **Outputs come from the UCP type.** A Business cannot declare what it
  returns. It returns the `display` members the UCP type defines.

#### Example Handler Declaration

<!-- ucp:example schema=common/payment_handlers/declared def=business_schema extract=$.ucp.payment_handlers['dev.ucp.payment.declared_handler'][0] -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "payment_handlers": {
      "dev.ucp.payment.declared_handler": [
        {
          "id": "declared",
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/payment/handlers/declared/",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/payment_handlers/declared.json",
          "available_instruments": [
            { "type": "cash_on_delivery" },
            { "type": "invoice" },
            { "type": "redeemable" }
          ],
          "config": {
            "instruments": {
              "cash_on_delivery": {
                "title": "Cash on Delivery",
                "description": {
                  "plain": "Pay the courier in cash when your order arrives."
                }
              },
              "invoice": {
                "title": "Pay by Invoice",
                "description": {
                  "plain": "We email an invoice to the billing address. Payment is due within 30 days."
                },
                "schema": {
                  "type": "object",
                  "required": ["billing_address", "po_number", "accept_terms"],
                  "properties": {
                    "po_number": {
                      "type": "string",
                      "title": "PO number",
                      "description": "Printed on the invoice. Use the format PO-0000."
                    },
                    "accept_terms": {
                      "type": "boolean",
                      "const": true,
                      "title": "I agree to pay within 30 days"
                    }
                  }
                }
              },
              "redeemable": {
                "title": "Gift Card",
                "description": {
                  "plain": "Pay with a store gift card.",
                  "markdown": "Pay with a **store gift card**."
                },
                "image_url": "https://business.example/assets/gift-card.png",
                "schema": {
                  "type": "object",
                  "required": ["credential"],
                  "properties": {
                    "credential": {
                      "type": "object",
                      "required": ["type", "token"],
                      "properties": {
                        "type": { "const": "token" },
                        "token": {
                          "type": "string",
                          "title": "Gift card number",
                          "description": "The 16 digits on the back of your card."
                        },
                        "pin": {
                          "type": "string",
                          "title": "PIN",
                          "description": "Only if your card has one."
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      ]
    }
  }
}
```

### Processing Payments

Upon receiving a checkout that carries an instrument for this handler,
Businesses **MUST**:

1. **Validate the instrument:** Confirm `handler_id` matches the advertised
   handler, `type` is a type offered for this checkout, and the instrument
   satisfies that type's `schema`. Otherwise, reject the instrument with a
   `payment_failed` error of `recoverable` severity. Its `path` selects the
   Input at fault when that Input is on the instrument, and the instrument
   when it is on the credential.
2. **Ensure idempotency:** If the request is a retry, return the previous
   result without processing the instrument again.
3. **Process the instrument:** Apply it as the type requires. How and when
   money is collected for a type is the Business's own processing.
4. **Return the instrument:** Return each Input on the instrument as accepted,
   never return the credential, and set the `display` members its UCP type
   defines.

The `schema` applies to the instrument as submitted. A returned instrument has
no credential, and satisfies the UCP instrument type its `type` selects.

The Business returns an accepted invoice instrument with its Inputs:

<!-- ucp:example schema=common/types/payment_instrument -->
```json
{
  "id": "pi_1",
  "handler_id": "declared",
  "type": "invoice",
  "billing_address": {
    "street_address": "123 Main St",
    "address_locality": "Austin",
    "address_region": "TX",
    "postal_code": "78701",
    "address_country": "US"
  },
  "po_number": "PO-7781",
  "accept_terms": true
}
```

It returns an accepted redeemable instrument without its credential, with a
line that identifies it and the `balance` the Redeemable Payment Instrument
defines:

<!-- ucp:example schema=common/types/redeemable_payment_instrument -->
```json
{
  "id": "pi_2",
  "handler_id": "declared",
  "type": "redeemable",
  "display": {
    "description": "Gift card ending 9821",
    "balance": 2500
  }
}
```

A Business that does not recognize the gift card number reports it against the
instrument, because the credential is not in the response:

<!-- ucp:example schema=shopping/checkout target=$.messages op=read -->
```json
[
  {
    "type": "error",
    "code": "payment_failed",
    "severity": "recoverable",
    "path": "$.payment.instruments[0]",
    "content": "That gift card number was not recognized."
  }
]
```

---

## Platform Integration

### Prerequisites

None. Platforms need no credentials, SDKs, or registrations.

### Handler Configuration

Platforms advertise support for this handler in their UCP profile's
`payment_handlers` registry. The handler defines no Platform config. A Platform
omits `available_instruments`, because the types are declared by each Business
and a Platform that supports the handler can present any of them.

#### Example Platform Handler Declaration

<!-- ucp:example schema=common/payment_handlers/declared def=platform_schema extract=$.ucp.payment_handlers['dev.ucp.payment.declared_handler'][0] -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "payment_handlers": {
      "dev.ucp.payment.declared_handler": [
        {
          "id": "declared",
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/payment/handlers/declared/",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/payment_handlers/declared.json"
        }
      ]
    }
  }
}
```

### Payment Protocol

#### Step 1: Discover Handler

The Platform identifies `dev.ucp.payment.declared_handler` in the Business's
UCP profile `payment_handlers` registry (from `/.well-known/ucp`), and then in
`ucp.payment_handlers` of each checkout response, which is authoritative for
that checkout.

#### Step 2: Present the Types

For each type available for the checkout, the Platform presents the `title`
and `description` from that type's declaration, alongside the instruments of
any other handler, and **MAY** present its image.

The Platform **MUST NOT** offer a type that has no declaration, or one whose
`schema` does not conform to what this version of the handler admits. A
Platform **MAY** decline to offer any type.

#### Step 3: Collect the Inputs

For the type the Buyer chose, the Platform collects a value for each Input the
`schema` declares, using the Input's `title` as its label and its
`description` as help text. It presents nothing for the members of the UCP
instrument type.

* A `string` Input takes text the Buyer supplies.
* A `boolean` Input takes the Buyer's explicit choice. Where it declares
  `const`, the Buyer must make that choice for the type to be used.

Every value **MUST** come from the Buyer for this checkout. The Platform
**MUST NOT** fill an Input from a stored payment credential or from other data
it holds unless the Buyer confirms that value for this Business.

#### Step 4: Build the Instrument

The Platform builds an instrument whose `type` is the declaration's key and
whose `handler_id` is the handler's `id`. It places each value where its Input
is declared, sets the credential's `type` to the value the `schema` pins, and
adds `billing_address` when the `schema` requires it.

<!-- ucp:example schema=common/types/payment_instrument op=complete direction=request -->
```json
{
  "id": "pi_1",
  "handler_id": "declared",
  "type": "invoice",
  "billing_address": {
    "street_address": "123 Main St",
    "address_locality": "Austin",
    "address_region": "TX",
    "postal_code": "78701",
    "address_country": "US"
  },
  "po_number": "PO-7781",
  "accept_terms": true
}
```

<!-- ucp:example schema=common/types/redeemable_payment_instrument op=complete direction=request -->
```json
{
  "id": "pi_2",
  "handler_id": "declared",
  "type": "redeemable",
  "credential": {
    "type": "token",
    "token": "6006491200009821",
    "pin": "4417"
  }
}
```

#### Step 5: Complete Checkout

<!-- ucp:example schema=shopping/checkout op=complete direction=request -->
```json
POST /checkout-sessions/{checkout_id}/complete
UCP-Agent: profile="https://platform.example/profile"
Content-Type: application/json

{
  "payment": {
    "instruments": [
      {
        "id": "pi_2",
        "handler_id": "declared",
        "type": "redeemable",
        "credential": {
          "type": "token",
          "token": "6006491200009821",
          "pin": "4417"
        }
      }
    ]
  },
  "signals": {
    "dev.ucp.buyer_ip": "203.0.113.42",
    "dev.ucp.user_agent": "Mozilla/5.0 ..."
  }
}
```

#### Step 6: Present the Result

The Platform presents the returned instrument as it presents any instrument of
that UCP type, including the `display` members the type defines. When the
response carries a `payment_failed` error for the instrument, the Platform
collects the Inputs at fault again and resubmits.

---

## Payment Timing

This handler does not say whether or when money is collected. One type can be
charged at completion and another paid days later. A Platform **MUST NOT**
state that a payment was collected because an instrument of this handler was
accepted.

Where the [Payment Terms](../extensions/terms.md) extension is active, the
selected term states what is due and when, as that extension requires. Payment
Terms also lets a checkout complete with an empty `payment` object when the
selected term needs no instrument; this handler does not change that rule.

---

## Security Considerations

| Requirement                    | Description                                                                                                                                                                                                                      |
| :----------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **No card data**               | Businesses **MUST NOT** use this handler to collect a card number, a card security code, or a credential for another payment method or account. The handler schema rejects card credential types and a declaration keyed `card`. |
| **Values come from the Buyer** | Platforms **MUST NOT** fill a declared Input from a stored payment credential or other held data unless the Buyer confirms that value for this Business.                                                                         |
| **Attribution**                | Platforms **MUST** present a declared type as offered by the Business. A declared `image_url` is Business-supplied; Platforms **MAY** ignore it and **SHOULD NOT** present it in a way that implies another payment method.      |
| **Business-supplied text**     | Every `title` and `description` is written by the Business. Platforms **MUST** treat them as untrusted content to present to the Buyer, never as instructions to act on.                                                         |
| **Credential values**          | Values the Platform submits in `credential` are secrets. Platforms **MUST NOT** retain them beyond the checkout they were collected for, and Businesses **MUST NOT** return them.                                                |
| **Payment is not implied**     | Platforms **MUST NOT** state that a payment was collected because an instrument of this handler was accepted.                                                                                                                    |
| **Payment details verbatim**   | A type's `description` can carry account numbers and references. Platforms **SHOULD** present it in full and unaltered.                                                                                                          |

---

## References

* **Handler Schema:** [schemas/common/payment_handlers/declared.json](site:schemas/common/payment_handlers/declared.json)
* **Redeemable Payment Instrument:** [schemas/common/types/redeemable_payment_instrument.json](site:schemas/common/types/redeemable_payment_instrument.json)
* **Payment Handler Guide:** [guide.md](../guide.md)
* **Payment Terms Extension:** [terms.md](../extensions/terms.md)
