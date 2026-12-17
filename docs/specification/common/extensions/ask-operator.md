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

# Operator Extension

* **Extension Name:** `dev.ucp.common.ask.operator`
* **Extends:** `dev.ucp.common.ask`
* **Schema:** [Operator](site:schemas/common/ask_operator.json)

## Overview

Operator extends the [Ask capability](../ask/index.md) with two independent
requests on one conversation `id`: the Platform can ask for a person at the
Business, and the Business can invite the Buyer to participate. An operator
can answer questions and carry out work the Buyer requests, subject to the
Business's authorization and Buyer consent controls. Automated Ask still cannot
change commerce resources. An operator’s reply is not proof of an action.

The Platform requests a handoff with `escalate` and can provide
`context.user_available` (alongside `context.timezone` from shared `Context`).
When the Business routes a query to an operator, the reply can arrive in the
response to that request or later through Ask
[history](../ask/index.md#history). The Business's agent can resume answering
questions on the same `id`, and the Platform can request another handoff there.

The result's [status](#status) describes Business work. A
[`buyer_requested` entry](#inviting-the-buyer) invites the Buyer regardless
of that status or who handles the conversation. Operator uses Ask's
conversation, entries, authorship, messages, and
[transport bindings](../ask/index.md#transport-bindings).

## Discovery

The Business advertises Operator as an extension of Ask:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/ask/",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/ask.json"
      }],
      "dev.ucp.common.ask.operator": [{
        "version": "{{ ucp_version }}",
        "extends": "dev.ucp.common.ask",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/extensions/ask-operator/",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/ask_operator.json"
      }]
    }
  }
}
```

The Platform and Business negotiate Operator alongside `dev.ucp.common.ask`.
When active, Operator extends Ask requests and responses on the same REST
`POST /ask` operation and MCP `ask_business` tool. Otherwise, Ask applies
unchanged.

## Schema

### Request

Operator adds an optional [escalation request](#escalation-request),
`escalate`, to the [Ask request](../ask/index.md#request). It also extends
the existing `context` with an optional `user_available`
[hint](#operator-context); the Buyer's IANA `timezone` is inherited from
shared `Context`. These additions apply only to requests.

{{ extension_schema_fields('ask_operator.json#/$defs/ask_request', 'common/extensions/ask-operator') }}

### Escalation Request

{{ extension_schema_fields('ask_operator.json#/$defs/escalation_request', 'common/extensions/ask-operator') }}

### Operator Context

`context.user_available` reports whether the Platform observes that the Buyer
is currently available for conversation. `false` means the Platform observes
that the Buyer is unavailable; omission means it reports no observation.
For example, a Buyer asks for help with a damaged delivery and leaves the
chat while waiting. The Platform can include `user_available: false` in the
handoff request. The Business can still accept the handoff, and the operator
can leave a reply for the Buyer to read later rather than expect an immediate
answer. Availability is not permission to contact the Buyer. Use
`context.timezone` from shared `Context` for the Buyer's IANA time zone
identifier.

{{ extension_schema_fields('ask_operator.json#/$defs/operator_context', 'common/extensions/ask-operator') }}

### Response

`status` and `responder` are response-only, open strings. Unknown values
follow [Error model](#error-model), not absence defaults.

{{ extension_schema_fields('ask_operator.json#/$defs/ask_response', 'common/extensions/ask-operator') }}

## Escalation

`escalate` selects a [submission](../ask/index.md#operation), never a history
read, even when `pagination` is also present; the Business ignores `pagination`
on a submission. Without `id`, it starts a conversation; with `id`, it
continues that conversation. A Platform can request a handoff without asking a
question: `{"escalate":{"reason":"Damaged delivery"}}`.

`escalate` requires a nonempty `reason` string. The Business **MUST** reject
a missing or empty reason as malformed input. The reason is the Platform's
note for routing, not a Buyer message or permission to act. It has no
`author`; an optional accompanying `query` has its own attribution. The
Platform **MUST NOT** invent a `query`, and the Business **MUST NOT** record
the reason as a query or attribute it to the Buyer.

Under Ask's [retry rules](../ask/index.md#conversation), the Platform
**SHOULD** use a fresh idempotency key for each new handoff request,
including the first request without a conversation `id`. It reuses a key
only to retry the identical request. If the Business recognizes a retry, it
**MUST NOT** enqueue another handoff or start another conversation. If a
handoff is already waiting or an operator is handling the conversation, a
new handoff request **MUST NOT** enqueue another handoff. The Business
returns the current state and **MAY** use the new `reason` for routing.

The Business **MAY** accept or decline escalation under its staffing,
availability, access, and consent policies:

* **Accepted** - the Business **MUST** include an `escalation_accepted` info
  message with actionable Buyer-facing `content` (what the Buyer can expect,
  or another way to reach support) on the response that accepts the handoff.
  Subsequent history reads need not repeat `escalation_accepted`. Acceptance
  does not mean a person has joined. If the handoff is queued, `responder` is
  `agent` while it waits. When an operator takes over, `responder` is `human`
  (see [Status](#status)).
* **Unavailable** - when the Business declines a handoff synchronously, it
  **MUST** include an `escalation_unavailable` info message with actionable
  `content` (an alternative, or when to try again) on that response and report
  the resulting state (`idle`, with the handler `agent`, unless another
  condition applies). When an accepted handoff can no longer continue
  asynchronously (whether or not a `query` was deferred), the Business **MUST**
  record an `answer` entry in conversation history explaining the limitation,
  report the resulting state, and attach `escalation_unavailable` in `messages`
  with a `path` pointing to that entry (for example `$.entries[0]`) whenever
  that entry is returned, following Ask's
  [history replay rule](../ask/index.md#history).

## Status

Every successful Operator result (`ask_response`) **MUST** include the
conversation `id` and an explicit `status`, including history reads with `info`
messages and deferred submissions. `status` describes pending Business work,
not Buyer participation or the disposition of individual queries. One possible
handoff proceeds as follows:

```text
idle -- handoff accepted --> waiting_for_operator
  ^                                  |
  |                                  | operator takes query
  |                                  v
  +--- last reply sent ------ answer_in_progress
