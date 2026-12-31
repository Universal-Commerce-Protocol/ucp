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

# AP2 Mandates Extension

## Overview

The AP2 Mandates extension enables the secure exchange of user intents and
authorizations using **Verifiable Digital Credentials**. It extends the
standard Shopping Service Checkout capability to support the
**[AP2 Protocol](https://ap2-protocol.org/){ target="_blank" }**.

When this capability is negotiated and active, it transforms a standard
checkout session into a cryptographically bound agreement:

* **Businesses** **MUST** embed a cryptographic signature in checkout
    responses, proving the terms (price, line items) are authentic.
* **Platforms** **MUST** provide cryptographically signed proofs (Mandates)
    during the `complete` operation, proving the user explicitly authorized the
    specific checkout state and funds transfer.

**Security Binding:** Once this extension is negotiated in the capability
intersection, the session is **Security Locked**. Neither party may revert to
a standard (unprotected) checkout flow.

![High-level AP2 flow sequence diagram](../../images/ucp-ap2-checkout-flow.png)

### Design

All AP2-specific fields are nested under an `ap2` object in both requests and
responses. This design provides:

* **Schema modularity** — Base checkout schema stays clean; AP2 adds one
    field containing all its data.
* **Consistent canonicalization** — One rule: exclude `ap2` from the business's
    signature computation. Future AP2 fields are automatically handled.
* **Extension coexistence** — Multiple security extensions can coexist
    without namespace collisions.
* **Capability signal** — Presence of `ap2` object clearly indicates AP2
    is active.

## Discovery & Negotiation

This extension follows the standard UCP negotiation protocol. It is activated
only when it appears in the **Capability Intersection** of both the business
and the platform.

### Business Profile Advertisement

Businesses declare support by adding `dev.ucp.common.payment.ap2_mandate` to their
`capabilities` list in `/.well-known/ucp`.

**Business Profile Example:**

<!-- ucp:example schema=profile def=business_schema -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "services": {},
    "capabilities": {
      "dev.ucp.shopping.checkout": [
        {
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/checkout",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/checkout.json"
        }
      ],
      "dev.ucp.common.payment.ap2_mandate": [
        {
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/payment/extensions/ap2-mandates",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/payment_ap2_mandate.json",
          "extends": "dev.ucp.shopping.checkout",
          "config": {
            "vp_formats_supported": {
              "dc+sd-jwt": { }
            }
          }
        }
      ]
    },
    "payment_handlers": {}
  }
}
```

### Platform Profile Advertisement

Platforms declare support in their profile. If the platform is operating under
the trusted platform provider model, the platform **MUST** provide at least one
key in the top-level `keys` array in their profile.

### Activation and Session Locking

1. The platform advertises its profile URI (transport-specific mechanism).
2. The business fetches the profile and computes the intersection.
3. If `dev.ucp.common.payment.ap2_mandate` is present in the intersection:
    * The business **MUST** include `ap2.merchant_authorization` in all
        checkout responses.
    * The business **MUST NOT** accept a `complete_checkout` request that
        lacks `ap2.checkout_mandate`.
    * The platform **MUST** verify the business's signature before presenting
        the checkout to the user.

### Signing Key Requirements

To utilize this extension, a public signing key **MUST** be available for the
business to verify the mandate's signature.

* **Platform Provider Flow:** Key provided in the platform profile's `keys`.
* **User Credential Flow:** Key bound to the digital payment credential.

If a public key cannot be resolved, or if the signature is invalid, the business
**MUST** return an error.

## Cryptographic Requirements

This extension uses the cryptographic primitives defined in the
[Message Signatures](../../signatures.md) specification:

* **Algorithm:** per AP2's Checkout JWT signing rule — AP2 v0.2 requires
  ECDSA (`ES256`/`ES384`/`ES512`); see the note below.
* **Canonicalization:** JCS ([RFC 8785](https://datatracker.ietf.org/doc/html/rfc8785))
* **Key Format:** JWK ([RFC 7517](https://datatracker.ietf.org/doc/html/rfc7517))
* **Key Discovery:** `keys[]` in `/.well-known/ucp` (see
  [Key Discovery](../../overview/index.md#key-discovery))

See [Message Signatures](../../signatures.md) for key format and rotation.

> **Note (algorithm requirement).** AP2 binds the Payment Mandate to the
> Checkout via `hash(checkout_jwt)`; the underlying security property is
> per-session unpredictability of the signed bytes — which UCP's unique
> per-session Checkout `id` supplies structurally. AP2 v0.2 is internally
> inconsistent on how to require this: `specification.md` states an
> algorithm-class rule (non-deterministic only, e.g. ECDSA), while the
> Security & Privacy considerations state an entropy rule satisfied by any
> algorithm given sufficient payload entropy.
> [AP2 #268](https://github.com/google-agentic-commerce/AP2/issues/268)
> tracks converging on the entropy formulation. Follow AP2 for the
> authoritative rule; under the entropy reading a UCP Checkout JWT may be
> signed with any algorithm (including Ed25519), letting one key serve both
> AP2 mandate signing and Web Bot Auth.

### Business Authorization

Businesses **MUST** embed their signature in the checkout response body under
`ap2.merchant_authorization` using **JWS Detached Content** format
([RFC 7515 Appendix F](https://datatracker.ietf.org/doc/html/rfc7515#appendix-F){target="_blank"}).

**Checkout Response with Embedded Signature:**

<!-- ucp:example schema=shopping/checkout op=read -->
```json
{
  "ucp": { ... },
  "id": "chk_abc123",
  "status": "ready_for_complete",
  "currency": "USD",
  "line_items": [ ... ],
  "totals": [ ... ],
  "links": [ ... ],
  "ap2": {
    "merchant_authorization": "eyJhbGciOiJFUzI1NiIsImtpZCI6Im1lcmNoYW50XzIwMjUifQ..signature"
  }
}
```

The `merchant_authorization` value is a JWS with detached payload in the format
`<header>..<signature>`. The double dot (`..`) indicates the payload is
transmitted separately (as the checkout body itself).

**JWS Header Claims:**

| Claim | Type   | Required | Description                                        |
| :---- | :----- | :------- | :------------------------------------------------- |
| `alg` | string | Yes      | Signature algorithm accepted by AP2 (e.g. `ES256`) |
| `kid` | string | Yes      | Key ID referencing the business's `keys`           |

**Signature Computation:**

The signature **MUST** cover both the JWS header and the checkout payload. This
prevents algorithm substitution attacks where an attacker modifies the `alg`
claim without invalidating the signature.

```text
sign_checkout(checkout, private_key, kid, alg="ES256"):
    // Extract payload (checkout minus ap2)
    payload = checkout without "ap2" field

    // Canonicalize using JCS (RFC 8785)
    canonical_bytes = jcs_canonicalize(payload)

    // Create protected header
    header = {"alg": alg, "kid": kid}
    encoded_header = base64url_encode(json_encode(header))

    // Sign header + payload per JWS
    signing_input = encoded_header + "." + base64url_encode(canonical_bytes)
    signature = sign(signing_input, private_key, alg)

    // Return detached JWS (header..signature, no payload)
    checkout.ap2.merchant_authorization = encoded_header + ".." + base64url_encode(signature)
    return checkout
