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

# Buyer Consent Extension

## Overview

The Buyer Consent extension lets businesses communicate the consent options they
offer and lets platforms transmit buyers' consent decisions for data usage,
communication preferences, and required policy agreements. Purposes include
marketing, analytics, preferences, sale or sharing of data, and agreement to
policies published by the business.

Consent is modeled as a two-level structure:

- **Purpose** — what the consent is for. Keyed at the top level by a
    reverse-DNS identifier (e.g., `dev.ucp.consent.marketing`). Each purpose
    carries a `granted` state, a `source` identifying who asserted that state,
    a human-readable `description`, and optional `links`.
- **Segment** — an optional refinement scoping the parent purpose to a
    specific channel (e.g., email, SMS), vendor (e.g., a measurement provider),
    program, or individual policy. Each segment has the same shape (`granted`,
    `source`, `description`, optional `links`) and overrides the parent purpose
    for its specific scope.

The structure is bounded to one level of nesting: purposes have segments;
segments do not nest further.

## Scope

This extension defines the mechanism by which businesses and platforms establish
and communicate buyer consent state. Except for the handling of required
[policy agreements](#policy-agreements), it does not dictate either party's
behavior in response to that state — how a business acts on it (e.g., sending
emails, sharing data) and how a platform surfaces existing decisions to the
buyer (e.g., displaying current subscription state with an unsubscribe
affordance) are governed by business policy and applicable regulation, not by
this specification.

Businesses are responsible for selecting the initial `granted` value according
to their applicable policy before advertising consent options. The advertised
value with `source: "business"` is the business's authoritative default;
buyers may override it through the platform. A business default does not
constitute buyer agreement to a policy or its segments. Policy
reasoning remains the business's responsibility.

## Discovery

Businesses advertise consent support in their profile. The capability can extend
cart, checkout, or both:

<!-- ucp:example schema=profile def=business_schema extract=$.capabilities target=$.ucp.capabilities -->

```json
{
  "capabilities": {
    "dev.ucp.shopping.buyer_consent": [
      {
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/extensions/buyer-consent",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/buyer_consent.json",
        "extends": [
          "dev.ucp.shopping.cart",
          "dev.ucp.shopping.checkout"
        ]
      }
    ]
  }
}
```

## Schema Composition

When this capability is active, the **buyer object** within cart and/or checkout
carries a `consent` field:

- **Cart path**: `cart.buyer.consent`
- **Checkout path**: `checkout.buyer.consent`

The `buyer` object (and therefore `consent`) is optional on all cart and
checkout operations — cart `create` / `update`, and checkout `create` / `update`
/ `complete`. Platforms MAY submit captured consent on `complete_checkout`
alongside payment. Required [policy agreements](#policy-agreements) can be
collected on earlier operations and do not need to be resent on completion.

## Schema Definition

### Consent Object

A map of per-purpose consent decisions. Keys are reverse-DNS purpose identifiers
such as `dev.ucp.consent.marketing` or `com.example.purpose.loyalty`. Values are
[Consent Purpose](#consent-purpose) objects. A purpose may contain nested
[Consent Segment](#consent-segment) refinements for channel, vendor, program, or
individual policy scopes.

### Consent Purpose

{{ extension_schema_fields('buyer_consent.json#/$defs/consent_purpose', 'shopping/extensions/buyer-consent') }}

### Consent Segment

{{ extension_schema_fields('buyer_consent.json#/$defs/consent_segment', 'shopping/extensions/buyer-consent') }}

## Well-known purposes

This extension defines four well-known purpose identifiers under the
`dev.ucp.consent.*` namespace. Businesses may define additional purposes under
reverse-DNS namespaces they control. These identifiers are operational
definitions, not legal taxonomies.

| Identifier                        | Purpose                                                   |
| --------------------------------- | --------------------------------------------------------- |
| `dev.ucp.consent.analytics`       | Analytics and performance measurement                     |
| `dev.ucp.consent.marketing`       | Marketing communications                                  |
| `dev.ucp.consent.preferences`     | Remembering buyer preferences                             |
| `dev.ucp.consent.sale_or_sharing` | Sale or sharing of personal data with third parties       |

## Well-known segments

For the `dev.ucp.consent.marketing` purpose, this extension defines well-known
channel segment identifiers:

| Identifier                        | Channel |
| --------------------------------- | ------- |
| `dev.ucp.consent.marketing.email` | Email   |
| `dev.ucp.consent.marketing.sms`   | SMS     |

## Advertise and confirm

The same map shape carries two complementary directions of information:

| Direction                | Who populates | Fields populated                                                          |
| ------------------------ | ------------- | ------------------------------------------------------------------------- |
| **Advertise** (response) | Business      | `granted`, `source`, `description`; `links` and `segments` when present   |
| **Confirm** (request)    | Platform      | `granted`, `source`; `segments` when present                              |

`description` and `links` are response-only; the platform does not echo them on
confirm. `granted` and `source` are required in both directions: businesses
send the current state and its source when advertising; platforms send the
current state and its source when confirming.

The `source` field carries the authorship of the current `granted` value:

- `source: "business"` means the value reflects the business's default; no
  buyer preference applies.
- `source: "platform"` means the value reflects the buyer's stated
  preference, captured by the platform.

The source signals how the platform should treat the current value:
`source: "business"` invites the platform to present the choice for buyer
engagement; `source: "platform"` indicates a recorded buyer preference.

### Example: purposes and segments

The simplest case is purpose-level consent capture — `analytics` here shows
the buyer's consent recorded at the parent. Purposes can also carry segments
for finer-grained control: `marketing` is set to off, but the buyer has
consented to SMS marketing. The segment's `granted: true`
overrides the parent's `granted: false` for that scope (more-specific values
win).

<!-- ucp:example schema=shopping/buyer_consent def=consent op=read extract=$.buyer.consent -->

```json
{
  "ucp": { ... },
  "id": "checkout_456",
  "status": "ready_for_complete",
  "currency": "USD",
  "buyer": {
    "consent": {
      "dev.ucp.consent.analytics": {
        "granted": true,
        "source": "platform",
        "description": "Site analytics and performance measurement"
      },
      "dev.ucp.consent.marketing": {
        "granted": false,
        "source": "business",
        "description": "Promotional communications",
        "segments": {
          "dev.ucp.consent.marketing.email": {
            "granted": false,
            "source": "business",
            "description": "Promotional emails"
          },
          "dev.ucp.consent.marketing.sms": {
            "granted": true,
            "source": "platform",
            "description": "Marketing text messages"
          }
        }
      }
    }
  }
}
```

The buyer has engaged with two specific choices (analytics broadly, SMS
marketing specifically); both carry `source: "platform"`. The remaining
values (parent `marketing`, `email` segment) carry `source: "business"`.

### Advertise example

Businesses advertise available purposes and segments with the current consent
state (either the buyer's prior decision or the business default):

<!-- ucp:example schema=shopping/buyer_consent def=consent op=read extract=$.buyer.consent -->

```json
{
  "ucp": { ... },
  "id": "checkout_456",
  "status": "ready_for_complete",
  "currency": "USD",
  "buyer": {
    "consent": {
      "dev.ucp.consent.marketing": {
        "granted": false,
        "source": "business",
        "description": "Promotional communications across all channels",
        "links": [{ "type": "privacy_policy", "url": "https://example.com/privacy" }],
        "segments": {
          "dev.ucp.consent.marketing.email": {
            "granted": true,
            "source": "platform",
            "description": "Promotional emails and exclusive offers"
          },
          "dev.ucp.consent.marketing.sms": {
            "granted": false,
            "source": "business",
            "description": "Marketing text messages",
            "links": [{ "type": "terms_of_service", "url": "https://example.com/sms-terms" }]
          },
          "com.example.channel.marketing": {
            "granted": false,
            "source": "business",
            "description": "Marketing messages via a third-party channel"
          }
        }
      },
      "dev.ucp.consent.analytics": {
        "granted": true,
        "source": "business",
        "description": "Site analytics and performance measurement",
        "segments": {
          "com.example.analytics": {
            "granted": false,
            "source": "business",
            "description": "Third-party analytics measurement",
            "links": [{ "type": "privacy_policy", "url": "https://example.com/analytics-privacy" }]
          }
        }
      },
      "dev.ucp.consent.preferences": {
        "granted": true,
        "source": "business",
        "description": "Remember preferences and personalize the shopping experience"
      },
      "dev.ucp.consent.sale_or_sharing": {
        "granted": false,
        "source": "platform",
        "description": "Sale or sharing of personal data with third parties",
        "links": [{ "type": "privacy_policy", "url": "https://example.com/privacy" }]
      }
    }
  }
}
```

In this example, the buyer has previously opted in to promotional email
(`marketing.email` shows `source: "platform"`) and previously opted out of
data sale (`sale_or_sharing` shows `source: "platform"`). Every other choice
remains at its business-asserted default and is a candidate for the platform
to surface for explicit capture.

### Confirm example

Platforms submit the current state of every advertised purpose and segment in a
subsequent `update_checkout` or `complete_checkout` request. For each choice,
the platform echoes the advertised `granted` and `source` when no buyer
preference applies, or sets `source: "platform"` with the buyer's stated
`granted` value when one does.

<!-- ucp:example schema=shopping/buyer_consent def=consent op=complete direction=request extract=$.buyer.consent -->

```json
{
  "buyer": {
    "consent": {
      "dev.ucp.consent.marketing": {
        "granted": true,
        "source": "platform",
        "segments": {
          "dev.ucp.consent.marketing.email": { "granted": true,  "source": "platform" },
          "dev.ucp.consent.marketing.sms":   { "granted": true,  "source": "platform" },
          "com.example.channel.marketing":   { "granted": false, "source": "business" }
        }
      },
      "dev.ucp.consent.analytics": {
        "granted": true,
        "source": "business",
        "segments": {
          "com.example.analytics": { "granted": false, "source": "business" }
        }
      },
      "dev.ucp.consent.preferences":     { "granted": true,  "source": "business" },
      "dev.ucp.consent.sale_or_sharing": { "granted": false, "source": "platform" }
    }
  }
}
```

Here, the buyer opted in to marketing on email and SMS; other choices are
echoed at their advertised values, including `sale_or_sharing` which retains
a prior platform-captured choice.

## Policy agreements

A consent purpose MAY use the `type` of a policy in the response's core
[`policies[]` array](../../overview/index.md#policies) as its key. That consent
purpose records the buyer's agreement to the policy. The policy supplies the
terms and reference URL; the consent `description` supplies the buyer-facing
agreement prompt. This links agreement to published policy terms without
introducing another well-known purpose identifier.

Whether agreement is required before completing checkout is a business rule.
Businesses MUST advertise only policies requiring affirmative agreement as
policy consent inputs. Notice-only policies MUST instead use warning messages
with `presentation: "disclosure"`, following the [disclosure rendering
contract](../checkout/index.md#disclosure); displaying a notice is not consent.

As with other consent purposes, a business MAY advertise one agreement without
segments, or MAY add multiple segments for finer-grained agreements. The purpose
key links the agreement to the policy; segment keys remain reverse-DNS
refinements of that purpose under a namespace the business controls. No
well-known policy segment identifiers are introduced. The ordinary
[segment override rule](#normative-requirements) applies; which agreements are
required is a business rule surfaced through the checkout lifecycle below.

Businesses MUST advertise an agreement for which no buyer decision applies with
`granted: false` and `source: "business"`. A buyer's explicit refusal is instead
represented by `granted: false` and `source: "platform"`. Platforms MUST obtain
the buyer's explicit agreement before submitting `granted: true` with
`source: "platform"`; they MUST NOT infer agreement from displaying a disclosure,
a business default, or the buyer's intent to purchase.

### Checkout lifecycle

Businesses enforce required policy agreements through the existing [Checkout
Status Lifecycle](../checkout/index.md#checkout-status-lifecycle) and [Error
Handling](../checkout/index.md#error-handling):

- When the platform can collect consent, businesses MUST return a `recoverable`
  error for each purpose or segment the buyer still needs to agree to, on the
  first applicable checkout create or update response and on later checkout
  responses where the business determines agreement is outstanding. Each error
  MUST identify the corresponding purpose or segment using `path` and SHOULD
  use the policy's `type` as its `code`. Checkout remains `incomplete` until
  the required agreements are obtained, unless another condition requires
  escalation.
- Platforms can collect the required agreements and submit them on
  `update_checkout`. Once the business's agreement requirements are satisfied
  by explicit buyer decisions (`granted: true`, `source: "platform"`), the
  business MAY return `ready_for_complete` if all other completion prerequisites
  are satisfied.
- Before accepting `complete_checkout`, businesses MUST evaluate any consent
  supplied in the request and any policy changes against the recorded consent
  state. If a required agreement remains outstanding, businesses MUST NOT place
  an order or accept asynchronous completion. They return the same recoverable
  error when the platform can collect consent, with `incomplete` unless another
  condition requires escalation. Businesses MUST NOT force a web handoff merely
  because the buyer has not yet agreed. The core checkout lifecycle's other
  completion prerequisites still apply.
- If a required agreement is outstanding and the platform cannot collect it,
  for example because Buyer Consent was not negotiated, businesses MUST return
  `status: "requires_escalation"`, an error with
  `severity: "requires_buyer_input"`, and a `continue_url` where the buyer can
  review and agree on the web. Platforms MUST hand off via that URL.

The `consent` field remains optional on requests, including
`complete_checkout`. Omitting it means no consent update: the business retains
previously recorded decisions. An agreement accepted on an earlier operation
MUST NOT require resubmission solely because checkout is being completed.
When submitting a consent map, platforms still MUST include all advertised
purposes and segments under the ordinary [confirm
semantics](#normative-requirements). Malformed consent entries remain subject to
normal request validation.

### Policy changes

Businesses MUST ensure recorded agreement still applies to the policy terms in
effect at completion. If changed terms invalidate an agreement, the business
MUST reset the affected purpose or segments to `granted: false` and
`source: "business"`, and surface the outstanding agreement through the
[checkout lifecycle](#checkout-lifecycle), including on a read response that
discovers the change. An advertised `granted: false`, `source: "business"` for
a policy agreement means there is no applicable accepted agreement. Platforms
MUST obtain buyer agreement to the currently advertised terms before replacing
that state with `granted: true`; a persisted preference MUST NOT override it.
Valid agreements retained and advertised by the business do not require renewed
buyer input or resubmission.

How the business detects changed terms is an implementation detail; for example,
it can compare when agreement was captured with when the policy was updated.
This does not introduce policy-version or agreement-timestamp fields into the
protocol.

### Example: one agreement without segments

A business publishes its custom-order policy and requires agreement. With Buyer
Consent negotiated, a create response advertises the outstanding agreement as a
recoverable condition (unrelated checkout fields elided):

<!-- ucp:example schema=shopping/buyer_consent def=dev.ucp.shopping.checkout op=create -->

```json
{
  "ucp": { ... },
  "id": "checkout_456",
  "line_items": [ ... ],
  "status": "incomplete",
  "currency": "USD",
  "totals": [ ... ],
  "links": [ ... ],
  "policies": [
    {
      "type": "com.example.policy.custom_order",
      "description": { "plain": "Custom orders cannot be canceled after production begins." },
      "url": "https://example.com/custom-orders"
    }
  ],
  "buyer": {
    "consent": {
      "com.example.policy.custom_order": {
        "granted": false,
        "source": "business",
        "description": "I agree to the custom-order policy."
      }
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "com.example.policy.custom_order",
      "severity": "recoverable",
      "path": "$.buyer.consent['com.example.policy.custom_order']",
      "content": "Agree to the custom-order policy to continue."
    }
  ]
}
```

After the buyer explicitly agrees, the platform includes this consent map in
`buyer.consent` on `update_checkout`:

<!-- ucp:example schema=shopping/buyer_consent def=consent op=update direction=request -->

```json
{
  "com.example.policy.custom_order": { "granted": true, "source": "platform" }
}
```

If all other prerequisites are satisfied, checkout becomes `ready_for_complete`.
The platform can then call `complete_checkout` without resending `buyer.consent`;
the recorded agreement remains valid unless the applicable terms change.

### Example: policy agreement with segments

A business requires agreement to cancellation and proof-approval terms through
separate segments, but does not require a separate purpose-level agreement.
Here the parent purpose remains at its business default, `granted: false`. The
buyer has agreed to the cancellation terms but not the proof-approval terms.
The business identifies that outstanding requirement with a recoverable error
whose `path` points to the proof-approval segment:

<!-- ucp:example schema=shopping/buyer_consent def=dev.ucp.shopping.checkout op=update -->

```json
{
  "ucp": { ... },
  "id": "checkout_456",
  "line_items": [ ... ],
  "status": "incomplete",
  "currency": "USD",
  "totals": [ ... ],
  "links": [ ... ],
  "policies": [
    {
      "type": "com.example.policy.custom_order",
      "description": { "plain": "Production starts only after proof approval. Custom orders cannot be canceled after production begins." },
      "url": "https://example.com/custom-orders"
    }
  ],
  "buyer": {
    "consent": {
      "com.example.policy.custom_order": {
        "granted": false,
        "source": "business",
        "description": "I agree to the custom-order policy.",
        "segments": {
          "com.example.policy.custom_order.cancellation": {
            "granted": true,
            "source": "platform",
            "description": "I agree that custom orders cannot be canceled after production begins."
          },
          "com.example.policy.custom_order.proof_approval": {
            "granted": false,
            "source": "business",
            "description": "I agree that production starts only after I approve the proof."
          }
        }
      }
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "com.example.policy.custom_order",
      "severity": "recoverable",
      "path": "$.buyer.consent['com.example.policy.custom_order'].segments['com.example.policy.custom_order.proof_approval']",
      "content": "Agree to the proof-approval terms to continue."
    }
  ]
}
```

After capturing the outstanding agreement, the platform submits the complete
consent map on `update_checkout`. Descriptions and links remain response-only:

<!-- ucp:example schema=shopping/buyer_consent def=consent op=update direction=request extract=$.buyer.consent -->

```json
{
  "buyer": {
    "consent": {
      "com.example.policy.custom_order": {
        "granted": false,
        "source": "business",
        "segments": {
          "com.example.policy.custom_order.cancellation": { "granted": true, "source": "platform" },
          "com.example.policy.custom_order.proof_approval": { "granted": true, "source": "platform" }
        }
      }
    }
  }
}
```

Both business-required segment agreements are now granted, so checkout can
become `ready_for_complete` if all other prerequisites are satisfied. The
parent remains `granted: false`; the segment values override it for their
respective scopes, and the business has no separate parent-level requirement.

### Example: platform cannot collect agreement

If Buyer Consent was not negotiated and the business needs an agreement that
has not been captured, it returns a web handoff instead of an in-band consent
input (other checkout fields elided):

<!-- ucp:example schema=shopping/checkout op=create -->

```json
{
  "ucp": { ... },
  "id": "checkout_456",
  "line_items": [ ... ],
  "status": "requires_escalation",
  "currency": "USD",
  "totals": [ ... ],
  "links": [ ... ],
  "continue_url": "https://example.com/checkout/checkout_456",
  "messages": [
    {
      "type": "error",
      "code": "com.example.policy.custom_order",
      "severity": "requires_buyer_input",
      "content": "Review and agree to the custom-order policy on the web to continue."
    }
  ]
}
```

## Data dependencies

Some consent states depend on additional buyer or checkout data. For example,
SMS marketing consent requires a buyer phone number. When the
platform confirms a consent value whose required dependency is missing,
businesses surface the gap through the standard [Checkout Status
Lifecycle](../checkout/index.md#checkout-status-lifecycle) and [Error
Handling](../checkout/index.md#error-handling) mechanisms.

On `create_cart`, `update_cart`, `create_checkout`, and `update_checkout`,
businesses SHOULD surface missing dependencies as `warning` messages so the
platform can collect the data on a subsequent operation. The advertised
consent decisions remain valid; the warning is informational.

<!-- ucp:example schema=shopping/checkout target=$.messages op=read -->

```json
[
  {
    "type": "warning",
    "code": "missing_consent_data",
    "content": "Phone number is required for SMS marketing.",
    "path": "$.buyer.phone_number"
  }
]
```

On `complete_checkout`, businesses MUST NOT transition the checkout to
`completed` while a confirmed consent decision has unmet data dependencies.
Missing dependencies MUST be surfaced via the standard [Error
Handling](../checkout/index.md#error-handling) flow.

## Normative requirements

1. **Use the advertised settings.** Businesses MUST advertise the complete
   set of consent options they support. Platforms decide which choices to
   present to the buyer and when; when presenting a choice, platforms MUST
   use the advertised `description`, `links`, `granted` value, and
   purpose/segment grouping. The `source` field informs platform decisions
   (see [Advertise and confirm](#advertise-and-confirm)) and is not
   user-facing content. Identifiers outside the `dev.ucp.consent.*` namespace
   are opaque handles; platforms MUST NOT infer semantics from such paths
   alone. UCP-defined identifiers carry the semantics established in this
   specification.

2. **Confirm semantics.** The `consent` field is optional on requests;
   omitting it provides no consent update and the business retains its prior
   position. When submitting `consent`, platforms MUST include every advertised
   purpose and segment key, carrying both `granted` and `source` for each.
   Omitting an advertised key within a submitted `consent` map MUST NOT be
   used to signal any value.

3. **Advertised set is authoritative.** Businesses MUST ignore purposes and
   segments in a request that were not advertised in a prior response. Platforms
   MUST NOT prompt for or transmit purposes or segments the business did not
   advertise.

4. **More-specific values win.** For an advertised segment, the segment's
   `granted` value overrides the parent purpose's `granted` for that segment.

5. **Source attribution requires a buyer-stated preference.** Platforms MUST
   set `source: "platform"` only when the `granted` value reflects the buyer's
   stated preference. For choices to which no buyer preference applies,
   platforms MUST echo the advertised `source` unchanged. The protocol does
   not prescribe what counts as a buyer-stated preference; that determination
   is made by the platform under applicable policy.

6. **Per-business attribution.** A consent decision captured with a specific
   business is attributable only to that business; platforms MUST NOT
   propagate it as the basis for `source: "platform"` in a different business's
   request. Broader buyer preferences that are not tied to a specific business
   are independent of per-business decisions and may be applied to each
   business's advertised choices on their own basis.

7. **Persistence and reversibility.** Platforms MAY persist a buyer's prior
   preferences (`source: "platform"`) across interactions with the same
   business and MAY suppress re-presentation of unchanged values. Where
   preferences are persisted, platforms SHOULD give the buyer the ability
   to change them.
