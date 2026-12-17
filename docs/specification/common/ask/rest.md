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

# Ask - REST Binding

This document specifies the HTTP/REST binding for the
[Ask Capability](index.md).

## Protocol Fundamentals

### Discovery

Businesses advertise REST transport availability for the Common service and
the Ask capability through their UCP profile at `/.well-known/ucp`.

<!-- ucp:example schema=profile def=business_schema -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "services": {
      "dev.ucp.common": [
        {
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/overview",
          "transport": "rest",
          "schema": "https://ucp.dev/{{ ucp_version }}/services/common/rest.openapi.json",
          "endpoint": "https://business.example.com/ucp"
        }
      ]
    },
    "capabilities": {
      "dev.ucp.common.ask": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/ask",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/ask.json"
      }]
    },
    "payment_handlers": {}
  }
}
```

## Endpoints

| Endpoint | Method | Capability | Description |
| :--- | :--- | :--- | :--- |
| `/ask` | POST | [Ask](index.md) | Ask the Business about its resources, policies, and services, including questions other capabilities cannot answer. |

### `POST /ask`

Maps to the [Ask](index.md) capability.

{{ method_fields('ask_business', 'common/rest.openapi.json', 'common/ask/rest') }}

#### Example

The Buyer asks a policy question about a specific product, identified here by
its page URL. `ids` grounds the question in any Business resource, by a
Business-issued Global ID (GID) or by a secondary identifier the Business
recognizes — a SKU, handle, or URL — so the Platform can pass whichever it
already has (see [Scoping a Question](index.md#scoping-a-question)).

=== "Request"

    <!-- ucp:example schema=common/ask def=ask_request op=create direction=request -->
    ```json
    POST /ask HTTP/1.1
    Host: business.example.com
    Content-Type: application/json

    {
      "query": "What is your return policy for these on sale?",
      "ids": ["https://business.example.com/products/winter-jacket"],
      "context": {
        "address_country": "US",
        "language": "en",
        "intent": "buying a discounted winter jacket as a gift"
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=common/ask def=ask_response op=read -->
    ```json
    {
      "ucp": {
        "version": "{{ ucp_version }}",
        "capabilities": {
          "dev.ucp.common.ask": [
            {"version": "{{ ucp_version }}"}
          ]
        }
      },
      "entries": [
        {
          "type": "answer",
          "content": {
            "plain": "Sale items can be returned within 14 days of delivery for store credit. Items returned to a different region may be subject to local return rules — see the refund policy for details.",
            "markdown": "Sale items can be returned within **14 days** of delivery for store credit. Items returned to a different region may be subject to local return rules — see the refund policy for details.",
            "html": "Sale items can be returned within <strong>14 days</strong> of delivery for store credit. Items returned to a different region may be subject to local return rules — see the refund policy for details."
          },
          "links": [
            {
              "type": "refund_policy",
              "url": "https://business.example.com/policies/refunds",
              "title": "Refund Policy"
            }
          ]
        }
      ]
    }
    ```

#### Multi-turn Example

A Business that supports multi-turn conversations returns an opaque `id` that
the Platform replays on the next turn. Turn 1 omits `id` (a new
conversation); turn 2 replays the identifier to build on it.

Turn 1, request — a new conversation (no `id`):

<!-- ucp:example schema=common/ask def=ask_request op=create direction=request -->
```json
POST /ask HTTP/1.1
Host: business.example.com
Content-Type: application/json
Idempotency-Key: 3f2b8c1e-5d4a-4e9b-8a7c-2c6d1e0f9b3a

{
  "query": "Is this jacket warm enough for winter?",
  "ids": ["https://business.example.com/products/winter-jacket"]
}
```

Turn 1, response — the Business issues a conversation identifier:

<!-- ucp:example schema=common/ask def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [
        {"version": "{{ ucp_version }}"}
      ]
    }
  },
  "id": "conv_9a3f2e7b",
  "query_id": "ent_01",
  "expires_at": "2026-06-22T18:30:00Z",
  "entries": [
    {
      "id": "ent_02",
      "type": "answer",
      "content": {
        "plain": "Yes — it's insulated for sub-zero conditions and rated for harsh winter use."
      }
    }
  ]
}
```

Turn 2, request — replay the identifier to continue:

<!-- ucp:example schema=common/ask def=ask_request op=create direction=request -->
```json
POST /ask HTTP/1.1
Host: business.example.com
Content-Type: application/json
Idempotency-Key: 7c9e6679-7425-40de-944b-e07fc1f90ae7

