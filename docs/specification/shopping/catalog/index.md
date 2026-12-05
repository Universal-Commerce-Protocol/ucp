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

# Catalog Capability

## Overview

The Catalog capability allows platforms to search and browse business product catalogs.
This enables product discovery before checkout, supporting use cases like:

* Free-text product search
* Category and filter-based browsing
* Batch product/variant retrieval by identifier
* Price comparison across variants

## Capabilities

| Capability | Description |
| :--- | :--- |
| [`dev.ucp.shopping.catalog.search`](search.md) | Search for products using query text and filters. |
| [`dev.ucp.shopping.catalog.lookup`](lookup.md) | Retrieve products or variants by identifier. |
| [`dev.ucp.shopping.catalog.feed`](feed.md) | Materialized catalog feeds for offline indexing; extends the common [Feed capability](../../common/feed/index.md) with a record type. |

## Key Concepts

* **Product**: A catalog item with title, description, media, and one or more
  variants.
* **Variant**: A purchasable item with specific option selections (e.g., "Blue /
  Large"), price, and availability.
* **Price**: Price values include both amount (in minor currency units) and
  currency code, enabling multi-currency catalogs.
* **Sale basis**: How quantity is denominated—as whole items (`each`, the
  default) or in a unit of measure such as weight, length, area, volume, or
  time. See [Quantities and units](../../overview/index.md#quantities-and-units).

### Relationship to Checkout

Catalog operations return product and variant IDs that can be used directly in
checkout `line_items[].item.id`. The variant ID from catalog retrieval should match
the item ID expected by checkout.

Catalog responses (pricing, availability, etc.) reflect the Business's current
terms for the given request but are not transactional commitments — checkout
is authoritative. Responses can be session-specific and **SHOULD NOT** be
reused across sessions without re-validation.

## Sale basis and quantity units

`variants[].quantity_unit` advertises a variant's sale basis before a
transaction. The descriptor follows the shared
[quantities and units](../../overview/index.md#quantities-and-units) contract. Its
absence advertises the default `each` basis; the Business advertises a
non-`each` basis by including the descriptor.

The catalog is where the Platform learns the sale basis before transacting:
`unit` and `scale` define how quantities are denominated, and an optional
[`increment`](../../overview/index.md#ordering-increment) advertises the ordering
granularity the Business sells in, letting the Platform build quantity
steppers and validate input before submission. A Business selling bananas by
the pound in quarter-pound multiples advertises
`{ "unit": "LBR", "scale": 2, "display_text": "lb", "increment": 25 }`.

The sale basis is not limited to physical measure: metered offerings —
parking by the minute, labor by the hour — use the same descriptor (`MIN`,
`HUR`) with the same contract.

`variants[].id` identifies the purchasable variant; `quantity_unit` defines the
denomination and granularity used to order it.
Bananas whose `quantity_unit` is
`{ "unit": "LBR", "scale": 2, "display_text": "lb" }` are sold in
hundredth-of-a-pound steps, so a `quantity` of `150` represents 1.50 lb.

### Distinction from unit price

`quantity_unit` and a variant's [`unit_price`](#variant) answer different
questions and are set independently:

* `quantity_unit` is the **sale basis** — the unit `quantity` is counted in and
  `price` is quoted in.
* `unit_price` is a **display comparator** — a derived "price per standard
  measure" (for example, per 100 mL) for shelf-style comparison. Its `measure`
  is the packaging or content quantity of the variant and its `reference` is the
  comparison denominator.

The unit fields in `quantity_unit`, `unit_price.measure`, and
`unit_price.reference` follow the shared
[quantities and units](../../overview/index.md#quantities-and-units) contract. The two
unit-price fields use the shared measure type, so their integer `value` fields
are step counts. The Business **MAY** provide `quantity_unit`, `unit_price`,
both, or neither on a variant.

To keep the display comparator defined, the Business **MUST** use a positive
integer for both `unit_price.measure.value` and `unit_price.reference.value`.
The Business **MUST** set `unit_price.currency` equal to `price.currency`.
Within `unit_price`, the Business **MUST** use identical values for
`measure.unit` and `reference.unit`. The Business **MAY** use different `scale`
values for those measures. The Business **MUST NOT** perform cross-unit or
currency conversion as part of the unit-price calculation. Each measure
represents its integer `value × 10^-scale` in the common unit. The Business
**MUST** compute the comparator from `price.amount` and those scaled values:

```text
(price.amount / (measure.value × 10^-measure.scale)) × (reference.value × 10^-reference.scale)
```

The Business **MUST** round the result once to the currency's minor units
according to its pricing rules and return it as `unit_price.amount`. The
returned `unit_price.amount` is authoritative. The Platform **MUST NOT**
recompute it or substitute its own result.

The same-unit and same-currency rules are semantic invariants. JSON Schema
validates the corresponding fields independently and does not enforce either
equality.

For example, a 50 m cable spool sold by `each` can omit `quantity_unit` while
carrying a `unit_price` per metre. Its `measure` can be
`{ "value": 5000, "unit": "MTR", "scale": 2, "display_text": "m" }` and its
`reference` can be
`{ "value": 1, "unit": "MTR", "display_text": "m" }`. Both measures use
`MTR`; they represent 50 m and 1 m respectively without cross-unit conversion.

On transaction lines, presence marks the role: the Business **MUST** echo
`unit_price` on any line whose pricing basis differs from its sale basis (see
[Checkout — pricing basis](../checkout/index.md#quantity-and-sale-basis)). A
catalog-only `unit_price`, like this spool's per-metre figure, is a display
comparator; a line-level one carries the rate the charge is computed from.

### Example: a good sold by weight

A `get_product` response for bananas sold by the pound. The variant advertises
`quantity_unit`
`{ "unit": "LBR", "scale": 2, "display_text": "lb", "increment": 25 }` and a
`price` of `79` — $0.79 per whole pound, sold in 0.25-lb multiples:

<!-- ucp:example schema=shopping/catalog_lookup op=get_product -->
```json
{
  "ucp": { "version": "{{ ucp_version }}" },
  "product": {
    "id": "prod_bananas",
    "title": "Bananas",
    "description": { "plain": "Fresh bananas sold by the pound." },
    "price_range": {
      "min": { "amount": 79, "currency": "USD" },
      "max": { "amount": 79, "currency": "USD" }
    },
    "variants": [
      {
        "id": "var_bananas",
        "title": "Bananas",
        "description": { "plain": "Fresh bananas sold by the pound." },
        "price": { "amount": 79, "currency": "USD" },
        "quantity_unit": { "unit": "LBR", "scale": 2, "display_text": "lb", "increment": 25 },
        "availability": { "available": true }
      }
    ]
  }
}
```

## Shared Entities

### Context

Location and market context for catalog operations. All fields are optional
hints for relevance and localization. Platforms MAY geo-detect context from
request headers.

Context signals are provisional—not authoritative data. Businesses SHOULD use
these values when verified inputs (e.g., shipping address) are absent, and MAY
ignore or down-rank them if inconsistent with higher-confidence signals
(authenticated account, risk detection) or regulatory constraints (export
controls). Eligibility and policy enforcement MUST occur at checkout time using
binding transaction data.

Businesses determine market assignment—including currency—based on context
signals. Price filter values are denominated in `context.currency`; when
the presentment currency differs, businesses SHOULD convert before applying
(see [Price Filter](search.md#price-filter)). Response prices include
explicit currency codes confirming the resolution.

When `context.eligibility` claims are present, Businesses that accept them
**MAY** adjust `price` / `list_price` directly for strikethrough display and
**MAY** use `messages` with `code: "eligibility_benefit"` to attribute the
adjustment to a specific claim.

{{ schema_fields('types/context', 'shopping/catalog') }}

### Signals

Environment data provided by the platform to support authorization
and abuse prevention. Signal values MUST NOT be buyer-asserted claims. See
[Signals](../../overview/index.md#signals) for details and privacy requirements.

{{ schema_fields('types/signals', 'shopping/catalog') }}

### Attribution

Platform-provided referral and conversion-event context — campaign IDs,
click identifiers, and source/medium markers communicated by the platform.
See [Attribution](../../overview/index.md#attribution) for details and consent
requirements.

{{ schema_fields('types/attribution', 'shopping/catalog') }}

### Product

A catalog item representing a sellable item with one or more purchasable variants.

`media` and `variants` are ordered arrays. Businesses **SHOULD** return the
most relevant variant and media item first — default for lookups, best match
based on query and context for search. Platforms **SHOULD** treat the first
media item they present as featured.

{{ schema_fields('types/product', 'shopping/catalog') }}

### Variant

A purchasable item with specific option selections, price, and availability.

In lookup responses, each variant carries an `inputs` array for correlation:
which request identifiers resolved to this variant, and whether the match
was `exact` or `featured` (server-selected). See
[Client Correlation](lookup.md#client-correlation) for details.

`media` is an ordered array. Businesses **SHOULD** return the featured variant
media item as the first element. Platforms **SHOULD** treat the first media
item they present as featured.

{{ schema_fields('types/variant', 'shopping/catalog') }}

#### Pricing state

!!! note "Proposed — requires a TC-approved Enhancement Proposal"
    The pricing-state model in this section is a **prototype** responding to
    UCP issue #877 ("price on request"). It is not part of the released
    specification: core schema changes require an Enhancement Proposal and
    Technical Council approval before implementation.

A variant's `pricing` object is a **response-scoped disclosure statement**,
not a permanent SKU characteristic or a buyer authorization. The Business
chooses a response appropriate for the caller; the Platform must enforce its
own authenticated entitlement and agreed pricing-profile support.

| `pricing.mode` | Meaning | Selling `price` |
|---|---|---|
| absent / `public` | Ordinary public advertised selling price. | REQUIRED |
| `buyer_specific` | Price disclosure is restricted to an entitled caller, even if the same list price is shared by many entitled buyers. | MAY be absent while unresolved; MAY be present only in an appropriately restricted response |
| `quote_required` | The caller is permitted to know that a quotation is required. | FORBIDDEN |
| `contract_only` | Commercial pricing requires an applicable contract or negotiated terms, rather than an ordinary listed price available following a disclosure-only gate. | FORBIDDEN |
| `undisclosed` | **Disclosure-neutral**: the Business is not revealing whether a listed price becomes available after entitlement, or whether a quotation is needed. | FORBIDDEN |

The additional `undisclosed` mode addresses the privacy finding reported by
AirShelf in [#969](https://github.com/Universal-Commerce-Protocol/ucp/issues/969#issuecomment-6599693166).
For example, if an anonymous caller must not learn which products appear on
an NDA-gated price list, the Business should return `undisclosed` for both
price-list and quote-only products. It **MUST NOT** attach `price`,
`unit_price`, `list_price`, `pricing.reason`, or
`pricing.next_step` to an `undisclosed` variant (schema enforced).
It must also avoid leaking that distinction through other descriptions,
metadata, availability, message codes, result ordering, filters, or aggregates
(not schema-enforced). The neutral state does **not** promise that signing in
or accepting an NDA will produce a price.

A **disclosure-only NDA** protecting a seller's common price list is not a
commercial negotiated-price contract. After a buyer is entitled to see that
list, `buyer_specific` plus `price` is the candidate response; to an
anonymous caller who is allowed to know list membership,
`buyer_specific` without price is permissible. Where list membership is
private, use `undisclosed` instead. Reserve `contract_only` for an
unresolved *commercial pricing contract* (not the mere existence of an NDA).
A seller that cannot safely distinguish these without revealing policy must
choose a neutral response; JSON Schema cannot decide its disclosure policy.

For a synthetic single-SKU NDA case, the anonymous Catalog Product record
when membership is private is:

<!-- ucp:example schema=shopping/types/product op=read -->
```json
{
  "id": "prod-nda",
  "title": "Subscription",
  "description": { "plain": "Enterprise software" },
  "variants": [
    {
      "id": "v-nda",
      "title": "Subscription",
      "description": { "plain": "Enterprise software" },
      "pricing": { "mode": "undisclosed" }
    }
  ]
}
```

The *same* variant in a Product record returned to a fully entitled caller,
**only after** authentication and pricing-profile support are established,
may be:

<!-- ucp:example schema=shopping/types/product op=read -->
```json
{
  "id": "prod-nda",
  "title": "Subscription",
  "description": { "plain": "Enterprise software" },
  "price_range": {
    "min": { "amount": 100000, "currency": "USD" },
    "max": { "amount": 100000, "currency": "USD" }
  },
  "variants": [
    {
      "id": "v-nda",
      "title": "Subscription",
      "description": { "plain": "Enterprise software" },
      "pricing": { "mode": "buyer_specific" },
      "price": { "amount": 100000, "currency": "USD" }
    }
  ]
}
```

A Product may have a genuinely public **free** variant (`price.amount = 0`) next
to an `undisclosed` variant that has no selling price in the anonymous
response. If the Business intends to advertise the free offer through UCP,
it should not suppress that public zero merely to make all variants look
unpriced. The public zero is a real eligible price; the neutral variant
is **not** free. When this Product includes a partial `price_range`,
`min` and `max` are both zero **only for the publicly priced subset**.
The range may instead be omitted because not every variant is priced.
Neither representation claims that the undisclosed offer is free or that
the Product's overall commercial options are limited to zero.

A generic "Sign-in is available" affordance can remain disclosure-neutral
if it is offered consistently across products regardless of NDA price-list
membership and does not imply that signing in reveals an amount or annual
pricing. Do not emit a product-specific `price_on_request` message for
an `undisclosed` variant: it leaks whether quoting is necessary.
Such presentation and message consistency are **behavioral privacy
requirements**, not invariants JSON Schema can verify. This proposal
introduces no portable sign-in message code or pricing-outcome promise.

A different SKU in the anonymous response can also use `undisclosed`,
yet transition to `quote_required` once the caller is entitled. Thus the
anonymous mode does not expose the seller's private price-list membership.

**Legacy and restricted-price safety:** a priced `buyer_specific` record
can pass the old Variant schema because older validators ignore the unknown
`pricing` property. Validation therefore does not prevent an old Platform
from treating that price, `unit_price`, or `price_range` as public.
Before returning any restricted price or derived aggregate, the Business
**MUST** independently establish caller entitlement and explicit support
for the revised pricing semantics. A disclosure message or
`pricing.mode` alone is not evidence of client understanding. If either
requirement is absent, fail closed: omit restricted prices from that
consumer's response, return only genuinely public data where safe, or use
an existing supported denial/negotiation path. **Do not** send a malformed
public-price record in an attempt to disguise it; the exact UCP capability
negotiation and migration signal remain a TC decision. Platforms **MUST**
suppress buyer-specific prices and aggregates without their own verified
authorization and profile negotiation, and must partition caches by the
authenticated buyer, entitlement revision, capabilities and freshness.
Transport caches and logs must not redistribute restricted price data.

`mode` remains an open vocabulary. Unknown modes remain structurally
valid, but an unaware Platform **MUST NOT** display their amounts,
filter/sort numerically on them, or treat a missing amount as zero.
`next_step: "request_quote"` is only a prototype availability hint; it
does not establish a quote endpoint, and must not be used on an
`undisclosed` record. Likewise, an automatic `price_on_request` message
can leak whether a hidden item requires a quote and must not accompany a
privacy-neutral response. `list_price` is a reference figure, not the
selling price, and `unit_price` requires a selling `price`.

How a product becomes purchasable is outside this proposal. Identity
linking, quote formation (#929/#930), and accepted-term handoff (#845)
remain separate interfaces and governance decisions. The proposal does
not guarantee end-to-end seller/platform interoperability or protect
information against every side channel.

<!-- ucp:example schema=shopping/catalog_lookup op=get_product -->
```json
{
  "ucp": { "version": "{{ ucp_version }}" },
  "product": {
    "id": "prod_industrial_printer",
    "title": "Industrial Printer",
    "description": { "plain": "High-volume printer, available in standard and custom-enterprise configurations." },
    "price_range": {
      "min": { "amount": 1000000, "currency": "USD" },
      "max": { "amount": 1000000, "currency": "USD" }
    },
    "variants": [
      {
        "id": "var_industrial_printer_standard",
        "title": "Standard configuration",
        "description": { "plain": "Stocked configuration with a published price." },
        "price": { "amount": 1000000, "currency": "USD" }
      },
      {
        "id": "var_industrial_printer_custom",
        "title": "Custom enterprise configuration",
        "description": { "plain": "Built-to-order configuration priced on quoted terms." },
        "pricing": { "mode": "quote_required", "next_step": "request_quote" }
      }
    ]
  }
}
```

### Price

{{ schema_fields('types/price', 'shopping/catalog') }}

### Price Range

{{ schema_fields('types/price_range', 'shopping/catalog') }}

When every variant has an ordinary/public or resolved buyer-specific selling
price, `price_range` remains required. If a variant has no price or uses an
unrecognized mode, `price_range` **MAY** be omitted. When present it **MUST**
aggregate only eligible selling prices for this response, without zero-filling
missing amounts; a partial range describes the priced subset, not every
variant. When no eligible price exists, no usable selling range exists.

A Platform that does not understand a mode **MUST** suppress or recompute a
received range rather than assume that every included amount is usable.
JSON Schema validates structure, not arithmetic or a consumer's understanding
of extension modes. The schema forbids either range when no variant carries
a numeric price; behavioral rules additionally govern numeric but unusable
unknown-mode amounts. `list_price_range` remains a reference-price range,
never a substitute for a selling price, and follows the same context isolation.
Product-based feed representations inherit these rules; this does not claim
that a proposed feed capability has been adopted.

### Media

One logical media item on a Product or Variant — such as an image, a video, or
a 3D model. A media item is a resource the Platform renders: `url` identifies
it, `sources` lists alternate renditions of it, `preview` is a still the
Platform can show before or instead of it, and `width` and `height` are its
intrinsic pixel dimensions. The `width` and `height` on `preview` and on each
`sources` entry are the pixel dimensions of that still or rendition.

`type` is an open string with four well-known values: `image`, `video`,
`external_video`, and `model_3d`. A Platform **MUST NOT** reject a product or
response because it does not recognize a media item's `type`. It **MAY**
present such an item from `preview` and `name`, or omit it. Recognizing a
`type` only enables type-specific presentation.

A Platform **MAY** refuse to load or embed a media URL that does not use the
`https` scheme.

A Platform selects a rendition from `sources` by `mime_type` and dimensions. A
Business that provides `sources` **SHOULD** include the rendition at `url`.

{{ schema_fields('types/media', 'shopping/catalog') }}

#### Image

`url` is a directly displayable image. `sources`, when present, lists alternate
encodings and sizes of it — for example `image/avif`, `image/webp`, and
`image/jpeg`, or width variants for responsive layout. The Business **SHOULD**
make `url` the most broadly decodable rendition, because a Platform that does
not select from `sources` loads `url` directly.

{{ schema_fields('types/media_image', 'shopping/catalog') }}

#### Video

`url` is a playable rendition of the video: a progressive file or an
adaptive-streaming manifest. `sources`, when present, lists alternate
renditions and manifests.

{{ schema_fields('types/media_video', 'shopping/catalog') }}

#### External Video

A video presented through a third-party player. `url` is the player, which the
Platform embeds; a video the Business serves as files from any origin,
including a CDN, is `video`. A Platform that does not embed third-party players
presents `preview` or omits the item.

A Platform that embeds the player **MUST** isolate it from the Platform's
authority: no Platform credentials, no access to Platform APIs or agent tools,
no protocol messaging privileges, and no navigation of the host application.
Before embedding, it **MUST** decline the item unless `url` is an absolute
`https` URL without userinfo that is not same-site with the Platform. On the
web, the player is one iframe whose `src` is `url`, sandboxed and
credentialless, granting only the capabilities the player needs:

```html
<iframe sandbox="allow-scripts allow-same-origin" allow="fullscreen" credentialless src="https://videos.example.com/embed/123"></iframe>
```

See
[Iframe Sandbox Attributes](../../embedded-protocol.md#iframe-sandbox-attributes)
and [Credentialless Iframes](../../embedded-protocol.md#credentialless-iframes).

{{ schema_fields('types/media_external_video', 'shopping/catalog') }}

#### 3D Model

`url` is the primary model file, such as GLB. `sources`, when present, lists
alternate formats such as glTF and USDZ.

{{ schema_fields('types/media_model_3d', 'shopping/catalog') }}

### Product Option

{{ schema_fields('types/product_option', 'shopping/catalog') }}

### Option Value

{{ schema_fields('types/option_value', 'shopping/catalog') }}

### Selected Option

{{ schema_fields('types/selected_option', 'shopping/catalog') }}

### Rating

{{ schema_fields('types/rating', 'shopping/catalog') }}

### Policy

Policies (return/refund terms, warranty, and the like) that apply to the
products in a catalog response. JSONPath targets in `applies_to` are
relative to the response root — `$.products[N]` for search and batch lookup,
`$.product` for get_product. See [Policies](../../overview/index.md#policies) for the full model.

{{ schema_fields('types/policy', 'shopping/catalog') }}

## Actions

Catalog Search, batch Lookup, and successful Get Product responses can include
extension-defined Actions. In Catalog, an Action is outstanding work that gates
the effect its type defines, which may affect which products the Business
returns or how the Platform handles them.

Search, batch Lookup, and successful Get Product are independent Catalog
operations; their responses do not share a containing-resource lifetime. The
Business **MAY** use the same Action `id` in separate responses; that equality
does not identify the same work. A concrete Action-type contract **MAY** define
stronger correlation for its instances.

For Search and batch Lookup, the Business decides whether to return zero, some,
or all otherwise relevant products under the Action-type contract and its own
policy. A Message can point to the Action to explain the response. Successful
Get Product still includes `product`; its existing error response is unchanged.

After processing an Action, the Platform performs a fresh Catalog operation and
the later Business response is authoritative. Catalog defines no Action
lifecycle, polling, or resume behavior; a concrete Action-type contract **MAY**
define those behaviors for processing its instances. The common shape and rules
are defined in [Overview — Actions](../../overview/index.md#actions).

For example, this Search response returns no products and explains that age
verification may affect the results:

<!-- ucp:example schema=shopping/catalog_search op=search -->
```json
{
  "ucp": {...},
  "products": [],
  "actions": {
    "com.example.identity.age_verification": [
      {
        "id": "age-check-1"
      }
    ]
  },
  "messages": [
    {
      "type": "info",
      "code": "age_verification_required",
      "content": "Complete age verification to see age-restricted products matching your search.",
      "path": "$.actions['com.example.identity.age_verification'][0]"
    }
  ]
}
```

Returning zero products is one Business choice; returning a subset or the full
result set is also conformant. The Action type and Message code are illustrative;
Catalog defines neither.

## Messages and Error Handling

All catalog responses include an optional `messages` array that allows businesses
to provide context about errors, warnings, or informational notices.

### Message Types

Messages communicate business outcomes and provide context:

| Type | When to Use | Example Codes |
| :--- | :--- | :--- |
| `error` | Business-level errors | `NOT_FOUND`, `OUT_OF_STOCK`, `REGION_RESTRICTED` |
| `warning` | Important conditions affecting purchase | `DELAYED_FULFILLMENT`, `FINAL_SALE` |
| `info` | Additional context without issues | `PROMOTIONAL_PRICING`, `LIMITED_AVAILABILITY` |

Warnings with `presentation: "disclosure"` carry notices (e.g., allergen
declarations, safety warnings) that platforms must not hide or dismiss. See
[Warning Presentation](../checkout/index.md#warning-presentation) for the full
rendering contract.

**Note**: Most catalog errors use `severity: "recoverable"` - agents
handle them programmatically (retry, inform user, show alternatives).
`get_product` returns `severity: "unrecoverable"` when an identifier
doesn't resolve; agents MUST NOT retry the same `id` (see the
[REST](rest.md#product-not-found) and [MCP](mcp.md#product-not-found)
examples).

#### Message (Error)

{{ schema_fields('types/message_error', 'shopping/catalog') }}

#### Message (Warning)

{{ schema_fields('types/message_warning', 'shopping/catalog') }}

#### Message (Info)

{{ schema_fields('types/message_info', 'shopping/catalog') }}

### Common Scenarios

#### Empty Search

When search finds no matches, return an empty array without messages.

<!-- ucp:example schema=shopping/catalog_search op=search -->
```json
{
  "ucp": {...},
  "products": []
}
```

This is not an error - the query was valid but returned no results.

#### Backorder Warning

When a product is available but has delayed fulfillment, return the product with
a warning message. Use the `path` field to target specific variants.

<!-- ucp:example schema=shopping/catalog_search op=search -->
```json
{
  "ucp": {...},
  "products": [
    {
      "id": "prod_xyz789",
      "title": "Professional Chef Knife Set",
      "description": { "plain": "Complete professional knife collection." },
      "price_range": {
        "min": { "amount": 29900, "currency": "USD" },
        "max": { "amount": 29900, "currency": "USD" }
      },
      "variants": [
        {
          "id": "var_abc",
          "title": "12-piece Set",
          "description": { "plain": "Complete professional knife collection." },
          "price": { "amount": 29900, "currency": "USD" },
          "availability": { "available": true }
        }
      ]
    }
  ],
  "messages": [
    {
      "type": "warning",
      "code": "delayed_fulfillment",
      "path": "$.products[0].variants[0]",
      "content": "12-piece set on backorder, ships in 2-3 weeks"
    }
  ]
}
```

Agents can present the option and inform the user about the delay. The `path`
field uses RFC 9535 JSONPath to target specific components.

#### Identifiers Not Found

When requested identifiers don't exist, return success with the found products
(if any). The response MAY include informational messages indicating which
identifiers were not found.

<!-- ucp:example schema=shopping/catalog_lookup op=lookup -->
```json
{
  "ucp": {...},
  "products": [],
  "messages": [
    {
      "type": "info",
      "code": "not_found",
      "content": "prod_invalid"
    }
  ]
}
```

Agents correlate results using the `inputs` array on each variant. See
[Client Correlation](lookup.md#client-correlation).

#### Product Disclosure

When a product requires a disclosure (e.g., allergen notice, safety warning),
return it as a warning with `presentation: "disclosure"`. The `path` field targets the
relevant component in the response — when it targets a product, the
disclosure applies to all of its variants.

<!-- ucp:example schema=shopping/catalog_search op=search -->
```json
{
  "ucp": {...},
  "products": [
    {
      "id": "prod_nut_butter",
      "title": "Artisan Nut Butter Collection",
      "description": { "plain": "Assorted artisan nut butters." },
      "price_range": {
        "min": { "amount": 1299, "currency": "USD" },
        "max": { "amount": 1499, "currency": "USD" }
      },
      "variants": [
        {
          "id": "var_almond",
          "title": "Almond Butter",
          "description": { "plain": "Smooth almond butter." },
          "price": { "amount": 1299, "currency": "USD" },
          "availability": { "available": true }
        },
        {
          "id": "var_cashew",
          "title": "Cashew Butter",
          "description": { "plain": "Creamy cashew butter." },
          "price": { "amount": 1499, "currency": "USD" },
          "availability": { "available": true }
        }
      ]
    }
  ],
  "messages": [
    {
      "type": "warning",
      "code": "allergens",
      "path": "$.products[0]",
      "content": "**Contains: tree nuts.** Produced in a facility that also processes peanuts, milk, and soy.",
      "content_type": "markdown",
      "presentation": "disclosure",
      "image_url": "https://merchant.com/allergen-tree-nuts.svg",
      "url": "https://merchant.com/allergen-info"
    }
  ]
}
```

See [Warning Presentation](../checkout/index.md#warning-presentation) for the
full rendering contract.

## Scopes

The Catalog Search and Catalog Lookup capabilities define the following
well-known scopes for user-authenticated access:

| Scope | Description |
| :--- | :--- |
| `dev.ucp.shopping.catalog.search:read` | Search on behalf of the authenticated user — personalized results, member pricing, gated inventory. |
| `dev.ucp.shopping.catalog.lookup:read` | Lookup on behalf of the authenticated user — personalized pricing or availability for specific products. |

Scope declaration, derivation, and rules for extending this set with
custom scopes are defined in [Identity Linking — Scopes](../../common/identity-linking/index.md#scopes).

[Catalog Feed](feed.md) access is Platform-level; no user-authenticated scope
is defined for it (see the common
[Feed capability](../../common/feed/index.md#scopes)).

## Transport Bindings

The capabilities above are bound to specific transport protocols:

* [REST Binding](rest.md): RESTful API mapping.
* [MCP Binding](mcp.md): Model Context Protocol mapping via JSON-RPC.

[Catalog Feed](feed.md) is document-based and defines no transport binding; a
Platform fetches the endpoint and documents defined by the common
[Feed capability](../../common/feed/index.md) directly.
