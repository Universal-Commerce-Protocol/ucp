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

# Catalog Search Capability

* **Capability Name:** `dev.ucp.shopping.catalog.search`

Performs a search against the business's product catalog. Supports free-text
queries, filtering by category and price, and pagination.

## Operation

| Operation | Description |
| :--- | :--- |
| **Search Catalog** | Search for products using provided inputs and filters. |

### Request

{{ extension_schema_fields('catalog_search.json#/$defs/search_request', 'shopping/catalog') }}

### Response

{{ extension_schema_fields('catalog_search.json#/$defs/search_response', 'shopping/catalog') }}

## Search Inputs

A valid search request MUST include at least one of: a `query` string,
one or more `filters`, or an extension-defined input. When `query` is
omitted, the request represents a browse operation — the business returns
products matching the provided filters without text-relevance ranking.
Extensions MAY define additional inputs (e.g., visual similarity, or the
product references defined by the
[Catalog Recommendations](../extensions/recommendations.md) extension).

Implementations MUST validate that incoming requests contain at least one
recognized input and SHOULD reject empty or invalid requests with an
appropriate error. Implementations define and enforce their own rules for
input presence and content — for example, requiring `query`, rejecting
empty `query` strings, or accepting filter-only requests for category browsing.

## Search Filters

Filter criteria for narrowing search results. Standard filters are defined below;
merchants MAY support additional custom filters via `additionalProperties`.

{{ schema_fields('types/search_filters', 'shopping/catalog') }}

### Price Filter

{{ schema_fields('types/price_filter', 'shopping/catalog') }}

Under the [proposed pricing-state model](index.md#pricing-state),
numeric matching includes only prices usable for the authenticated caller
and negotiated pricing profile. `undisclosed`, unpriced
`buyer_specific`, `quote_required` and `contract_only` records must
not be treated as zero. Restricted `buyer_specific` prices must not be
used for filtering unless the caller is entitled to those prices and the
Platform supports their disclosure semantics.

A genuine public/free variant with `price.amount = 0` matches an
inclusive numeric filter for zero. A sibling `undisclosed` or unpriced
`quote_required` variant cannot match that filter merely because it lacks
a price. For example, with a free variant and a hidden variant, a
consumer can compute a partial zero-only range without concluding that
the hidden variant costs zero. This is a synthetic, testable distinction,
not proof of seller-wide query completeness.

**Open TC decision:** an anonymous price filter can exclude items that
would have prices after identity linking, producing an apparently empty
result. An empty response must not be presented as a complete price match
when the Business cannot safely evaluate the filter against hidden
prices. A Business may reject an unsupported filter through an existing
supported error path; a new portable "incomplete/unsupported due to
hidden prices" status or warning code is not specified by this
experimental patch. Do not assume AirShelf's vendor-specific
`price_filter_unsupported` is standardized. Any signal must avoid
revealing private price-list membership through per-item results,
counts, ordering or pagination.

## Pagination

Cursor-based pagination for list operations. Cursors are opaque strings. A
Business **MAY** encode them as stateless keyset tokens.

### Page Size

The `limit` parameter is a requested page size, not a guaranteed result
count. When `limit` is omitted, the Business **MUST** apply a default page
size. A default of 10 is **RECOMMENDED**, but the Business **MAY** choose
another value.

The Business **MAY** return fewer results than the requested or default page
size, including when enforcing its maximum page size. A Platform **MUST NOT**
assume that the response count equals either value.

### Pagination Request

{{ extension_schema_fields('types/pagination.json#/$defs/request', 'shopping/catalog') }}

### Pagination Response

{{ extension_schema_fields('types/pagination.json#/$defs/response', 'shopping/catalog') }}

## Actions

Search responses adopt the response-only `actions` map. The required `products`
array can be empty; the Business decides whether it contains zero, some, or all
otherwise relevant products under the Action-type contract. See
[Catalog — Actions](index.md#actions) for the parent contract and example, and
[Overview — Actions](../../overview/index.md#actions) for the common rules.

## Transport Bindings

* [REST Binding](rest.md#post-catalogsearch): `POST /catalog/search`
* [MCP Binding](mcp.md#search_catalog): `search_catalog` tool
