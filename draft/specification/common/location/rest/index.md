# Location - REST Binding

This document specifies the HTTP/REST binding for the [Location Capability](https://ucp.dev/draft/specification/common/location/index.md).

## Protocol Fundamentals

### Discovery

Businesses advertise REST transport availability for the Common service and Location capabilities through their UCP profile at `/.well-known/ucp`.

```json
{
  "ucp": {
    "version": "draft",
    "services": {
      "dev.ucp.common": [
        {
          "version": "draft",
          "spec": "https://ucp.dev/draft/specification/overview",
          "transport": "rest",
          "schema": "https://ucp.dev/draft/services/common/rest.openapi.json",
          "endpoint": "https://business.example.com/ucp"
        }
      ]
    },
    "capabilities": {
      "dev.ucp.common.location.search": [{
        "version": "draft",
        "spec": "https://ucp.dev/draft/specification/common/location/search",
        "schema": "https://ucp.dev/draft/schemas/common/location_search.json"
      }],
      "dev.ucp.common.location.lookup": [{
        "version": "draft",
        "spec": "https://ucp.dev/draft/specification/common/location/lookup",
        "schema": "https://ucp.dev/draft/schemas/common/location_lookup.json"
      }]
    },
    "payment_handlers": {}
  }
}
```

## Endpoints

| Endpoint            | Method | Capability                                                                    | Description                                                                                   |
| ------------------- | ------ | ----------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `/locations/search` | POST   | [Search](https://ucp.dev/draft/specification/common/location/search/index.md) | Search for physical locations.                                                                |
| `/locations/lookup` | POST   | [Lookup](https://ucp.dev/draft/specification/common/location/lookup/index.md) | Lookup Locations by identifier, optionally refined by explicit spatial relations and filters. |

### `POST /locations/search`

Maps to the [Location Search](https://ucp.dev/draft/specification/common/location/search/index.md) capability. See the [complete transport-neutral Search example](https://ucp.dev/draft/specification/common/location/search/#examples).

**Inputs**

| Name       | Type                                                                     | Requirement | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ---------- | ------------------------------------------------------------------------ | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| query      | string                                                                   | Optional    | Free-text search query for natural language location search (e.g., 'restaurants near me that deliver', 'hotels with pool').                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| context    | [Context](/draft/specification/reference/#context)                       | Optional    | Provisional buyer signals for relevance and localization—not authoritative data. Businesses SHOULD use these values when verified inputs (e.g., shipping address) are absent, and MAY ignore or down-rank them if inconsistent with higher-confidence signals (authenticated account, risk detection) or regulatory constraints (export controls). Eligibility and policy enforcement MUST occur at checkout time using binding transaction data. Context SHOULD be non-identifying and can be disclosed progressively—coarse signals early, finer resolution as the session progresses. Higher-resolution data (shipping address, billing address) supersedes context. |
| signals    | [Signals](/draft/specification/reference/#signals)                       | Optional    | Environment data provided by the platform to support authorization and abuse prevention. Values MUST NOT be buyer-asserted claims — platforms provide signals based on direct observation or independently verifiable third-party attestations. All signal keys MUST use reverse-domain naming to ensure provenance and prevent collisions when multiple extensions contribute to the shared namespace.                                                                                                                                                                                                                                                                 |
| distance   | [Location Distance](/draft/specification/reference/#location-distance)   | Optional    | Optional explicit-center radius predicate. When present, it combines with `serves` and every supplied `filters` predicate using AND.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| serves     | [Location Serves](/draft/specification/reference/#location-serves)       | Optional    | Optional authoritative service-target predicate. When present, it combines with `distance` and every supplied `filters` predicate using AND.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| filters    | [Location Filter](/draft/specification/reference/#location-filter)       | Optional    | Filter criteria to narrow Location Search and Lookup results. All supplied filters combine with AND.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| pagination | [Pagination Request](/draft/specification/reference/#pagination-request) | Optional    | Cursor-based pagination for list operations.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |

**Output**

This object MUST be one of the following types: [Location Search Search Response](/draft/specification/reference/#location-search-search-response), [Error Response](/draft/specification/reference/#error-response).

#### Binding envelope example

```json
POST /locations/search HTTP/1.1
Host: business.example.com
Content-Type: application/json
Request-Id: 8ef9b0c2-78d1-4e4b-91c2-3e2ef0d3ab9f
UCP-Agent: profile="https://platform.example/profiles/v2026-01/agent.json"

{
  "query": "grocery store"
}
```

```json
HTTP/1.1 200 OK
Content-Type: application/json
Content-Digest: sha-256=:yG9a8bC7...:

{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.common.location.search": [
        {"version": "draft"}
      ]
    }
  },
  "locations": [
    {
      "id": "loc_valley_grocers",
      "name": "Valley Grocers"
    }
  ]
}
```

### `POST /locations/lookup`

Maps to the [Location Lookup](https://ucp.dev/draft/specification/common/location/lookup/index.md) capability. See the [complete transport-neutral Lookup example](https://ucp.dev/draft/specification/common/location/lookup/#examples).

**Inputs**

| Name     | Type                                                                   | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| -------- | ---------------------------------------------------------------------- | ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ids      | Array[string]                                                          | **Required** | Identifiers of the Locations to look up. The Business MUST support canonical `Location.id` values and MAY support secondary or alias identifiers.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| distance | [Location Distance](/draft/specification/reference/#location-distance) | Optional     | Optional explicit-center radius predicate applied after ID resolution. It combines with `serves` and every supplied `filters` predicate using AND.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| serves   | [Location Serves](/draft/specification/reference/#location-serves)     | Optional     | Optional authoritative service-target predicate applied after ID resolution. It combines with `distance` and every supplied `filters` predicate using AND.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| filters  | [Location Filter](/draft/specification/reference/#location-filter)     | Optional     | Filter criteria to narrow Location Search and Lookup results. All supplied filters combine with AND.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| context  | [Context](/draft/specification/reference/#context)                     | Optional     | Provisional buyer signals for relevance and localization—not authoritative data. Businesses SHOULD use these values when verified inputs (e.g., shipping address) are absent, and MAY ignore or down-rank them if inconsistent with higher-confidence signals (authenticated account, risk detection) or regulatory constraints (export controls). Eligibility and policy enforcement MUST occur at checkout time using binding transaction data. Context SHOULD be non-identifying and can be disclosed progressively—coarse signals early, finer resolution as the session progresses. Higher-resolution data (shipping address, billing address) supersedes context. |
| signals  | [Signals](/draft/specification/reference/#signals)                     | Optional     | Environment data provided by the platform to support authorization and abuse prevention. Values MUST NOT be buyer-asserted claims — platforms provide signals based on direct observation or independently verifiable third-party attestations. All signal keys MUST use reverse-domain naming to ensure provenance and prevent collisions when multiple extensions contribute to the shared namespace.                                                                                                                                                                                                                                                                 |

**Output**

This object MUST be one of the following types: [Location Lookup Lookup Response](/draft/specification/reference/#location-lookup-lookup-response), [Error Response](/draft/specification/reference/#error-response).

#### Binding envelope example

```json
POST /locations/lookup HTTP/1.1
Host: business.example.com
Content-Type: application/json
Request-Id: 2c9b0c2a-18d1-4e4b-91c2-3e2ef0d3ab9f
UCP-Agent: profile="https://platform.example/profiles/v2026-01/agent.json"

{
  "ids": ["loc_downtown"]
}
```

```json
HTTP/1.1 200 OK
Content-Type: application/json

{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.common.location.lookup": [
        {"version": "draft"}
      ]
    }
  },
  "locations": [
    {
      "id": "loc_downtown",
      "inputs": [
        {"id": "loc_downtown"}
      ],
      "name": "Downtown Store"
    }
  ]
}
```

## HTTP Headers

The following headers are defined for the HTTP binding and apply to all operations unless otherwise noted.

**Request Headers**

| Header            | Required | Description                                                                                                                                                                                                                                                                                                                                                                                                |
| ----------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Authorization`   | No       | `Bearer` credentials. OAuth 2.0 access token issued by the business's authorization server, discovered via RFC 9728 protected-resource metadata where published and RFC 8414 or OpenID Connect Discovery server metadata. Covers both platform self-authentication (client_credentials) and platform authentication on behalf of an end user (authorization_code). See the Identity Linking specification. |
| `X-API-Key`       | No       | Reusable API key allocated to the platform by the business.                                                                                                                                                                                                                                                                                                                                                |
| `Signature`       | No       | RFC 9421 HTTP Message Signature. Format: `sig1=:<base64-signature>:`.                                                                                                                                                                                                                                                                                                                                      |
| `Signature-Input` | No       | RFC 9421 Signature-Input header. Format: `sig1=("@method" "@path" ...);created=<timestamp>;keyid="<key-id>"`.                                                                                                                                                                                                                                                                                              |
| `Content-Digest`  | No       | Body digest per RFC 9530. Format: `sha-256=:<base64-digest>:`.                                                                                                                                                                                                                                                                                                                                             |
| `Request-Id`      | **Yes**  | Unique UUID for tracing requests across components.                                                                                                                                                                                                                                                                                                                                                        |
| `User-Agent`      | No       | Identifies the user agent string making the call.                                                                                                                                                                                                                                                                                                                                                          |
| `UCP-Agent`       | **Yes**  | Identifies the UCP agent making the call, containing the signer's profile URI. Format: profile="https://example.com/.well-known/ucp".                                                                                                                                                                                                                                                                      |
| `Accept-Language` | No       | Preferred natural languages for localization.                                                                                                                                                                                                                                                                                                                                                              |
| `Accept-Encoding` | No       | Supported content-codings (compression).                                                                                                                                                                                                                                                                                                                                                                   |
| `Content-Type`    | No       | Media type of the request body: `application/json`.                                                                                                                                                                                                                                                                                                                                                        |
| `Accept`          | No       | Response media types the client accepts: `application/json`.                                                                                                                                                                                                                                                                                                                                               |

**Response Headers**

| Header            | Required | Description                                   |
| ----------------- | -------- | --------------------------------------------- |
| `Signature`       | No       | RFC 9421 HTTP Message Signature for response. |
| `Signature-Input` | No       | RFC 9421 Signature-Input header for response. |
| `Content-Digest`  | No       | Body digest per RFC 9530 for response.        |

### Specific Header Requirements

- **UCP-Agent**: All requests **MUST** include the `UCP-Agent` header containing the platform profile URI using Dictionary Structured Field syntax ([RFC 8941](https://datatracker.ietf.org/doc/html/rfc8941)). Format: `profile="https://platform.example/profile"`.

## Error Handling

UCP uses a two-layer error model separating transport-level errors from business outcomes.

### Transport Errors

Use HTTP status codes for protocol-level issues that prevent request processing:

| Status | Meaning                                                     |
| ------ | ----------------------------------------------------------- |
| 400    | Bad Request - Malformed JSON or missing required parameters |
| 401    | Unauthorized - Missing or invalid authentication            |
| 429    | Too Many Requests - Rate limited                            |
| 500    | Internal Server Error                                       |

### Business Outcomes

All application-level outcomes return HTTP 200 with the UCP envelope and optional `messages` array. See [Location Overview](https://ucp.dev/draft/specification/common/location/#messages-and-error-handling) for message semantics.

## Entities

### UCP Response Location (Envelope)

UCP metadata for location responses.

| Name             | Type                                               | Requirement  | Description                                                                                                                                    |
| ---------------- | -------------------------------------------------- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| version          | string                                             | **Required** | Version identifier in YYYY-MM-DD format.                                                                                                       |
| status           | string                                             | Optional     | **Constant = success**. Application-level status of the UCP operation. Defaults to 'success' when omitted.                                     |
| map_order        | Map\[string, Array[string]\]                       | Optional     | Preferred key-traversal order for sibling registry fields inside the root `ucp` envelope (`services`, `capabilities`, and `payment_handlers`). |
| services         | Map\[string, Array[UCP Service]\]                  | Optional     | Service registry keyed by reverse-domain name.                                                                                                 |
| capabilities     | Map\[string, Array[Capability (Response Schema)]\] | Optional     | Capability registry keyed by reverse-domain name.                                                                                              |
| payment_handlers | Map\[string, Array[Payment Handler]\]              | Optional     | Payment handler registry keyed by reverse-domain name.                                                                                         |

### Amenity Type

| Name                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Type | Requirement | Description |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | ----------- | ----------- |
| Reverse-domain identifier used for collision-safe namespacing of capabilities, services, handlers, eligibility claims, and extension-contributed keys. Must contain at least two dot-separated segments (e.g., 'dev.ucp.shopping.checkout', 'com.example.loyalty_gold'). Segments after the first are domain- or identifier-derived: they may contain interior hyphens, may start with a digit, and may contain underscores (e.g., 'com.example-shop.checkout', 'com.2example.cart', 'dev.ucp.common.identity_linking'), but must not start or end with a hyphen. The first segment (the reversed top-level domain) is letters and digits, and may contain interior hyphens to support internationalized (punycode) top-level domains such as 'xn--p1ai'. |      |             |             |

**Pattern:** `^[a-z](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9_-]*[a-z0-9_])?)+$`

### Amenity

Buyer-facing presentation metadata for one amenity identifier. The containing map key, not this metadata, defines amenity identity and filter matching.

| Name        | Type   | Requirement  | Description                                                                                                                                                                                                                                                                    |
| ----------- | ------ | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| description | string | **Required** | Short, plain-text, buyer-facing label or phrase for the amenity, suitable for direct use in a compact list (e.g., 'Curbside pickup'). The Business SHOULD localize it for the request when possible. This content does not participate in amenity identity or filter matching. |

### Location

| Name            | Type                                                                         | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                    |
| --------------- | ---------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| id              | string                                                                       | **Required** | Stable, opaque, Business-scoped Location identifier.                                                                                                                                                                                                                                                                                                                           |
| name            | string                                                                       | **Required** | Buyer-facing, Business-owned display name.                                                                                                                                                                                                                                                                                                                                     |
| address         | [Postal Address](/draft/specification/reference/#postal-address)             | Optional     | Physical address of the location.                                                                                                                                                                                                                                                                                                                                              |
| media           | Array\[[Media](/draft/specification/reference/#media)\]                      | Optional     | Location media assets (e.g., images, logos, hero banners). First item is the featured media for presentation.                                                                                                                                                                                                                                                                  |
| geo             | [Geo](/draft/specification/reference/#geo)                                   | Optional     | Geographic coordinates for the location.                                                                                                                                                                                                                                                                                                                                       |
| amenities       | Map\[string, [Amenity](/draft/specification/common/location/rest/#amenity)\] | Optional     | Static features, services, or capabilities of the Location, keyed by reverse-domain amenity identifier. Each value provides a buyer-facing description; the key alone defines amenity identity and filter matching.                                                                                                                                                            |
| hours           | Array\[[Daily Hour](/draft/specification/reference/#daily-hour)\]            | Optional     | Regular weekly operating hours whose day and time values use this Location's canonical local civil-time frame. Multiple entries for the same day support split shifts. An omitted day has no regular interval beginning that day; an interval beginning on the preceding day can carry into it. Omission of the entire `hours` property means the regular schedule is unknown. |
| exception_hours | Array\[[Exception Hour](/draft/specification/reference/#exception-hour)\]    | Optional     | Date-specific operating-hour exceptions, including full closures, whose date and time values use this Location's canonical local civil-time frame.                                                                                                                                                                                                                             |
| timezone        | string                                                                       | Optional     | The Business-owned IANA Time Zone Database identifier (e.g., 'America/New_York') defining this Location's canonical local civil-time frame for all returned schedule day, time, and date fields. The Business does not vary this canonical framing by the requesting Platform's or Buyer's timezone. Required when hours or exception_hours is present.                        |

### Lookup Location

Location with required correlation metadata for lookup responses.

| Name            | Type                                                                      | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                    |
| --------------- | ------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| id              | string                                                                    | **Required** | Stable, opaque, Business-scoped Location identifier.                                                                                                                                                                                                                                                                                                                           |
| name            | string                                                                    | **Required** | Buyer-facing, Business-owned display name.                                                                                                                                                                                                                                                                                                                                     |
| address         | [Postal Address](/draft/specification/reference/#postal-address)          | Optional     | Physical address of the location.                                                                                                                                                                                                                                                                                                                                              |
| media           | Array\[[Media](/draft/specification/reference/#media)\]                   | Optional     | Location media assets (e.g., images, logos, hero banners). First item is the featured media for presentation.                                                                                                                                                                                                                                                                  |
| geo             | [Geo](/draft/specification/reference/#geo)                                | Optional     | Geographic coordinates for the location.                                                                                                                                                                                                                                                                                                                                       |
| amenities       | Map[string, Amenity]                                                      | Optional     | Static features, services, or capabilities of the Location, keyed by reverse-domain amenity identifier. Each value provides a buyer-facing description; the key alone defines amenity identity and filter matching.                                                                                                                                                            |
| hours           | Array\[[Daily Hour](/draft/specification/reference/#daily-hour)\]         | Optional     | Regular weekly operating hours whose day and time values use this Location's canonical local civil-time frame. Multiple entries for the same day support split shifts. An omitted day has no regular interval beginning that day; an interval beginning on the preceding day can carry into it. Omission of the entire `hours` property means the regular schedule is unknown. |
| exception_hours | Array\[[Exception Hour](/draft/specification/reference/#exception-hour)\] | Optional     | Date-specific operating-hour exceptions, including full closures, whose date and time values use this Location's canonical local civil-time frame.                                                                                                                                                                                                                             |
| timezone        | string                                                                    | Optional     | The Business-owned IANA Time Zone Database identifier (e.g., 'America/New_York') defining this Location's canonical local civil-time frame for all returned schedule day, time, and date fields. The Business does not vary this canonical framing by the requesting Platform's or Buyer's timezone. Required when hours or exception_hours is present.                        |
| inputs          | Array\[[Lookup Location Inputs](#lookup-location-inputs)\]                | **Required** | Which request identifiers resolved to this Location. Each entry preserves one identifier exactly as supplied in the request.                                                                                                                                                                                                                                                   |

#### Lookup Location Inputs

| Name | Type   | Requirement  | Description                                               |
| ---- | ------ | ------------ | --------------------------------------------------------- |
| id   | string | **Required** | The identifier exactly as supplied in the lookup request. |

### Location Filter

| Name      | Type                                                                  | Requirement | Description                                                                                                                                                                                            |
| --------- | --------------------------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| hours     | [Location Filter Hours](#location-filter-hours)                       | Optional    | Filter by operating hours, evaluated at the one supplied instant.                                                                                                                                      |
| amenities | Array\[[Amenity Type](/draft/specification/reference/#amenity-type)\] | Optional    | Filter by amenity identifier. A Location matches only when its `amenities` map contains every supplied identifier as an exact key; descriptions and namespace prefixes do not participate in matching. |
| items     | Array[string]                                                         | Optional    | Current item-availability filter. A candidate Location matches only when the Business can currently provide every referenced item at that Location; all references combine with AND.                   |

#### Location Filter Hours

| Name    | Type   | Requirement  | Description                                                                                                                                                                                                                                                                                                                    |
| ------- | ------ | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| open_at | string | **Required** | The RFC 3339 instant at which matching Locations must be open, expressed with `Z` or a numeric offset. The Platform selects the instant that represents the Buyer's intent. The Business evaluates it exactly as supplied using each Location's authoritative `timezone`; the supplied offset does not identify that timezone. |

### Location Distance

| Name   | Type                                       | Requirement  | Description                                                                                                                                                                             |
| ------ | ------------------------------------------ | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| center | [Geo](/draft/specification/reference/#geo) | **Required** | Explicit center of the radius. The Platform MUST supply it; the Business MUST NOT derive it from context, signals, an IP address, or `serves`.                                          |
| max    | number                                     | **Required** | Inclusive maximum distance in RFC 7035 distance unit (meters). A Business unable to honor the supplied value MUST reject the request rather than clamp it or substitute another radius. |

### Location Serves

| Name    | Type                                                 | Requirement | Description                               |
| ------- | ---------------------------------------------------- | ----------- | ----------------------------------------- |
| point   | [Geo](/draft/specification/reference/#geo)           | Optional    | WGS 84 coordinates of the service target. |
| address | [Locality](/draft/specification/reference/#locality) | Optional    | Coarse locality of the service target.    |

### Error Response

| Name         | Type                                                        | Requirement  | Description                                                       |
| ------------ | ----------------------------------------------------------- | ------------ | ----------------------------------------------------------------- |
| ucp          | UCP Error                                                   | **Required** | UCP protocol metadata. Status MUST be 'error' for error response. |
| messages     | Array\[[Message](/draft/specification/reference/#message)\] | **Required** | Array of messages describing why the operation failed.            |
| continue_url | string                                                      | Optional     | URL for buyer handoff or session recovery.                        |

## Conformance

A conforming REST transport implementation **MUST**:

1. Implement endpoints for each Location capability advertised in the Business's UCP profile, per their respective capability requirements ([Search](https://ucp.dev/draft/specification/common/location/search/index.md), [Lookup](https://ucp.dev/draft/specification/common/location/lookup/index.md)). Each capability **MAY** be adopted independently.
1. Evaluate the `distance` and `serves` relations and the `filters.items` availability predicate only against their explicit Platform-supplied operands. Never derive an operand from `context`, `signals`, or an IP address, and never apply an implicit serviceability or item-availability check when its input is absent.
1. Apply `distance`, `serves`, and every supplied `filters` predicate conjunctively (AND).
1. Support cursor-based pagination for Search according to the shared pagination contract (see [Pagination](https://ucp.dev/draft/specification/common/location/search/#pagination)).
1. Return HTTP 200 for Lookup requests; unknown identifiers result in fewer or no Locations returned (**MAY** include informational `not_found` messages).
1. Return HTTP 200 when a Lookup request exceeds the Business's batch maximum, process the first maximum number of distinct identifiers in request order, and include an informational `batch_limit_applied` message.