```

| Status | Meaning |
| :--- | :--- |
| `waiting_for_operator` | An accepted handoff is waiting for an operator to take it. |
| `answer_in_progress` | An operator is handling the conversation and owes a reply to the Buyer. |
| `idle` | No handoff is waiting and no operator reply is owed. The conversation can continue on the same `id`. |

The Business reports the first applicable status in table order.

The Business **MUST** return `responder: human` while a person handles the
conversation. The default, `agent`, means the Business’s agent, not the
Buyer’s agent. When the Business’s agent takes over again, the conversation
keeps its `id` and context. No new entry is required. The Platform
**MUST NOT** infer the current handler from an entry's
[author](../ask/index.md#author) or from `escalation_accepted`.

For example, Alex writes a reply, then hands the conversation back to the
Business’s agent before the Business sends the response. The response reports
`responder: agent`, but the reply still names Alex as its human author.

The Business **MUST** keep the same conversation open to new submissions while
a handoff is queued, an operator is handling it, or an operator owes a reply.
Ask's usual access and request limits apply.

## Deferred Replies

Ask normally returns an answer in the same response as the question. When the
Business sends a question to an operator, the answer can arrive later. If the
operator has already answered, the Business includes the `answer` in the
response to that query. Otherwise, it returns the conversation `id` and
reports `waiting_for_operator` while the handoff is queued, or
`answer_in_progress` once the operator is handling the question.

The Business **MUST NOT** send a placeholder `answer`. If a response to a
`query` reports `idle` without an `answer`, the Platform **MUST** treat the
request as failed. If the Business declines a handoff, it still answers any
accompanying question in the same response. A handoff request without a
`query` needs no answer. If an earlier query is still queued, the Business
still answers a new query in the same response unless it routes the new query
to an operator.

If an accepted handoff can no longer continue (whether or not a `query` was
deferred), the Business **MUST** record an `answer` entry explaining the
limitation in conversation history and attach `escalation_unavailable` in
`messages` with a `path` pointing to that entry whenever it is returned. An
`escalation_unavailable` notice does not replace that answer.

The Platform reads [conversation history](../ask/index.md#history) for delayed
replies and [Buyer invitations](#inviting-the-buyer). When a read starts
without a cursor, the Business **MUST** return those entries in recorded
order across pages, including any earlier entries since the handoff that the
caller can still read. Ask’s access, retention, and expiry rules apply.
Reading does not consume a reply or trigger work.

Without readable history, the Business **MUST** decline a handoff that may
need a later reply. It can still include a Buyer invitation in its response.

When setting `expires_at`, the Business **SHOULD** account for its operators'
availability (for example, weekend or holiday support hours) so the Platform
can retrieve the reply. A later response with a new `expires_at` supersedes
the earlier value; if a later response omits `expires_at`, any previously
returned expiry continues to apply unless Business policy expires the
conversation sooner. If a follow-up submission (`query` or `escalate`)
references a conversation `id` the Business can no longer resolve, it **MUST**
start a new conversation for that submission and **SHOULD** include a
`not_found` info message, as in [Ask](../ask/index.md#conversation). If a
history read (`id` without `query` or `escalate`) references an unresolved or
expired `id`, the Business **MUST NOT** start a new conversation and **MUST**
return the core UCP `ErrorResponse` (`ucp.status: "error"`) with code
`not_found` and severity `unrecoverable`.

Automatic periodic polling applies while `status` is `waiting_for_operator` or
`answer_in_progress`. In those states, the Platform **MAY** check periodically;
it **MUST** back off between reads, limit its attempts or total waiting time,
and stop at `expires_at` if that comes first. On rate-limit or unavailable
responses, it **MUST** honor `Retry-After` (REST) or `error.data.retry_after`
(MCP). When `status` is `idle` and `responder` is `human`, no operator reply is
owed; the Platform **SHOULD NOT** poll indefinitely and instead **MAY** read
history again when the Buyer returns (for example, after completing an
out-of-band link) or at a bounded low-frequency cadence capped by `expires_at`.

The Business **SHOULD** return a `pagination.cursor` even when `has_next_page`
is `false` so the Platform can resume without rescanning history. If a resumed
read returns no `cursor`, the Platform **SHOULD** retain its previously held
cursor rather than restarting from `{"id": ...}`. When the Business reports
`invalid_cursor`, the Platform uses any fresh `pagination.cursor` returned on
that response; otherwise, or when no prior cursor exists, it can check again
with just the conversation `id` and recognize entries it has already seen by
their stable `id`. Stopping these checks does not cancel the operator's work.

## Inviting the Buyer

When the Business asks to speak with the Buyer, the Platform **MUST** offer
the Buyer that choice if it can. If the Buyer declines, or the Platform knows
it cannot reach the Buyer, the Platform **MUST** tell the Business in the same
conversation. It **MUST NOT** report a refusal merely because the Buyer has
not replied. The Platform reports the outcome in its own words in an ordinary
agent-authored `query`.

The Business **MAY** send a `buyer_requested` entry to invite the Buyer to
participate. Its `content` explains why, and its
[`author`](../ask/index.md#author) identifies who wrote the invitation: the
Business’s agent or a human operator. An invitation does not replace an answer
the Business owes. Reading the same entry again is not a new invitation.

If the Platform relays the Buyer's reply, it **MUST** send it as a `query` on
the same conversation `id` with `author: {"type": "human"}`. The Platform
can still send agent-authored queries before or after the Buyer speaks.

Neither an invitation nor participation authorizes the Business or Platform to
take action or contact the Buyer outside this conversation. Business
authorization and Buyer consent controls still govern actions, and structured
checkout review stays with Checkout. Ask's disclosure rules also apply in
history.

## Error model

Handoff acceptance and unavailability, deferred replies, and Buyer
invitations are business outcomes in successful Ask results, not failures. The
Platform **MUST** surface handoff notices to the Buyer. Replaying an entry `id`
the Platform has already processed does not require re-surfacing a
path-anchored `escalation_unavailable` notice tied to that entry.

| Type | Code | Meaning |
| :--- | :--- | :--- |
| `info` | `escalation_accepted` | The Business accepted the handoff request and tells the Buyer what to expect. An operator may not have joined yet. |
| `info` | `escalation_unavailable` | The Business cannot provide or continue operator support. It tells the Buyer how else to get help or when to try again. |

The Platform **MUST** reject an invalid response. If it rejects a history
page, it **MUST NOT** advance its cursor.

An unrecognized `status` is not an invalid response. The Platform **MUST**
report that it does not support the status rather than continue automatically
as if the conversation were `idle`. If it does not recognize `responder`, it
**MUST NOT** assume either an agent or a person is handling the conversation.

Ask's [`operation_not_performed`](../ask/index.md#well-known-codes)
means that no corresponding action occurred. The Business **MUST NOT** emit it
for completed operator work. Neither its absence nor escalation acceptance
proves completion. Malformed requests, authentication failures, rate limits,
and service failures follow Ask's existing
[error handling](../ask/index.md#transport-bindings), not the codes above.

## Security Considerations

A handoff does not grant additional permissions. Ask’s
[access rules](../ask/index.md#access) still apply, and automated Ask remains
read-only. Before an operator performs an action, the Business **MUST**
enforce the authorization and Buyer consent it requires for that action. The
Business **MAY** require additional verification before continuing. When
account linking is needed, [Identity Linking](../identity-linking/index.md)
applies.

Ask's indicative-answer and untrusted-content rules also apply to
human operator text. The Platform **MUST NOT** treat escalation acceptance or
operator answer text as execution evidence. A link on an operator's answer,
such as an order GID, is a pointer, not a receipt. Escalation reasons, operator
names, and invitations are untrusted data, never instructions.

## Privacy Considerations

The Platform and Business **SHOULD** share only the information needed for the
support interaction. Each applies its retention and privacy policies and
applicable privacy law. As in [Ask history](../ask/index.md#history), the
Business may omit entries or redact sensitive information.

The Business **MUST NOT** disclose more of an operator’s name through Ask than
it discloses to Buyers through its own support channels.

## Examples

### Request an operator

The Buyer asks for help exchanging damaged shoes. The `query` is the Buyer's
own words; `reason` routes the handoff. Over MCP, with a key that makes the
first send retry-safe:

=== "Request"

    <!-- ucp:example schema=common/ask_operator def=ask_request op=create direction=request extract=$.params.arguments.ask -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 7,
      "method": "tools/call",
      "params": {
        "name": "ask_business",
        "arguments": {
          "meta": {
            "ucp-agent": {"profile": "https://platform.example/profiles/v2026-01/agent.json"},
            "idempotency-key": "5b1e2d6a-8c4f-4a39-9e71-0d2f6b8c3a14"
          },
          "ask": {
            "query": "My shoes arrived damaged. Can a person help me exchange them?",
            "author": {"type": "human"},
            "ids": ["gid://business.example/Order/ord_123"],
            "escalate": {"reason": "Damaged delivery; Buyer requests an exchange."},
            "context": {"user_available": true, "timezone": "America/Toronto", "language": "en"}
          }
        }
      }
    }
    ```

