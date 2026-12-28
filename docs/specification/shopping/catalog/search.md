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
queries, filtering by taxonomy, condition, and price, and pagination.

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

### Taxonomy Filter

`filters.taxonomy` matches a Product if any requested `{id, value}` pair
matches an entry in that Product's `taxonomy`. Both strings must match the
same entry. The same `value` in a different vocabulary is not a match.
References on variants, options, and option values do not by themselves
match this Product filter. As with other filters, different filter fields
combine with AND.

For example, browse for products classified as either of these merchant terms:

<!-- ucp:example schema=shopping/catalog_search op=search direction=request -->
```json
{
  "filters": {
    "taxonomy": [
      { "id": "merchant", "value": "Footwear" },
      { "id": "merchant", "value": "Apparel" }
    ]
  }
}
```

The legacy `filters.categories` continues to match bare values against the
Product's legacy `categories` during the transition. Use `filters.taxonomy`
for new integrations and supply the vocabulary of each requested term. The
shared filter also applies to [Catalog Lookup](lookup.md#filters) requests and
[Catalog Feed](feed.md#filters) manifests.

### Price Filter

{{ schema_fields('types/price_filter', 'shopping/catalog') }}

### Condition Filter

`filters.condition` matches a variant if its
[`condition`](index.md#variant) contains any of the requested labels. A
variant with no stated condition does not match. A match does not imply that
other labels are absent: filtering for `new` also matches a variant with
`["new", "secondhand"]`. Other specified filters still combine with AND.

For example, to find variants labeled `new` or `refurbished`:

<!-- ucp:example schema=shopping/catalog_search op=search direction=request -->
```json
{
  "filters": { "condition": ["new", "refurbished"] }
}
```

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
