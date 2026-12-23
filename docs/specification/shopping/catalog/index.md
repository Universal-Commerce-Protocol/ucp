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

`condition` describes the condition of the item as sold, including whether it
is offered for resale. It is an optional array of distinct labels from an open
vocabulary:

| Label | Meaning |
| --- | --- |
| `new` | Unused. |
| `used` | Previously used. |
| `refurbished` | Restored to working order by the manufacturer, the Business, or a third party. |
| `secondhand` | Offered as a resale item. Does not, by itself, assert prior use, wear, or refurbishment. |

Labels can describe complementary facts. For example, `["used", "refurbished"]`
states that the item was both used and restored. `["refurbished"]` alone does
not say whether the item was previously used, and `["new", "secondhand"]`
describes an unused item offered for resale. Report only labels supported by
the source data; when that source states a single label, use a one-element
array. An importer may use a default defined by the source format itself;
it should not infer a condition when the source has no such default. For
example:

<!-- ucp:example schema=shopping/types/variant op=read -->
```json
{
  "id": "variant_123",
  "title": "Refurbished phone",
  "description": { "plain": "A previously used phone restored to working order." },
  "price": { "amount": 25000, "currency": "USD" },
  "condition": ["used", "refurbished"]
}
```

`condition` does not describe the item's state when returned or establish
return eligibility, which is governed by the applicable
[return policy](../extensions/return-policy.md#eligibility).

Condition is set per variant because variants of one product can differ (for
example, a new and a refurbished edition of the same phone). Businesses
**SHOULD** set `condition` explicitly on every physical-goods variant,
including `["new"]`. It need not be supplied for non-physical goods, such as
digital goods, gift cards, or services. If the condition is not stated, omit
`condition` rather than sending an empty array or assuming `new`. Platforms
**MUST NOT** reject a variant because it has an unrecognized label or treat
that label as `new`. See [Condition Filter](search.md#condition-filter) for
how to match labels in a catalog request.

{{ schema_fields('types/variant', 'shopping/catalog') }}

### Price

{{ schema_fields('types/price', 'shopping/catalog') }}

### Price Range

{{ schema_fields('types/price_range', 'shopping/catalog') }}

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

A Platform **MUST NOT** load or embed a media URL that does not use the `https`
scheme.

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

### Taxonomy Reference

Products, variants, options, and option values can each carry `taxonomy`: an
array of `{id, value}` references. `id` identifies a vocabulary; `value` is an
opaque concept identifier within that vocabulary. A node can carry several
references, from different vocabularies or from the same vocabulary. A
reference describes the node that carries it. It does not supply a new
selection key or make references from different vocabularies equivalent.

Use an established vocabulary name where one exists (for example,
`google_product_category` or `shopify`). Otherwise use a reverse-domain name
or a URI controlled by the vocabulary owner, such as `com.example.sizing`.
A Business can use its own vocabulary for merchant-specific concepts. UCP
standardizes the reference shape, not the catalog vocabulary or mappings
between vocabularies. Platforms can still display names and labels when they
do not recognize a reference.

`taxonomy` is the replacement for the legacy `categories` field. During the
transition, `categories` remains optional on products and variants. Prefer
`taxonomy` for new integrations. Where an old entry names a known vocabulary,
move its inner `taxonomy` string to `id` and keep its `value`. For an entry
without a vocabulary, use the actual source vocabulary or a merchant-owned
identifier rather than guessing an external taxonomy. See
[Taxonomy Filter](search.md#taxonomy-filter) for the corresponding filter.

{{ schema_fields('types/taxonomy_reference', 'shopping/catalog') }}

### Product Option

`name` is display text in the response language. An option can carry taxonomy
references that describe its axis without standardizing its display name.
Its values can have their own references. In this example both size concepts
come from one merchant-owned vocabulary:

<!-- ucp:example schema=shopping/types/product_option op=read direction=response -->
```json
{
  "name": "Size",
  "taxonomy": [{ "id": "com.example.sizing", "value": "shoe_size" }],
  "values": [
    {
      "id": "size_9_10_5",
      "label": "US M 9 / W 10.5",
      "taxonomy": [
        { "id": "com.example.sizing", "value": "us_m_9" },
        { "id": "com.example.sizing", "value": "us_w_10_5" }
      ]
    }
  ]
}
```

{{ schema_fields('types/product_option', 'shopping/catalog') }}

### Option Value

`label` is display text. If present, the value's `id` identifies the merchant's
selectable value. It is distinct from `taxonomy[].id`, which names a vocabulary.

{{ schema_fields('types/option_value', 'shopping/catalog') }}

### Selected Option

In a response, each `name` in a Variant's `options` matches the `name` of its
option in the enclosing Product's `options` in the same response language.
Use that match to find the option's taxonomy references. Selection still uses
the merchant's option value ID when available, with name and label matching
as before; it does not use external taxonomy identifiers.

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