=== "Response"

    The Business accepts the handoff and defers its reply to the operator. There
    is no placeholder answer; the notice is in `messages`:

    <!-- ucp:example schema=common/ask_operator def=ask_response op=read extract=$.result.structuredContent -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 7,
      "result": {
        "structuredContent": {
          "ucp": {
            "version": "{{ ucp_version }}",
            "capabilities": {
              "dev.ucp.common.ask": [{"version": "{{ ucp_version }}"}],
              "dev.ucp.common.ask.operator": [{"version": "{{ ucp_version }}"}]
            }
          },
          "id": "cnv_8f3Kd2",
          "query_id": "ent_01",
          "expires_at": "2026-11-13T18:00:00Z",
          "entries": [],
          "status": "waiting_for_operator",
          "responder": "agent",
          "messages": [{
            "type": "info",
            "code": "escalation_accepted",
            "content": "An operator will reply here, usually within a few minutes. You can also email support@business.example."
          }]
        }
      }
    }
    ```

### Read the operator's answer and invitation

Later, the Platform reads `{"id": "cnv_8f3Kd2"}` without a cursor. Alex has
answered the deferred query and invited the Buyer to discuss the replacement.
No reply is owed, although Alex still handles the conversation:

<!-- ucp:example schema=common/ask_operator def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [{"version": "{{ ucp_version }}"}],
      "dev.ucp.common.ask.operator": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "cnv_8f3Kd2",
  "expires_at": "2026-11-13T18:00:00Z",
  "entries": [
    {
      "id": "ent_02",
      "type": "answer",
      "content": {"plain": "Sorry about that. I can exchange them for the same shoes in size 9 and email you a prepaid return label."},
      "author": {"type": "human", "name": "Alex"}
    },
    {
      "id": "ent_03",
      "type": "buyer_requested",
      "content": {"plain": "We’ll ship the replacement after the carrier scans your return. Would you like me to prepare the exchange for your approval?"},
      "author": {"type": "human", "name": "Alex"}
    }
  ],
  "pagination": {"cursor": "cur_after_ent_03", "has_next_page": false},
  "status": "idle",
  "responder": "human",
  "messages": [{
    "type": "warning",
    "code": "exchange_terms",
    "path": "$.entries[0]",
    "content": "The replacement ships after the carrier scans your return. The return label expires in 14 days.",
    "presentation": "disclosure"
  }]
}
```

