# Order Capability - REST Binding

This document specifies the REST binding for the [Order Capability](https://ucp.dev/draft/specification/shopping/order/index.md).

## Protocol Fundamentals

### Discovery

Businesses advertise REST transport availability through their UCP profile at `/.well-known/ucp`.

```json
{
  "ucp": {
    "version": "draft",
    "services": {
      "dev.ucp.shopping": [
        {
          "version": "draft",
          "spec": "https://ucp.dev/draft/specification/overview",
          "transport": "rest",
          "schema": "https://ucp.dev/draft/services/shopping/rest.openapi.json",
          "endpoint": "https://business.example.com/ucp/v1"
        }
      ]
    },
    "capabilities": {
      "dev.ucp.shopping.order": [
        {
          "version": "draft",
          "spec": "https://ucp.dev/draft/specification/shopping/order",
          "schema": "https://ucp.dev/draft/schemas/shopping/order.json"
        }
      ]
    },
    "payment_handlers": {}
  }
}
```

### Base URL

All UCP REST endpoints are relative to the business's base URL, which is discovered through the UCP profile at `/.well-known/ucp`. The endpoint for the order capability is the `endpoint` of the entry with `"transport": "rest"` under `ucp.services["dev.ucp.shopping"]` in the business profile.

### Content Types

- **Response**: `application/json`

All response bodies **MUST** be valid JSON as specified in [RFC 8259](https://tools.ietf.org/html/rfc8259).

### Transport Security

All REST endpoints **MUST** be served over HTTPS with minimum TLS version 1.3.

## Operations

| Operation               | Method | Endpoint       | Description                        |
| ----------------------- | ------ | -------------- | ---------------------------------- |
| [Get Order](#get-order) | `GET`  | `/orders/{id}` | Get the current state of an order. |

For the Order Event Webhook (business -> platform push), see the [Order Capability overview](https://ucp.dev/draft/specification/shopping/order/#order-event-webhook).

### Get Order

Returns the current-state snapshot of an order.

#### Input Schema

- `id` (String, required): The order ID (path parameter).

#### Output Schema

| Name          | Type                                                                                   | Requirement  | Description                                                                                                                                                        |
| ------------- | -------------------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ucp           | [UCP Order Response Schema](/draft/specification/reference/#ucp-response-order-schema) | **Required** | UCP metadata for order responses. No payment handlers needed post-purchase.                                                                                        |
| id            | string                                                                                 | **Required** | Unique order identifier.                                                                                                                                           |
| label         | string                                                                                 | Optional     | Human-readable label for identifying the order. MUST only be provided by the business.                                                                             |
| checkout_id   | string                                                                                 | **Required** | Associated checkout ID for reconciliation.                                                                                                                         |
| permalink_url | [Https Url](/draft/specification/reference/#https-url)                                 | **Required** | Permalink to access the order on merchant site.                                                                                                                    |
| line_items    | Array\[[Order Line Item](/draft/specification/shopping/order/#order-line-item)\]       | **Required** | Line items representing what was purchased — can change post-order via edits or exchanges.                                                                         |
| fulfillment   | [Order Fulfillment](#order-fulfillment)                                                | **Required** | Fulfillment data: buyer expectations and what actually happened.                                                                                                   |
| adjustments   | Array\[[Adjustment](/draft/specification/shopping/order/#adjustment)\]                 | Optional     | Post-order events (refunds, returns, credits, disputes, cancellations, etc.) that exist independently of fulfillment.                                              |
| currency      | string                                                                                 | **Required** | ISO 4217 currency code. MUST match the currency from the originating checkout session.                                                                             |
| totals        | [Totals](/draft/specification/reference/#totals)                                       | **Required** | Different totals for the order.                                                                                                                                    |
| policies      | Array\[[Policy](/draft/specification/reference/#policy)\]                              | Optional     | Snapshot of the policies that applied to the items at checkout, captured on the order as a durable record. `applies_to` targets are relative to the response root. |
| messages      | Array\[[Message](/draft/specification/reference/#message)\]                            | Optional     | Business outcome messages (errors, warnings, informational). Present when the business needs to communicate status or issues to the platform.                      |
| attribution   | [Attribution](/draft/specification/shopping/checkout/#attribution)                     | Optional     | Snapshot of the attribution associated with the originating checkout. Read-only on the order.                                                                      |

#### Order Fulfillment

| Name         | Type                                                                                 | Requirement | Description                                                                                                      |
| ------------ | ------------------------------------------------------------------------------------ | ----------- | ---------------------------------------------------------------------------------------------------------------- |
| expectations | Array\[[Expectation](/draft/specification/shopping/order/#expectation)\]             | Optional    | Buyer-facing groups representing when/how items will be delivered. Can be split, merged, or adjusted post-order. |
| events       | Array\[[Fulfillment Event](/draft/specification/shopping/order/#fulfillment-event)\] | Optional    | Append-only event log of actual shipments. Each event references line items by ID.                               |

#### Example

```http
GET /orders/order_abc123 HTTP/1.1
UCP-Agent: profile="https://platform.example/.well-known/ucp"
Accept: application/json
Signature-Input: sig1=("@method" "@authority" "@path" "ucp-agent");created=1706800000;keyid="platform-2026"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:
```

```json
HTTP/1.1 200 OK
Content-Type: application/json

{
  "ucp": {
    "version": "draft",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "draft"}]
    }
  },
  "id": "order_abc123",
  "checkout_id": "checkout_xyz789",
  "permalink_url": "https://business.example.com/orders/abc123",
  "currency": "USD",
  "line_items": [
    {
      "id": "li_shoes",
      "item": { "id": "prod_shoes", "title": "Running Shoes", "price": 3000 },
      "quantity": { "total": 1, "fulfilled": 1 },
      "totals": [
        {"type": "subtotal", "amount": 3000},
        {"type": "total", "amount": 3000}
      ],
      "status": "fulfilled"
    }
  ],
  "fulfillment": {
    "expectations": [
      {
        "id": "exp_1",
        "line_items": [{ "id": "li_shoes", "quantity": 1 }],
        "method_type": "shipping",
        "destination": {
          "street_address": "123 Main St",
          "address_locality": "Austin",
          "address_region": "TX",
          "address_country": "US",
          "postal_code": "78701"
        },
        "description": "Delivered"
      }
    ],
    "events": [
      {
        "id": "evt_1",
        "occurred_at": "2026-01-08T10:30:00Z",
        "type": "delivered",
        "line_items": [{ "id": "li_shoes", "quantity": 1 }],
        "tracking_number": "1Z999AA10123456784",
        "tracking_url": "https://ups.com/track/1Z999AA10123456784",
        "description": "Delivered to front door"
      }
    ]
  },
  "adjustments": [],
  "totals": [
    { "type": "subtotal", "amount": 3000 },
    { "type": "fulfillment", "amount": 800 },
    { "type": "tax", "amount": 304 },
    { "type": "total", "amount": 4104 }
  ]
}
```

```json
HTTP/1.1 200 OK
Content-Type: application/json

{
  "ucp": {
    "version": "draft",
    "status": "error",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "draft"}]
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "not_found",
      "severity": "unrecoverable",
      "content": "Order not found."
    }
  ]
}
```

```json
HTTP/1.1 200 OK
Content-Type: application/json

{
  "ucp": {
    "version": "draft",
    "status": "error",
    "capabilities": {
      "dev.ucp.shopping.order": [{"version": "draft"}]
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "unauthorized",
      "severity": "unrecoverable",
      "content": "Not authorized to access this order."
    }
  ]
}
```

## HTTP Headers

**Request Headers**

| Header            | Required | Description                                                                                                                                                                                                                                                                                                                                                                                                |
| ----------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Authorization`   | No       | `Bearer` credentials. OAuth 2.0 access token issued by the business's authorization server, discovered via RFC 9728 protected-resource metadata where published and RFC 8414 or OpenID Connect Discovery server metadata. Covers both platform self-authentication (client_credentials) and platform authentication on behalf of an end user (authorization_code). See the Identity Linking specification. |
| `X-API-Key`       | No       | Reusable API key allocated to the platform by the business.                                                                                                                                                                                                                                                                                                                                                |
| `Signature`       | No       | RFC 9421 HTTP Message Signature. Required when using HTTP Message Signatures for authentication. Format: `sig1=:<base64-signature>:`.                                                                                                                                                                                                                                                                      |
| `Signature-Input` | No       | RFC 9421 Signature-Input header. Required when using HTTP Message Signatures for authentication. Format: `sig1=("@method" "@path" ...);created=<timestamp>;keyid="<key-id>"`.                                                                                                                                                                                                                              |
| `Request-Id`      | **Yes**  | For tracing the requests across network layers and components.                                                                                                                                                                                                                                                                                                                                             |
| `User-Agent`      | No       | Identifies the user agent string making the call.                                                                                                                                                                                                                                                                                                                                                          |
| `UCP-Agent`       | **Yes**  | Identifies the UCP agent making the call. All requests MUST include the UCP-Agent header containing the signer's profile URI using RFC 8941 Dictionary syntax. The URL MUST point to /.well-known/ucp. Format: profile="https://example.com/.well-known/ucp".                                                                                                                                              |
| `Accept-Language` | No       | Localization. Tells the receiver the user's preferred natural languages, often with "weights" or priorities.                                                                                                                                                                                                                                                                                               |
| `Accept-Encoding` | No       | Compression. The client tells the server which content-codings it supports, usually for compression.                                                                                                                                                                                                                                                                                                       |
| `Accept`          | No       | Response media types the client accepts: `application/json`.                                                                                                                                                                                                                                                                                                                                               |

**Response Headers**

| Header            | Required | Description                                                                                                           |
| ----------------- | -------- | --------------------------------------------------------------------------------------------------------------------- |
| `Signature`       | No       | RFC 9421 HTTP Message Signature for response. Contains the signature value in the format `sig1=:<base64-signature>:`. |
| `Signature-Input` | No       | RFC 9421 Signature-Input header for response. Describes signed components, timestamp, and key ID.                     |
| `Content-Digest`  | No       | JCS-canonicalized body digest per RFC 8785. Format: `sha-256=:<base64-digest>:`.                                      |

### Specific Header Requirements

- **UCP-Agent**: All requests **MUST** include the `UCP-Agent` header containing the platform profile URI using Dictionary Structured Field syntax ([RFC 8941](https://datatracker.ietf.org/doc/html/rfc8941)). Format: `profile="https://platform.example/profile"`.

## Message Signing

Request and response signatures follow the [Message Signatures](https://ucp.dev/draft/specification/signatures/index.md) specification using RFC 9421 HTTP Message Signatures. See [REST Request Signing](https://ucp.dev/draft/specification/signatures/#rest-request-signing) and [REST Request Verification](https://ucp.dev/draft/specification/signatures/#rest-request-verification) for the complete algorithm.

## Conformance

Platforms implementing the REST binding:

- **MUST** include `UCP-Agent` header with profile URL on all requests
- **MUST** check the `messages` array in responses before accessing order data
- **SHOULD** delegate to the business via `permalink_url` for the authoritative order experience - the business site is the source of truth for order details and post-purchase operations

Businesses implementing the REST binding:

- **MUST** serve all endpoints over HTTPS with TLS 1.3+
- **SHOULD** sign responses per the [Message Signatures](https://ucp.dev/draft/specification/signatures/index.md) specification

See [Order Capability - Guidelines](https://ucp.dev/draft/specification/shopping/order/#operations-guidelines) for capability-level requirements that apply across all transports.
