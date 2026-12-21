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

# Identity Capability

* **Capability Name:** `dev.ucp.common.identity`
* **Schema:** `https://ucp.dev/{{ ucp_version }}/schemas/common/identity.json`

## Overview

The Identity capability provides a read-only resource representing the
authenticated Buyer's profile and account state with a Business. While
[Identity Linking](../identity-linking/index.md) establishes an OAuth 2.0
relationship and issues a user identity token, the Identity capability exposes a
structured operation (`Get Identity`) for a Platform to retrieve the
authenticated Buyer's business-scoped attributes and negotiated identity
extensions before starting a cart, checkout, or booking session.

Identity is a Common capability bound to the `dev.ucp.common` service. A single
`Get Identity` call returns user state applicable across every vertical the
Business exposes, including retail shopping and lodging.

Typical upper-funnel use cases include:

* Confirming which account or contact profile is linked with the Business.
* Retrieving vertical- or vendor-specific account state (such as memberships,
  entitlements, or preferences) via negotiated extensions that compose onto
  `dev.ucp.common.identity` to personalize discovery and search experiences.

## Operation

| Operation | Description |
| :--- | :--- |
| **Get Identity** | Retrieve the authenticated Buyer's identity resource and any active extensions. |

## Schema

### Identity

{{ schema_fields('identity_resp', 'common/identity') }}

### Link

{{ schema_fields('types/link', 'common/identity') }}

## Access and Relationship to Identity Linking

`dev.ucp.common.identity` operates at the
[User-authenticated](../identity-linking/index.md#access-levels) access level.
The Platform **MUST** present a valid user identity token obtained via
[Identity Linking](../identity-linking/index.md) on every `Get Identity`
request.

The Business resolves the target user exclusively from the presented user
identity token; `Get Identity` takes no user identifier in the request path or
body. This prevents horizontal privilege escalation and ensures that a Platform
can only read the profile corresponding to the subject of the presented user
identity token.

A Business **MUST** populate `id` with an opaque identifier for the
authenticated user and **SHOULD** issue pairwise identifiers per Platform
(derived from the OAuth client, such as `client_id` or `azp`, per
[OIDC Core §8](https://openid.net/specs/openid-connect-core-1_0.html#PairwiseAlg){ target="_blank" })
to prevent cross-Platform correlation. A Business **MAY** populate additional
profile fields (`email`, `email_verified`, `phone_number`, `phone_verified`,
`first_name`, `last_name`, `links`) according to the granted OAuth scopes, user
consent, and its data-minimization policy.

When populating verification flags (`email_verified`, `phone_verified`), the
corresponding contact field (`email`, `phone_number`) **MUST** also be present.
An explicit `false` value asserts that the Business knows the contact value is
not verified; omitting the flag indicates that no verification assertion is
made.

For `phone_number`, a Business **SHOULD** normalize stored numbers to E.164
format and **MUST** omit `phone_number` (along with `phone_verified`) when a
stored number cannot be reliably normalized rather than returning an
unnormalized local string.

## Extension Composition

Extensions can compose onto `dev.ucp.common.identity` by declaring
`dev.ucp.common.identity` in their `extends` field and defining a
`dev.ucp.common.identity` entry in their schema `$defs`. Both core UCP
extensions and third-party vendor extensions can attach authenticated buyer
state to the identity response without requiring new transport endpoints.

When an extension is negotiated alongside `dev.ucp.common.identity` and the
user identity token carries the scopes required by that extension, the Business
includes the extension in `ucp.capabilities` on the response and populates the
extension-defined top-level properties on the identity payload.

Negotiating an extension does not authorize release of its data; the granted
OAuth scopes on the user identity token remain authoritative. When the user
identity token lacks a scope that an extension requires, the Business **MUST**
return the base identity response, **MUST** omit that extension's properties,
and **MUST** omit the extension from `ucp.capabilities` on the response (so the
Platform can distinguish an ungranted scope from an empty result and request
incremental authorization). The Business **MUST NOT** fail `Get Identity` with
`insufficient_scope` for a missing extension scope.

### Example Response

<!-- ucp:example schema=common/identity op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.identity": [
        { "version": "{{ ucp_version }}" }
      ]
    }
  },
  "id": "usr_9f8e7d6c",
  "email": "e.beckett@example.com",
  "email_verified": true,
  "first_name": "Elisa",
  "last_name": "Beckett",
  "links": [
    {
      "type": "privacy_policy",
      "url": "https://business.example.com/policies/privacy",
      "title": "Privacy Policy"
    }
  ]
}
```

## Messages and Error Handling

A Business **MAY** include a `messages` array of errors, warnings, or
informational notes on the identity response. Transport-level authentication
failures (such as a missing, expired, or revoked Bearer token, or a token
lacking the required scope) follow the normative challenge rules in
[Identity Linking — Error Handling](../identity-linking/index.md#error-handling).

### Message (Error)

{{ schema_fields('types/message_error', 'common/identity') }}

### Message (Warning)

{{ schema_fields('types/message_warning', 'common/identity') }}

### Message (Info)

{{ schema_fields('types/message_info', 'common/identity') }}

## Security Considerations

* **Token-Derived Subject:** A Business **MUST** derive the user identity
  strictly from the validated user identity token presented in the HTTP
  `Authorization` header (using `Bearer`, or `DPoP` with a valid DPoP proof per
  [Identity Linking — Sender-Constrained Tokens](../identity-linking/index.md#sender-constrained-tokens))
  and **MUST NOT** return data belonging to any other user.
* **Data Minimization:** A Business **SHOULD** return only the profile fields
  and extension data needed for the negotiated capabilities and authorized
  scopes. Raw credentials or unmasked sensitive account numbers **MUST NOT** be
  exposed.
* **Opaque and Pairwise Identifiers:** A Business **SHOULD** issue pairwise
  subject identifiers for `id` per Platform (keyed to the OAuth client, such as
  `client_id` or `azp`, per OIDC Core §8) so independent Platforms linked to
  the same Buyer cannot correlate the user across Platforms when PII is
  withheld. A Platform **MUST** treat `id` and any extension identifiers as
  opaque strings and **MUST NOT** assume `id` is portable or identical across
  different Platforms.

## Scopes

The Identity capability defines the following well-known scope for
user-authenticated access:

| Scope | Description |
| :--- | :--- |
| `dev.ucp.common.identity:read` | Read the authenticated Buyer's identity profile and negotiated identity extensions. |

A Business that advertises `dev.ucp.common.identity` **MUST** list
`dev.ucp.common.identity:read` in the `config.scopes` map of its
`dev.ucp.common.identity_linking` capability entry so Platforms can derive and
request the scope required for `Get Identity`.

`dev.ucp.common.identity:read` is the baseline scope gating the `Get Identity`
operation. A Business that applies finer-grained field minimization **MAY**
advertise narrower optional custom scopes in `config.scopes` and declare which
identity fields each scope releases via the per-scope `claims` metadata defined
in
[Identity Linking — Per-Scope Policy and Metadata](../identity-linking/index.md#per-scope-policy-and-metadata).
In that model, only `dev.ucp.common.identity:read` gates access to the
operation (returning at minimum `id`), while additional granted scopes widen
the populated profile fields.

Scope declaration, derivation, and rules for extending this set with custom
scopes are defined in
[Identity Linking — Scopes](../identity-linking/index.md#scopes).

## Transport Bindings

The capability is bound to specific transport protocols:

* [REST Binding](rest.md): RESTful API mapping (`GET /identity`).
* [MCP Binding](mcp.md): Model Context Protocol mapping via JSON-RPC (`get_identity` tool).