{
  "query": "And is it waterproof?",
  "id": "conv_9a3f2e7b"
}
```

Turn 2, response:

<!-- ucp:example schema=common/ask def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [
        {"version": "{{ ucp_version }}"}
      ]
    }
  },
  "id": "conv_9a3f2e7b",
  "query_id": "ent_03",
  "expires_at": "2026-06-22T18:30:00Z",
  "entries": [
    {
      "id": "ent_04",
      "type": "answer",
      "content": {
        "plain": "It's water-resistant with a durable water-repellent finish — good for snow and light rain, though not fully waterproof."
      }
    }
  ]
}
```

#### History Read Example

A Business that serves history returns it for `id` without `query` (see
[History](index.md#history)). Here the Platform asks for two entries at a
time. The read appends nothing, so it needs no idempotency key.

=== "Request"

    Request — read without a cursor; this Business starts at the first retained
    entry:

    <!-- ucp:example schema=common/ask def=ask_request op=create direction=request -->
    ```json
    POST /ask HTTP/1.1
    Host: business.example.com
    Content-Type: application/json

    {
      "id": "conv_9a3f2e7b",
      "pagination": { "limit": 2 }
    }
    ```

=== "Response"

    Response - both sides of turn 1, with the query and answer entry `id`s
    matching the turn 1 response (`query_id` and `entries[0].id`); `cursor`
    reads turn 2:

    <!-- ucp:example schema=common/ask def=ask_response op=read -->
    ```json
    {
      "ucp": {
        "version": "{{ ucp_version }}",
        "capabilities": {
          "dev.ucp.common.ask": [
            {"version": "{{ ucp_version }}"}
          ]
        }
      },
      "id": "conv_9a3f2e7b",
      "expires_at": "2026-06-22T18:30:00Z",
      "entries": [
        {
          "id": "ent_01",
          "type": "query",
          "content": { "plain": "Is this jacket warm enough for winter?" }
        },
        {
          "id": "ent_02",
          "type": "answer",
          "content": {
            "plain": "Yes — it's insulated for sub-zero conditions and rated for harsh winter use."
          }
        }
      ],
      "pagination": { "cursor": "cur_after_ent_02", "has_next_page": true }
    }
    ```

#### "Can't Answer" Example

When the Business cannot address the question, the response is still HTTP 200
with an `answer` entry stating the limitation.

<!-- ucp:example schema=common/ask def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [
        {"version": "{{ ucp_version }}"}
      ]
    }
  },
  "entries": [
    {
      "type": "answer",
      "content": {
        "plain": "I don't have information about competitor pricing. For questions about this store's products, I can help with policies, materials, fit, and availability."
      }
    }
  ]
}
```

## HTTP Headers

The following headers are defined for the HTTP binding.

{{ header_fields('ask_business', 'common/rest.openapi.json') }}

### Specific Header Requirements

{{ header_requirements('ucp_agent') }}

* **Idempotency-Key**: The Common service declares `Idempotency-Key` as an
    optional request header. A Platform **SHOULD** include a fresh key on each
    logical submission, including a first turn without `id`, and reuse it
    only to retry that identical request; a read needs no key, and a read
    that reuses one can return a stale cached result (see
    [Conversation](index.md#conversation)). When present, the Business
    **MUST**:
    1. Store the key with the result for at least 24 hours.
    2. Return the cached result for a duplicate key whose request body matches
       the original, without appending a second turn or starting a second
       conversation, and only to the extent the current request is authorized
       to access it.
    3. Return `409 Conflict` if the key is reused with a mismatched body.
    See [Message Signatures — Replay Protection](../../signatures.md#replay-protection)
    for the full payload-matching contract.

## Error Handling

UCP uses a two-layer error model separating transport errors from business outcomes.

### Transport Errors

Use HTTP status codes for protocol-level issues that prevent request processing:

| Status | Meaning |
| :--- | :--- |
| 400 | Bad Request - Malformed JSON or missing required parameters, including a request that carries no active selector (see [Operation](index.md#operation)) |
| 401 | Unauthorized - Missing or invalid authentication |
| 403 | Forbidden - Authenticated caller lacks the required scope or access to the requested resource |
| 409 | Conflict - `Idempotency-Key` reused with a mismatched request body |
| 429 | Too Many Requests - Rate limited; honor `Retry-After` when present |
| 500 | Internal Server Error |
| 503 | Service Unavailable - Temporary unavailability; honor `Retry-After` when present |

### Business Outcomes

Ask business outcomes return HTTP 200 with the UCP envelope and `entries`.
See [Answer](index.md#answer) for submission requirements. Per-answer warnings
or info notes, including history-read `info` codes (`history_unavailable`,
`invalid_cursor`), ride in the optional `messages` array. See
[Ask Overview](index.md#messages-and-error-handling) for message semantics.

Capability-negotiation failures and unresolved history reads instead return
the core UCP `ErrorResponse` (`ucp.status: "error"`) without `entries`, still
using HTTP 200. For an unresolved history read, the Business **MUST** include
a message of type `error` with code `not_found` and severity `unrecoverable`.
See [Error Handling](../../overview/index.md#error-handling) and
[Conversation](index.md#conversation).

#### Example: Answer with a Disclosure Warning

When an answer touches on a regulated disclosure (allergens, safety, legal),
the binding disclosure is referenced as a warning with
`presentation: "disclosure"`. The answer itself states the limitation and
defers to the binding source.

<!-- ucp:example schema=common/ask def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [
        {"version": "{{ ucp_version }}"}
      ]
    }
  },
  "entries": [
    {
      "type": "answer",
      "content": {
        "plain": "This nut butter is made with almonds. For complete allergen information, please consult the on-product allergen disclosure, which is the authoritative source.",
        "markdown": "This nut butter is made with almonds. For complete allergen information, please consult the on-product allergen disclosure, which is the authoritative source."
      },
      "links": [
        {
          "type": "faq",
          "url": "https://business.example.com/faq/allergens",
          "title": "Allergen FAQ"
        }
      ]
    }
  ],
  "messages": [
    {
      "type": "warning",
      "code": "allergens",
      "path": "$.entries[0]",
      "content": "**Contains: tree nuts.** Produced in a facility that also processes peanuts, milk, and soy.",
      "content_type": "markdown",
      "presentation": "disclosure"
    }
  ]
}
```

