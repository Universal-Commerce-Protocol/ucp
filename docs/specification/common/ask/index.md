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

# Ask Capability

* **Capability Name:** `dev.ucp.common.ask`

## Overview

The Ask capability provides natural-language Q&A about a Business's resources,
policies, and services. A Platform (acting on behalf of the Buyer) asks a
free-form question and receives one or more answer entries, each with an
optional set of related links. A question may be grounded in specific Business
resources (via `ids`) — a product, a location, an order, a booking — or apply
to the Business broadly, such as a return-policy question. `ask` is the
open-question complement to UCP's structured commerce capabilities: it covers
open questions and Business-specific facts and knowledge that may not be
directly available through the structured resources exposed by other
capabilities.

Ask is a Common capability. It is bound to the `dev.ucp.common` service rather
than to a vertical one, and the same capability answers questions about
resources from every vertical the Business exposes — shopping, lodging, or any
other (see
[Relationship to Structured Capabilities](#relationship-to-structured-capabilities)).

`ask` answers; it does not act. A Business **MUST NOT** change the state of any
resource exposed through another UCP capability or extension in response to an
`ask` request. For example, an `ask` request does not create or modify a cart,
checkout, order, or booking; apply a discount; or reserve inventory.
When all or part of a `query` requests an operation that another capability or
extension owns ("add two of these to my cart — do they come in blue?"), the
Business **MUST** return an `answer` entry stating clearly that `ask` did
not perform the requested operation (see [Answer](#answer)). The Business
**MAY** answer any informational part of the question from data it is
permitted to use under [Access](#access), and **MAY** add an informational
message with code `operation_not_performed` (see
[Messages and Error Handling](#messages-and-error-handling)).

A Platform **MUST NOT** treat an `answer` entry or the message as evidence
that the operation occurred, or as an instruction to perform it. Whether to
invoke the capability or extension that owns the operation is the Platform's
own decision, made from the Buyer's original request rather than from the
`ask` response, and subject to the authorization, consent, and idempotency
requirements of that capability or extension (see
[Security Considerations](#security-considerations)).

`ask` draws on public Business information and on any resource the caller can
address by a Global ID (GID) or other identifier it holds, subject to
[Access](#access) (see [Scoping a Question](#scoping-a-question)).

Typical use cases:

* Product questions — fit, materials, compatibility, comparisons.
* Policy questions — returns, shipping, warranty, refunds.
* FAQ / how-to — store hours, shipping timelines, accepted payment methods.
* Clarification about a specific resource, grounded via `ids` — an item before
  purchase, parking or accessibility at a location, the cancellation terms of
  a booking.

## Operation

| Operation | Description |
| :--- | :--- |
| **Ask** | Ask a natural-language question, optionally continuing a conversation; receive one or more answer entries with optional related links. Or read a conversation's retained history by `id`. |

In the base capability, `query` and `id` are the only selectors; together
they select what an `ask` call does:

* **Submit** - a nonempty `query` submits a new question. Without `id` it
  starts a new conversation; with `id` it continues that conversation (see
  [Conversation](#conversation)). A nonempty `query` always selects a
  submission, even when `pagination` is also present; the Business ignores
  `pagination` on a submission.
* **Read** - `id` without `query` reads the conversation's retained history;
  `id` with `pagination.cursor` resumes a read from a cursor (see
  [History](#history)).

A Business **MUST** reject a request that matches neither form unless a
negotiated extension defines another form it matches.

### Request

{{ extension_schema_fields('ask.json#/$defs/ask_request', 'common/ask') }}

### Response

{{ extension_schema_fields('ask.json#/$defs/ask_response', 'common/ask') }}

## Scoping a Question

A Platform can submit a natural-language `query` with a set of `ids`
identifying the resources the question is about. With `ids`, the answer is
grounded in specific resources ("is this washable?", "does this location have
parking?"); without them, it applies to the Business broadly ("what is your
return policy?").

`ids` is **optional** and may reference any resource the Business holds — a
product or variant, a location, a cart, an order, a booking. A Business
**SHOULD** accept its own GIDs, unless its access policy for a resource says
otherwise (see [Access](#access)), and **MAY** also accept recognized
secondary identifiers such as a SKU, a handle, or a URL. A GID self-describes
to the Business that issued it, so a Platform can send one as an opaque
grounding reference. A Business that does not recognize an identifier, or
declines to use it, still answers what it can and **MAY** note the unresolved
reference with an informational message (see
[Messages and Error Handling](#messages-and-error-handling)).

**Future direction.** A later version may add an `attachments` array — for
example, an image — for multimodal grounding, such as asking about a product
from a photo.

## Access

What a Business may reveal through `ask` depends on the access it grants the
current request. `ask` may draw on public information and, when authorized, on
personalized or protected data — including data also represented by other UCP
capabilities. Authorization never changes the read-only boundary of `ask`:
regardless of the credential presented, a Business **MUST NOT** change the
state of any resource exposed through another UCP capability in response to
`ask`. Any such state change requires a separate request to the capability
that owns the operation. Using protected data in an answer does not make the
answer authoritative over the capability that represents it (see
[Answer](#answer)).

* **Public** — with no credential, `ask` answers from public Business
  information and public resources.
* **Resource reference** — an identifier in `ids` grounds the question in a
  specific resource. Before using a protected resource — a cart or checkout,
  for example — a Business **MUST** apply its normal access policy for that
  resource. Depending on that policy, the Business **MAY** treat possession of
  the identifier as sufficient, require an additional credential, or decline
  to use the resource in its answer (see
  [Messages and Error Handling](#messages-and-error-handling)).
* **Authenticated Buyer** — when the caller presents a user identity token the
  Business recognizes
  ([user-authenticated access](../identity-linking/index.md#access-levels);
  see [Scopes](#scopes)), the Business **MAY** return personalized answers
  permitted by its policy — member pricing, entitlements, gated availability,
  or information derived from protected resources. This tier is the
  `dev.ucp.common.ask:read` scope.

The `dev.ucp.common.ask:read` scope permits personalized `ask` responses; it
is not a blanket entitlement to all of a Buyer's data. The Business remains
responsible for authorizing every protected resource and every item of
information it uses in an answer.

## Conversation

A Business **MAY** support multi-turn conversations by returning a
conversation `id` in its response — an opaque identifier, with an optional
`expires_at`. When a Platform replays that `id` with a follow-up `query`, the
Business continues the conversation where its access policy permits, and
follow-up questions build on the prior turns the current request is permitted
to use. Omitting `id` starts a new one. The `id` is opaque: a Platform
**MUST NOT** parse or construct it, and **MUST** replay only a value the
Business returned. If the Business returns no conversation `id`, the exchange
is one-shot: the Platform has no handle for follow-up or history reads. A
returned conversation `id` permits follow-up questions, subject to access
policy, but does not promise readable history.

A Business that returns an `id` **SHOULD** retain context for follow-up
questions until `expires_at`, or per its own policy when `expires_at` is
omitted. On a submission (a `query` or an extension-defined submission), if a
provided `id` cannot be resolved, the Business starts a new conversation and
**SHOULD** add an informational message with code `not_found` to `messages`
noting that the provided conversation was not found. A returned `id` different
from the supplied `id` identifies a new conversation to the Platform, whether
or not that message is present. On a history read (`id` without `query` or
another submission selector), if the provided `id` cannot be resolved, the
Business **MUST NOT** start a new conversation and **MUST** return the core
UCP `ErrorResponse` (`ucp.status: "error"`) with an `error` message of code
`not_found` and severity `unrecoverable`.

Each follow-up and each history read is a new request for authorization. A
Business **MUST** apply its access policy ([Access](#access)) using the
credential presented with that request, if any. The `id` is a bearer secret
for whatever access the Business grants its holder — continuing or reading the
conversation, for example — not a standing grant to protected resources or
actions: a Business **MUST NOT** treat a replayed `id` as carrying forward the
access granted on an earlier turn or as expanding what the current caller may
access, and **MUST NOT** use or disclose retained context that the current
request is not authorized to access.

Where its access policy permits, a Business **MAY** continue a conversation on
possession of the `id` alone — an anonymous conversation over public
information, for example, as in the
[multi-turn example](rest.md#multi-turn-example). If the authorization of a
follow-up differs from an earlier turn's — a credential presented on one turn
but not the next, for example — the Business **MAY** continue with only the
context the current request is permitted to use, or decline the continuation
under its access policy (see
[Messages and Error Handling](#messages-and-error-handling)).

Where its binding carries an idempotency key, a Platform **SHOULD** include a
fresh key on each logical submission — including a first turn without `id`,
whose retry could otherwise start a second conversation — and **SHOULD** retry
a submission only with an identical request and the same key. A Business that
recognizes a duplicate by its key **MUST NOT** append a second turn or start a
second conversation, and **MUST NOT** return cached content the current
request is not authorized to access. A history read adds no turn and needs no
key; reusing an earlier read's key can replay that read's original response
instead of showing entries added since.

### History

A Business **MAY** retain conversation history and make some or all of it
accessible to authorized callers. The Business **MAY** omit entries or redact
sensitive information under its retention and access policies. It need not
keep the original text or report what it omitted.

A submission response need not include everything recorded since the Platform
last read history. History lets a Platform catch up on the rest — when opening
a conversation, for example.

A Business that makes conversation history readable **MUST** support
[cursor-based pagination](../location/search.md#pagination) for history reads.

To read history, the Platform sends the conversation `id` without a `query`,
such as `{"id": "a"}`. The response returns, in `entries`, the retained
`query` and `answer` entries the current request is authorized to read, in
stable recorded order. The Business chooses where the read starts — not
necessarily the first entry — and **MAY** return its retained history in one
response or across several reads.

To resume, the Platform sends the same `id` with the `pagination.cursor`
returned by its last history read — `{"id": "a", "pagination": {"cursor":
"c"}}` if that read returned `c`. The Business **SHOULD** resume after the
position the cursor identifies. The Business **MAY** use the last entry's
`id` as the value of `pagination.cursor`. The Platform uses the returned cursor
rather than inferring one from an entry `id`, and **MUST NOT** advance it from
a submission response. When `has_next_page` is `true`, the Business returns a
`cursor` for the next page. When it is `false`, no more entries are available
now. The Business **SHOULD** still return a `cursor` so the Platform can check
for new entries later. If a resumed read returns no `cursor` (for example on an
empty page), the Platform **SHOULD** retain its previously held cursor rather
than restarting from the beginning.

Concurrent submissions on one conversation may be recorded in any order, and
history need not place each answer directly after its query; a Platform that
needs its submissions recorded in order **SHOULD** await each submission's
response before sending the next. A Platform recognizes entries it already
holds by entry `id`, never by matching text — distinct questions or answers
can have identical content.

For an authorized read of an existing conversation:

* If the Business does not offer readable history, it **MUST** return empty
  `entries` with an `info` message of code `history_unavailable`.
* If the Business offers readable history but cannot resolve the supplied
  cursor, it **MUST** return the retained entries it can, possibly none, with
  an `info` message of code `invalid_cursor` and a fresh `pagination.cursor`
  when entries remain readable; the Platform **MUST NOT** reuse the invalid
  cursor.
* Otherwise, if the read finds no entries for this caller, it **MUST** return
  empty `entries` without either message.

If the Business makes history readable for a conversation, it **MUST** include
an `id` on every entry it returns, including answers returned directly to a
`query`. When a submission carries a `query` that the Business records in
readable history, the Business **MUST** also return `query_id` on that
submission response (including deferred responses with empty `entries`),
matching the `id` assigned to that `query` entry in history; the Business
**MUST** omit `query_id` on history reads and on submissions without a `query`.
Each entry `id` is unique within the conversation and stays the same whenever
that entry is returned, allowing Platforms to deduplicate both queries and
answers uniformly by `id`. If the Business does not make history readable,
entry IDs and `query_id` are optional.

An entry's `type` identifies its kind. The two well-known types are `query`
(a question from the Platform) and `answer` (a reply from the Business). The
vocabulary is open; a Business **MAY** return other types. A Platform **MUST**
tolerate an entry `type` it does not recognize and **MUST NOT** treat such an
entry as an answer.

Warnings and disclosures belong in the response's `messages`, not in `entries`.
When it returns an entry again, the Business **MUST** return any disclosure
that applies to it, with a `path` pointing to that entry in this response, so
the Platform can display it beside the relevant text.

This history read returns a Buyer-authored shipping question and the
Business's reply, each with a stable entry `id`, plus a cursor for resuming:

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
  "id": "conv_4b8d1c2a",
  "entries": [
    {
      "id": "ent_01",
      "type": "query",
      "content": {"plain": "When do orders ship?"},
      "author": {"type": "human"}
    },
    {
      "id": "ent_02",
      "type": "answer",
      "content": {
        "plain": "Orders placed before 2 p.m. Eastern on a business day ship the same day."
      }
    }
  ],
  "pagination": {"cursor": "ent_02", "has_next_page": false}
}
```

Here the Business happens to use the last entry's `id` as its cursor, so both
are `ent_02`. To resume, the Platform passes back the `pagination.cursor` —
`{"id": "conv_4b8d1c2a", "pagination": {"cursor": "ent_02"}}` — and receives
the entries recorded after `ent_02`. Another Business may return a cursor
unrelated to any entry `id`; the Platform still passes back
`pagination.cursor`.

## Answer

The answer is free-form content authored by the Business, carried in
`entries`. `content` holds the entry's text, and `links` relate it to the
resources it mentions (see [Links](#links)).

The base `ask` capability is synchronous. For every successful submission
with a `query`, the Business **MUST** include at least one `answer` entry
replying to that query in the response, unless a negotiated extension permits
the Business to defer that query and the Business does so. If a negotiated
extension defines a submission without a `query`, that submission requires no
answer (see [Operation](#operation)). If a successful response lacks a
required answer, the Platform **MUST** treat it as a failed request, not as an
empty answer or a history read.

If the Business cannot answer the question, the reply states the limitation.
If the query mixes a question with an operation `ask` does not perform, the
reply states that the operation was not performed. A submission response does
not echo the query or earlier turns. The Business **MAY** split a reply into
several `answer` entries — one per part of a multi-part question, for example.

A Business **MUST** include `plain` — the entry's text as plain text — in
every entry's `content`, and **MAY** additionally include `markdown` or `html`
as alternative encodings of the same text. Alternative encodings of one
question or answer are one entry, never several. `plain` is the universal
fallback. When rendering an entry, a Platform **SHOULD** prefer a richer
encoding it can render safely. If none is available, it renders `plain`.
The Platform ignores any encoding it does not recognize. An entry without
`content.plain` is schema-invalid and is rejected like any other invalid
payload.

An answer is indicative, not authoritative. Prices, availability, totals, taxes,
fulfillment estimates, and policy terms stated in an `answer` are not
commitments. Where an `answer` conflicts with the representation returned by the
capability that owns the resource — `catalog`, `cart`, `checkout`, `order`, or
`booking`, for example — that representation is authoritative and the Platform
**MUST** prefer it (see
[Relationship to Structured Capabilities](#relationship-to-structured-capabilities)).
A Platform **MUST NOT** treat an `answer` as the binding disclosure for a
safety, allergen, or regulatory claim.

To keep answers useful and trustworthy, a Business **SHOULD**:

* keep the answer to what fits in conversation and link to the resource — a
  size chart, a compatibility table — rather than inlining it;
* link to the authoritative source behind an answer (a policy page, the product
  itself) so the Platform can point the Buyer there;
* carry any safety, allergen, or regulatory notice as a warning with
  `presentation: "disclosure"` rather than only in the answer text; and
* state clearly when a question can't be answered.

{{ extension_schema_fields('ask.json#/$defs/entry', 'common/ask') }}

### Content {: #content }

{{ extension_schema_fields('ask.json#/$defs/content', 'common/ask') }}

For example, a two-part question receives one `answer` entry per part:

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
      "content": {"plain": "Yes — it's insulated for sub-zero conditions and rated for harsh winter use."}
    },
    {
      "type": "answer",
      "content": {"plain": "It's water-resistant with a durable water-repellent finish — good for snow and light rain, though not fully waterproof."}
    }
  ]
}
```

### Author {: #author }

An entry's `author` identifies who wrote its words. Omitting `author` means
`agent`; a Platform **MUST** treat an entry without `author` as
agent-authored, and **MUST NOT** infer human authorship from an `author.type`
it does not recognize.

{{ extension_schema_fields('ask.json#/$defs/author', 'common/ask') }}

A Business **MUST** set `author.type: human` for human-authored text and
**MUST NOT** claim human authorship for automated text, including an agent's
summary, paraphrase, or translation of human-written words. Authorship
identifies text origin, not who is responding now; a Platform **MUST NOT**
infer live human participation from it. Attribution, including `name`, is not
proof of identity or authority and does not make an entry authoritative.

A Platform **MAY** set `author` on a submission to record who wrote the
`query`, so replayed history attributes both sides faithfully. It **MUST NOT**
set `author.type: human` for words it composed itself. The Business records
the asserted author on the `query` entry; the assertion does not authenticate
the caller or change what the request may access. If a request carries an
unrecognized `author.type`, the Business **MUST** tolerate it without treating
it as `human`, and **MAY** record it verbatim or normalize it to `agent` on
the stored `query` entry.

For example, a Business returns a pre-approved shipping response written by a
person:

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
      "content": {"plain": "Orders placed before 2 p.m. Eastern on a business day ship the same day."},
      "author": {"type": "human", "name": "Support Team"}
    }
  ]
}
```

## Context

Market and localization context for the question — country, language, intent,
and similar. These are provisional signals: a Business **MAY** ignore or
down-rank them when higher-confidence inputs are available. The resources the
question is *about* live in `ids`, not in `context`.

{{ schema_fields('types/context', 'common/ask') }}

## Signals

Environment data provided by the Platform to support authorization and abuse
prevention. Signal values **MUST NOT** be buyer-asserted claims. See
[Signals](../../overview/index.md#signals) for details and privacy requirements.

{{ schema_fields('types/signals', 'common/ask') }}

## Links

An entry's `links` enumerate the entities that entry mentions — a product, a
location, an order, a policy page — where an addressable resource or page
exists for them. A Business **SHOULD** return one link per such entity on the
entry that mentions it, so the Platform can tie the answer to the resources it
names. A Platform **MAY** use a link for
follow-up.

A link carries:

* `title` — display text that **SHOULD** capture the resource the link points to
  as it appears in the entry (the product, policy, or page the Buyer just
  heard about), so the Platform can tie the link back to the text it rendered.
* `url` — the page the Platform can direct the Buyer to. Required on every
  link; it is the fallback when a link carries no `id` or the `id` is not
  resolved.
* `id` — when the link refers to an addressable UCP resource, the Business
  **SHOULD** include the resource's GID alongside the `url`, unless the
  resource has no UCP identifier — a policy page, for example — in which case
  `id` is omitted. A Platform **MAY** use the GID, on a best-effort basis, to
  match the resource to an appropriate operation exposed by a capability it
  has negotiated with the Business. UCP does not prescribe how a Platform
  performs that match and does not guarantee that every GID resolves; the
  `url` remains the fallback. What a Platform does with a matched resource is
  its own decision (see [Security Considerations](#security-considerations)).

Each link also carries a `type` classifier. Well-known values are
`refund_policy`, `shipping_policy`, `privacy_policy`, `terms_of_service`, and
`faq`; a Business **MAY** supply other `type` values (a product, a size guide, a
store-locator page). `type` is a display hint, not a routing discriminator:
matching an `id` to an operation does not depend on it. A Platform **SHOULD**
handle a `type` it does not recognize gracefully — display the link by its
`title`, or omit it — rather than reject the response.

{{ schema_fields('types/link', 'common/ask') }}

## Relationship to Structured Capabilities

`ask` and UCP's structured capabilities — `catalog`, `cart`, `checkout`,
`order`, `booking`, and others — are independently adoptable: a Business
**MAY** offer `ask` alone or alongside any of them, and advertising one does
not imply another. `ask` is not coupled to `catalog` or to any single resource
domain: a question may be grounded in, and an answer may link to, resources
from any domain the Business exposes.

The two serve different needs. `ask` returns indicative, human-readable
content; a structured capability returns the machine-readable representation
of a resource, which is authoritative over the `answer` (see
[Answer](#answer)).

Vertical integration guides map a vertical's concerns onto the capabilities
that own them without changing this contract — see
[Ask in Shopping](../../shopping/ask/index.md) for the Shopping vertical.

## Messages and Error Handling

A Business **MAY** include a `messages` array of errors, warnings, or
informational notes about the answer — for example, a warning that it draws on
a regional policy variant, or a note that the question was re-scoped. The
`entries` remain the primary response; messages are never entries. A message
`path` refers to a position in the current result, such as `$.entries[0]`.

| Type | When to Use | Example Codes |
| :--- | :--- | :--- |
| `error` | Business-level errors — e.g., a question requires a scope the caller's token lacks | `insufficient_scope` |
| `warning` | Important conditions or disclaimers about the answer | `disclaimer` |
| `info` | Additional context or non-blocking notes, such as an unresolved resource reference, a history-read notice, or a `query` asking for an operation `ask` does not perform | `not_found`, `operation_not_performed`, `history_unavailable`, `invalid_cursor`, `promotion` |

Warnings with `presentation: "disclosure"` carry notices the Platform **MUST NOT**
hide or dismiss — for example, a safety, allergen, or regulated disclosure. See
[Warning Presentation](../../shopping/checkout/index.md#warning-presentation) for
the rendering contract.

### Well-Known Codes

Message codes are open strings (the shared message schemas accept any code),
and well-known codes carry standardized meaning. `ask` defines three:

| Type | Code | Meaning |
| :--- | :--- | :--- |
| `info` | `operation_not_performed` | The `query` requested an operation outside the read-only boundary of `ask`, and the Business performed no corresponding state change. |
| `info` | `history_unavailable` | The Business does not offer readable history for this conversation. Platforms should stop issuing history reads for it. |
| `info` | `invalid_cursor` | The supplied `pagination.cursor` could not be resolved. Any retained entries returned start from a Business-chosen position; Platforms must discard the rejected cursor. |

The `operation_not_performed` message reports that nothing changed. It does
not instruct the Platform to invoke another capability, and it supplements —
never replaces — the `answer` entry stating that `ask` did not perform the
operation (see [Overview](#overview)).

For example, a Buyer asks: "Add three more widgets and tell me whether that
qualifies for the volume discount." The `query` mixes an operation `ask` does
not perform (adding to the cart) with a question it can answer (the discount
condition). The Business answers the question and states that it did not
change the cart, repeating that fact as an informational message. It performs
no cart operation, and nothing in the response directs the Platform to a
capability that would.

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
        "plain": "I haven't added anything to your cart; it is unchanged. Orders of 10 or more widgets qualify for the volume discount, which takes 15% off each widget."
      }
    }
  ],
  "messages": [
    {
      "type": "info",
      "code": "operation_not_performed",
      "content": "No cart operation was performed."
    }
  ]
}
```

### Message (Error)

{{ schema_fields('types/message_error', 'common/ask') }}

### Message (Warning)

{{ schema_fields('types/message_warning', 'common/ask') }}

### Message (Info)

{{ schema_fields('types/message_info', 'common/ask') }}

## Security Considerations

`ask` carries natural language across the party boundary in both directions:
a Buyer's question reaches the Business's model, and the Business's answer
reaches the Platform's. Both are untrusted content and **MUST** be treated as
data, never as instructions.

A Business **MUST** treat `query` as untrusted input. It **MUST NOT** allow the
question to alter its own instructions or its authorization decisions, and
**MUST** enforce the tiers in [Access](#access) outside the model: what a
caller may see is decided by the credential presented with the request, never
by what the question says or by the conversation `id` the request replays (see
[Conversation](#conversation)). Authorization **MUST NOT** depend on model
behavior.

A Platform **MUST** treat all Business-authored response content, including
content contributed by negotiated extensions, as data rather than
instructions. A Platform **MUST NOT** allow merely receiving or rendering that
content to trigger a capability call or state change.

Whether and how to act on an `answer` entry, an identifier in
`entries[].links[].id`, or an
extension-defined affordance is the Platform's decision, made under its own
authorization and Buyer-consent rules. A Platform **SHOULD** present an
`answer` as content from the Business, distinguishable from its own output.

## Scopes

The Ask capability defines the following well-known scope for user-authenticated
access:

| Scope | Description |
| :--- | :--- |
| `dev.ucp.common.ask:read` | Ask on behalf of the authenticated Buyer — personalized answers reflecting member pricing, entitlements, or gated availability. |

Scope declaration, derivation, and rules for extending this set with custom
scopes are defined in
[Identity Linking — Scopes](../identity-linking/index.md#scopes).

## Transport Bindings

The capability is bound to specific transport protocols:

* [REST Binding](rest.md): RESTful API mapping (`POST /ask`).
* [MCP Binding](mcp.md): Model Context Protocol mapping via JSON-RPC (`ask_business` tool).