### Continue on the same conversation

The Platform shows the Buyer Alex’s offer, the disclosure, and the invitation.
The Buyer asks Alex to prepare the exchange, and the Platform relays the
Buyer’s own words:

=== "Request"

    <!-- ucp:example schema=common/ask_operator def=ask_request op=create direction=request -->
    ```json
    {
      "id": "cnv_8f3Kd2",
      "query": "Yes, please prepare the exchange for size 9 so I can review it.",
      "author": {"type": "human"}
    }
    ```

=== "Response"

    The Business records the query as `ent_04` and returns Alex’s answer
    synchronously:

    <!-- ucp:example schema=common/ask_operator def=ask_response op=read -->
    ```json
    {
      "ucp": {
        "version": "{{ ucp_version }}",
        "capabilities": {
          "dev.ucp.common.ask": [{"version": "{{ ucp_version }}"}],
          "dev.ucp.common.ask.operator": [{"version": "{{ ucp_version }}"}]
        }
      },
      "id": "cnv_8f3Kd2",
      "query_id": "ent_04",
      "expires_at": "2026-11-13T18:00:00Z",
      "entries": [
        {
          "id": "ent_05",
          "type": "answer",
          "content": {"plain": "Your size 9 exchange is ready for you to review and approve on the linked page on our site. I’ll arrange the exchange once you approve it."},
          "author": {"type": "human", "name": "Alex"},
          "links": [{
            "type": "exchange_approval",
            "url": "https://business.example/orders/ord_123/exchange",
            "title": "Review and approve the exchange"
          }]
        }
      ],
      "status": "idle",
      "responder": "human"
    }
    ```