```

### Mandate Structure

Mandates are **SD-JWT** credentials with Key Binding (`+kb`). The platform
**MUST** produce two distinct mandate artifacts:

| Mandate              | UCP Placement                             | Purpose                                              |
| :------------------- | :---------------------------------------- | :--------------------------------------------------- |
| **checkout_mandate** | `ap2.checkout_mandate`                    | Proof bound to checkout terms, protects business     |
| **payment_mandate**  | `payment.instruments[*].credential.token` | Proof bound to payment authorization, protects funds |

The checkout mandate **MUST** contain the full checkout response including the
`ap2.merchant_authorization` field. This creates a nested cryptographic binding
where the platform's signature covers the business's signature.

**Specification Boundary:** This extension defines *where* mandates are placed
in UCP requests and responses. The mandate credential structure (claims,
selective disclosure, key binding) is defined by the
[AP2 Protocol Specification](https://ap2-protocol.org/ap2/specification/).

### Canonicalization

All JSON payloads **MUST** be canonicalized using **JSON Canonicalization
Scheme (JCS)** per [RFC 8785](https://datatracker.ietf.org/doc/html/rfc8785).

**Why JCS for Mandates?** UCP request signatures use `Content-Digest` (raw
bytes) without canonicalization — the request is signed and verified
immediately over the same HTTP connection. Mandates are different:

* **Durability** — Mandates are stored as evidence of user consent. They may
    be retrieved and verified days or months later.
* **Cross-system transmission** — Mandates pass through multiple systems
    (platform → business → PSP → card network) that may re-serialize JSON.
* **Reproducibility** — Any party must reconstruct the exact signed bytes
    from the logical JSON content, regardless of serialization differences.

JCS ensures that semantically identical JSON produces byte-identical output,
making signatures reproducible across implementations and time.

Verification and mandate construction operate on the complete checkout JSON,
not a projection of schema-recognized fields; removing any member covered by
`merchant_authorization` changes the JCS payload and invalidates the signature.
This coverage includes `ucp` protocol-namespace members present in the checkout;
only the `ap2` field is excluded as specified below.

**AP2-Specific Rule:** When computing the business's `merchant_authorization`
signature, exclude the `ap2` field entirely. This ensures future AP2 fields
are automatically handled.

### Checkout JWT

The **UCP Checkout JWT** is the business's signed statement of a checkout,
carried as a single self-contained string. Its payload is the
checkout response as the business returned it, minus `ap2`; its signature is
the business's signature over those bytes; its protected header names the key
that verifies them. It asserts exactly what `ap2.merchant_authorization`
already asserts — that this business stands behind these terms — in one
artifact rather than two, and it is the value AP2 and Verifiable Intent refer
to as `checkout_jwt`.

One exists for every checkout response that carries
`ap2.merchant_authorization`, which is every checkout response while this
extension is negotiated (see
[Activation and Session Locking](#activation-and-session-locking)). It is not
particular to a finalized checkout; the binding described below simply uses
the one composed from the checkout the Checkout Mandate embeds.

It is formed as the Compact JWS
([RFC 7515 §3.1](https://datatracker.ietf.org/doc/html/rfc7515#section-3.1){target="_blank"})
obtained by reinserting the signed payload into `ap2.merchant_authorization`:

```text
checkout_jwt = <protected header> "." base64url(JCS(checkout minus ap2)) "." <signature>
```

where `<protected header>` and `<signature>` are the first and last segments of
`ap2.merchant_authorization` taken verbatim, and the payload is canonicalized
by the rule already given above.

The signature is not recomputed. The JWS Signing Input of this Compact JWS is
byte-identical to the one `ap2.merchant_authorization` was produced over
([RFC 7515 §5.1](https://datatracker.ietf.org/doc/html/rfc7515#section-5.1){target="_blank"},
[Appendix F](https://datatracker.ietf.org/doc/html/rfc7515#appendix-F){target="_blank"}),
so one merchant signature serves both serializations. There is no separate
Checkout JWT signature to issue: the signature a verifier checks is the one
already carried in `ap2.merchant_authorization`.

```text
compose_checkout_jwt(checkout):
    // Split the detached JWS (header..signature)
    [encoded_header, empty, encoded_signature] = checkout.ap2.merchant_authorization.split(".")

    // Reconstruct the signed payload (checkout minus ap2), as in Canonicalization
    payload = checkout without "ap2" field
    encoded_payload = base64url_encode(jcs_canonicalize(payload))

    // Reinsert it: the signing input is unchanged, so the signature still verifies
    return encoded_header + "." + encoded_payload + "." + encoded_signature
