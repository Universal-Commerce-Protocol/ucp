# Catalog Search Capability

- **Capability Name:** `dev.ucp.shopping.catalog.search`

Performs a search against the business's product catalog. Supports free-text queries, filtering by category and price, and pagination.

## Operation

| Operation          | Description                                            |
| ------------------ | ------------------------------------------------------ |
| **Search Catalog** | Search for products using provided inputs and filters. |

### Request

| Name        | Type                                                                           | Requirement | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ----------- | ------------------------------------------------------------------------------ | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| query       | string                                                                         | Optional    | Free-text search query.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| context     | [Context](/draft/specification/reference/#context)                             | Optional    | Provisional buyer signals for relevance and localization—not authoritative data. Businesses SHOULD use these values when verified inputs (e.g., shipping address) are absent, and MAY ignore or down-rank them if inconsistent with higher-confidence signals (authenticated account, risk detection) or regulatory constraints (export controls). Eligibility and policy enforcement MUST occur at checkout time using binding transaction data. Context SHOULD be non-identifying and can be disclosed progressively—coarse signals early, finer resolution as the session progresses. Higher-resolution data (shipping address, billing address) supersedes context. |
| signals     | [Signals](/draft/specification/reference/#signals)                             | Optional    | Environment data provided by the platform to support authorization and abuse prevention. Values MUST NOT be buyer-asserted claims — platforms provide signals based on direct observation or independently verifiable third-party attestations. All signal keys MUST use reverse-domain naming to ensure provenance and prevent collisions when multiple extensions contribute to the shared namespace.                                                                                                                                                                                                                                                                 |
| attribution | [Attribution](/draft/specification/shopping/catalog/#attribution)              | Optional    | Platform-emitted referral and conversion-event context — campaign identifiers, click IDs, source/medium markers, etc. The same parameters platforms communicate via URL query parameters in browser-based flows.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| filters     | [Search Filters](/draft/specification/shopping/catalog/search/#search-filters) | Optional    | Filter criteria to narrow search results. All specified filters combine with AND logic.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| pagination  | [Pagination Request](/draft/specification/reference/#pagination-request)       | Optional    | Pagination parameters for requests.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |

### Response

| Name       | Type                                                                                       | Requirement  | Description                                                                                                                                                                                            |
| ---------- | ------------------------------------------------------------------------------------------ | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ucp        | [UCP Catalog Response Schema](/draft/specification/reference/#ucp-response-catalog-schema) | **Required** | UCP metadata for catalog responses.                                                                                                                                                                    |
| products   | Array\[[Product](/draft/specification/shopping/catalog/#product)\]                         | **Required** | Products matching the search criteria.                                                                                                                                                                 |
| pagination | [Pagination Response](/draft/specification/reference/#pagination-response)                 | Optional     | Pagination information in responses.                                                                                                                                                                   |
| actions    | [Actions](/draft/specification/reference/#actions)                                         | Optional     | Outstanding extension-defined Actions for this catalog search response.                                                                                                                                |
| messages   | Array\[[Message](/draft/specification/reference/#message)\]                                | Optional     | Errors, warnings, or informational messages about the search results.                                                                                                                                  |
| policies   | Array\[[Policy](/draft/specification/reference/#policy)\]                                  | Optional     | Policies (e.g., return/refund terms) that apply to the products in these search results. `applies_to` targets are relative to the response root; when absent or empty, refer to the URLs in `links[]`. |

## Search Inputs

A valid search request MUST include at least one of: a `query` string, one or more `filters`, or an extension-defined input. When `query` is omitted, the request represents a browse operation — the business returns products matching the provided filters without text-relevance ranking. Extensions MAY define additional inputs (e.g., visual similarity, or the product references defined by the [Catalog Recommendations](https://ucp.dev/draft/specification/shopping/extensions/recommendations/index.md) extension).

Implementations MUST validate that incoming requests contain at least one recognized input and SHOULD reject empty or invalid requests with an appropriate error. Implementations define and enforce their own rules for input presence and content — for example, requiring `query`, rejecting empty `query` strings, or accepting filter-only requests for category browsing.

## Search Filters

Filter criteria for narrowing search results. Standard filters are defined below; merchants MAY support additional custom filters via `additionalProperties`.

| Name       | Type                                                         | Requirement | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ---------- | ------------------------------------------------------------ | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| categories | Array[string]                                                | Optional    | Filter by product categories (OR logic — matches products in any listed categories). Values match against the value field in product category entries. Valid values can be discovered from the categories field in search results, merchant documentation, or standard taxonomies that businesses may align with.                                                                                                                                                |
| condition  | Array[string]                                                | Optional    | Filter by variant condition labels (OR logic). A variant matches if its `condition` contains at least one requested label. A variant with no stated condition does not match.                                                                                                                                                                                                                                                                                    |
| price      | [Price Filter](/draft/specification/reference/#price-filter) | Optional    | Price range filter denominated in context.currency. When context.currency matches the presentment currency, businesses apply the filter directly. When it differs, businesses SHOULD convert filter values to the presentment currency before applying; if conversion is not supported, businesses MAY ignore the filter and SHOULD indicate this via a message. When context.currency is absent, filter denomination is ambiguous and businesses MAY ignore it. |

### Price Filter

| Name | Type                                             | Requirement | Description                            |
| ---- | ------------------------------------------------ | ----------- | -------------------------------------- |
| min  | [Amount](/draft/specification/reference/#amount) | Optional    | Minimum price in ISO 4217 minor units. |
| max  | [Amount](/draft/specification/reference/#amount) | Optional    | Maximum price in ISO 4217 minor units. |

### Condition Filter

`filters.condition` matches a variant if its [`condition`](https://ucp.dev/draft/specification/shopping/catalog/#variant) contains any of the requested labels. A variant with no stated condition does not match. A match does not imply that other labels are absent: filtering for `new` also matches a variant with `["new", "secondhand"]`. Other specified filters still combine with AND.

For example, to find variants labeled `new` or `refurbished`:

```json
{
  "filters": { "condition": ["new", "refurbished"] }
}
```

## Pagination

Cursor-based pagination for list operations. Cursors are opaque strings. A Business **MAY** encode them as stateless keyset tokens.

### Page Size

The `limit` parameter is a requested page size, not a guaranteed result count. When `limit` is omitted, the Business **MUST** apply a default page size. A default of 10 is **RECOMMENDED**, but the Business **MAY** choose another value.

The Business **MAY** return fewer results than the requested or default page size, including when enforcing its maximum page size. A Platform **MUST NOT** assume that the response count equals either value.

### Pagination Request

Pagination parameters for requests.

| Name   | Type    | Requirement | Description                                                                                                                                                                                                                                                                                                                                                                                      |
| ------ | ------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| cursor | string  | Optional    | Opaque cursor from previous response.                                                                                                                                                                                                                                                                                                                                                            |
| limit  | integer | Optional    | Requested page size, not a guaranteed result count. When omitted, the Business MUST apply a default page size. A default of 10 is RECOMMENDED, but the Business MAY choose another value. The Business MAY return fewer results than the requested or default page size, including when enforcing its maximum page size. A Platform MUST NOT assume that the response count equals either value. |

### Pagination Response

Pagination information in responses.

| Name          | Type    | Requirement  | Description                                                                           |
| ------------- | ------- | ------------ | ------------------------------------------------------------------------------------- |
| cursor        | string  | Optional     | Cursor to fetch the next page of results. MUST be present when has_next_page is true. |
| has_next_page | boolean | **Required** | Whether more results are available.                                                   |
| total_count   | integer | Optional     | Total number of matching items, if available.                                         |

## Actions

Search responses adopt the response-only `actions` map. The required `products` array can be empty; the Business decides whether it contains zero, some, or all otherwise relevant products under the Action-type contract. See [Catalog — Actions](https://ucp.dev/draft/specification/shopping/catalog/#actions) for the parent contract and example, and [Overview — Actions](https://ucp.dev/draft/specification/overview/#actions) for the common rules.

## Transport Bindings

- [REST Binding](https://ucp.dev/draft/specification/shopping/catalog/rest/#post-catalogsearch): `POST /catalog/search`
- [MCP Binding](https://ucp.dev/draft/specification/shopping/catalog/mcp/#search_catalog): `search_catalog` tool