#### Example: Unresolved History Read

When a history read (`id` without `query`) targets an expired or unknown
conversation identifier, the Business does not start a new conversation and
returns HTTP 200 with `ErrorResponse` (`ucp.status: "error"`):

<!-- ucp:example schema=common/types/error_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "status": "error",
    "capabilities": {
      "dev.ucp.common.ask": [
        {"version": "{{ ucp_version }}"}
      ]
    }
  },
  "messages": [
    {
      "type": "error",
      "code": "not_found",
      "severity": "unrecoverable",
      "content": "Conversation conv_9a3f2e7b was not found or has expired."
    }
  ]
}
```

## Entities

### UCP Response Ask {: #ucp-response-ask-schema }

{{ extension_schema_fields('ucp.json#/$defs/response_ask_schema', 'common/ask/rest') }}

### Ask Entry {: #ask-entry }

{{ extension_schema_fields('ask.json#/$defs/entry', 'common/ask/rest') }}

### Content {: #content }

{{ extension_schema_fields('ask.json#/$defs/content', 'common/ask/rest') }}

### Author {: #author }

{{ extension_schema_fields('ask.json#/$defs/author', 'common/ask/rest') }}

### Error Response {: #error-response }

{{ schema_fields('types/error_response', 'common/ask/rest') }}

## Conformance

A conforming REST transport implementation **MUST**:

1. When `dev.ucp.common.ask` is advertised in the Business's UCP profile, expose
   `POST /ask` under the `dev.ucp.common` service's REST `endpoint`.
2. Validate request bodies against the [Ask schema](index.md).
3. Return HTTP 200 for every well-formed, authorized, in-limits request; convey
   Ask business outcomes through `entries` and the optional `messages` array,
   and use HTTP error status codes only for transport-level issues
   (authentication, rate limiting, unavailability, malformed input).
   Capability-negotiation failures and unresolved history reads return HTTP 200
   with the core UCP `ErrorResponse` without `entries`.
4. Follow [Answer](index.md#answer) for submissions. A "can't answer" outcome
   is an `answer` entry that states the limitation, not an error code or a
   non-2xx status. A history read may return empty `entries`.