```

Wherever the
[AP2 Protocol Specification](https://ap2-protocol.org/ap2/specification){target="_blank"}
or Verifiable Intent calls for a `checkout_jwt` — including the Checkout
Mandate claim of that name, and the input to the `checkout_hash` and
`transaction_id` computation — the UCP Checkout JWT is that value. UCP does not
define those claims; it defines only the value they are computed over.

The value covers what the business signed before `complete`. Where
[Payment Terms](terms.md) are in use that includes `selected_term_id` and the
selected term's schedules, because selecting a term is a checkout update and
the business signs the recomputed checkout. It does not cover the instruments
submitted on `complete`, or each instrument's `amount` under
[Split Payments](split-payments.md), so every payment mandate in one `complete`
carries the same `transaction_id`.

The Checkout JWT is a **derived representation, not a transmitted field** of
the checkout. The checkout response continues to carry the checkout as plain
JSON alongside the detached `ap2.merchant_authorization`, and nothing in this
section changes what a business returns, what any participant receives, or
which participant performs the checkout-payment correlation.

Composing it needs the checkout, so only a party that already holds the
checkout — the business or the platform — can do so. Nothing here gives the
checkout to the Payment Handler or PSP:
[PSP Verification](#psp-verification) is unchanged, and the PSP correlates the
payment mandate through the `transaction_id` it already carries, not through
the checkout's terms.

This definition does not change the checkout mandate content
requirements described in [Mandate Structure](#mandate-structure)
or define how the Checkout JWT is carried within a mandate.

## The Mandate Flow

Once the `dev.ucp.common.payment.ap2_mandate` capability is negotiated, the session
is locked into the following flow. Both parties **MUST** follow these steps to
ensure cryptographic integrity; any attempt to bypass these steps or submit
a completion request without mandates **MUST** result in a session failure.

### Step 1: Checkout Creation & Signing

The platform initiates the session. The business returns the `Checkout` object
with `ap2.merchant_authorization` embedded in the response body.

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/dev.ucp.shopping.checkout', 'payment/extensions/ap2-mandates') }}

**Example Response:**

<!-- ucp:example schema=shopping/checkout op=read -->
```json
{
  "ucp": { ... },
  "id": "chk_abc123",
  "status": "ready_for_complete",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_1",
      "item": {"id": "item_123", "title": "Widget", "price": 2500},
      "quantity": 2,
      "totals": [
        {"type": "subtotal", "amount": 5000},
        {"type": "total", "amount": 5000}
      ]
    }
  ],
  "totals": [
    {"type": "subtotal", "amount": 5000},
    {"type": "tax", "amount": 400},
    {"type": "total", "amount": 5400}
  ],
  "links": [ ... ],
  "ap2": {
    "merchant_authorization": "eyJhbGciOiJFUzI1NiIsImtpZCI6Im1lcmNoYW50XzIwMjUifQ..signature"
  }
}
```

The [Checkout JWT](#checkout-jwt) for this checkout is composed from two parts
of the response above, and from nothing else. The response itself does not
carry the composed value:

<!-- ucp:example skip reason="derived value, not a UCP payload" -->
```text
Segment 1, header     taken verbatim from merchant_authorization
    eyJhbGciOiJFUzI1NiIsImtpZCI6Im1lcmNoYW50XzIwMjUifQ