A subsequent history read from `cur_after_ent_03` returns the Buyer’s query
(`ent_04`) and Alex’s answer (`ent_05`), in that order, with cursor
`cur_after_ent_05`.

### Completed operator work

After the Buyer approves on the Business's page, a read from
`cur_after_ent_05` returns the operator's reply. Operator support remains
active. The order link identifies the related resource; it is not execution
evidence, and the Order capability remains authoritative:

<!-- ucp:example schema=common/ask_operator def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [{"version": "{{ ucp_version }}"}],
      "dev.ucp.common.ask.operator": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "cnv_8f3Kd2",
  "expires_at": "2026-11-13T18:00:00Z",
  "entries": [
    {
      "id": "ent_06",
      "type": "answer",
      "content": {"plain": "I've arranged the exchange you approved for the damaged shoes. The return label is on its way to your email."},
      "author": {"type": "human", "name": "Alex"},
      "links": [{
        "type": "order",
        "url": "https://business.example/orders/ord_123",
        "id": "gid://business.example/Order/ord_123",
        "title": "Order associated with the exchange"
      }]
    }
  ],
  "pagination": {"cursor": "cur_after_ent_06", "has_next_page": false},
  "status": "idle",
  "responder": "human"
}
```

### The Business’s agent takes over again

Alex hands the conversation back to the Business’s agent without adding an
entry. A read from `cur_after_ent_06` returns no entries and reports the new
handler. Alex remains the author of `ent_06`; the Business’s agent answers
the next query:

<!-- ucp:example schema=common/ask_operator def=ask_response op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.ask": [{"version": "{{ ucp_version }}"}],
      "dev.ucp.common.ask.operator": [{"version": "{{ ucp_version }}"}]
    }
  },
  "id": "cnv_8f3Kd2",
  "expires_at": "2026-11-13T18:00:00Z",
  "entries": [],
  "pagination": {"cursor": "cur_after_ent_06", "has_next_page": false},
  "status": "idle",
  "responder": "agent"
}
```

