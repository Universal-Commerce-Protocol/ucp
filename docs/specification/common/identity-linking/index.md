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

# Identity Linking Capability

* **Capability Name:** `dev.ucp.common.identity_linking`
* **Schema:** `https://ucp.dev/{{ ucp_version }}/schemas/common/identity_linking.json`

## Overview

The Identity Linking capability enables a **platform** to obtain authorization
to perform actions on behalf of a **user** on a **business**'s (relying
party) site.

This linkage is foundational for user-authenticated commerce experiences: accessing
loyalty benefits, personalized offers, saved addresses, wishlists, and order
history. Capabilities without identity linking still operate at public or
agent-authenticated access levels — identity linking upgrades the experience,
it does not gate it.

**This specification uses
[OAuth 2.0](https://datatracker.ietf.org/doc/html/rfc6749){ target="_blank" }**
for authorization. Direct OAuth 2.0 against the business domain (via
[Discovery](#discovery)) is always available. When the business declares
trusted external identity providers in `config.providers`, platforms
**MAY** instead chain identity from a provider via the
[Accelerated IdP Flow](#accelerated-idp-flow), skipping the
browser-based flow when they already hold a suitable upstream token.

### Participants

| UCP Role | Identity Role | Description |
| :------- | :------------ | :---------- |
| **Platform** | User Agent | Trusted intermediary that initiates identity linking and presents user identity tokens to businesses on behalf of the user. |
| **Business** | Authorization Server / Relying Party | Hosts its own OAuth 2.0 authorization server. Authenticates users and issues access tokens scoped to UCP capabilities. |
| **User** | Resource Owner | The person whose identity is being linked. Grants explicit consent to the platform during the OAuth authorization flow. |

### Access Levels

Capabilities operate at three access levels:

| Level | Authentication | Example |
| :---- | :------------- | :------ |
| **Public** | None | Browse a public catalog |
| **Agent-authenticated** | Platform credentials | Guest checkout, create a cart |
| **User-authenticated** | Platform credentials + user identity token | Saved addresses, full order history, personalized pricing |

Identity linking bridges agent-authenticated to user-authenticated access: the
platform obtains a user identity token by completing the OAuth flow described
below, and presents it on subsequent requests.

**Identity linking and capability negotiation are independent layers.** A
capability is advertised and negotiated based on its own profile presence —
never excluded because identity linking is absent. Identity linking, when
present, declares the **scopes** that gate user-authenticated operations
*within* negotiated capabilities (see [Scopes](#scopes)). A merchant whose
profile lists `dev.ucp.shopping.order` has it in the negotiated intersection
either way. If their profile *also* lists identity linking with
`dev.ucp.shopping.order:read` in `config.scopes`, operations covered by
that scope require a user identity token.

### Business-Populated Response Values

When a request is user-authenticated, a business **MAY** populate response
fields it owns for that user from its own stored state, rather than only echoing
values the platform supplied.

Request annotations determine whether the platform may send a field; they do
not assign semantic ownership of its value. A field annotated
`ucp_request: "omit"` is excluded from requests and, when permitted and present
on a response, is populated by the business (for example, `totals`, `messages`,
and `order`). Fields annotated `optional` for an operation, or left unannotated,
may also be supplied by the platform in applicable requests. Where the response
schema and the field's semantic contract permit business-owned user state, the
business **MAY** populate it from stored state on the response (for example,
`buyer` and `payment.instruments[]`).

Identity linking provides the authenticated user context for these values.
When the request is user-authenticated, a business **MAY** return the
user's loyalty membership in `loyalty` (see [Loyalty](../extensions/loyalty.md)), saved
payment instruments in `payment.instruments[]` (see [Checkout](../../shopping/checkout/index.md)), or
buyer profile data in `buyer`, subject to the limits below.

Scalar profile fields connected to the authenticated user, such as
`buyer.email`, `buyer.phone_number`, `buyer.first_name`, and `buyer.last_name`,
use their normal schema-defined values; the base buyer schema does not define
separate selectable ids for email addresses or phone numbers. Fulfillment
destination selection remains governed by the
[Fulfillment](../../shopping/extensions/fulfillment.md) contract. Identity linking
alone neither authorizes nor prohibits proactive disclosure of the precise address
nor recipient-contact fields of an unselected saved fulfillment destination. Any
such disclosure remains subject to the applicable response contract and the
data-minimization guidance in this section.

Businesses **MUST NOT** return stored user-specific state unless the request is
user-authenticated and authorized for the operation. They **MUST** only return
values that belong to the authenticated user and are appropriate for the
current transaction, and **SHOULD** limit them to the data needed for that
transaction. Platforms **MUST** treat returned business-owned identifiers as
opaque and business-scoped, and **MUST NOT** infer raw credentials from a
display value.

### UCP and OAuth

UCP defines commerce semantics (which scopes mean what, which gate which
operations); OAuth ([RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" })
defines identity machinery (endpoints, flows, accepted scope
vocabulary); runtime messages carry per-request advisories.

* **UCP `config.scopes`** declares **hard gates**: scopes that *require*
    user authentication for the operations they cover.
* **OAuth `scopes_supported`** (RFC 8414) declares the **accepted scope
    vocabulary**: every scope the authorization server will honor if
    requested.
* The diff (`scopes_supported` ∖ `config.scopes`) is the **optional
    layer**: scopes the merchant accepts but doesn't gate, used to
    advertise authentication-unlocked features without requiring auth.
* **UCP `messages[]`** carry **runtime contextual hints**: per-request
    notices like `identity_optional` (see
    [Optional Authentication](#optional-authentication)) signaling that
    authenticating would unlock value in the current context.

## General Guidelines

### For Platforms

* **MUST** authenticate token endpoint requests using a method advertised in
    the business's `token_endpoint_auth_methods_supported` metadata
    ([RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }):
    * **Confidential clients** (server-side platforms that can protect a
        credential) **SHOULD** prefer asymmetric methods —
        `private_key_jwt`
        ([RFC 7523 §2.2](https://datatracker.ietf.org/doc/html/rfc7523#section-2.2){ target="_blank" })
        or `tls_client_auth`
        ([RFC 8705](https://datatracker.ietf.org/doc/html/rfc8705){ target="_blank" })
        — and **MAY** use `client_secret_basic`
        ([RFC 6749 §2.3.1](https://datatracker.ietf.org/doc/html/rfc6749#section-2.3.1){ target="_blank" },
        [RFC 7617](https://datatracker.ietf.org/doc/html/rfc7617){ target="_blank" })
        where the business supports it.
    * **Public clients** (native, desktop, browser-extension, and on-device
        agent runtimes per
        [RFC 8252 §8.5](https://datatracker.ietf.org/doc/html/rfc8252#section-8.5){ target="_blank" })
        **MUST** use `none` and rely on PKCE with `S256`
        ([RFC 7636](https://datatracker.ietf.org/doc/html/rfc7636){ target="_blank" })
        as proof-of-possession of the authorization code. Public clients
        **MUST NOT** embed a `client_secret`.

    Platforms **MUST** select the strongest method offered by the business
    that is compatible with the platform's deployment model.

* **MUST** include user identity tokens in the HTTP `Authorization` header
    using the scheme named by the token response's `token_type`: the Bearer
    scheme, `Authorization: Bearer <access_token>`
    ([RFC 6750 §2.1](https://datatracker.ietf.org/doc/html/rfc6750#section-2.1){ target="_blank" }),
    or, for sender-constrained tokens, the DPoP scheme with a DPoP proof
    (see [Sender-Constrained Tokens](#sender-constrained-tokens)).
* **MUST** process `WWW-Authenticate: Bearer` challenges per
    [RFC 6750 §3](https://datatracker.ietf.org/doc/html/rfc6750#section-3){ target="_blank" }
    on `401` and `403` responses to user-authenticated operations.
    Platforms **MUST** extract the `scope` parameter (when present) to
    construct subsequent authorization requests, and **SHOULD** follow
    the `resource_metadata` pointer
    ([RFC 9728](https://datatracker.ietf.org/doc/html/rfc9728){ target="_blank" })
    when present to discover the protecting authorization server.
    Platforms that support DPoP **MUST** process `DPoP` challenges in
    the same way (see
    [Sender-Constrained Tokens](#sender-constrained-tokens)).
* **MUST** implement the OAuth 2.0 Authorization Code flow
    ([RFC 6749 §4.1](https://datatracker.ietf.org/doc/html/rfc6749#section-4.1){ target="_blank" })
    as the account linking mechanism.
* **MUST** use PKCE
    ([RFC 7636](https://datatracker.ietf.org/doc/html/rfc7636){ target="_blank" })
    with `code_challenge_method=S256` for all authorization code exchanges.
* **MUST** validate the `iss` parameter in the authorization response
    ([RFC 9207](https://datatracker.ietf.org/doc/html/rfc9207){ target="_blank" })
    to prevent Mix-Up Attacks. The platform **MUST** verify that the `iss`
    value matches the authorization server's issuer URI (as declared in its
    [RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }
    metadata). If the values do not match, the platform **MUST**
    abort and discard the authorization response.
* **SHOULD** include a unique, unguessable `state` parameter in the
    authorization request to prevent CSRF
    ([RFC 6749 §10.12](https://datatracker.ietf.org/doc/html/rfc6749#section-10.12){ target="_blank" }).
* When `config.providers` is present, the platform **MAY** chain
    identity from a listed provider via the
    [Accelerated IdP Flow](#accelerated-idp-flow). If no listed provider
    is supported or suitable, the platform **MUST** fall back to direct
    OAuth on the business domain via [Discovery](#discovery) (see
    [Identity Providers](#identity-providers)).
* Before initiating identity chaining with a business, the platform
    **SHOULD** offer the user a choice of available identity providers and
    indicate which provider's identity will be shared with the business.
* Revocation and security events:
    * **MUST** call the business's token revocation endpoint
        ([RFC 7009](https://datatracker.ietf.org/doc/html/rfc7009){ target="_blank" })
        when a user initiates an unlink action on the platform side.
    * **SHOULD** support
        [OpenID RISC Profile 1.0](https://openid.net/specs/openid-risc-1_0-final.html){ target="_blank" }
        to handle asynchronous account updates and cross-account protection
        events initiated by the business.

### For Businesses

* **MUST** implement OAuth 2.0
    ([RFC 6749](https://datatracker.ietf.org/doc/html/rfc6749){ target="_blank" }).
* **MUST** publish authorization server metadata via
    [RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }
    at `/.well-known/oauth-authorization-server`.
* **MUST** populate `scopes_supported` in
    [RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }
    metadata to allow platforms
    to detect scope mismatches before initiating an authorization flow.
* **MUST** return the `iss` parameter in the authorization response
    ([RFC 9207](https://datatracker.ietf.org/doc/html/rfc9207){ target="_blank" }).
* **MUST** enforce PKCE
    ([RFC 7636](https://datatracker.ietf.org/doc/html/rfc7636){ target="_blank" })
    validation at the token endpoint for all authorization code exchanges.
    Requests without a valid `code_verifier` **MUST** be rejected.
* **MUST** enforce exact string matching for the `redirect_uri` parameter
    during authorization requests to prevent open redirects and token theft.
    The `redirect_uri` in the token request **MUST** be identical to the one
    in the authorization request. **Exception — loopback redirects:** For
    redirect URIs targeting `127.0.0.1` or `[::1]`, businesses **MUST** ignore
    the port component and match on scheme, host, and path only, to accommodate
    native and desktop clients that obtain an ephemeral port from the OS at
    runtime
    ([RFC 8252 §7.3](https://datatracker.ietf.org/doc/html/rfc8252#section-7.3){ target="_blank" }).
* **MUST** declare supported client authentication methods in
    `token_endpoint_auth_methods_supported`
    ([RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }) and enforce one of the declared methods at the token endpoint.
    Businesses **SHOULD** support at least one asymmetric confidential-client
    method (`private_key_jwt` or `tls_client_auth`) and **MAY** support `none`
    for public clients per
    [RFC 8252](https://datatracker.ietf.org/doc/html/rfc8252){ target="_blank" }.
    When `none` is advertised, businesses **MUST** require PKCE with `S256` and
    **MUST** reject any authorization code redemption that lacks a valid
    `code_verifier`. Requests that fail the negotiated authentication method
    **MUST** be rejected with `invalid_client`; requests that fail PKCE
    **MUST** be rejected with `invalid_grant`.
* **MUST** validate user identity tokens on every user-authenticated request:
    verify `iss`, `aud` (the business's resource server identifier), `exp`,
    scopes, and `client_id` / `azp` (or equivalent) to confirm the token was
    issued to the authenticated platform client
    ([RFC 9068 §4](https://datatracker.ietf.org/doc/html/rfc9068#section-4){ target="_blank" }).
    For a sender-constrained token, businesses **MUST** also verify the
    DPoP proof (see [Sender-Constrained Tokens](#sender-constrained-tokens)).
* **MUST** emit a `WWW-Authenticate` challenge (`Bearer` per
    [RFC 6750 §3](https://datatracker.ietf.org/doc/html/rfc6750#section-3){ target="_blank" },
    `DPoP`, or both)
    on `401 Unauthorized` (`identity_required`) and `403 Forbidden`
    (`insufficient_scope`) responses to user-authenticated operations.
    See [Error Handling](#error-handling) for the full normative
    requirements, including which scheme to use.
* **MUST** implement token revocation
    ([RFC 7009](https://datatracker.ietf.org/doc/html/rfc7009){ target="_blank" }).
    Revoking a `refresh_token` **MUST** also immediately invalidate all
    `access_token`s issued from it.
* **MUST** support revocation requests authenticated with the same client
    credentials used at the token endpoint.
* **MAY** declare trusted external identity providers in
    `config.providers` (see [Identity Providers](#identity-providers)).
    Businesses **MUST** only list providers they explicitly trust and
    **MUST NOT** list their own authorization server.
* When the business lists external identity providers of `type: oauth2` in
    `config.providers`, the business **MUST** support the JWT bearer assertion
    grant type
    ([RFC 7523](https://datatracker.ietf.org/doc/html/rfc7523){ target="_blank" })
    at its token endpoint to accept JWT authorization grants from those
    IdPs, and **MUST** include
    `urn:ietf:params:oauth:grant-type:jwt-bearer` in `grant_types_supported`
    in its RFC 8414 metadata.
* **SHOULD** provide an account creation flow if the user does not already have
    an account, or return a `continue_url` in an `identity_required` error
    response (see [Error Handling](#error-handling)) pointing to an onboarding
    flow.
* **MUST** support standard UCP scopes as defined in the
    [Scopes](#scopes) section.
* **SHOULD** publish protected resource metadata at
    `/.well-known/oauth-protected-resource`
    ([RFC 9728](https://datatracker.ietf.org/doc/html/rfc9728){ target="_blank" })
    and reference it via the `resource_metadata` parameter in
    `WWW-Authenticate` challenges. This lets platforms discover the
    authorization server protecting the resource without relying on
    domain conventions and prepares the deployment for future delegated
    domain conventions. The business **MUST** publish this metadata when
    the authorization server does not live on the business domain.
* Every entry in `authorization_servers` **MUST** be an authorization
    server issuer identifier
    ([RFC 8414 §2](https://datatracker.ietf.org/doc/html/rfc8414#section-2){ target="_blank" })
    whose discovered metadata `issuer` is identical to the entry
    ([RFC 8414 §3.3](https://datatracker.ietf.org/doc/html/rfc8414#section-3.3){ target="_blank" }).
    A hostname that serves OAuth endpoints is not an issuer identifier
    unless its metadata declares it as `issuer`. Branding is a property
    of endpoint URLs (RFC 8414 places no host constraint on
    `authorization_endpoint` or `token_endpoint`) or of redirects from
    them, never of the issuer identifier.
* **SHOULD** support
    [OpenID RISC Profile 1.0](https://openid.net/specs/openid-risc-1_0-final.html){ target="_blank" }
    to signal revocation and account state changes to platforms.

## Discovery

UCP discovery is a three-step pipeline.

**Step 1 — Resolve candidate AS issuers.** Platforms fetch the
business's protected-resource metadata per
[RFC 9728](https://datatracker.ietf.org/doc/html/rfc9728){ target="_blank" };
each entry in `authorization_servers` is a candidate AS issuer (see
[Selection](#selection)). A candidate issuer **MAY** be hosted on a
different origin than the business domain. If the business publishes no
protected-resource metadata, the business domain is the sole candidate
issuer (single-host deployments).

**Step 2 — Fetch AS metadata.** Using a candidate issuer from Step 1,
platforms resolve authorization-server metadata via a strict two-tier
hierarchy. Well-known URLs are constructed per
[RFC 8414 §3.1](https://datatracker.ietf.org/doc/html/rfc8414#section-3.1){ target="_blank" }
(the well-known segment is inserted between the host and any issuer
path, not appended).

1. **RFC 8414 (Primary):** Fetch
   `https://{host}/.well-known/oauth-authorization-server{path}`.
    * `2xx` response: use this metadata. Proceed to Step 3.
    * `404 Not Found`: proceed to OIDC Discovery (item 2).
    * Any other non-2xx response, network error, or timeout: **MUST**
      abort metadata resolution for this issuer. **MUST NOT** proceed to
      item 2.

2. **OIDC Discovery (Fallback):** Fetch
   `{issuer}/.well-known/openid-configuration`.
    * `2xx` response: use this metadata. Proceed to Step 3.
    * Any non-2xx response, network error, or timeout: **MUST** abort
      metadata resolution for this issuer.

Platforms **MUST NOT** silently fall through to OIDC Discovery on any
error other than `404` in item 1.

**Step 3 — Validate the issuer.** The `issuer` value in the discovered
metadata **MUST** byte-for-byte match the candidate issuer being
evaluated (per
[RFC 8414 §3.3](https://datatracker.ietf.org/doc/html/rfc8414#section-3.3){ target="_blank" }).
Platforms **MUST NOT** normalize (e.g., strip trailing slashes) before
comparison.

### Selection

Platforms evaluate each candidate entry from Step 1 through Steps 2
and 3. An entry that fails either step (for example, because its metadata
reports a different `issuer`) **MUST** be discarded and **MUST NOT**
by itself cause discovery to fail. Platforms **MAY** also exclude entries
for authorization servers at which they cannot act as a client (see
[Client Identity](#client-identity)). Among the remaining entries,
platforms **SHOULD** prefer array order, which expresses the business's
preference. Discovery fails only when no entry remains.

### Client Identity

This specification does not define client registration. A platform
acts as an OAuth client of the business's authorization server using a
client identity it has either registered out of band with that server
or established through a client identification method the server
advertises in its metadata — for example, Client ID Metadata Documents
([draft-ietf-oauth-client-id-metadata-document](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-client-id-metadata-document){ target="_blank" }),
where `client_id` is an HTTPS URL at which the platform publishes its
redirect URIs and public keys. Either way, the platform authenticates
at the token endpoint with a method the server lists in
`token_endpoint_auth_methods_supported` (see
[For Platforms](#for-platforms)).

## Account Linking Flow

Identity linking uses the OAuth 2.0 Authorization Code flow with PKCE.

```text
Platform                              Business AS
   |                                       |
   |-- (1) Discover metadata via RFC 8414 -->|
   |<-- authorization_endpoint, token_endpoint, scopes_supported --|
   |                                       |
   |-- (2) Authorization Request --------->|
   |       response_type=code              |
   |       client_id, redirect_uri         |
   |       scope=<derived scope set>       |
   |       code_challenge (S256)           |
   |       state                           |
   |                                       |
   |       [user authenticates and         |
   |        grants consent at business]    |
   |                                       |
   |<-- (3) Authorization Response --------|
   |       code, state, iss                |
   |                                       |
   |  Validate: state matches, iss matches |
   |  discovered issuer URI                |
   |                                       |
   |-- (4) Token Request ----------------->|
   |       grant_type=authorization_code   |
   |       code, redirect_uri              |
   |       code_verifier                   |
   |       client auth (per advertised     |
   |       token_endpoint_auth_method)     |
   |                                       |
   |<-- (5) Token Response ----------------|
   |       access_token, refresh_token     |
   |       token_type, scope               |
```

**Step 2 — Scope set:** Platforms derive the authorization scope set from the
business's `config.scopes` map (see [Scope Derivation](#scope-derivation)).
Platforms **MUST** request only the derived scope set — not a superset.

**Step 3 — Validation:** The platform **MUST** verify that the `state`
parameter matches the value sent in step 2, and that the `iss` parameter
matches the authorization server's `issuer` URI from discovered metadata.
If either check fails, the platform **MUST** discard the authorization
response.

**Step 4 — PKCE:** The `code_verifier` **MUST** correspond to the
`code_challenge` sent in step 2. Businesses **MUST** reject token requests
where `code_verifier` is absent or does not verify against the stored
`code_challenge`.

**Step 5 - Token type:** `token_type` is `Bearer` unless the business
binds the token to a DPoP key, in which case it is `DPoP` (see
[Sender-Constrained Tokens](#sender-constrained-tokens)).

## Sender-Constrained Tokens

User identity tokens are bearer tokens by default: any party that holds
the token string can present it. A platform's client identity is
typically shared by every user of the platform, so client authentication
and `client_id` / `azp` checks bind a token to the platform, not to the
user who linked the account. Businesses **MAY** bind user identity tokens
to a key the platform holds, using DPoP
([RFC 9449](https://datatracker.ietf.org/doc/html/rfc9449){ target="_blank" }).
A DPoP-bound token carries the SHA-256 JWK thumbprint of that key in its
`cnf.jkt` confirmation claim, so a copied token is unusable without a
proof signed by the same key.

Other binding mechanisms do not provide a per-user key. Certificate-bound
tokens
([RFC 8705](https://datatracker.ietf.org/doc/html/rfc8705){ target="_blank" })
bind to the platform's client certificate, and the signing keys in a UCP
profile identify the platform and are the same for every user. A DPoP key
travels in the proof itself, so a platform can hold a distinct key for
each user without publishing it.

The requirements of RFC 9449 apply in full. This section adds only the
rules specific to UCP.

### Signaling

* A business that issues DPoP-bound tokens **MUST** list
    `dpop_signing_alg_values_supported` in its RFC 8414 metadata
    ([RFC 9449 §5.1](https://datatracker.ietf.org/doc/html/rfc9449#section-5.1){ target="_blank" })
    and in the protected resource metadata of each resource that
    accepts them
    ([RFC 9728 §2](https://datatracker.ietf.org/doc/html/rfc9728#section-2){ target="_blank" }).
    The resource's listing is what tells a platform that the resource
    verifies proofs; the authorization server's listing alone does not.
* A business that requires DPoP-bound tokens at a protected resource
    **MUST** set `dpop_bound_access_tokens_required` to `true` in that
    resource's protected resource metadata
    ([RFC 9728 §2](https://datatracker.ietf.org/doc/html/rfc9728#section-2){ target="_blank" }).
    The requirement applies to every access token presented to that
    resource, including tokens that identify only the platform. Requests
    that carry no access token are unaffected.
* A business that advertises neither issues `token_type` `Bearer`, and
    platforms that do not support DPoP link accounts as described in
    [Account Linking Flow](#account-linking-flow).

### Platform Requirements

* When the business's RFC 8414 metadata and the protected resource
    metadata both list `dpop_signing_alg_values_supported` and share an
    algorithm the platform supports, platforms **SHOULD** send a DPoP
    proof with every token request for that resource, including
    requests for tokens that identify only the platform, and
    **SHOULD** bind the authorization code to
    the key with `dpop_jkt`
    ([RFC 9449 §10](https://datatracker.ietf.org/doc/html/rfc9449#section-10){ target="_blank" }).
    Platforms **MUST** send proofs when the protected resource metadata
    sets `dpop_bound_access_tokens_required` to `true`. A platform that
    does not support DPoP, or supports no algorithm that both documents
    list, cannot present access tokens to such a resource and
    **SHOULD NOT** start account linking for it. When the protected
    resource metadata omits `dpop_signing_alg_values_supported`,
    platforms **SHOULD NOT** send a DPoP proof for that resource.
* Platforms **SHOULD** store DPoP private keys so that application code
    cannot read the key material, for example in a hardware or software
    security module
    ([RFC 9449 §11.4](https://datatracker.ietf.org/doc/html/rfc9449#section-11.4){ target="_blank" }).

### Business Requirements

* A business that binds a token **MUST** return `token_type` `DPoP` and
    convey the bound key in the `cnf.jkt` claim, in the JWT access token
    or in its introspection response
    ([RFC 9449 §6](https://datatracker.ietf.org/doc/html/rfc9449#section-6){ target="_blank" }).
* On every request that presents a DPoP-bound token, businesses **MUST**
    verify the proof
    ([RFC 9449 §4.3](https://datatracker.ietf.org/doc/html/rfc9449#section-4.3){ target="_blank" }),
    including that the SHA-256 JWK thumbprint of the proof's key equals
    the token's `cnf.jkt` and that `ath` matches the presented token.
    Businesses **MUST** reject a DPoP-bound token presented with the
    `Bearer` scheme
    ([RFC 9449 §7.2](https://datatracker.ietf.org/doc/html/rfc9449#section-7.2){ target="_blank" }).
* A business whose authorization server lists
    `dpop_signing_alg_values_supported` **SHOULD NOT** issue a DPoP-bound
    access token for a resource whose protected resource metadata omits
    `dpop_signing_alg_values_supported`, and **SHOULD** issue `token_type`
    `Bearer` instead
    ([RFC 9449 §5](https://datatracker.ietf.org/doc/html/rfc9449#section-5){ target="_blank" }).
* Proof lifetime limits, server-provided nonces, and `jti` replay
    handling follow
    [RFC 9449 §11.1](https://datatracker.ietf.org/doc/html/rfc9449#section-11.1){ target="_blank" }.
    A DPoP proof binds the access token, HTTP method, and URI (without
    query) and does not cover the request body
    ([RFC 9449 §11.7](https://datatracker.ietf.org/doc/html/rfc9449#section-11.7){ target="_blank" }).

### Proof Errors

A request rejected solely because its DPoP proof is unacceptable (for
example, it is malformed, outside the accepted `iat` window, reuses a
`jti`, or lacks a required nonce) is not an `identity_required`
condition: the account link is intact and the user is not involved.

* Businesses **MUST** answer such a request with `401` and a `DPoP`
    challenge whose `error` is `invalid_dpop_proof`, or `use_dpop_nonce`
    with a `DPoP-Nonce` header
    ([RFC 9449 §7.1](https://datatracker.ietf.org/doc/html/rfc9449#section-7.1){ target="_blank" },
    [§9](https://datatracker.ietf.org/doc/html/rfc9449#section-9){ target="_blank" }).
    The response **MUST NOT** carry an `identity_required` message.
* Platforms recover by sending a corrected proof, using the supplied
    nonce when one is given. Platforms **MUST NOT** restart account
    linking or prompt the user in response. The same applies to
    `use_dpop_nonce` at the token endpoint
    ([RFC 9449 §8](https://datatracker.ietf.org/doc/html/rfc9449#section-8){ target="_blank" }).
* A proof signed by a key other than the one the token is bound to does
    not authenticate the request. Businesses handle it as an invalid
    token under [Error Handling](#error-handling), with
    `error="invalid_token"`.
* Other challenges for resources that support or require DPoP follow the
    scheme selection rules in [Error Handling](#error-handling), and
    `DPoP` challenges **SHOULD** include `algs`.

### Example

Token request with a DPoP proof, and the bound token response:

```http
POST /oauth2/token HTTP/1.1
Host: merchant.example.com
Content-Type: application/x-www-form-urlencoded
DPoP: <dpop-proof>

grant_type=authorization_code
&code=<auth-code>
&redirect_uri=https://agent.example.com/callback
&code_verifier=<verifier>
&client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer
&client_assertion=<client-assertion>

HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{
  "access_token": "<token>",
  "token_type": "DPoP",
  "expires_in": 3600,
  "refresh_token": "<refresh>",
  "scope": "dev.ucp.shopping.order:read"
}
```

Claims of the issued JWT access token:

<!-- ucp:example skip reason="OAuth access token claims, not UCP payload" -->
```json
{
  "iss": "https://merchant.example.com",
  "aud": "https://merchant.example.com",
  "sub": "user-7781",
  "client_id": "platform-client-id",
  "scope": "dev.ucp.shopping.order:read",
  "exp": 1790903600,
  "cnf": { "jkt": "<sha256-jwk-thumbprint-of-dpop-key>" }
}
```

A user-authenticated request that presents the token:

```http
GET /orders/order_abc123 HTTP/1.1
Host: merchant.example.com
UCP-Agent: profile="https://agent.example.com/.well-known/ucp"
Authorization: DPoP <token>
DPoP: <dpop-proof>
```

The decoded DPoP proof for that request. Header:

<!-- ucp:example skip reason="DPoP proof header, not UCP payload" -->
```json
{
  "typ": "dpop+jwt",
  "alg": "<signing-algorithm>",
  "jwk": {
    "kty": "EC",
    "crv": "<curve>",
    "x": "<base64url-x-coordinate>",
    "y": "<base64url-y-coordinate>"
  }
}
```

Claims:

<!-- ucp:example skip reason="DPoP proof claims, not UCP payload" -->
```json
{
  "jti": "<unique-proof-id>",
  "htm": "GET",
  "htu": "https://merchant.example.com/orders/order_abc123",
  "iat": 1790900000,
  "ath": "<base64url-sha256-of-access-token>"
}
```

## Identity Providers

The `config.providers` map declares external trusted identity providers
from which the business will accept chained identity via JWT bearer
assertions for the [Accelerated IdP Flow](#accelerated-idp-flow). Each
key identifies an IdP namespace and maps to an array of mechanism
entries — an IdP **MAY** offer multiple token acquisition mechanisms
under a single key. The map is additive metadata on top of the
always-available direct OAuth path against the business domain (see
[Discovery](#discovery)); for the chaining path, it is a closed
allowlist — a business **MUST** reject a JWT authorization grant
whose `iss` does not match a listed `oauth2` mechanism entry (see
[Business Token Issuance](#business-token-issuance)).

* **When absent or empty:** platforms run direct OAuth against the
    business domain via [Discovery](#discovery).
* **When present:** platforms **MAY** select a mechanism entry whose
    `type` they support and chain identity via the
    [Accelerated IdP Flow](#accelerated-idp-flow) — typically one
    belonging to an IdP they already hold a valid upstream token for.
    If no listed mechanism is supported or suitable, platforms **MUST**
    fall back to direct OAuth on the business domain.
* **Self-listing forbidden.** Businesses **MUST NOT** list their own
    authorization server in `config.providers`. Chaining-to-self is
    degenerate (the same server would issue and validate the assertion),
    and direct OAuth is already available via [Discovery](#discovery).
    Platforms **MUST** ignore any `oauth2` mechanism entry whose
    `auth_url` matches the business's own issuer URI.

### Provider Configuration

Each key in `config.providers` is a reverse-domain identifier for an IdP
namespace; its value is an array of mechanism entries.

A provider key is a reverse-domain **identifier**, not a schema-bearing entity:
it declares no `schema` URL, so the
[Authority Binding](../../overview/index.md#authority-binding) (which binds an entity's
`schema` URL to its namespace authority) does not apply here. A provider's trust
anchor is its `auth_url`, governed by the discovery rules below; binding
`auth_url` to the provider's namespace authority is a possible future hardening,
tracked separately.

Each entry is described by its `type`:

| Field | Type | Required | Description |
| :---- | :--- | :------- | :---------- |
| `type` | string | Yes | Provider mechanism discriminator. `oauth2` is the only type defined in this version; future versions **MAY** define additional types as non-breaking extensions. |
| `auth_url` | string (URI) | Yes, for `oauth2` | Base URL for authorization server metadata discovery. |
| `required_claims` | array of strings | No, for `oauth2` | OIDC Core §5.1 claim names the business requires in the JWT authorization grant (e.g. `email`). Optional pre-filter hint — see [Provider Selection](#provider-selection). |

The `type` value is an open string, not a closed enumeration. Platforms
**MUST** treat provider entries whose `type` they do not support as filtered
out (see [Provider Selection](#provider-selection)) rather than rejecting the
business's configuration.

For `oauth2` providers, platforms **MUST** discover the authorization server
metadata from `auth_url` using the same two-tier metadata hierarchy as
[Discovery](#discovery) Step 2 (RFC 8414 primary with §3.1 path insertion,
OIDC fallback on 404 only), treating `auth_url` as the issuer. The
protected-resource step does not apply — `auth_url` is already the IdP
issuer — and the business validates the JWT grant's `iss` against it per
[Business Token Issuance](#business-token-issuance).

### Provider Selection

Platforms iterate over the `(provider key, mechanism entry)` pairs in
the business's `config.providers` map and select an entry they support
— typically one belonging to an IdP they already hold a valid upstream
token for, enabling the [Accelerated IdP Flow](#accelerated-idp-flow).
Mechanism entries under the same provider key are alternatives; a
platform may match any one of them.

A mechanism's `type` determines whether it participates in the token
and scope model. The `oauth2` type chains identity via token exchange
and contributes to the scopes of the business-issued token. Other types
**MAY** contribute no scopes — presence in `providers` does not imply
participation in the scope or token-issuance model. Selection turns on
whether the platform *supports* a mechanism's `type` and holds (or can
obtain) a suitable upstream identity, independent of whether that type
issues a token.

When a mechanism entry declares `required_claims`, platforms **SHOULD**
filter out that entry during selection if their upstream identity lacks
any of the listed claim names (e.g., the upstream token does not carry
`email`). This avoids a wasted chaining attempt that would be rejected
at the token endpoint. Reactive enforcement remains mandatory (see
[Chaining Errors at the Token Endpoint](#chaining-errors-at-the-token-endpoint))
because not every business will declare `required_claims`, and the hint
expresses claim presence only — value constraints (e.g., requiring
`email_verified=true`) are enforced reactively.

### Profile Example

A business that trusts an external IdP for chaining, while also accepting
direct OAuth flows (always available via discovery):

<!-- ucp:example schema=profile def=business_schema -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "services": {},
    "capabilities": {
      "dev.ucp.common.identity_linking": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/identity-linking/",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/identity_linking.json",
        "config": {
          "providers": {
            "app.example.login": [
              {
                "type": "oauth2",
                "auth_url": "https://accounts.example-login.app/",
                "required_claims": ["email"]
              }
            ]
          },
          "scopes": {
            "dev.ucp.shopping.order:read":   {},
            "dev.ucp.shopping.order:manage": {}
          }
        }
      }]
    },
    "payment_handlers": {}
  }
}
```

The platform can use the Accelerated IdP Flow with `app.example.login` if
it already holds a valid token there; otherwise it runs the standard
[Account Linking Flow](#account-linking-flow) against the business domain
via [Discovery](#discovery).

## Accelerated IdP Flow

After a platform has linked the user's identity with a trusted IdP, it can
chain that identity to new businesses without a browser redirect: the
platform obtains a **JWT authorization grant** from the IdP and presents it
to the business's token endpoint. The business validates the grant and issues
its own access token under its own authority.

This flow profiles the identity and authorization chaining pattern in
[draft-ietf-oauth-identity-chaining](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-identity-chaining-08){ target="_blank" }.
UCP tightens the JWT authorization grant beyond what the base RFCs
mandate: `aud` **MUST** be a single-valued URI plus a unique `jti` (see
[JWT Authorization Grant](#jwt-authorization-grant)).

### Flow

1. Platform discovers `config.providers` in the business's identity linking
   capability and selects a provider it already holds a valid token for.
2. Platform requests a JWT authorization grant from the IdP via token
   exchange ([RFC 8693](https://datatracker.ietf.org/doc/html/rfc8693){ target="_blank" })
   at the IdP's token endpoint:
    * `grant_type`: `urn:ietf:params:oauth:grant-type:token-exchange`
    * `subject_token`: the platform's existing IdP access token
    * `subject_token_type`: `urn:ietf:params:oauth:token-type:access_token`
    * `resource` and/or `audience`: the business's authorization server
      issuer URI. Platforms **MUST** include at least one.
      [RFC 8693 §2.1](https://datatracker.ietf.org/doc/html/rfc8693#section-2.1){ target="_blank" }
      permits URI values in either parameter; IdP implementations vary
      in which they accept. The IdP maps the value to the `aud` claim
      in the resulting grant; when both are sent they **MUST** carry
      identical values.
    * `requested_token_type`: `urn:ietf:params:oauth:token-type:jwt`
3. The IdP validates the subject token, verifies the platform is authorized
   to request a grant for the target business, and returns a short-lived
   JWT authorization grant with `issued_token_type` set to
   `urn:ietf:params:oauth:token-type:jwt`.
4. Platform presents the grant to the business's token endpoint via the JWT
   bearer assertion grant
   ([RFC 7523](https://datatracker.ietf.org/doc/html/rfc7523){ target="_blank" }):
    * `grant_type`: `urn:ietf:params:oauth:grant-type:jwt-bearer`
    * `assertion`: the JWT authorization grant
    * `scope`: the derived scope set (see [Scope Derivation](#scope-derivation))

    The request carries a DPoP proof when the business offers DPoP-bound
    tokens (see [Sender-Constrained Tokens](#sender-constrained-tokens)).
5. The business validates the grant, resolves the user identity, and issues
   an access token under its own authority.
6. Platform presents the business-issued token on subsequent requests
   using the scheme its `token_type` names.

The platform **MUST NOT** present a raw IdP token directly to a business.
Identity chaining ensures each business issues tokens under its own authority
with the correct audience binding and scope policy.

### JWT Authorization Grant

The JWT authorization grant is a signed JWT
([RFC 7519](https://datatracker.ietf.org/doc/html/rfc7519){ target="_blank" })
issued by the IdP that asserts the user's identity for use with a specific
business. It is **not** an access token — it is a short-lived credential the
platform presents to the business's authorization server to obtain one.

The grant **MUST** conform to
[RFC 7523 §3](https://datatracker.ietf.org/doc/html/rfc7523#section-3){ target="_blank" },
with two UCP-specific constraints:

* `aud` **MUST** be a single value (the business's AS issuer URI), not an
  array — chaining targets one business per grant.
* `jti` **MUST** be present (RFC 7523 says MAY) so businesses can enforce
  single-use replay protection (see [Security Considerations](#security-considerations)).

`exp` **SHOULD** be no more than 60 seconds after `iat`. The IdP **MAY**
include additional claims to convey authorization context (consent records,
user attributes, etc.).

### Business Token Issuance

Upon receiving a JWT authorization grant at its token endpoint, the
business's authorization server **MUST** validate the assertion per
[RFC 7523 §3](https://datatracker.ietf.org/doc/html/rfc7523#section-3){ target="_blank" },
with the following UCP-specific requirements:

* `iss` **MUST** match the `auth_url` of an `oauth2` mechanism entry
  listed in `config.providers`.
* `aud` **MUST** match the business's own AS issuer URI exactly.
* The JWT signature **MUST** be verified against the IdP's `jwks_uri`; if
  JWKS cannot be retrieved, the business **MUST** fail closed.

Once the assertion is validated, the business resolves the user from
`sub` (auto-provisioning permitted) and issues an access token scoped to
the subset of requested scopes whose per-scope policy is satisfied by
the grant's claims (`acr`, `auth_time`, `amr`, etc.). If no requested
scope can be satisfied, the business **MUST** return `invalid_scope`
per [RFC 6749 §5.2](https://datatracker.ietf.org/doc/html/rfc6749#section-5.2){ target="_blank" };
platforms recover by requesting a step-up grant from the IdP or running
direct OAuth. If user interaction is required (terms acceptance,
onboarding), the business **MUST** reject the grant with `invalid_grant`
(see [Chaining Errors at the Token Endpoint](#chaining-errors-at-the-token-endpoint));
platforms recover by running the [Account Linking Flow](#account-linking-flow)
against an interactive provider.

**Claims for user resolution.** Beyond `sub`, businesses commonly need
additional claims to provision a new account with a usable contact
identifier or to surface UX hints when an existing account may match.
The stable identity key per IdP is `(iss, sub)`. For `oauth2`
providers, IdPs **SHOULD** include relevant
[OIDC Core §5.1 standard claims](https://openid.net/specs/openid-connect-core-1_0-31.html#StandardClaims){ target="_blank" }
— particularly `email` and `email_verified` — in the JWT authorization
grant when available and the user has consented. Businesses
**SHOULD NOT** auto-link accounts across IdPs by matching email or any
other claim, and **SHOULD** require user-mediated linking (the user
authenticating to the existing account) before merging identities,
except as permitted below. See
[Security Considerations](#security-considerations).

Businesses **MAY** resolve a grant to an existing account by matching
`email` when all of the following hold: the business has independently
established that the grant's issuer is the mailbox authority for the
email's domain (for example, a consumer mailbox provider's own domain,
where every account is a hosted mailbox); the grant asserts
`email_verified` as the JSON boolean `true`; the existing account's
address was verified by the business itself, not imported from an IdP
claim; and neither the grant's `(iss, sub)` nor the account is already
linked to a conflicting counterpart (for example, the account is
already linked to a different `sub` from the same `iss`, or the grant's
`(iss, sub)` is already linked to a different account). Once linked,
the business **MUST** resolve that account by `(iss, sub)` and
**MUST NOT** re-target the link on a later change to `email`.
Businesses **SHOULD** notify the account holder when a link is created
this way. The cross-IdP risks in
[Security Considerations](#security-considerations) remain the
business's to assess per domain, including the provider's
address-recycling policy. DNS delegation per
[draft-hardt-email-verification §3](https://www.ietf.org/archive/id/draft-hardt-email-verification-02.html#section-3){ target="_blank" }
is one signal a business **MAY** consult when establishing authority;
this specification does not define its evaluation.

### Chaining Errors at the Token Endpoint

Validation failures use the standard OAuth 2.0 token-endpoint error format
([RFC 6749 §5.2](https://datatracker.ietf.org/doc/html/rfc6749#section-5.2){ target="_blank" }).
JWT-grant-specific failures (signature, `iss`, `aud`, `exp`, `jti` replay,
unrecognized provider, user-interaction required) map to `invalid_grant`
per [RFC 7523 §3.1](https://datatracker.ietf.org/doc/html/rfc7523#section-3.1){ target="_blank" }.
Businesses **MAY** include `error_description` and `error_uri` to aid
diagnosis or to point to onboarding documentation; platforms **MUST NOT**
treat `error_description` as machine-readable.

**Missing or insufficient claims.** When the JWT authorization grant
lacks a claim the business requires (e.g., `email` for account
resolution), the business **MUST** reject with `invalid_grant`. The
business **MAY** include `error_description` naming the missing claim
for human diagnosis (e.g., `"missing required claim: email"`); platforms
**MUST NOT** parse it for automated recovery and **SHOULD** fall back to
direct OAuth, where the business can prompt the user for the missing
information. Businesses **SHOULD** advertise standard-claim requirements
via `required_claims` (see
[Provider Configuration](#provider-configuration)) so platforms can
pre-filter; requirements beyond OIDC Core §5.1 **SHOULD** be documented
in developer-facing materials.

### Token Lifecycle

JWT bearer assertion grants don't establish long-lived sessions:
businesses **SHOULD NOT** issue refresh tokens in response, since they
would outlive the IdP session and grant continued access after the user
revokes the IdP relationship
([draft-ietf-oauth-identity-chaining §5.4](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-identity-chaining-08#section-5.4){ target="_blank" }).
When a business-issued token expires, the platform obtains a new JWT
grant from the IdP and re-presents it.

Revocation does not propagate across the chain. On unlink, platforms
**SHOULD** call the revocation endpoint
([RFC 7009](https://datatracker.ietf.org/doc/html/rfc7009){ target="_blank" })
at *both* layers — the IdP's and the business's.

## IdP Requirements

The requirements in this section apply to identity providers of
`type: oauth2`. Other provider types define their own discovery and
proof-presentation requirements (see [Future Extensibility](#future-extensibility)).

Identity providers of `type: oauth2` listed in `config.providers` **MUST**
publish authorization server metadata via
[RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }
or OpenID Connect Discovery. The metadata **MUST** include:

* `revocation_endpoint` — to support token revocation per the
    [Token Lifecycle](#token-lifecycle) section.
* `jwks_uri` — so businesses can verify the signature on JWT authorization
    grants issued by the IdP.
* `urn:ietf:params:oauth:grant-type:token-exchange` in `grant_types_supported`
    — to enable the Accelerated IdP Flow.

When processing token exchange requests for JWT authorization grants, the
IdP **MUST**:

* Authenticate the platform and verify it is authorized to present the
    subject token
    ([RFC 8693 §2.1](https://datatracker.ietf.org/doc/html/rfc8693#section-2.1){ target="_blank" }).
* Verify the target business (identified by `resource` and/or `audience`,
    which **MUST** carry identical values when both are sent — see
    [Flow](#flow)) is a known relying party and the user has authorized
    identity sharing with it. The IdP **MUST NOT** issue grants for
    businesses the user has not authorized.
* Issue a JWT authorization grant conforming to the
    [JWT Authorization Grant](#jwt-authorization-grant) requirements.
* Return `issued_token_type` as `urn:ietf:params:oauth:token-type:jwt`.

IdPs **SHOULD** populate OIDC Core §5.1 standard claims in JWT
authorization grants when the user has consented to share them — at
minimum `email` and `email_verified` when applicable — to support
account provisioning and UX hints at the business. Standard claims are
advisory; stable per-IdP identification remains `(iss, sub)`.

## Scopes

Scopes define the user-authenticated permissions a business grants to a
platform. Businesses declare the scopes they offer in `config.scopes` of their
`dev.ucp.common.identity_linking` entry. Each key is the OAuth scope string as
it appears on the wire (`{capability}:{scope}`, e.g.
`dev.ucp.shopping.order:read`); each value is a per-scope policy object.

Listing a scope in `config.scopes` declares that the corresponding
operations require a user identity token. Operations *not* gated by any
listed scope operate at whatever access level the business permits — public,
agent-authenticated, or otherwise. The business defines the access policy
for non-scoped operations; UCP does not prescribe a default.

This capability defines one well-known scope:
`dev.ucp.common.identity_linking:browser_session`, which gates
[Browser Sessions](#browser-sessions).

### Scope Token Format

Scope tokens follow the convention `{capability-name}:{scope-name}`:

* `dev.ucp.shopping.order:read`
* `dev.ucp.shopping.order:manage`
* `dev.ucp.shopping.checkout:manage`

The capability name uses UCP's reverse-DNS naming. The scope name denotes
the **permission** being granted — typically an operation group on a
resource (`read`, `manage`, `write`) or an entry-point operation (`create`)
defined by each capability's specification.

Scope names **MUST** match the pattern `^[a-z][a-z0-9_]*$`. Third-party
capabilities follow the same convention using their own reverse-DNS name:
`com.example.loyalty:points`.

Each capability's specification defines its **well-known** scopes — the
standard set platforms expect. Businesses **MAY** declare additional
**custom** scopes following the same convention to gate operations at
finer granularity (for example, to gate `complete` independently from the
well-known `dev.ucp.shopping.checkout:manage`, or to require elevated
authentication for high-value purchases). Platforms **MUST** treat any
scope listed in `config.scopes` — well-known or custom — as gating its
operations behind user authentication.

### Per-Scope Policy and Metadata

Each scope's value is an open object that carries per-scope policy and
metadata. Empty `{}` means "user auth required, nothing else." Possible
fields include authentication constraints (`min_acr`, `max_token_age`,
`require_mfa`), declarative metadata (`claims` produced when granted),
or other scope-specific configuration. Platforms **MUST** ignore
unrecognized fields.

Advertised scopes **MUST** apply uniformly across identity paths. The
same `config.scopes` map governs scope availability whether the platform
obtained user identity via direct OAuth or the
[Accelerated IdP Flow](#accelerated-idp-flow). Per-scope policy gates
which assertions satisfy a scope; businesses honoring `min_acr` (for
example) **MUST** apply the same threshold regardless of path.

#### `description`

Optional human-readable description of the scope that platforms can use
to present and explain context (requirement and value) to the user.

<!-- ucp:example schema=common/identity_linking def=scope_policy -->
```json
{
  "description": {
    "plain": "Manage your orders: cancel, return, or modify post-purchase.",
    "markdown": "**Manage your orders**: cancel, return, or modify post-purchase."
  }
}
```

Businesses **SHOULD** provide a description for each scope they declare.
Platforms **MAY** display the text to inform their own consent UX.

### Scope Derivation

Platforms derive the authorization scope set from the business's
`config.scopes` before initiating the account linking flow:

1. Read `config.scopes` from the business's `dev.ucp.common.identity_linking`
   capability entry.
2. Filter to scopes whose capability prefix is in the negotiated capability
   set — ignore scopes for capabilities the platform does not support.
3. From the remaining set, select the scopes the platform intends to use
   (informed by which operations it plans to call; see each capability's spec
   for operation-to-scope mappings).
4. Apply the per-scope policy on each selected scope when constructing the
   authorization request.

If no scope is required for the operations the platform intends to call, the
platform can skip the identity linking flow — operations work with public or
agent-authenticated access. However, linking may still be beneficial to
unlock session-native personalization (saved addresses, member pricing, order
history visibility, etc.); the merchant resolves these from the authenticated
user context regardless of which scopes were granted.

### Consent Presentation

Consent screens are rendered by the business's authorization server. This
specification does not define scope description strings — the authorization
server is responsible for presenting human-readable consent text for the
scopes it supports. Consent screens **SHOULD** group related scopes
intelligibly rather than listing individual operations: for example, "Allow
[platform] to view your order history" rather than "grant
`dev.ucp.shopping.order:read`."

## Error Handling

When returning a `WWW-Authenticate` challenge in this section, businesses
select the scheme from what the resource accepts and what the request
presented
([RFC 9449 §7.1](https://datatracker.ietf.org/doc/html/rfc9449#section-7.1){ target="_blank" },
[§7.2](https://datatracker.ietf.org/doc/html/rfc9449#section-7.2){ target="_blank" }):

* **Bearer-only resource:** businesses **MUST** emit a `Bearer` challenge
    per
    [RFC 6750 §3](https://datatracker.ietf.org/doc/html/rfc6750#section-3){ target="_blank" }.
* **DPoP-required resource (`dpop_bound_access_tokens_required` is
    `true`):** businesses **MUST** emit a `DPoP` challenge with the
    required parameters and **SHOULD** include `algs`.
* **Resource accepts both `Bearer` and `DPoP`, no token presented:**
    businesses **MUST** emit both `Bearer` and `DPoP` challenges,
    carrying the required parameters on each, and **SHOULD** include
    `algs` on the `DPoP` challenge.
* **Resource accepts both `Bearer` and `DPoP`, token presented:**
    businesses **MUST** emit a challenge in the presented scheme (and
    **SHOULD** include `algs` when using `DPoP`), rejecting any
    DPoP-bound token presented with the `Bearer` scheme
    ([RFC 9449 §7.2](https://datatracker.ietf.org/doc/html/rfc9449#section-7.2){ target="_blank" }).

A request rejected solely because of its DPoP proof is a proof error,
not `identity_required` (see [Proof Errors](#proof-errors)).

### `identity_required`

When an operation is gated by a scope listed in `config.scopes` and the
request arrives with an absent, expired, invalid, or unverifiable user
identity token, the business **MUST** return:

* HTTP `401 Unauthorized`
* A `WWW-Authenticate` challenge header using the scheme(s) selected per
    [Error Handling](#error-handling) above (`Bearer` per
    [RFC 6750 §3](https://datatracker.ietf.org/doc/html/rfc6750#section-3){ target="_blank" },
    `DPoP` per
    [RFC 9449 §7.1](https://datatracker.ietf.org/doc/html/rfc9449#section-7.1){ target="_blank" },
    or both)
* A UCP error response body containing a message with
    `code: "identity_required"`

The `WWW-Authenticate` header **MUST** include a `realm` parameter set to
the business's issuer URI as declared in
[RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }
metadata. When the request included a token but it was invalid, expired, or
unverifiable, the header **MUST** also include `error="invalid_token"` and
**MAY** include `error_description` per RFC 6750 §3. When no token was
presented, the `error` parameter **SHOULD** be omitted (RFC 6750 §3.1).

The header **SHOULD** include a `resource_metadata` parameter
([RFC 9728 §5.1](https://datatracker.ietf.org/doc/html/rfc9728#section-5.1){ target="_blank" })
pointing to the protected resource metadata document
(`/.well-known/oauth-protected-resource`).

The business **MAY** include a `continue_url` in the response body for
**non-OAuth onboarding flows** (e.g., account creation, terms acceptance)
where the user must complete a hosted step before re-authenticating.
`continue_url` **MUST NOT** be used to convey a pre-baked OAuth
authorization request; the platform constructs its own authorization
request from the `WWW-Authenticate` challenge and discovered metadata,
including PKCE values, `state`, and `redirect_uri` it owns.

**No token presented** (first request to a gated operation — `error` omitted per RFC 6750 §3.1):

```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer realm="https://merchant.example.com",
                  resource_metadata="https://merchant.example.com/.well-known/oauth-protected-resource"
Content-Type: application/json

{
  "messages": [
    {
      "type": "error",
      "code": "identity_required",
      "content": "User identity is required to access order history.",
      "severity": "requires_buyer_review"
    }
  ]
}
```

**Token present but invalid or expired** (`error="invalid_token"` included per RFC 6750 §3):

```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer realm="https://merchant.example.com",
                  error="invalid_token",
                  error_description="The access token expired",
                  resource_metadata="https://merchant.example.com/.well-known/oauth-protected-resource"
Content-Type: application/json

{
  "messages": [
    {
      "type": "error",
      "code": "identity_required",
      "content": "User identity is required to access order history.",
      "severity": "requires_buyer_review"
    }
  ]
}
```

### `insufficient_scope`

When a request arrives with a valid user identity token but the token
lacks a scope required by the operation (or fails a scope-level policy
such as `min_acr` or `max_token_age`), the business **MUST** return:

* HTTP `403 Forbidden`
* A `WWW-Authenticate` challenge header using the scheme selected per
    [Error Handling](#error-handling) above (`Bearer` per RFC 6750 §3,
    or `DPoP` per RFC 9449 §7.1)
* A UCP error response body containing a message with
    `code: "insufficient_scope"`

The `WWW-Authenticate` header **MUST** include:

* `realm="<business issuer URI>"`
* `error="insufficient_scope"`
* `scope="<space-separated full required scope set for the operation>"`

and **SHOULD** include a `resource_metadata` parameter pointing to the
protected resource metadata document (RFC 9728).

The `scope` parameter **MUST** list the **full** set of scopes required
for the operation, not just the missing ones. The platform compares the
full set against scopes already granted on its current token and uses
incremental authorization to request only the scopes it does not yet
have, avoiding redundant consent prompts for scopes the user has already
approved.

```http
HTTP/1.1 403 Forbidden
WWW-Authenticate: Bearer realm="https://merchant.example.com",
                  error="insufficient_scope",
                  scope="dev.ucp.shopping.order:read dev.ucp.shopping.order:manage",
                  resource_metadata="https://merchant.example.com/.well-known/oauth-protected-resource"
Content-Type: application/json

{
  "messages": [
    {
      "type": "error",
      "code": "insufficient_scope",
      "content": "This operation requires scopes: dev.ucp.shopping.order:read, dev.ucp.shopping.order:manage",
      "severity": "requires_buyer_review"
    }
  ]
}
```

> **Note:** `identity_required` and `insufficient_scope` are intentionally
> distinct. Platforms **MUST NOT** retry an `insufficient_scope` response by
> re-initiating a fresh account linking flow — they **MUST** instead request
> only the missing scope(s) via incremental authorization to preserve
> previously granted scopes.

## Optional Authentication

A mechanism for the **business** to signal to the **platform** that
authentication is available and would provide value in the current context,
even though the operation succeeded without it. The platform may then present
this signal to the user.

### `identity_optional`

Businesses **SHOULD** include this info-severity code in successful
responses when authentication is available and would meaningfully
unlock additional capabilities in the current context. The `content`
field conveys the business's value prompt to the platform (e.g.,
"Sign in for member pricing and personalized results.").

<!-- ucp:example schema=shopping/checkout extract=$.messages target=$.messages -->
```json
{
  "messages": [
    {
      "type": "info",
      "code": "identity_optional",
      "content": "Sign in for member pricing and personalized results."
    }
  ]
}
```

## Browser Sessions

User identity tokens authenticate API calls, not browser navigation. When a
platform drives a top-level browser surface (such as an agent browser, browser
assistant, or WebView) to open a
[Shopping Permalink](../../permalink.md) or a
[Checkout Continue URL](../../shopping/checkout/index.md#continue-url), this
optional exchange sets a first-party web session cookie for the linked user
without putting tokens in `GET` URLs or pushing credentials through cross-site
form `POST` requests (which enable login CSRF,
[RFC 9700 §4.7](https://datatracker.ietf.org/doc/html/rfc9700#section-4.7){ target="_blank" },
and withhold `SameSite=Lax` cookies). Instead, the target browser first loads a
single-use code tied to a browser-binding cookie, the platform binds its user
identity token to that code on a back-channel `POST`, and the browser submits
the form back to the same origin. This flow does not run inside an embedded
(`iframe`) checkout. It signs in only the browser that runs Step 3; a native
app that handles the destination URL (see
[Permalink Discovery](../../permalink.md#discovery)) keeps its own session,
possibly for a different account.

### Scope and Endpoint Discovery

* **Well-known scope:** A business supporting browser sessions **MUST** list
    `dev.ucp.common.identity_linking:browser_session` in `config.scopes` and
    `scopes_supported`. Because a web session confers full storefront account
    access (unlike operation-scoped API tokens, aside from actions gated on
    recent authentication), the consent screen **MUST** disclose that this
    scope grants full website access, and `scope_policy.description` **SHOULD**
    state the same (see
    [Per-Scope Policy and Metadata](#per-scope-policy-and-metadata)). Platforms
    **SHOULD** request this scope only when they implement this flow and the
    business publishes an endpoint.
* **Accelerated IdP consent:** Because the
    [Accelerated IdP Flow](#accelerated-idp-flow) skips the business consent
    page, platforms **MUST** obtain user consent for full website access before
    requesting `dev.ucp.common.identity_linking:browser_session` there.
    Businesses control availability through per-scope policy (such as `min_acr`).
* **Protected Resource Metadata:** Each supported origin publishes
    `ucp_browser_session_endpoint` at
    `{origin}/.well-known/oauth-protected-resource`
    ([RFC 9728](https://datatracker.ietf.org/doc/html/rfc9728){ target="_blank" }),
    where `resource` **MUST** match the browsed origin (`scheme://host[:port]`,
    no trailing slash) byte-for-byte
    ([RFC 9728 §3.3](https://datatracker.ietf.org/doc/html/rfc9728#section-3.3){ target="_blank" }).
    A business declaring this scope **MUST** publish the endpoint on at least
    one designated origin it operates (its profile origin, permalink endpoint
    origin, or a `continue_url` origin it returns) and **MAY** publish it on
    other designated origins. If
    it issues DPoP-bound tokens, it **MUST** also list
    `dpop_signing_alg_values_supported` in every metadata document carrying the
    endpoint (see [Signaling](#signaling)). Origins that also support
    [Agent-to-Human Redirect Handoff](#agent-to-human-redirect-handoff)
    include `"ucp_browser_session_redirect_supported": true` alongside
    `ucp_browser_session_endpoint`. Platforms **MUST NOT** send redirect-mode
    requests to an origin unless its metadata sets this field to `true`.
* **Endpoint URL:** `ucp_browser_session_endpoint` (written `{endpoint}` below)
    **MUST** be an absolute `https` URL with a non-empty authority, a non-root
    path, and no userinfo, query, fragment, whitespace, backslash, or trailing
    slash, and **MUST** be same-origin with `resource`. Paths beneath
    `{endpoint}/` are reserved.
* **Origin checks (platforms):** Platforms **MUST NOT** follow redirects when
    fetching protected resource metadata and **MUST NOT** use an endpoint whose
    metadata or URL fails any rule above (comparing URLs in browser-serialized
    form: lowercase scheme and host, no default port). Before sending a token to
    `{endpoint}/authorize`, the platform **MUST** confirm both that
    `authorization_servers` lists the token's issuer (byte-for-byte) and that
    the business itself designated that origin (its profile origin, permalink
    `config.endpoint` origin, or a `continue_url` origin it returned). Other
    origins cannot use this flow in this version. Platforms **SHOULD** finish
    these checks and refresh any near-expiry token before Step 1.

### Session Handoff Flow

Steps 1 and 2 below describe direct mode, where the platform controls the
browser and reads `code` from the business page.
[Redirect mode](#agent-to-human-redirect-handoff) replaces them and submits
Step 3 from `{endpoint}/complete`.

```text
Browser (Platform-Controlled)      Platform Backend          Business ({endpoint})
            |                             |                           |
            |--- (1) GET {endpoint} --------------------------------->|
            |<-- 200 HTML <form><code> + __Host-ucp_bsc --------------|
            |                             |                           |
            |-- read code from DOM ------>|                           |
            |                             |-- (2) POST .../authorize->|
            |                             |   Authorization + JSON    |
            |                             |<-- 204 No Content --------|
            |                             |                           |
            |--- (3) Same-origin POST {endpoint} (code + cookie) ---->|
            |<-- 303 Location: {origin}{continue_to} + session cookie-|
```

**Step 1 (Load code page):** The platform opens `{endpoint}` as a top-level
`GET` with no query parameters (businesses **MUST** ignore unrecognized query
parameters). Platforms **SHOULD** run one handoff at a time per origin and
browser profile, since a second `GET` replaces the binding cookie. The Step 1
response **MUST NOT** redirect and **MUST NOT** create, alter, or clear any
storefront session or account-state cookie. It returns `200 OK` (`text/html`) with no auto-submit, one
`<form method="post">` (default `enctype` and `target`) whose resolved `action`
equals `{endpoint}`, and one enabled, non-empty `<input type="hidden" name="code">`
inside it. `code` **MUST** carry at least 128 bits of entropy, use only
URL-unreserved characters (`A-Z`, `a-z`, `0-9`, `-`, `.`, `_`, `~`), expire
within 60 seconds, and be single-use. The response **MUST** set a `__Host-`
cookie (`Secure`, `Path=/`, no `Domain`) with `HttpOnly`, explicit
`SameSite=Strict` or `SameSite=Lax` (omitted `SameSite` risks cross-site `POST`
transmission), and lifetime no longer than `code`, plus
`Cache-Control: no-store`, `Content-Security-Policy: frame-ancestors 'none'`,
`Cross-Origin-Opener-Policy: same-origin`, and `Referrer-Policy: same-origin`
(so Step 3 sends its real `Origin`). The page **SHOULD** omit scripts,
third-party subresources, and other form controls, and send
`Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (omitting
`form-action`, because browsers can enforce it on redirects after submission
and block a `continue_to` target that redirects to another origin).

*Implementation note (non-normative):* To keep Step 1 stateless, businesses can
derive `code` = `nonce || exp || MAC(k, nonce || exp)` and cookie =
`MAC(k', code)`. Step 2 checks the `code` MAC without cookies and stores state
only then (write-once with remaining TTL); Step 3 checks the cookie against
`code` and atomically gets-and-deletes it (or writes a short-lived tombstone
keyed on a valid `code` MAC if Step 3 arrives first).

**Step 2 (Authorize code):** After confirming Step 1 returned `200 OK`, landed
on `{endpoint}`, and has one matching form and `code` input, the platform's
backend (never page JavaScript) reads `code` from that page and sends
`POST {endpoint}/authorize` with `application/json`, the user token for that
browser profile, and `{"code": "...", "continue_to": "..."}` (`continue_to`
optional, path and query). Platforms **MUST NOT** follow redirects from
`{endpoint}/authorize`.

**Step 3 (Submit form same-origin):** On `2xx`, the browser submits the Step 1
form (`POST {endpoint}`, `application/x-www-form-urlencoded`), sending the
binding cookie and any existing site session cookies.

### Authorization Request and Responses

`{endpoint}/authorize` is an OAuth protected resource, not a UCP operation:
`UCP-Agent` and capability negotiation are not required, and message signatures
are optional. In this version it accepts the business's user identity tokens.

* **Auth and CSRF checks:** The business **MUST** require the `application/json`
    media type, ignore cookies, and authenticate solely via `Authorization`.
    Beyond standard token checks, it **MUST** require
    `dev.ucp.common.identity_linking:browser_session`, apply per-scope policy,
    and reject tokens whose `aud` does not identify a resource server it operates
    for the accounts on this origin (`aud` need not match the browsed origin's
    `resource`; a shared AS **MUST** issue business-specific `aud` values).
    Businesses **SHOULD** ignore unrecognized JSON fields.
* **Replay and code reuse:** Because DPoP proofs do not cover the request body,
    businesses accepting DPoP at `{endpoint}/authorize` **MUST** reject reused
    `jti` values for the same key within the proof window. A duplicate `POST`
    naming an already-authorized `code` **MUST** return `400` and invalidate
    that `code`.
* **Destination (`continue_to`):** `continue_to` is an optional JSON string
    holding an already percent-encoded path and optional query on `{endpoint}`'s
    origin. At Step 2 the business **MUST** validate it without percent-decoding:

    1. Reject unless it starts with one `/` (not `//`), uses only ASCII
       characters with valid `%XX` escapes, and contains no backslash,
       whitespace, control characters, or `#`.
    2. Resolve it against `{endpoint}`'s origin using RFC 3986 dot-segment
       removal.
    3. Reject unless the result is same-origin with `{endpoint}`, its path does
       not start with `//`, and it is neither `{endpoint}` nor beneath
       `{endpoint}/`.
    4. Store the path and query unchanged alongside `(client_id, sub, grant)`.

    Non-string values fail with `400`; invalid strings authorize and fall back
    to the default destination (never `400`). Platforms targeting a same-origin
    permalink or `continue_url` pass its path and query unchanged; if it has a
    fragment or would fail these checks, they omit `continue_to` and open the
    URL after Step 3 succeeds.

| Outcome | Status | Response contract | Code state | Platform action |
| :--- | :--- | :--- | :--- | :--- |
| Authorized | `2xx` (`204` in this version) | No required body; ignore any body | Bound to `(client_id, sub, grant, continue_to)` | Submit Step 3 form |
| Token absent, invalid, expired, or revoked | `401` | Challenges per [Error Handling](#error-handling) (`realm` = issuer, `resource_metadata` = origin metadata) with an `identity_required` message in the UCP error body | Unchanged | Refresh token or re-link |
| DPoP proof bad or nonce required | `401` | Challenges per [Proof Errors](#proof-errors); **MUST NOT** carry `identity_required` | Unchanged | Retry Step 2 on same code with new proof |
| Missing scope or scope policy failed | `403` | Challenge per [`insufficient_scope`](#insufficient_scope) naming `dev.ucp.common.identity_linking:browser_session` | Unchanged | Incremental auth, then restart Step 1 |
| Wrong media type, bad body, or bad/expired/reused code | `400` | UCP error response body with `code: "invalid_request"`; **MUST NOT** carry `identity_required` | Unchanged; invalidated if already authorized | Restart Step 1 (do not retry code or re-link) |

Platforms act on the HTTP status code and `WWW-Authenticate` header alone;
response bodies are informational.

### Session Redemption and Account State

Redemption is `POST {endpoint}` (`application/x-www-form-urlencoded`) only: a
`GET` **MUST NOT** redeem a code, and `POST {endpoint}` **MUST** ignore
query-string `code` values. The business **MUST** reject a request whose
`Origin` is absent, `null`, or not `{endpoint}`'s origin, without setting a
session cookie or redirecting; the rules below apply only to requests that pass
this check. It **MUST** reject the request unless the binding cookie matches
`code` and `code` is authorized and unexpired.

* **Consume and clear:** On every Step 3 `POST`, regardless of outcome, the
    business **MUST** atomically consume `code` and clear the binding cookie
    (repeating `Path=/; Secure`, omitting `Domain`).
* **Guest or anonymous session:** The business **MUST** rotate the session ID to
    prevent fixation, set its standard session cookie (cookie host scope is its
    choice; platforms may rely on the session only on `{endpoint}`'s origin),
    and handle anonymous cart state per its normal sign-in policy.
* **Same account already signed in:** The business **MAY** keep a non-derived
    session unchanged (it survives grant revocation) or one already derived
    from the same grant (it remains grant-derived), or rotate into a session
    derived from the authorizing grant.
* **Different account already signed in:** The business **MUST NOT** replace the
    session or send the browser to `continue_to`. It **MUST** keep the
    existing session and return a `409 Conflict` error page. On `409`, the
    platform **MUST** abandon the handoff, **SHOULD** tell the buyer why, and
    **MUST NOT** open `continue_to` or automate actions on that origin in that
    session without explicit buyer confirmation (after which it may open a
    required `continue_url`).
* **Responses and outcome check:** On success, the business **MUST** return
    `303 See Other` (never `307`/`308`) with an absolute `Location` on
    `{endpoint}`'s origin, `Cache-Control: no-store`, and
    `Referrer-Policy: no-referrer`. On failure (including `409`), it **MUST NOT**
    set a session cookie or auto-navigate (redirect, `<meta>` refresh, or
    script), and returns a non-empty `text/html` body with
    `Cache-Control: no-store`,
    `Content-Security-Policy: frame-ancestors 'none'`, and
    `Referrer-Policy: no-referrer`. The platform reads the outcome from the
    `POST {endpoint}` status itself (not a later page load); on `4xx` other than
    `409`, it **MAY** retry Step 1 once or open the destination signed out.

In redirect mode the buyer's browser handles Step 3 directly, so the platform
does not observe its status and the platform duties above (reading the status,
acting on `409`, retrying) do not apply.

### Agent-to-Human Redirect Handoff

In direct mode (above), the platform controls the browser tab and reads `code`
from the business page. When an agent on another origin hands control to the
human buyer in the buyer's own browser for logged-in completion, Same-Origin
Policy blocks it from reading Step 1's DOM. If the origin sets
`ucp_browser_session_redirect_supported` to `true`, the platform **MAY** use
redirect mode over `{endpoint}` and `{endpoint}/authorize` instead.

```text
Buyer Browser                         Platform Origin                Business ({endpoint})
      |                                      |                               |
      |-- start handoff -------------------->|                               |
      |   (bind state, verifier, endpoint)   |                               |
      |<-- 303 {endpoint}?... ---------------|                               |
      |    (client_id, redirect_uri, state,  |                               |
      |     code_challenge, S256)            |                               |
      |                                      |                               |
      |--- (1) GET {endpoint}?... ------------------------------------------>|
      |<-- 303 Location: {redirect_uri}?code&state --------------------------|
      |        + Set-Cookie: __Host-ucp_bsc (SameSite=Strict)                |
      |                                                                      |
      |--- GET {redirect_uri}?code&state --->|                               |
      |                                      |-- verify & consume state      |
      |                                      |-- (2) POST .../authorize ---->|
      |                                      |   {code, code_verifier,       |
      |                                      |    continue_to?}              |
      |                                      |<-- 204 No Content ------------|
      |<-- 303 {endpoint}/complete?code=... -|                               |
      |                                      |                               |
      |--- GET {endpoint}/complete?code=... -------------------------------->|
      |<-- 200 HTML auto-POST <form action={endpoint}> ----------------------|
      |--- (3) Same-origin POST {endpoint} (code + cookie) ----------------->|
      |<-- 303 Location: {origin}{continue_to} + session cookie -------------|
```

Redirect-mode parameters follow these constraints throughout the flow:

| Parameter | Constraint |
| :--- | :--- |
| `client_id` | Platform's OAuth client identifier, approved out of band on this origin (unique per origin) |
| `redirect_uri` | Exact approved HTTPS callback URI for `client_id`; no loopback address, fragment, or pre-set `code` or `state` query parameters |
| `state` | Opaque, single-use, 1 to 512 printable ASCII characters ([RFC 6749 Appendix A.5](https://datatracker.ietf.org/doc/html/rfc6749#appendix-A.5){ target="_blank" }), expires within 2 minutes, invalidated after any failed check |
| `code` | Inherits direct Step 1's entropy, URL-unreserved charset, expiry, and single-use rules; at most 512 characters in redirect mode |
| `code_challenge` | S256 challenge per [RFC 7636 §4.2](https://datatracker.ietf.org/doc/html/rfc7636#section-4.2){ target="_blank" } (`code_challenge_method=S256` only) |
| `code_verifier` | Verifier per [RFC 7636 §4.1](https://datatracker.ietf.org/doc/html/rfc7636#section-4.1){ target="_blank" }, sent at Step 2 only |

**Step 1 (Cross-origin authorization redirect):** The platform **MUST**
initiate a handoff only on a verified request from the signed-in buyer (such as
a same-origin `POST` carrying a CSRF token, or a single-use link verified
against the buyer's active platform session cookie), never on a cross-site
request alone. Before navigating the browser, it completes the origin checks in
[Scope and Endpoint Discovery](#scope-and-endpoint-discovery), binds a fresh
`state`, PKCE `code_verifier`, and target `{endpoint}` to the buyer's platform
session, and responds with `303 See Other` to `{endpoint}` carrying
`client_id`, `redirect_uri`, `state`, `code_challenge`, and
`code_challenge_method=S256`. The platform **MUST** send the Step 1 URL only in
that `303` response, never as a shareable link.

Businesses **MUST** restrict redirect mode to explicitly approved OAuth
clients; they **MAY** reuse existing out-of-band client registrations (see
[Client Identity](#client-identity)). Client identification alone (such as
dynamic registration or Client ID Metadata Documents) does not constitute
approval. On each enabled origin, each approved `client_id` is unique and maps
to its permitted HTTPS `redirect_uri` values and expected token `issuer`. Step
1 **MUST NOT** fetch external client metadata.

Platforms **MUST NOT** pass `continue_to` on Step 1. `GET {endpoint}` without
redirect parameters runs direct Step 1 unchanged. When any of `client_id`,
`redirect_uri`, `state`, `code_challenge`, or `code_challenge_method` is
present, an endpoint that implements redirect mode **MUST** return a `400`
failure page (Step 3 failure headers, no cookies set or changed, no redirect)
unless the origin sets `ucp_browser_session_redirect_supported` to `true`, all
five parameters appear exactly once and satisfy the constraints above,
`client_id` and `redirect_uri` match the origin's approved client list
byte-for-byte, and `code_challenge_method` is `S256`. It ignores other query
parameters, including `continue_to`.

Otherwise, it follows direct Step 1's cookie isolation (and **MUST NOT** read
or vary its response on storefront session cookies), `__Host-` binding cookie,
and `code` rules (at most 512 characters, bound to redirect mode, `client_id`,
and `code_challenge`), and returns `303 See Other` to `redirect_uri` with
`code` and `state` appended per
[RFC 6749 §4.1.2](https://datatracker.ietf.org/doc/html/rfc6749#section-4.1.2){ target="_blank" },
with `Cache-Control: no-store` and `Referrer-Policy: no-referrer`.

**Step 2 (Callback validation and back-channel authorization):** At
`redirect_uri`, the platform **MUST** identify the session solely from the
callback request's cookies, verify that `state` belongs to that authenticated
platform session, and authorize the handoff using that user's identity token.
Neither the handoff URL nor `state` establishes the buyer's identity. All
platform cookies consulted at `redirect_uri` (session and handoff cookies)
**MUST** be sent on cross-site top-level `GET` navigation (`SameSite=Lax`, not
`Strict`). If the session is absent or does not match (for example, a
forwarded link, shared browser, or other device), the platform **MUST NOT**
call `{endpoint}/authorize`; it may have the buyer sign in and start a new
handoff, or offer an unauthenticated link. Otherwise, it consumes `state`
(keeping `code_verifier` only for retries of that request) and sends
`POST {endpoint}/authorize` to the bound `{endpoint}` with that user's token
and the Step 2 JSON payload plus `"code_verifier"`:

<!-- ucp:example skip reason="OAuth protected resource payload, not UCP schema" -->
```json
{
  "code": "<one-time-code>",
  "code_verifier": "<pkce-verifier>",
  "continue_to": "/buy/sku_123:1"
}
```

Step 2 follows
[Authorization Request and Responses](#authorization-request-and-responses) with
four additional `400 invalid_request` checks, each invalidating `code` on
failure: for a redirect-mode `code`, the token's `iss` **MUST** match the
approved entry's `issuer`, its `client_id` / `azp` **MUST** equal Step 1's
`client_id`, and `code_verifier` **MUST** satisfy
[RFC 7636 §4.1](https://datatracker.ietf.org/doc/html/rfc7636#section-4.1){ target="_blank" }
and verify against Step 1's `code_challenge` per
[RFC 7636 §4.6](https://datatracker.ietf.org/doc/html/rfc7636#section-4.6){ target="_blank" };
for a direct-mode `code`, the request **MUST** be rejected if the JSON body
includes a `code_verifier` member.

On `2xx`, including after token refresh or DPoP nonce retry, the platform
**MUST** respond to the callback with `303 See Other` to
`{endpoint}/complete?code=<code_value>`, `Cache-Control: no-store`, and
`Referrer-Policy: no-referrer` (also sending `Cache-Control: no-store` and
`Referrer-Policy: no-referrer` on failed callback responses). On an
unrecoverable `401`, `403`, or `400`, it handles auth on its own surface or
offers a plain signed-out link instead of navigating to `{endpoint}/complete`.

**Step 3 (Same-origin completion bounce):** Browsers withhold `SameSite=Lax`
and `SameSite=Strict` cookies on cross-site `POST` requests, so
`GET {endpoint}/complete?code=<code_value>` serves a same-origin bounce page.
It **MUST NOT** redeem `code`, check its MAC or expiry, set or change cookies,
or redirect. If `code` is missing, repeated, or fails the `code` constraints
above, it returns a `400` failure page with the Step 3 failure headers and no
cookies mutated. Otherwise it returns `200 OK` (`text/html`) with
`Cache-Control: no-store`, `Referrer-Policy: same-origin` (so the `POST` sends
a non-null `Origin`), `Cross-Origin-Opener-Policy: same-origin`, and
`Content-Security-Policy: default-src 'none'; script-src 'nonce-<nonce>'; base-uri 'none'; frame-ancestors 'none'`
(omitting `form-action`, as in direct Step 1). The page renders one
`<form method="post">` whose action is `{endpoint}`, a hidden `code` input, an
inline script with a matching nonce that submits the form while the page loads
(replacing the `/complete` history entry), and a `<noscript>` submit button:

```html
<!doctype html>
<meta charset="utf-8">
<form method="post" action="https://merchant.example.com/ucp/browser-session">
  <input type="hidden" name="code" value="<one-time-code>">
  <noscript><button type="submit">Continue</button></noscript>
</form>
<script nonce="<nonce>">document.forms[0].submit();</script>
```

Submitting that form executes the Step 3 `POST {endpoint}` redemption,
consumption, cookie clearing, `303` redirect, and `409 Conflict` rules
[defined above](#session-redemption-and-account-state). Redirect mode establishes
a browser session only on the business origin serving `{endpoint}`; it does not
extend that session to other origins. Any subsequent navigation to a separate
storefront or hosted checkout follows the business's existing session
management policies. The same revocation and authentication boundaries apply to
sessions established in either mode.

### Revocation and Session Boundaries

* **Grant revocation:** Step 2 records the authorizing grant (the refresh-token
    family, or the access token when no refresh token is issued, as in the
    [Accelerated IdP Flow](#accelerated-idp-flow)). When that grant is revoked
    (via RFC 7009 on the refresh or access token, account unlink, or business
    termination), the business **MUST** invalidate pending codes and end active
    derived browser sessions. Derived sessions **SHOULD NOT** outlive their
    grant (for IdP-chained tokens without refresh tokens, bounded by `exp`; see
    [Token Lifecycle](#token-lifecycle)).
* **Not recent authentication:** Derived browser sessions **MUST NOT** satisfy
    recent-authentication or step-up checks (such as changing passwords,
    recovery contacts, or saved payment instruments) and **SHOULD NOT** mark a
    device as trusted.

### Browser Session Example

Step 1 (`GET` code page and browser-binding cookie):

```http
GET /ucp/browser-session HTTP/1.1
Host: merchant.example.com

HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Cache-Control: no-store
Content-Security-Policy: default-src 'none'; frame-ancestors 'none'
Cross-Origin-Opener-Policy: same-origin
Referrer-Policy: same-origin
Set-Cookie: __Host-ucp_bsc=<binding>; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=60
```

```html
<!doctype html>
<form method="post" action="https://merchant.example.com/ucp/browser-session">
  <input type="hidden" name="code" value="<one-time-code>">
</form>
```

Step 2 (back-channel authorization):

```http
POST /ucp/browser-session/authorize HTTP/1.1
Host: merchant.example.com
Content-Type: application/json
Authorization: DPoP <token>
DPoP: <dpop-proof>

{
  "code": "<one-time-code>",
  "continue_to": "/buy/sku_123:1"
}

HTTP/1.1 204 No Content
Cache-Control: no-store
```

Step 3 (same-origin form submission and redirect):

```http
POST /ucp/browser-session HTTP/1.1
Host: merchant.example.com
Origin: https://merchant.example.com
Content-Type: application/x-www-form-urlencoded
Cookie: __Host-ucp_bsc=<binding>

code=<one-time-code>

HTTP/1.1 303 See Other
Location: https://merchant.example.com/buy/sku_123:1
Cache-Control: no-store
Referrer-Policy: no-referrer
Set-Cookie: __Host-ucp_bsc=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0
Set-Cookie: __Host-sid=<session-id>; Path=/; Secure; HttpOnly; SameSite=Lax
```

## Security Considerations

* **PKCE.** PKCE (`S256`) is REQUIRED for all authorization code flows.
  Plain PKCE (`plain`) **MUST NOT** be used. Businesses **MUST** reject
  authorization code exchanges without a valid `code_verifier`.
* **Client authentication.** Businesses negotiate client authentication via
  `token_endpoint_auth_methods_supported`
  ([RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }).
  Confidential clients **SHOULD** prefer asymmetric methods
  (`private_key_jwt`, `tls_client_auth`) over `client_secret_basic` to
  eliminate shared-secret leak risk. Public clients (native, desktop, and
  on-device agents per
  [RFC 8252 §8.5](https://datatracker.ietf.org/doc/html/rfc8252#section-8.5){ target="_blank" })
  cannot keep a `client_secret` confidential and **MUST** use `none`; for
  these clients PKCE with `S256` is the proof-of-possession that
  authenticates the authorization grant. Businesses **MUST NOT** require
  `client_secret_basic` as the only method when serving native or agent
  platforms.
* **Mix-Up Attack prevention.** Platforms **MUST** validate the `iss`
  parameter in the authorization response
  ([RFC 9207](https://datatracker.ietf.org/doc/html/rfc9207){ target="_blank" }).
  Businesses **MUST**
  return `iss` in every authorization response. Without `iss` validation,
  an attacker that controls one authorization server can redirect a
  victim's authorization code to a different server. This applies to OAuth
  authorization responses. The browser session redirect is not one: it binds
  the target `{endpoint}` to `state` instead.
* **Authentication challenges.** Businesses **MUST** emit
  `WWW-Authenticate` challenges (`Bearer` per
  [RFC 6750 §3](https://datatracker.ietf.org/doc/html/rfc6750#section-3){ target="_blank" },
  `DPoP`, or both, as selected in [Error Handling](#error-handling))
  on `401` and `403` responses to user-authenticated operations. Platforms
  **MUST** process the structured `scope` and `error` parameters to drive
  authorization flow decisions; `error_description` is a human-readable
  hint only and **MUST NOT** be used for control-flow decisions. The
  `realm` parameter **MUST** match the business's issuer URI so platforms
  can correlate the challenge with the correct authorization server.
* **`redirect_uri` exactness.** Businesses **MUST** enforce exact string
  matching for `redirect_uri`. Partial-match or prefix-match implementations
  are a common source of open redirect and token theft vulnerabilities.
* **`issuer` exactness.** The `issuer` value in RFC 8414 metadata and the
  `iss` parameter in authorization responses **MUST** be identical
  (byte-for-byte). Platforms **MUST NOT** normalize before comparison.
  Normalization (e.g., stripping trailing slashes) is a known source of
  `iss` validation bypass.
* **Multiple authorization servers.** Array order in
  `authorization_servers` is a preference, not a security boundary;
  businesses **MUST** list only authorization servers they accept being
  used for the protected resource. Platforms **SHOULD** log or surface
  entries discarded during [Selection](#selection) so that a
  misconfigured entry is visible to the business rather than silently
  skipped.
* **Transport security.** All communication between platform and business
  **MUST** use HTTPS with a minimum of TLS 1.2
  ([RFC 6749 §1.6](https://datatracker.ietf.org/doc/html/rfc6749#section-1.6){ target="_blank" }).
* **`scopes_supported`.** Businesses **MUST** populate `scopes_supported` in
  RFC 8414 metadata. Platforms **SHOULD** verify that the derived scope set is
  a subset of `scopes_supported` before initiating the authorization flow, to
  fail fast on scope mismatches rather than at the consent screen.
* **Token revocation.** Platforms **MUST** revoke user identity tokens at the
  business's revocation endpoint (RFC 7009) when a user unlinks their account.
  Businesses **MUST** reject subsequent requests that present revoked tokens.
* **Sender-constrained tokens.** A bearer user identity token can be
  replayed by any party that obtains it, including another user of the
  same platform, because client authentication identifies the platform
  rather than the user. DPoP-bound tokens narrow this exposure; they do
  not remove it (see
  [Sender-Constrained Tokens](#sender-constrained-tokens)). In the
  [Accelerated IdP Flow](#accelerated-idp-flow), the JWT authorization
  grant remains a bearer credential: binding begins with the token the
  business issues. Businesses **SHOULD** consider requiring DPoP-bound
  tokens at resources that expose personal data or allow changes that
  cannot be undone.
* **DPoP key scope.** A token bound to a key that a platform uses for
  all of its users is protected only against use outside that platform.
  Platforms **SHOULD** use a separate DPoP key for each user,
  **SHOULD** select the key from the authenticated user context
  of the task being performed, never from the token being presented,
  and **SHOULD NOT** let another user cause a proof to be signed with
  that key. Refresh tokens issued to confidential clients are not bound
  to the DPoP key
  ([RFC 9449 §5](https://datatracker.ietf.org/doc/html/rfc9449#section-5){ target="_blank" }),
  so on a platform whose users share one client identity, a refresh
  token that reaches another user's context can be redeemed with a
  proof from any key.
* **DPoP proof replay.** A DPoP proof binds the access token, HTTP
  method, and URI (without query); it does not cover the request body or
  guarantee single execution
  ([RFC 9449 §11.1](https://datatracker.ietf.org/doc/html/rfc9449#section-11.1){ target="_blank" },
  [§11.7](https://datatracker.ietf.org/doc/html/rfc9449#section-11.7){ target="_blank" }).
  Within the proof's acceptance window, a captured token and proof can be
  replayed unless mitigated via short lifetimes, server-provided nonces,
  or `jti` tracking per RFC 9449 §11.1. On a transport where every
  operation of a service uses one method and URL, such as MCP, `htm` and
  `htu` do not distinguish operations.
* **JWT grant lifetime.** JWT authorization grants **MUST** be short-lived;
  the `exp` claim **SHOULD** be no more than 60 seconds after `iat`. Short
  lifetimes limit the window for grant theft and replay.
* **JWT grant single-use.** Businesses **MUST** enforce single-use JWT
  authorization grants by tracking the `jti` claim within the grant's
  validity window. A short `exp` narrows the replay window, but only
  `jti` tracking closes it.
* **Grant relay.** Businesses **MUST NOT** store or forward JWT
  authorization grants received from platforms. Grants are bearer
  credentials scoped to a single audience (`aud`) and a single use.
* **Cross-IdP account linking.** Federation collapses trust boundaries:
  a business that auto-links accounts across listed providers based on
  any IdP-asserted claim (email, phone, name) extends each provider's
  verification process into account-takeover risk. A provider that
  issues `email_verified=true` for an email the user does not control
  can hijack any account at the business sharing that email. The stable
  per-IdP identifier is `(iss, sub)`; other claims are advisory.
  Businesses **SHOULD** require user-mediated linking — the user
  demonstrating control of the existing account via current-session
  authentication or equivalent — before merging accounts across IdPs.
  The one exception is email matching as permitted in
  [Business Token Issuance](#business-token-issuance), where the business
  has independently established that the grant's issuer is the mailbox
  authority for the email's domain. That exception narrows these risks
  but does not remove them: address recycling or reassignment by the
  mailbox provider remains the business's to assess per domain.
* **Browser session token sensitivity.** A token carrying
  `dev.ucp.common.identity_linking:browser_session` equals a full website
  session credential: anyone holding it can sign in to their own browser.
  Businesses **SHOULD** require DPoP-bound tokens for this scope (see
  [Sender-Constrained Tokens](#sender-constrained-tokens)).
* **Browser session code source and isolation.** Platforms **MUST** read `code`
  only from the Step 1 form DOM on `{endpoint}` in direct mode, or from the
  `state`-verified `redirect_uri` request in redirect mode, never from other
  inputs such as tool payloads, buyer messages, or model context, and
  **SHOULD** omit `code` from model context. Platforms **MUST NOT**
  expose user tokens to page JavaScript, **MUST** authorize codes only with the
  token of the user that browser profile acts for, and **MUST NOT** let a
  profile holding a derived session act for another user.
* **Browser session cookie downgrade.** Proof-of-possession ends at
  `{endpoint}/authorize`. The binding cookie keeps handoff credentials out of
  other browsers, but the resulting session cookie remains a bearer credential
  until Device Bound Session Credentials (DBSC) are widely supported.
* **Buyer-owned browser boundaries.** When a platform drives or hands off into
  the buyer's own browser, the business cannot tell buyer actions from
  platform actions in a derived session, derived sessions do not satisfy
  step-up or recent-authentication checks, and revoking the grant signs the
  buyer out of that derived session too (pre-existing non-derived sessions are
  unaffected).
* **Buyer review handoffs.** When a handoff follows a `requires_buyer_review`
  message, the platform **MUST NOT** perform that review or the resulting
  completion itself in any browser it drives (including through in-page tools);
  the buyer does.
* **Redirect mode trusts the client.** An approved client can sign any browser
  that loads a Step 1 URL into any account it holds a token for. A client
  that skips `state` validation, or an attacker allowed onto the origin's
  client list, could sign a victim into the attacker's account and collect
  what the victim saves there (login CSRF,
  [RFC 9700 §4.7](https://datatracker.ietf.org/doc/html/rfc9700#section-4.7){ target="_blank" }).
  Businesses therefore approve redirect-mode clients out of band; other
  clients use direct mode.
* **Codes in redirect URLs.** Redirect mode carries `code` in two `GET` URLs
  (the callback and `{endpoint}/complete`). A leaked `code` is still not a
  bearer credential: redemption requires the binding cookie Step 1 set in that
  browser, `code` expires within 60 seconds, the first Step 3 `POST` consumes
  it, and `iss`, `client_id`, and PKCE checks stop another client or user from
  authorizing it.
* **Handoff URL confidentiality.** The Step 1 URL contains transient
  authorization parameters and is intended only for immediate browser
  navigation, never as a shareable link. If an attacker loads a disclosed Step
  1 URL and steers the victim's browser to the resulting callback while `state`
  is still live, PKCE does not prevent authorization because `code_challenge`
  travels with `state`. Short-lived, single-use `state` limits the exposure
  window, though it does not eliminate the risk while the handoff is pending.
* **Step 1 session isolation.** Because Step 1 never reads or varies its
  response on storefront session cookies, unauthenticated callers cannot use
  it to probe login state.

## Future Extensibility

The schema is designed to accommodate non-OAuth provider mechanisms as
non-breaking extensions. The `provider.type` discriminator is a required,
open string: `oauth2` is the only type defined in this version, and it
reserves space for future types — wallet attestation, verifiable
credentials, or other proof-of-identity protocols. Future versions may
define additional `type` values and the corresponding discovery and
proof-presentation mechanics.

**Forward-compatibility rule for platforms:** When `config` contains fields
not defined in this version of the spec, platforms **MUST** ignore those
fields. Platforms **MUST** treat provider entries with an unsupported
`type` as filtered out, then apply the rules in
[Identity Providers](#identity-providers) to what remains.

## Examples

### Authorization Server Metadata

Example metadata hosted at `/.well-known/oauth-authorization-server` per
[RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414){ target="_blank" }:

<!-- ucp:example skip reason="OAuth metadata, not UCP payload" -->
```json
{
  "issuer": "https://merchant.example.com",
  "authorization_endpoint": "https://merchant.example.com/oauth2/authorize",
  "token_endpoint": "https://merchant.example.com/oauth2/token",
  "revocation_endpoint": "https://merchant.example.com/oauth2/revoke",
  "jwks_uri": "https://merchant.example.com/oauth2/jwks",
  "scopes_supported": [
    "dev.ucp.shopping.order:read",
    "dev.ucp.shopping.order:manage"
  ],
  "response_types_supported": ["code"],
  "grant_types_supported": [
    "authorization_code",
    "refresh_token",
    "urn:ietf:params:oauth:grant-type:jwt-bearer"
  ],
  "code_challenge_methods_supported": ["S256"],
  "token_endpoint_auth_methods_supported": [
    "private_key_jwt",
    "tls_client_auth",
    "client_secret_basic",
    "none"
  ],
  "authorization_response_iss_parameter_supported": true,
  "dpop_signing_alg_values_supported": ["<signing-algorithm>"],
  "service_documentation": "https://merchant.example.com/docs/oauth2"
}
```

Note: `authorization_response_iss_parameter_supported: true` advertises
[RFC 9207](https://datatracker.ietf.org/doc/html/rfc9207){ target="_blank" } support. `code_challenge_methods_supported: ["S256"]` signals PKCE.
Both **MUST** be present in UCP-compliant metadata. The
`urn:ietf:params:oauth:grant-type:jwt-bearer` grant type indicates the
business accepts JWT authorization grants from trusted IdPs via the
[Accelerated IdP Flow](#accelerated-idp-flow).

`token_endpoint_auth_methods_supported` lists every method the business
accepts. The example advertises asymmetric methods (`private_key_jwt`,
`tls_client_auth`) for confidential clients, `client_secret_basic` for
legacy compatibility, and `none` for public clients (native, desktop, and
on-device agents per
[RFC 8252](https://datatracker.ietf.org/doc/html/rfc8252){ target="_blank" });
when `none` is advertised, PKCE with `S256` is required. Businesses that
do not serve public clients **MAY** omit `none`.

`dpop_signing_alg_values_supported` is optional. It advertises that the
authorization server can issue DPoP-bound tokens. The business offers
them at resources whose metadata also lists it (see
[Sender-Constrained Tokens](#sender-constrained-tokens)).

### Protected Resource Metadata

Example metadata hosted at `/.well-known/oauth-protected-resource` per
[RFC 9728](https://datatracker.ietf.org/doc/html/rfc9728){ target="_blank" },
for a resource that requires DPoP-bound tokens and offers
[Browser Sessions](#browser-sessions):

<!-- ucp:example skip reason="OAuth metadata, not UCP payload" -->
```json
{
  "resource": "https://merchant.example.com",
  "authorization_servers": ["https://merchant.example.com"],
  "dpop_signing_alg_values_supported": ["<signing-algorithm>"],
  "dpop_bound_access_tokens_required": true,
  "ucp_browser_session_endpoint": "https://merchant.example.com/ucp/browser-session",
  "ucp_browser_session_redirect_supported": true
}
```

`dpop_signing_alg_values_supported` tells platforms that the resource
verifies DPoP proofs. `dpop_bound_access_tokens_required` is optional
and defaults to `false`: a resource that lists algorithms without it
accepts both `Bearer` and DPoP-bound tokens (see
[Sender-Constrained Tokens](#sender-constrained-tokens)).
`ucp_browser_session_endpoint` is optional; origins that do not support
[Browser Sessions](#browser-sessions) omit it.
`ucp_browser_session_redirect_supported` is optional and defaults to `false`.

### Business Profile (`/.well-known/ucp`)

The shape of `config.scopes` reflects the business's policy.

#### B2C retailer

Public catalog, guest checkout (no scope required), user-bound order
operations gated:

<!-- ucp:example schema=profile def=business_schema -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "services": {},
    "capabilities": {
      "dev.ucp.common.identity_linking": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/identity-linking/",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/identity_linking.json",
        "config": {
          "scopes": {
            "dev.ucp.shopping.order:read":    {},
            "dev.ucp.shopping.order:manage":  {}
          }
        }
      }]
    },
    "payment_handlers": {}
  }
}
```

**Reading this config:**

* `dev.ucp.shopping.order:read` and `:manage` — listed → user auth required
  to obtain.
* Catalog, checkout, cart, and everything else — not listed → no user-auth
  scope required. Public/agent-authenticated access. The user may still
  request, or the agent may still offer, linking to access additional
  capabilities such as personalization, saved addresses and credentials,
  loyalty pricing, etc.

#### B2B wholesaler

No guest checkout — every transaction requires an authenticated user:

<!-- ucp:example schema=profile def=business_schema -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "services": {},
    "capabilities": {
      "dev.ucp.common.identity_linking": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/identity-linking/",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/identity_linking.json",
        "config": {
          "scopes": {
            "dev.ucp.shopping.checkout:manage":  {},
            "dev.ucp.shopping.order:read":       {},
            "dev.ucp.shopping.order:manage":     {}
          }
        }
      }]
    },
    "payment_handlers": {}
  }
}
```

**The difference:** `dev.ucp.shopping.checkout:manage` is now listed. The
B2C example doesn't gate checkout; anyone can start a guest session. This
merchant requires the user to be authenticated for all checkout
operations — create, update, complete, and cancel.

Whether the user is B2B-eligible, what pricing they see, what payment terms
apply — those are user attributes the merchant resolves at runtime, not
additional scopes.

### End-to-End Walkthrough

**Setup:** Platform (AI shopping agent) + Business (B2C retailer from the
example above).

**Negotiated capabilities:** `dev.ucp.shopping.checkout`,
`dev.ucp.shopping.order`, `dev.ucp.common.identity_linking`.

**Step 1 — Scope derivation.** Platform reads business's `config.scopes`:

* `dev.ucp.shopping.order:read` (read order history)
* `dev.ucp.shopping.order:manage` (cancel/return)

The user wants the agent to be able to read order history and cancel orders
on their behalf, so the platform requests both scopes.

Derived scope set: `dev.ucp.shopping.order:read dev.ucp.shopping.order:manage`

**Step 2 — Discovery.** Platform fetches
`https://merchant.example.com/.well-known/oauth-authorization-server`,
receives `2xx`, extracts `authorization_endpoint` and `token_endpoint`.
Verifies both scopes are in `scopes_supported`.

**Step 3 — Authorization request.** Platform generates PKCE pair
(`code_verifier`, `code_challenge`), sends the user to:

```text
GET https://merchant.example.com/oauth2/authorize
  ?response_type=code
  &client_id=platform-client-id
  &redirect_uri=https://agent.example.com/callback
  &scope=dev.ucp.shopping.order:read dev.ucp.shopping.order:manage
  &code_challenge=<S256-hash>
  &code_challenge_method=S256
  &state=<random>
```

Reserved characters in `redirect_uri` and `:` in scope tokens must be
percent-encoded in the actual request; they are shown decoded here for readability.

**Step 4 — Authorization response.** User authenticates and consents.
Business redirects to:

```text
https://agent.example.com/callback
  ?code=<auth-code>
  &state=<random>
  &iss=https://merchant.example.com
```

Platform validates `state` matches and `iss` equals the discovered `issuer`.

**Step 5 — Token exchange.** Platform calls the token endpoint,
authenticating with `private_key_jwt`
([RFC 7523 §2.2](https://datatracker.ietf.org/doc/html/rfc7523#section-2.2){ target="_blank" }):

```http
POST https://merchant.example.com/oauth2/token
Content-Type: application/x-www-form-urlencoded

grant_type=authorization_code
&code=<auth-code>
&redirect_uri=https://agent.example.com/callback
&code_verifier=<verifier>
&client_id=platform-client-id
&client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer
&client_assertion=<signed-jwt>
```

A public client would instead identify itself with `client_id` alone
(no client assertion) and rely on PKCE as proof of possession of the
authorization code (see [For Platforms](#for-platforms)).

Business validates `code_verifier` against stored `code_challenge`, returns:

<!-- ucp:example skip reason="OAuth metadata, not UCP payload" -->
```json
{
  "access_token": "<token>",
  "token_type": "Bearer",
  "expires_in": 3600,
  "refresh_token": "<refresh>",
  "scope": "dev.ucp.shopping.order:read dev.ucp.shopping.order:manage"
}
```

Platform now includes `Authorization: Bearer <token>` on subsequent requests
to user-authenticated capability endpoints.