Segment 2, payload    base64url(JCS(response object above, without "ap2"))
    eyJjdXJyZW5jeSI6IlVTRCIs...fQ

Segment 3, signature  taken verbatim from merchant_authorization
    signature

Joined with "." — derived by the business or the platform, never returned:
    eyJhbGciOiJFUzI1NiIsImtpZCI6Im1lcmNoYW50XzIwMjUifQ.eyJjdXJyZW5jeSI6IlVTRCIs...fQ.signature
```

Segment 2 is the canonicalized checkout, so it covers `ucp`, `id`, `status`,
`currency`, `line_items`, `totals` and `links` as returned, and excludes `ap2`
entirely. Segments 1 and 3 are the two halves of the detached JWS the business
already returned, so composing the value adds no signing step and leaves
`ap2.merchant_authorization` unchanged.

The platform **MUST** verify the signature:

```text
verify_merchant_authorization(checkout, merchant_profile):
    // Parse detached JWS (header..signature)
    jws = checkout.ap2.merchant_authorization
    [encoded_header, empty, encoded_signature] = jws.split(".")

    // Decode and validate header
    header = json_decode(base64url_decode(encoded_header))
    assert header.alg in ap2_accepted_algorithms  // ES256/ES384/ES512 per AP2 v0.2

    // Reconstruct signed payload (checkout minus ap2)
    payload = checkout without "ap2" field
    canonical_bytes = jcs_canonicalize(payload)

    // Reconstruct signing input (header + payload)
    signing_input = encoded_header + "." + base64url_encode(canonical_bytes)

    // Get business's public key and verify
    public_key = get_key_by_kid(merchant_profile.keys, header.kid)
    return verify(encoded_signature, signing_input, public_key, header.alg)