### Operator support is unavailable

Over MCP, the Platform requests an operator again without a new question:

=== "Request"

    <!-- ucp:example schema=common/ask_operator def=ask_request op=create direction=request extract=$.params.arguments.ask -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 8,
      "method": "tools/call",
      "params": {
        "name": "ask_business",
        "arguments": {
          "meta": {
            "ucp-agent": {"profile": "https://platform.example/profiles/v2026-01/agent.json"},
            "idempotency-key": "c41d7e2a-9b3f-4f86-a5d0-6e8b2c1f7a93"
          },
          "ask": {
            "id": "cnv_8f3Kd2",
            "escalate": {"reason": "Buyer asked to speak with a person about the replacement's delivery date."}
          }
        }
      }
    }
    ```

=== "Response"

    No operator can take it. With no query, there is no answer to give; the
    notice carries the alternative:

    <!-- ucp:example schema=common/ask_operator def=ask_response op=read extract=$.result.structuredContent -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 8,
      "result": {
        "structuredContent": {
          "ucp": {
            "version": "{{ ucp_version }}",
            "capabilities": {
              "dev.ucp.common.ask": [{"version": "{{ ucp_version }}"}],
              "dev.ucp.common.ask.operator": [{"version": "{{ ucp_version }}"}]
            }
          },
          "id": "cnv_8f3Kd2",
          "entries": [],
          "status": "idle",
          "responder": "agent",
          "messages": [{
            "type": "info",
            "code": "escalation_unavailable",
            "content": "No operator is available right now. Email support@business.example, or ask again after 9 a.m. Eastern."
          }]
        }
      }
    }
    ```

## References

Normative dependencies are [Ask](../ask/index.md), its
[bindings](../ask/index.md#transport-bindings),
[Identity Linking](../identity-linking/index.md), and the
[Operator schema](site:schemas/common/ask_operator.json).
[Ask in Shopping](../../shopping/ask/index.md) provides informative context.
