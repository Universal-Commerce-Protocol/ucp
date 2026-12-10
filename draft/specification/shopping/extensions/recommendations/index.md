# Catalog Recommendations Extension

- **Capability Name:** `dev.ucp.shopping.catalog.recommendations`
- **Extends:** `dev.ucp.shopping.catalog.search`

## Overview

The Catalog Recommendations extension lets a Platform ask a Business for items related to catalog items the Platform already knows: items that resemble a product the Buyer is viewing, items that go with a product or a cart, and a replacement for an item that is unavailable. The Business owns the judgment of what is related; this extension defines how a Platform asks for it and what the answer guarantees.

This extension adds two fields to the Catalog Search request:

- `relation`: the relation the results bear to the references (`similar`, `complementary`, or `substitute`). When `relation` is omitted, the request is a regular search.
- `references`: the anchors for the request. Each reference carries one anchor kind; this extension defines `id`, a product or variant in the Business's catalog, and a Business advertises which kinds it accepts for each relation and for regular search. When `relation` is omitted, references (if advertised in `config.search`) act as ranking inputs; when `relation` is present, references are the subject the results relate to.

Responses are ordinary Catalog Search responses. Every returned item is a `products[]` entry, so other extensions that enrich Catalog Search results (for example, [Fulfillment](https://ucp.dev/draft/specification/shopping/extensions/fulfillment/index.md)) apply to recommended items without further composition.

**Dependencies:**

- Catalog Search (`dev.ucp.shopping.catalog.search`).

## Discovery

Support for each relation varies by Business: recommendations often run on a separate merchandising service, and substitution is common in grocery, pharmacy, and B2B catalogs. A Business declares the extension and advertises its supported anchored relations in `config.relations`, its search ranking-input support in `config.search`, or both:

```json
{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.shopping.catalog.recommendations": [
        {
          "version": "draft",
          "extends": "dev.ucp.shopping.catalog.search",
          "spec": "https://ucp.dev/draft/specification/shopping/extensions/recommendations",
          "schema": "https://ucp.dev/draft/schemas/shopping/catalog_recommendations.json",
          "config": {
            "search": { "references": { "id": { "max": 1 } } },
            "relations": {
              "similar": { "references": { "id": { "max": 2 } } },
              "complementary": { "references": { "id": { "max": 20 } } },
              "substitute": {}
            }
          }
        }
      ]
    }
  }
}
```

In `config.relations`, a Business lists the anchored relations it answers. In `config.search`, it advertises the anchor kinds regular search accepts as ranking inputs; when `config.search` is absent, regular search accepts no references. Under each entry in `config.relations` and under `config.search`, `references` lists the anchor kinds the Business accepts and how many of each it processes per request; when `references` is absent, the entry accepts `id`, one per request. A kind that is not listed is not accepted, so a Platform never sends a reference speculatively. A Business declaring the extension advertises at least one of `config.search` or `config.relations`; a Business that supports neither does not declare the extension.

A Platform that supports the extension declares it in its own profile without `config`. The extension is active only when both parties declare it and Catalog Search is in the negotiated intersection (see [Intersection Algorithm](https://ucp.dev/draft/specification/overview/#intersection-algorithm)). A Platform reads `config.relations` and `config.search` from the profile it already fetches, so it knows before calling which relations and search reference inputs it can use.

### Configuration

Relations and search reference support this Business advertises.

| Name      | Type                          | Requirement | Description                                                                                                                                                                                         |
| --------- | ----------------------------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| search    | Reference Policy              | Optional    | Anchor kinds regular search (when `relation` is omitted) accepts as ranking inputs. Absent means regular search accepts no references.                                                              |
| relations | Map[string, Reference Policy] | Optional    | Supported anchored relations, keyed by the value a Platform sends in `relation` (e.g., `similar`, `complementary`, `substitute`). A Platform MUST NOT send a `relation` value absent from this map. |

`config.search` and each entry in `config.relations` is a reference policy. An empty object means the entry accepts `id`, one per request.

Policy for accepted anchor kinds under one supported relation or regular search. An empty object means the entry accepts `id`, one per request.

| Name       | Type                                                        | Requirement | Description                                                                                                                                                                                                                                                                                                                                                                    |
| ---------- | ----------------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| references | [Reference Policy References](#reference-policy-references) | Optional    | Anchor kinds this Business accepts for this relation or regular search, keyed by kind, each with its limits. Absent means `id` with `max` 1. A kind that is absent is not accepted; a reference of an unlisted kind is dropped with an informational `unsupported_reference` message. Kinds listed together MAY appear together in one request, each bounded by its own `max`. |

#### Reference Policy References

| Name | Type                  | Requirement | Description                                                                                                                                                                                          |
| ---- | --------------------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id   | Reference Kind Policy | Optional    | Limits for one anchor kind under one relation or regular search. Extensions that define a kind MAY add kind-specific fields (for example accepted media types and a byte limit for an inline image). |

Each entry in `references` is the policy for one anchor kind under that relation or regular search. For `substitute`, a Business **SHOULD** set `id` `max` above `1` only when it supports joint-set substitution, since flat `products[]` does not correlate replacements to individual references.

Limits for one anchor kind under one relation or regular search. Extensions that define a kind MAY add kind-specific fields (for example accepted media types and a byte limit for an inline image).

| Name | Type    | Requirement | Description                                                                                                                                                                                                           |
| ---- | ------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| max  | integer | Optional    | Maximum references of this kind the Business processes per request. When a request carries more, the Business processes the first `max` in request order and includes an informational `batch_limit_applied` message. |

## Schema

Catalog search request extended with an optional relation and anchor references.

| Name        | Type                                                                                      | Requirement | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ----------- | ----------------------------------------------------------------------------------------- | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| query       | string                                                                                    | Optional    | Free-text search query.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| context     | [Context](/draft/specification/reference/#context)                                        | Optional    | Provisional buyer signals for relevance and localization—not authoritative data. Businesses SHOULD use these values when verified inputs (e.g., shipping address) are absent, and MAY ignore or down-rank them if inconsistent with higher-confidence signals (authenticated account, risk detection) or regulatory constraints (export controls). Eligibility and policy enforcement MUST occur at checkout time using binding transaction data. Context SHOULD be non-identifying and can be disclosed progressively—coarse signals early, finer resolution as the session progresses. Higher-resolution data (shipping address, billing address) supersedes context. |
| signals     | [Signals](/draft/specification/reference/#signals)                                        | Optional    | Environment data provided by the platform to support authorization and abuse prevention. Values MUST NOT be buyer-asserted claims — platforms provide signals based on direct observation or independently verifiable third-party attestations. All signal keys MUST use reverse-domain naming to ensure provenance and prevent collisions when multiple extensions contribute to the shared namespace.                                                                                                                                                                                                                                                                 |
| attribution | [Attribution](/draft/specification/shopping/checkout/#attribution)                        | Optional    | Platform-emitted referral and conversion-event context — campaign identifiers, click IDs, source/medium markers, etc. The same parameters platforms communicate via URL query parameters in browser-based flows.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| filters     | [Search Filters](/draft/specification/shopping/catalog/search/#search-filters)            | Optional    | Filter criteria to narrow search results. All specified filters combine with AND logic.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| pagination  | [Pagination Request](/draft/specification/reference/#pagination-request)                  | Optional    | Pagination parameters for requests.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| relation    | string                                                                                    | Optional    | Relation the results bear to `references`. Well-known values: `similar`, `complementary`, `substitute`. When omitted, the request is a regular search where `references` (if accepted under `config.search`) act as ranking inputs and anchors are not excluded. A Platform MUST NOT send a `relation` value unless the Business lists it in `config.relations`. A Business MUST NOT ignore `relation`; an unadvertised value yields an `unsupported_relation` error message, never a general search.                                                                                                                                                                   |
| references  | Array\[[Reference](/draft/specification/shopping/extensions/recommendations/#reference)\] | Optional    | Anchors for the request. When `relation` is omitted (regular search), they are ranking inputs combined with `query` when the Business supports the combination (otherwise it reports the input it did not use with an informational `unsupported_combination` message), and anchors are not excluded. When `relation` is present, they are the subject: results bear that relation to them and catalog anchors are never returned. Each reference carries one anchor kind; which kinds a Business accepts is advertised in `config.search.references` (when `relation` is omitted) and `config.relations.<relation>.references` (when `relation` is present).           |

### Reference

One anchor for the request. Carries exactly one anchor kind. This extension defines `id`. Other extensions define further kinds as additional properties and SHOULD name them with reverse-domain keys; a Business advertises the kinds it accepts in `config.relations` and `config.search`. A reference whose kind the Business does not accept is dropped with an informational `unsupported_reference` message.

| Name | Type   | Requirement | Description                                                                               |
| ---- | ------ | ----------- | ----------------------------------------------------------------------------------------- |
| id   | string | Optional    | Product or variant identifier. Resolution follows Catalog Lookup's supported identifiers. |

## Relations

| `relation`      | Returns                                                        |
| --------------- | -------------------------------------------------------------- |
| `similar`       | Alternatives that resemble the anchors ("more like this")      |
| `complementary` | Items that go with the anchors (cross-sell, basket completion) |
| `substitute`    | Replacements for the anchors, for the same need                |

A request names the relation it wants in `relation`; a Business advertises the anchored relations it answers in `config.relations`. When `relation` is omitted, the request is a regular [Catalog Search](https://ucp.dev/draft/specification/shopping/catalog/search/index.md), and any `references` advertised in `config.search` act as ranking inputs and anchors are not excluded.

The vocabulary is open. A Business **MAY** support additional anchored relations, and lists every value it supports in `config.relations`.

A relation is defined by what its results are to the references, independently of the operation that requests it. This version requests relations on Catalog Search, where the results are a ranked, paginated list. A later version **MAY** request the same relations on Catalog Lookup and Get Product, returning related items alongside the products those operations resolve, with the same values and the same `config.relations`; a Business's declaration carries over unchanged.

## Rules

In these rules, `messages[].path` targets the search request object (for example, `$.query`, `$.relation`, or `$.references[0]`).

1. **Negotiation**: A Platform **MUST NOT** send `relation` unless this extension is active and the value is a key of `config.relations`. A Platform **MUST NOT** send a reference of a kind the Business has not advertised — in `config.relations.<relation>.references` when `relation` is present, or in `config.search.references` when `relation` is omitted — nor more references of a kind than its `max`.
1. **Pairing**: When `relation` is `similar`, `complementary`, or `substitute`, `references` **MUST** contain at least one reference; results bear the relation to the references as a joint anchor set, and the response does not correlate results to individual references. When `relation` is omitted, `references` are ranking inputs combined with `query` when the Business supports the combination (see Ignored Inputs), anchors are not excluded, and the request follows the [Search Inputs](https://ucp.dev/draft/specification/shopping/catalog/search/#search-inputs) requirements. A Business **MUST** reject a request that violates this rule using the binding's invalid-request mechanism, never with an empty or general result.
1. **Anchor Kinds**: Each reference carries exactly one anchor kind. This extension defines `id`, which names a product or variant in the Business's catalog. Other extensions define further kinds as additional reference properties and **SHOULD** name them with reverse-domain keys (for example, `com.example.image`), so that independently authored kinds cannot collide. A Business advertises the kinds it accepts in `config.relations.<relation>.references` (per relation) and in `config.search.references` (for regular search). A reference whose kind the Business has not advertised for that relation or regular search is dropped, and the Business **MUST** include an informational `unsupported_reference` message whose `path` points at it.
1. **Resolution**: An `id` resolves as defined by Catalog Lookup's [Supported Identifiers](https://ucp.dev/draft/specification/shopping/catalog/lookup/#supported-identifiers). An `id` that does not resolve is dropped, and the Business **MUST** include an informational `not_found` message whose `path` points at its `id` and whose `content` names it. When no reference remains after dropping references, the Business **MUST** return an empty `products` array — never a fallback search or browse — except on a regular search (`relation` omitted) with `query` present, which proceeds on `query` and any `filters`.
1. **Substitute Target**: For `substitute`, a reference whose `id` resolves to more than one product or variant has no single item to replace (a product ID is one anchor even when the product has several variants). The Business **MUST NOT** choose one. It drops the reference as it would an unresolved one and **MUST** include an informational `ambiguous_reference` message whose `path` points at the reference's `id` and whose `content` names the matching identifiers, so the Platform can resend with one of them; as [Catalog Lookup](https://ucp.dev/draft/specification/shopping/catalog/lookup/index.md) already treats an identifier matching several products as a successful outcome, so does this extension. When no reference remains, the empty result of the Resolution rule applies. A Platform replacing a cart line **SHOULD** use that line's product or variant ID, sending one request per independent line; multiple references express a single joint anchor set (such as a kit replaced as a whole).
1. **Exclusion**: Under `similar`, `complementary`, and `substitute`, references are the subject and catalog anchors are never returned, on any page of the result set; when `relation` is omitted anchors are not excluded. A product ID excludes the product. A variant ID excludes that variant, and other variants of its product **MAY** be returned, except under `complementary`, where it excludes the product. See [Exclusion](#exclusion) for the table and mechanics.
1. **Anchor Limit**: A Business advertises, per kind (for each relation and for regular search), the maximum references it processes as `max` (default 1). When a request carries more references of a kind, the Business processes the first `max` of that kind in request order (before deduplication) and **MUST** include an informational `batch_limit_applied` message stating the limit and how many references were not processed. References that were not processed **MUST NOT** be reported as `not_found`.
1. **Ignored Inputs**: A Business that cannot combine the ranking inputs a request supplies (`query` and `references`) **MAY** process a subset of them. It **MUST** process at least one (and at least one reference when `relation` is present), **MUST NOT** silently ignore any, and **MUST** include an informational `unsupported_combination` message, with `path` pointing at each input it did not use (for example `$.query` or `$.references[1]`). A Platform **MUST NOT** assume an input influenced the results unless no such message names it.
1. **Query and Filters**: `query` and `filters` apply as defined by [Catalog Search](https://ucp.dev/draft/specification/shopping/catalog/search/#search-inputs). `filters` narrow the candidates and do not constrain the resolution of `references`: an item that fails the request's filters still anchors it. For `substitute`, the anchor's attributes guide relevance but are not matching constraints: a Platform **MUST NOT** assume a result preserves pack size, `quantity_unit`, or compatibility solely because the request used `substitute`. Hard constraints come only from supported `filters` and negotiated extensions. Checkout remains authoritative (see [Relationship to Checkout](https://ucp.dev/draft/specification/shopping/catalog/#relationship-to-checkout)).
1. **Unsupported Relation**: A Business **MUST NOT** ignore `relation`. A Business that receives a value it has not advertised (for example, from a Platform acting on a stale profile) **MUST** return `ucp.status: "error"` (an error response with no `products` field) containing an `error` message whose `code` is `unsupported_relation`, whose `severity` is `recoverable`, and whose `content` names the relations it supports; it **MUST NOT** answer with a general search.
1. **Buyer Identity**: Results reflect the Business's judgment about the anchors and are valid without buyer identity. A Business **MAY** personalize results for a buyer-authenticated request.

### Exclusion

| Reference  | `similar`, `substitute`                                         | `complementary` |
| ---------- | --------------------------------------------------------------- | --------------- |
| product ID | the product                                                     | the product     |
| variant ID | that variant; other variants of its product **MAY** be returned | the product     |

Exclusion follows what the relation is about: a purchasable unit, whose siblings can resemble or replace it, or a product, whose siblings cannot complement it. An excluded variant is removed from `variants[]` as under [Filters](https://ucp.dev/draft/specification/shopping/catalog/lookup/#filters); a product left with no returnable variants is omitted.

## Composition

This extension composes onto the Catalog Search request only. Results are `search_response.products[]` entries, so every extension that enriches Catalog Search results applies to them. With the [Fulfillment](https://ucp.dev/draft/specification/shopping/extensions/fulfillment/index.md) extension active, `filters.fulfills_to` and `filters.methods` narrow the candidates, and each returned variant carries its `fulfillment` methods.

## Examples

### Substitute for Store Pickup

A cart line is out of stock at the Buyer's store. The Platform asks for a replacement that can be picked up there, within budget. The unavailable item still anchors the request even though it fails the pickup filter; the filters apply to the candidates:

```json
{
  "relation": "substitute",
  "references": [{ "id": "prod_abc123_size10" }],
  "context": { "currency": "USD" },
  "filters": {
    "fulfills_to": { "location": "loc_downtown" },
    "methods": ["pickup"],
    "price": { "max": 15000 }
  },
  "pagination": { "limit": 5 }
}
```

The anchor variant is excluded. Because the anchor was a variant, another variant of the same product (Size 10 Wide) can be returned. With Fulfillment active, each result carries its pickup availability:

```json
{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "draft" }],
      "dev.ucp.shopping.catalog.recommendations": [{ "version": "draft" }],
      "dev.ucp.shopping.fulfillment": [{ "version": "draft" }]
    }
  },
  "products": [
    {
      "id": "prod_abc123",
      "title": "Blue Runner Pro",
      "description": { "plain": "Lightweight running shoes." },
      "price_range": {
        "min": { "amount": 12000, "currency": "USD" },
        "max": { "amount": 12000, "currency": "USD" }
      },
      "variants": [
        {
          "id": "prod_abc123_size10w",
          "title": "Size 10 Wide",
          "description": { "plain": "Size 10 Wide" },
          "price": { "amount": 12000, "currency": "USD" },
          "availability": { "available": true },
          "options": [{ "name": "Size", "label": "10 Wide" }],
          "fulfillment": {
            "methods": [
              {
                "type": "pickup",
                "location": "loc_downtown",
                "availability": { "available": true }
              }
            ]
          }
        }
      ]
    },
    {
      "id": "prod_def456",
      "title": "Trail Blazer X",
      "description": { "plain": "Waterproof trail shoes." },
      "price_range": {
        "min": { "amount": 14500, "currency": "USD" },
        "max": { "amount": 14500, "currency": "USD" }
      },
      "variants": [
        {
          "id": "prod_def456_size10",
          "title": "Size 10",
          "description": { "plain": "Size 10" },
          "price": { "amount": 14500, "currency": "USD" },
          "availability": { "available": true },
          "options": [{ "name": "Size", "label": "10" }],
          "fulfillment": {
            "methods": [
              {
                "type": "pickup",
                "location": "loc_downtown",
                "availability": { "available": true }
              }
            ]
          }
        }
      ]
    }
  ],
  "pagination": { "has_next_page": false }
}
```

### Guided Substitute

`query` steers the replacement toward the Buyer's stated preference:

```json
{
  "relation": "substitute",
  "references": [{ "id": "prod_abc123_size10" }],
  "query": "waterproof",
  "context": { "currency": "USD" }
}
```

### Ambiguous Substitute Reference

A substitute request names a shared SKU (`TEE-BLK`) that matches two variants. Rather than guess, the Business drops the reference and names the matches; the Platform resends with the variant ID from the cart line:

```json
{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "draft" }],
      "dev.ucp.shopping.catalog.recommendations": [{ "version": "draft" }]
    }
  },
  "products": [],
  "pagination": { "has_next_page": false },
  "messages": [
    {
      "type": "info",
      "code": "ambiguous_reference",
      "path": "$.references[0].id",
      "content": "TEE-BLK matches prod_tee_black_m and prod_tee_black_l; resend with one of these IDs."
    }
  ]
}
```

The Platform resends with the variant ID from the cart line:

```json
{
  "relation": "substitute",
  "references": [{ "id": "prod_tee_black_m" }]
}
```

### Goes Well With

Complementary items for a product the Buyer is viewing. The tent itself is never returned:

```json
{
  "relation": "complementary",
  "references": [{ "id": "prod_tent_4p" }],
  "context": { "address_country": "US", "currency": "USD" },
  "pagination": { "limit": 4 }
}
```

### Basket Completion

Complementary items for a whole cart, narrowed to two categories. The anchors form one joint set, and every anchor's product is excluded on every page:

```json
{
  "relation": "complementary",
  "references": [{ "id": "prod_tent_4p" }, { "id": "prod_stove_2b" }],
  "filters": { "categories": ["Sleeping Bags", "Camp Lighting"] },
  "context": { "address_country": "US", "currency": "USD" },
  "pagination": { "limit": 10 }
}
```

### Similar but Cheaper

Alternatives that resemble a product, within a lower price range:

```json
{
  "relation": "similar",
  "references": [{ "id": "prod_abc123" }],
  "filters": { "price": { "max": 10000 } },
  "context": { "currency": "USD" },
  "pagination": { "limit": 10 }
}
```

### Anchor Limit and Unresolved Anchors

A Business advertising `references.id.max: 20` for `complementary` receives 24 references, one of which is unknown. It processes the first 20 and reports both outcomes:

```json
{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "draft" }],
      "dev.ucp.shopping.catalog.recommendations": [{ "version": "draft" }]
    }
  },
  "products": [
    {
      "id": "prod_lantern_led",
      "title": "LED Camp Lantern",
      "description": { "plain": "Rechargeable 400-lumen lantern." },
      "price_range": {
        "min": { "amount": 2900, "currency": "USD" },
        "max": { "amount": 2900, "currency": "USD" }
      },
      "variants": [
        {
          "id": "prod_lantern_led_std",
          "title": "Standard",
          "description": { "plain": "Standard" },
          "price": { "amount": 2900, "currency": "USD" },
          "availability": { "available": true }
        }
      ]
    }
  ],
  "pagination": { "has_next_page": false },
  "messages": [
    {
      "type": "info",
      "code": "batch_limit_applied",
      "path": "$.references",
      "content": "Processed the first 20 of 24 references."
    },
    {
      "type": "info",
      "code": "not_found",
      "path": "$.references[3].id",
      "content": "prod_retired_001"
    }
  ]
}
```

### Inputs the Business Did Not Combine

A Business that advertises `id` under `config.search` but ranks text and product references separately keeps the reference and says so:

```json
{
  "query": "waterproof",
  "references": [{ "id": "prod_jacket_navy" }],
  "filters": { "price": { "max": 10000 } }
}
```

```json
{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "draft" }],
      "dev.ucp.shopping.catalog.recommendations": [{ "version": "draft" }]
    }
  },
  "products": [
    {
      "id": "prod_jacket",
      "title": "Trail Jacket",
      "description": { "plain": "Packable waterproof shell." },
      "price_range": {
        "min": { "amount": 8900, "currency": "USD" },
        "max": { "amount": 8900, "currency": "USD" }
      },
      "variants": [
        {
          "id": "prod_jacket_olive_m",
          "title": "Olive / M",
          "description": { "plain": "Olive / M" },
          "price": { "amount": 8900, "currency": "USD" },
          "availability": { "available": true }
        }
      ]
    }
  ],
  "pagination": { "has_next_page": false },
  "messages": [
    {
      "type": "info",
      "code": "unsupported_combination",
      "path": "$.query",
      "content": "query is not combined with product references; results reflect the reference only."
    }
  ]
}
```

### Unsupported Relation

A Platform acting on a stale profile requests a relation the Business no longer advertises. Rather than fall back to a general search, the Business returns an error response naming the relations it supports:

```json
{
  "ucp": {
    "version": "draft",
    "status": "error"
  },
  "messages": [
    {
      "type": "error",
      "code": "unsupported_relation",
      "path": "$.relation",
      "severity": "recoverable",
      "content": "Relation 'similar' is not supported; supported: complementary, substitute."
    }
  ]
}
```

### MCP Tool Call

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "search_catalog",
    "arguments": {
      "meta": {
        "ucp-agent": {
          "profile": "https://agent.example/profiles/shopping-agent.json"
        }
      },
      "catalog": {
        "relation": "complementary",
        "references": [{ "id": "prod_tent_4p" }],
        "pagination": { "limit": 4 }
      }
    }
  }
}
```

## Out of Scope

This extension does not define:

- Recommendations without anchors (such as context-only browse, sort orders like trending, or buyer-history filtering). This extension is scoped to anchored relations and reference-ranked search.
- Related items returned by Catalog Lookup or Get Product. The relations and their configuration are defined to carry over to those operations (see [Relations](#relations)); the request and response shapes there are not defined here.
- Anchor kinds other than `id`. The mechanism for adding and advertising a kind is defined above; the kinds themselves (for example an inline image) are defined by the extensions that introduce them.
- Substitution preferences that a Buyer sets on a cart, checkout, or order line.