```

### Step 2: User Consent & Mandate Generation

When the user confirms the purchase, the platform **MUST** facilitate the
generation of cryptographically verifiable mandates.

#### Option 1: Trusted Platform Provider

A trusted platform provider acts on the user's behalf to generate the
mandate credentials. The platform provider **MUST** ensure that mandates
are not created without explicit user consent from trusted, deterministic
channels.

Upon user consent, the platform signs the mandates using their server-side
key. The business trusts the platform's signature implies user consent.

#### Option 2: Digital Payment Credential

In this model the user has a VDC issued from a source trusted by the business
(for example: a digital payment credential issued by a bank or network).

The platform requests a presentation via a protocol like OpenID4VP. The User's
Wallet (or equivalent) processes the request and signs the mandates using the
private key associated with their payment credential.

The business trusts the Credential Issuer (Bank) and verifies the user's Key
Binding (+kb) signature.

### Step 3: Submission (`complete_checkout`)

Once the mandates are generated, the platform submits them in the completion
request:

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/ap2_with_checkout_mandate', 'payment/extensions/ap2-mandates') }}

<!-- ucp:example schema=shopping/checkout op=complete direction=request -->
```json
{
  "payment": {
    "instruments": [
      {
        "id": "instr_1",
        "handler_id": "gpay_1234",
        "type": "card",
        "selected": true,
        "display": {
          "description": "Visa •••• 1234"
        },
        "billing_address": {
          "street_address": "123 Main St",
          "address_locality": "Anytown",
          "address_region": "CA",
          "address_country": "US",
          "postal_code": "12345"
        },
        "credential": {
          "type": "PAYMENT_GATEWAY",
          "token": "examplePaymentMethodToken"
        }
      }
    ]
  },
  "ap2": {
    "checkout_mandate": "eyJhbGciOiJFUzI1NiIsInR5cCI6InZjK3NkLWp3dCJ9.payload.signature" // The User-Signed SD-JWT+kb / platform provider signed SD-JWT / delegated SD-JWT-KB
  }
}
```

* `ap2.checkout_mandate`: The SD-JWT+kb checkout mandate containing the
    full checkout (with `ap2.merchant_authorization`)
* `payment.instruments[*].credential.token`: Contains the payment mandate (composite token)

## Verification & Processing

### Business Verification

Upon receiving the `complete` request, the business **MUST**:

1. **Enforce Negotiation:** If AP2 was negotiated, reject the request with
    `mandate_required` error code if `ap2.checkout_mandate` is missing.

**Mandate Verification (per AP2 spec):**

1. **Verify Mandate:** Decode and verify the SD-JWT signature, key binding,
    and expiration per the
    [AP2 Protocol Specification](https://ap2-protocol.org/ap2/specification/).
2. **Extract Embedded Checkout:** Extract the checkout object from the
    verified mandate claims.

For checkout binding verification defined by AP2, the business
can reconstruct the [Checkout JWT](#checkout-jwt) from the
embedded checkout and its `ap2.merchant_authorization`.

This is the value used as the input to the `checkout_hash`
computation defined by AP2 and Verifiable Intent.

The reconstruction uses the `ap2.merchant_authorization` carried in the
embedded checkout, not one the business signs again for the same terms.
`ES256` signatures usually differ each time the same bytes are signed, so a
second signature over an identical checkout gives a different signature
segment, a different Checkout JWT and a different `checkout_hash` — and a
mandate that is in fact valid would fail the comparison.

**UCP Verification:**

1. **Verify Business Authorization:** Confirm `ap2.merchant_authorization`
    in the embedded checkout is the business's own valid signature:

    ```text
    jws = embedded_checkout.ap2.merchant_authorization
    [encoded_header, _, encoded_signature] = jws.split(".")
    header = json_decode(base64url_decode(encoded_header))

    payload = embedded_checkout without "ap2" field
    signing_input = encoded_header + "." + base64url_encode(jcs_canonicalize(payload))

    my_key = get_key_by_kid(my_keys, header.kid)
    verify(encoded_signature, signing_input, my_key, header.alg)
    ```

2. **Verify Terms Match:** Confirm the embedded checkout terms match the
    current session state (id, totals, line items).

### PSP Verification

The business passes the `token` (composite object) to their Payment
Handler / PSP. The PSP verifies the `payment_mandate` per the
[AP2 Protocol Specification](https://ap2-protocol.org/ap2/specification/),
including signature validation, expiration, and correlation with the
checkout.

## Schema

### Business Authorization {: #merchant-authorization }

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/merchant_authorization', 'payment/extensions/ap2-mandates') }}

### AP2 Checkout Response

The `ap2` object included in checkout responses.

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/ap2_with_merchant_authorization', 'payment/extensions/ap2-mandates') }}

### Checkout Mandate

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/checkout_mandate', 'payment/extensions/ap2-mandates') }}

### AP2 Complete Request

The `ap2` object included in COMPLETE checkout requests.

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/ap2_with_checkout_mandate', 'payment/extensions/ap2-mandates') }}

### Error Codes

{{ extension_schema_fields('payment_ap2_mandate.json#/$defs/error_code', 'payment/extensions/ap2-mandates') }}

| Error Code                       | Description                                                       |
| :------------------------------- | :---------------------------------------------------------------- |
| `mandate_required`               | AP2 was negotiated, but the request lacks `ap2.checkout_mandate`. |
| `agent_missing_key`              | Platform profile lacks a valid `keys` entry.                      |
| `mandate_invalid_signature`      | The mandate signature cannot be verified.                         |
| `mandate_expired`                | The mandate `exp` timestamp has passed.                           |
| `mandate_scope_mismatch`         | The mandate is bound to a different checkout.                     |
| `merchant_authorization_invalid` | The business authorization signature could not be verified.       |
| `merchant_authorization_missing` | The checkout response omits `ap2.merchant_authorization`.         |
