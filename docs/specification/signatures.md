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

# Message Signatures

This specification defines how UCP messages are cryptographically signed to
ensure authenticity and integrity.

## Overview

This specification defines how to sign and verify UCP messages using
[RFC 9421](https://www.rfc-editor.org/rfc/rfc9421) HTTP Message Signatures.
For mandatory algorithms, signer defaults, digest requirements, and
post-quantum transition policy, see
[Security & Cryptographic Policy](security.md#cryptographic-policy).
For UCP's identity model, supported authentication mechanisms, and key
discovery protocol, see
[Identity & Authentication](overview/index.md#identity-authentication).

HTTP Message Signatures protect against:

* **Impersonation** — Attackers sending messages claiming to be legitimate
    participants
* **Tampering** — Modification of message contents in transit
* **Replay attacks** — Captured messages resent to different endpoints or at
    different times
* **Method/endpoint confusion** — Signed payloads replayed with different
    HTTP methods or to different paths

### Architecture

UCP uses HTTP Message Signatures ([RFC 9421](https://www.rfc-editor.org/rfc/rfc9421))
for all HTTP-based transports:

```text
+-----------------------------------------------------------------+
|                     SHARED FOUNDATION                           |
+-----------------------------------------------------------------+
|  Signature Format: RFC 9421 §3.3.7 (JOSE algorithms over base)  |
|  Body Digest: RFC 9530 (Content-Digest, raw bytes)              |
|  Algorithms: Defined in Security & Cryptographic Policy         |
|  Key Format: Public JWK (RFC 7517 + key-type RFCs)              |
|  Key Discovery: keys[] (RFC 7517 JWK Set) in /.well-known/ucp   |
|  Replay Protection: idempotency-key (business layer)            |
+-----------------------------------------------------------------+
                              |
                              v
+-----------------------------------------------------------------+
|                     HTTP TRANSPORTS                             |
+-----------------------------------------------------------------+
|  REST API: Standard HTTP requests                               |
|  MCP: Streamable HTTP transport (JSON-RPC over HTTP)            |
+-----------------------------------------------------------------+
|  Headers:                                                       |
|    Signature-Input    (describes signed components)             |
|    Signature          (contains signature value)                |
|    Content-Digest     (body hash, raw bytes)                    |
+-----------------------------------------------------------------+
```

**Note:** UCP specifies streamable HTTP for MCP transport, replacing SSE-based
transports. This allows the same RFC 9421 signature mechanism to apply uniformly
across all UCP transports.

## Shared Foundation

The following cryptographic primitives are shared across all UCP HTTP transports.

### Signature Algorithms

Mandatory-to-implement algorithms, signer defaults, forbidden classes,
open-vocabulary tolerance, and the frozen omitted-`alg` fallback are
normatively defined in
[Security — Cryptographic Policy](security.md#cryptographic-policy). This
section defines RFC 9421 signing execution and parameter-matching
mechanics.

**RFC 9421 §3.3.7 (UCP mode).** Signers and verifiers **MUST** execute HTTP
Message Signatures per
[RFC 9421 §3.3.7](https://www.rfc-editor.org/rfc/rfc9421#section-3.3.7):
the asymmetric JSON Object Signing and Encryption (JOSE) algorithm resolved
from the matched JSON Web Key (JWK) is applied directly to the raw RFC 9421
signature base bytes — with no JOSE protected header, no pre-signing
base64url encoding, and raw signature bytes encoded into the `Signature`
header's byte sequence. Because the algorithm is conveyed by the matched
JWK, UCP signers **MUST NOT** place JOSE identifiers in `Signature-Input`'s
`;alg=` parameter and **SHOULD** omit `;alg=` unless a counterparty profile
(such as Web Bot Auth (WBA)) uses RFC 9421's explicit HTTP-algorithm mode.

**Explicit `;alg=` mode interoperability (RFC 9421 §3.2 step 6.5).** When a
counterparty includes an explicit HTTP Signature Algorithm `;alg=`
parameter in `Signature-Input`, verifiers **MUST** verify exact equivalence
against the trusted JWK's resolved algorithm per the IANA HTTP Signature
Algorithms registry (for example, the common mappings below) and **MUST**
skip the signature (`signature_invalid` if no other signature verifies) on
mismatch. Verifiers **MUST NOT** dispatch cryptographic verification from
`Signature-Input`'s `;alg=` parameter.

| JOSE `alg` (JWK)               | IANA HTTP Signature `alg` (`Signature-Input`) |
| :----------------------------- | :-------------------------------------------- |
| `ES384`                        | `ecdsa-p384-sha384`                           |
| `Ed25519` / `EdDSA`            | `ed25519`                                     |
| `ML-DSA-44`                    | `ml-dsa-44`                                   |
| `ML-DSA-65`                    | `ml-dsa-65`                                   |
| `ML-DSA-87`                    | `ml-dsa-87`                                   |
| `ES256` (prior releases only)  | `ecdsa-p256-sha256`                           |

**Signature encoding.** Raw signature bytes carried in `Signature` follow
[RFC 9421](https://www.rfc-editor.org/rfc/rfc9421) §3.3.7 and each
algorithm's defining specification (for example,
[RFC 9964](https://www.rfc-editor.org/rfc/rfc9964) for ML-DSA). In
particular, ECDSA uses fixed-width raw `r||s`
([RFC 9421](https://www.rfc-editor.org/rfc/rfc9421) §3.3.4–§3.3.5;
[RFC 7518](https://www.rfc-editor.org/rfc/rfc7518) §3.4 for P-521), **not**
Abstract Syntax Notation One (ASN.1) Distinguished Encoding Rules (DER).

### Key Format (JWK)

Businesses and Platforms **MUST** publish public keys in **JSON Web Key
(JWK)** format ([RFC 7517](https://www.rfc-editor.org/rfc/rfc7517)),
matching the envelope declared in
`source/schemas/profile.json#/$defs/jwk_public_key`:

| Field     | Type            | Required | Description                                                                                                                     |
| :-------- | :-------------- | :------- | :------------------------------------------------------------------------------------------------------------------------------ |
| `kid`     | string          | Yes      | Non-empty key identifier referenced by `Signature-Input` `keyid`                                                                |
| `kty`     | string          | Yes      | JWK key type per IANA JSON Web Key Types registry (e.g., `EC`, `OKP`, `AKP`; open vocabulary)                                   |
| `alg`     | string          | Cond.    | JOSE algorithm per IANA JOSE Algorithms registry; required when `kty` carries no curve (`AKP`), optional for legacy `EC`/`OKP`  |
| `use`     | string          | No       | JWK public key use (e.g., `sig`)                                                                                                |
| `key_ops` | array of string | No       | JWK key operations per RFC 7517 §4.3 (e.g., `["verify"]`)                                                                       |

Key-type-specific public members are defined by their respective RFCs —
[RFC 7518](https://www.rfc-editor.org/rfc/rfc7518) §6.2 for `EC` (`crv`,
`x`, `y`), [RFC 8037](https://www.rfc-editor.org/rfc/rfc8037) §2 for `OKP`
(`crv`, `x`), and [RFC 9964](https://www.rfc-editor.org/rfc/rfc9964) for
`AKP` (`pub`) — and are permitted as open properties.

**Public-key export and open vocabulary.** Businesses and Platforms
**MUST NOT** publish any JWK member with Parameter Information Class
`Private` in the IANA JSON Web Key Parameters registry (e.g., `d`, `p`,
`q`, `dp`, `dq`, `qi`, `oth`, `k`, `priv`). Profiles containing members
matched by `profile.json`'s non-exhaustive `not.anyOf` guard fail schema
validation; verifiers **MUST** skip any key carrying another
`Private`-class member as invalid. Verifiers **MUST** tolerate unrecognized
`kty` or `alg` entries without rejecting the profile (an unsupported key
affects only signatures referencing its `kid`).

**EC Example (P-384 / `ES384`):**

<!-- ucp:example schema=profile extract=$ target=$.keys[0] -->
```json
{
  "kid": "key-2027-01-ec",
  "kty": "EC",
  "crv": "P-384",
  "x": "Mpwh3yCwlqrqieke-Zon9UgZFbWAQsYyKtEJ99x4tw1IDqhJPS5op5jjMCLQrzsN",
  "y": "JLHRZO7zAgReAuEE4AdF25ClOBl3uFPfsbSEwhZtBDlmY9vAdP_4lPt0EfJRQF2r",
  "use": "sig",
  "alg": "ES384"
}
```

**AKP Example (`ML-DSA-65`, RFC 9964):**

<!-- ucp:example schema=profile extract=$ target=$.keys[0] -->
```json
{
  "kid": "key-2027-01-mldsa65",
  "kty": "AKP",
  "alg": "ML-DSA-65",
  "use": "sig",
  "pub": "hK4j-8pM2nQ7vR1sT5wX9yZ3aB6cD0eF4gH8iJ2kL6mN0oP4qR8sT2uV6wX0yZ4"
}
```

*(Note: a production `ML-DSA-65` public key is 1,952 raw bytes
base64url-encoded; this example uses a shortened placeholder.)*

**OKP Example (`Ed25519`, RFC 9864):**

<!-- ucp:example schema=profile extract=$ target=$.keys[0] -->
```json
{
  "kid": "poqkLGiymh_W0uP6PZFw-dvez3QJT5SolqXBCW38r0U",
  "kty": "OKP",
  "crv": "Ed25519",
  "x": "JrQLj5P_89iXES9-vFgrIy29clF9CC_oPPsw3c5D0bs",
  "use": "sig",
  "alg": "Ed25519"
}
```

A Business or Platform publishing a key used for **dual-audience**
signatures (those carrying `tag="web-bot-auth"`) **MUST** set `kid` to the
key's JWK SHA-256 Thumbprint
([RFC 7638](https://www.rfc-editor.org/rfc/rfc7638)) computed over the
defining RFC's required members (see [WBA Interop](#wba-interop) item 4).
The WBA-shape signature's `keyid` is that thumbprint, and a UCP verifier
resolves the key by matching `keyid` to `kid`; setting both to the
thumbprint lets `UCP-Agent` and `Signature-Agent` lookups resolve the same
key. For other keys, publishers **MAY** use any stable non-empty string for
`kid`.

### Key Discovery

Public keys are published in the signer's UCP profile. See
[Profile Structure](overview/index.md#profile-structure) for the publishing
contract and [Key Discovery](overview/index.md#key-discovery) for the
verifier lookup rule (which key list to read for each resolution
mechanism).

### Key Rotation

To rotate keys without service interruption:

1. **Add new key** — Publish the new key in the profile's `keys[]`
   alongside existing keys
2. **Start signing** — Begin signing with the new key
3. **Grace period** — Continue accepting signatures from old keys (minimum 7 days)
4. **Remove old key** — Remove the old key from `keys[]`. A key still
   listed in `keys[]` continues to verify.

**Recommendations:**

* Businesses and Platforms **SHOULD** rotate signing keys every 90 days
    unless operational key-management constraints require a different
    interval.
* Businesses and Platforms **SHOULD** publish multiple active keys in
    `keys[]` during transitions unless immediate single-key revocation is
    required.

**Key Compromise Response:**

1. Immediately remove the compromised key from `keys[]`; it continues
   to verify until absent from the array
2. Add new key with different `kid`
3. Reject all signatures made with compromised key

### WBA Interop

A UCP integrator MAY opt their primary signature into a Web Bot Auth-
compatible shape: a single **dual-audience** signature — one key, one
signing operation, one signature on the wire — that both a UCP verifier
(resolving via `UCP-Agent`) and a WBA verifier (resolving via
`Signature-Agent`) accept. When one algorithm is accepted by both the
receiving UCP verifier and the target WBA verifier, a single dual-audience
signature avoids sending two signatures; otherwise send two signatures per
[RFC 9421 §4.3](https://www.rfc-editor.org/rfc/rfc9421#section-4.3). The
requirements below apply to any signature carrying `tag="web-bot-auth"`.
WBA interop is
request-scoped: responses are signed with standard UCP signatures
(covering `@status`) and do not carry `tag="web-bot-auth"`.

**On the wire.** A dual-audience signature is a normal UCP signature with
a few additions: it carries a `Signature-Agent` header **alongside**
`UCP-Agent` (additive — `Signature-Agent` does not replace `UCP-Agent`),
signs the `signature-agent` component, uses the signing key's RFC 7638
thumbprint as `keyid`, and adds `created`, `expires`, and
`tag="web-bot-auth"`:

<!-- ucp:example schema=shopping/checkout op=create direction=request -->
```json
POST /checkout-sessions HTTP/1.1
Host: business.example.com
Content-Type: application/json
UCP-Agent: profile="https://platform.example/.well-known/ucp"
Signature-Agent: sig1="https://platform.example/.well-known/ucp";type=jwks_uri
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Content-Digest: sha-256=:X48E9q...:
Signature-Input: sig1=("@method" "@authority" "@path" "signature-agent";key="sig1" "ucp-agent" "idempotency-key" "content-digest" "content-type");keyid="poqkLGiymh_W0uP6PZFw-dvez3QJT5SolqXBCW38r0U";created=1738617600;expires=1738621200;tag="web-bot-auth"
Signature: sig1=:base64_signature_value:

{
  "line_items": [
    {
      "item": {"id": "item_123"},
      "quantity": 2
    }
  ]
}
```

One signature on the wire, two audiences. UCP-shape verifiers resolve via
`UCP-Agent`, find their expected components (`ucp-agent`,
`idempotency-key`), and ignore the rest; WBA-shape verifiers resolve via
`Signature-Agent` and find theirs (`@authority`, `signature-agent`,
`tag`, `created`/`expires`). Both verify the same bytes against the same
key (assuming both verifiers accept `Ed25519`). Here both headers point
at the same `/.well-known/ucp` URL (`type=jwks_uri`, so WBA verifiers
read the profile's `keys[]` as the JWK Set — see
[Deployment Patterns](overview/index.md#deployment-patterns-for-wba-interop)),
but `Signature-Agent` MAY point elsewhere.

The three `sig1` labels are bound together — the `Signature-Agent`
dictionary member key, the `;key="sig1"` parameter on the signed
`signature-agent` component, and the `Signature-Input` signature label —
per item 3 of the opt-in list below.

To opt in, a signer makes the following changes to their primary UCP
signature. Items marked **MUST** are required by
[draft-meunier-webbotauth-httpsig-protocol-00](https://datatracker.ietf.org/doc/draft-meunier-webbotauth-httpsig-protocol/00/)
§4.2; consult that draft for full details.

1. **Use an algorithm accepted by both the receiving UCP verifier and
   the target WBA verifier** (and permitted by
   [Security — Cryptographic Policy](security.md#cryptographic-policy)).
   Every UCP verifier implements `ES384` (`ecdsa-p384-sha384`), while
   WBA verifiers may accept a different subset of the IANA HTTP
   Signature Algorithms registry (for example, `ed25519`, `ml-dsa-44`,
   or `rsa-pss-sha512`). A single dual-audience signature works only
   when both sides accept the same algorithm; otherwise send two
   separate signatures per
   [RFC 9421 §4.3](https://www.rfc-editor.org/rfc/rfc9421#section-4.3),
   one per audience.
2. **MUST send a `Signature-Agent` header** alongside `UCP-Agent`. An
   RFC 8941 Dictionary Structured Field whose member's sf-string value
   is an HTTPS URL and whose `type` parameter selects the discovery
   mechanism; the member key matches the `Signature-Input` signature
   label. See
   [Deployment Patterns](overview/index.md#deployment-patterns-for-wba-interop)
   for the `jwks_uri`/`cimd`/`directory` variants and how each can reuse
   the UCP profile. (`data:` URI inline form is out of scope.)
3. **MUST sign the `signature-agent` component with `;key="<label>"`**
   matching the `Signature-Agent` dictionary member key (which equals
   the `Signature-Input` signature label). Per WBA §4.2.1.
4. **MUST set `keyid` to the JWK SHA-256 Thumbprint** of the signing
   key per [RFC 7638](https://www.rfc-editor.org/rfc/rfc7638), and
   publish that key with `kid` set to the same thumbprint (see
   [Key Format](#key-format-jwk)) so `UCP-Agent` and `Signature-Agent`
   lookups resolve it identically. Compute the thumbprint over the
   required members of the key type's defining RFC: `crv`, `kty`, `x`,
   `y` for `EC` (RFC 7638 §3.2); `crv`, `kty`, `x` for `OKP`
   ([RFC 8037](https://www.rfc-editor.org/rfc/rfc8037) §2, worked example
   in Appendix A.3); and `alg`, `kty`, `pub` for `AKP`
   ([RFC 9964](https://www.rfc-editor.org/rfc/rfc9964) §6).
5. **MUST include `created` and `expires` parameters.** The `expires`
   interval SHOULD be at most 24 hours.
6. **SHOULD include a `nonce`** for anti-replay — a base64url-encoded
   random value (RECOMMENDED 64 bytes), unique within the
   `created`/`expires` window (WBA §4.2.3). UCP's `Idempotency-Key` is
   business-layer payload deduplication, not a transport-bound nonce,
   and does not substitute. A verifying origin **MAY** require a `nonce` and
   re-challenge (HTTP 429) a signature that lacks or replays one
   (WBA §4.3–4.4).
7. **MUST include `tag="web-bot-auth"`.** WBA verifiers select
   signatures by this tag.

**Component requirements preserved — and enforced.** A WBA-shape
signature **MUST** still cover the same components a default UCP
signature does (the Required set in the
[Signed Components](#rest-request-signing) table); WBA accepts them as
"additional components" per
[draft-meunier-webbotauth-httpsig-protocol-00](https://datatracker.ietf.org/doc/draft-meunier-webbotauth-httpsig-protocol/00/)
§4.2.4. The verifier enforces this regardless of `tag` per the
[Identity Resolution Algorithm](overview/index.md#identity-resolution-algorithm),
so opting into Web Bot Auth never widens what UCP authenticates.

**Interop is one-way.** A UCP signer satisfies a Web Bot Auth
verifier — WBA verifiers accept UCP's richer covered set as
permitted "additional components" (protocol-00 §4.2.4). The
reverse does not hold: a minimal WBA signature (covering only
`@authority`) fails UCP's coverage gate and is rejected. UCP's goal
is to be verifiable *by* WBA verifiers, not to accept arbitrary WBA
signers — a UCP verifier accepts a strict subset of what a WBA
verifier does.

UCP verifiers see the same signature with three new things:

* The `tag` parameter is an RFC 9421 §2.3 signature parameter unknown
  to UCP-only verifiers and ignored per RFC 9421's permissive
  parameter handling.
* The `signature-agent` component is processed normally as a covered
  HTTP field; the `;key="<label>"` parameter selects a Dictionary
  member per RFC 9421 §2.1.2. Verifying WBA-shape signatures requires
  §2.1.2 support — UCP-default signatures don't use Dictionary-member
  component selection, so verifiers built only for UCP-default may
  need to add it.
* `created` and `expires` are required in WBA-shape signatures
  (item 5, per WBA §4.2). Enforcing them is **application-defined**
  (RFC 9421 §3.2.1) — not an automatic consequence of RFC 9421
  conformance, and not separately mandated by UCP, whose own replay
  protection is the business-layer `Idempotency-Key`. A WBA-aware
  verifier enforcing freshness rejects out-of-window signatures.

**Identity resolution.** WBA opt-in does not change default UCP
verification; see
[Identity Resolution Algorithm](overview/index.md#identity-resolution-algorithm).

**Tags.** UCP does not define its own `tag` (RFC 9421 §2.3). UCP
verifiers identify their signatures via the `UCP-Agent` header,
signed-components set, and URL routing.

**Multiple signatures.** Businesses and Platforms **MAY** include multiple
signatures on a message using the
[RFC 9421 §4.3](https://www.rfc-editor.org/rfc/rfc9421#section-4.3)
label mechanism — for example, dual-signing during a cryptographic
transition or when audiences require distinct keys or conflicting
component sets. For multi-signature OR-semantics and transition security
properties, see
[Security — Post-Quantum Transition](security.md#post-quantum-transition).
For UCP + WBA interop, prefer the single-signature shape described above
when one algorithm satisfies both audiences; otherwise include one
signature per audience.

## REST Binding

For HTTP REST transport, UCP uses
[RFC 9421 (HTTP Message Signatures)](https://www.rfc-editor.org/rfc/rfc9421).

### Headers

| Header            | Direction        | Required   | Description                                     |
| :---------------- | :--------------- | :--------- | :---------------------------------------------- |
| `Signature-Input` | Request/Response | Yes        | Describes signed components                     |
| `Signature`       | Request/Response | Yes        | Contains signature value                        |
| `Content-Digest`  | Request/Response | Cond. `*`  | RFC 9530 digest of raw request/response body    |
| `Signature-Agent` | Request          | Cond. `**` | WBA key source ([WBA Interop](#wba-interop))    |

* `*` Required when request/response has a body

* `**` Required when opting into Web Bot Auth-compatible signature shape;
absent for default UCP signatures (verifiers fall back to `UCP-Agent`-
derived identity).

`Content-Digest` follows [RFC 9530](https://www.rfc-editor.org/rfc/rfc9530) and
hashes the raw body bytes, binding the body to the signature without requiring
JSON canonicalization. Supported digest algorithms and verifier rules are
defined in
[Security — Message and Feed Digests](security.md#message-and-feed-digests).
For durable artifacts requiring canonicalization, see
[AP2 Mandates - Canonicalization](payment/extensions/ap2-mandates.md#canonicalization).

**Intermediary Warning:** Proxies, API gateways, and other intermediaries
**MUST NOT** re-serialize JSON bodies, as this would invalidate the signature.
The `Content-Digest` is computed over raw bytes; any modification breaks
verification.

### REST Request Signing

**Signed Components:**

| Component           | Required     | Description                                                  |
| :------------------ | :----------- | :----------------------------------------------------------- |
| `@method`           | Yes          | HTTP method (GET, POST, etc.)                                |
| `@authority`        | Yes          | Target host (prevents cross-host relay)                      |
| `@path`             | Yes          | Request path                                                 |
| `@query`            | Cond. `*`    | Query string (if present)                                    |
| `ucp-agent`         | Cond. `**`   | Profile URL (binds identity)                                 |
| `signature-agent`   | Cond. `***`  | WBA key source (when [WBA Interop](#wba-interop) opted into) |
| `idempotency-key`   | Cond. `****` | Idempotency header (state-changing)                          |
| `webhook-id`        | Cond. `‡`    | Event identifier (webhooks)                                  |
| `webhook-timestamp` | Cond. `‡`    | Event occurrence time (webhooks)                             |
| `content-digest`    | Cond. `†`    | Body digest (if body present)                                |
| `content-type`      | Cond. `†`    | Content-Type (if body present)                               |

* `*` Required if request has query parameters

* `**` Required if `UCP-Agent` header is present

* `***` Required if `Signature-Agent` header is present (i.e., WBA-shape signature)

* `****` Required if the header is present. Whether a request must carry
  `Idempotency-Key` at all is a binding-level rule, separate from this
  coverage check

* `‡` Required if the header is present. Webhook deliveries carry no
  `Idempotency-Key`, so these two headers are the only per-event replay
  signal; a signature omitting them leaves a signed delivery open to replay
  with an altered event identity or event time.

* `†` Required if request has a body

**Signature Generation:**

```text
sign_rest_request(method, path, query, body_bytes, idempotency_key, webhook_id,
                  webhook_timestamp, private_key, kid):
    // 1. Compute body digest (if body present)
    if body_bytes:
        digest = sha256(body_bytes)  // Hash raw bytes, no canonicalization
        digest_header = "sha-256=:" + base64(digest) + ":"

    // 2. Build component list
    components = ["@method", "@authority", "@path"]
    if query: components.append("@query")
    if ucp_agent: components.append("ucp-agent")
    if idempotency_key: components.append("idempotency-key")
    if webhook_id: components.append("webhook-id")
    if webhook_timestamp: components.append("webhook-timestamp")
    if body: components.extend(["content-digest", "content-type"])

    // 3. Build signature base (RFC 9421)
    signature_base = build_signature_base(
        components=components,
        method=method,
        path=path,
        query=query,
        headers={
            "idempotency-key": idempotency_key,
            "webhook-id": webhook_id,
            "webhook-timestamp": webhook_timestamp,
            "content-digest": digest_header,
            "content-type": "application/json"
        },
        keyid=kid
    )

    // 4. Sign per RFC 9421 §3.3.7 (algorithm per Security & Cryptographic Policy)
    signature = sign(signature_base, private_key)

    // 5. Return headers
    return {
        "Idempotency-Key": idempotency_key,
        "Content-Digest": digest_header,
        "Signature-Input": format_signature_input(components, kid),
        "Signature": "sig1=:" + base64(signature) + ":"
    }
```

For raw signature byte encodings by algorithm family (ECDSA raw `r||s`,
Ed25519, and ML-DSA), see [Signature Algorithms](#signature-algorithms).

**Complete Request Example:**

<!-- ucp:example schema=shopping/checkout op=create direction=request -->
```json
POST /checkout-sessions HTTP/1.1
Host: business.example.com
Content-Type: application/json
UCP-Agent: profile="https://platform.example/.well-known/ucp"
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Content-Digest: sha-256=:X48E9q...:
Signature-Input: sig1=("@method" "@authority" "@path" "ucp-agent" "idempotency-key" "content-digest" "content-type");keyid="platform-2027"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:

{
  "line_items": [
    {
      "item": {"id": "item_123"},
      "quantity": 2
    }
  ]
}
```

**GET Request Example (no body, no idempotency):**

```http
GET /checkout-sessions/chk_123 HTTP/1.1
Host: business.example.com
UCP-Agent: profile="https://platform.example/.well-known/ucp"
Signature-Input: sig1=("@method" "@authority" "@path" "ucp-agent");keyid="platform-2027"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:
```

### REST Response Signing

Response signatures use `@status` instead of `@method`:

**Signed Components:**

| Component        | Required   | Description                       |
| :--------------- | :--------- | :-------------------------------- |
| `@status`        | Yes        | HTTP status code (200, 201, etc.) |
| `content-digest` | Cond. `*`  | Body digest (if body present)     |
| `content-type`   | Cond. `*`  | Content-Type (if body present)    |

* `*` Required if response has a body

**Complete Response Example:**

The response body below is abbreviated for clarity — only the key fields
used in signing are shown. A full checkout response includes additional
required fields (`ucp`, `currency`, `line_items`, `totals`, `links`); see
[Create Checkout response](shopping/checkout/rest.md#create-checkout) for the
complete shape.

```http
HTTP/1.1 201 Created
Content-Type: application/json
Content-Digest: sha-256=:Y5fK8nLmPqRsT3vWxYzAbCdEfGhIjKlMnO...:
Signature-Input: sig1=("@status" "content-digest" "content-type");created=1738617601;keyid="business-2027"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:

{
  "id": "chk_123",
  "status": "ready_for_complete",
  "...": "abbreviated; see linked spec for full shape"
}
```

**Response Signature Generation:**

Response signing mirrors request signing with `@status` replacing `@method`:

```text
sign_rest_response(status, body_bytes, private_key, kid):
    // 1. Compute body digest (if body present)
    if body_bytes:
        digest = sha256(body_bytes)  // Hash raw bytes, no canonicalization
        digest_header = "sha-256=:" + base64(digest) + ":"

    // 2. Build signature base (RFC 9421)
    signature_base = build_signature_base(
        components=["@status", "content-digest", "content-type"],
        status=status,
        headers={"content-digest": digest_header, "content-type": "application/json"},
        created=current_timestamp(),
        keyid=kid
    )

    // 3. Sign per RFC 9421 §3.3.7 (algorithm per Security & Cryptographic Policy)
    signature = sign(signature_base, private_key)

    // 4. Return headers
    return {
        "Content-Digest": digest_header,
        "Signature-Input": 'sig1=("@status" "content-digest" "content-type");created=...;keyid="..."',
        "Signature": "sig1=:" + base64(signature) + ":"
    }
```

### REST Request Verification

**Resolving the Signer's Keys:**

See
[Identity Resolution Algorithm](overview/index.md#identity-resolution-algorithm)
for the key-resolution rule (chosen by verifier capability and the
headers present, not by the signature's `tag`). This section specifies
header parsing only — `UCP-Agent` for the default UCP regime,
`Signature-Agent` for the WBA-shape regime.

**`UCP-Agent` parsing rules** (default UCP regime):

1. Parse as RFC 8941 Dictionary
2. Extract the `profile` key (REQUIRED)
3. Value MUST be a quoted string containing an HTTPS URL
4. For business profiles, URL MUST point to `/.well-known/ucp`; platform
   profile URLs are not path-constrained
5. Reject non-HTTPS URLs

**`Signature-Agent` parsing rules** (WBA-shape regime):

1. Parse as RFC 8941 Dictionary.
2. **MUST** locate the dictionary member whose key equals the
   signature label being verified (for `Signature-Input: sig1=...`,
   find member `sig1`). If no matching member exists, verification
   of this signature **MUST** fail.
3. The member's value **MUST** be an sf-string containing an HTTPS
   URL. Its `type` parameter selects resolution — `jwks_uri` (a JWK
   Set URL, e.g. the UCP profile), `cimd` (a Client ID Metadata
   Document), or `directory` (an origin hosting a well-known
   directory); see
   [Deployment Patterns](overview/index.md#deployment-patterns-for-wba-interop).
   `data:` URI inline form is out of scope for UCP-WBA interop.
4. Verification of this signature **MUST** fail if the URL is
   non-HTTPS.

**Example (default UCP):**

```text
// Header
UCP-Agent: profile="https://platform.example/.well-known/ucp"

// Parsed
profile_url = "https://platform.example/.well-known/ucp"
```

**Example (Signature-Agent, WBA-shape):**

```text
// Headers
Signature-Agent: sig1="https://platform.example/.well-known/ucp";type=jwks_uri
Signature-Input: sig1=("@method" "@authority" ...);...

// Parsed (member key matches sig1)
type = jwks_uri
jwks_uri = "https://platform.example/.well-known/ucp"
```

**Applicability:**

* **Platform → Business requests:** Profile URL from `UCP-Agent` header
* **Business → Platform webhooks:** Profile URL from `UCP-Agent` header

Both routines below verify a **single candidate** signature `(label,
sig_input)` parsed from `Signature-Input` against `expected_version` — the
negotiated `ucp.version` per
[Protocol Version](overview/index.md#protocol-version) (the Platform's
declared profile version on requests; the negotiated session or order
version on responses and webhooks). Verifiers **MUST NOT** take
`expected_version` from an unverified message body (for webhooks on shared
endpoints, see
[Security — HTTP Message Signatures](security.md#http-message-signatures)).
`skip_signature(reason)` means the
candidate does not authenticate the message: under multi-signature handling
([RFC 9421 §4.3](https://www.rfc-editor.org/rfc/rfc9421#section-4.3); see
the [Identity Resolution Algorithm](overview/index.md#identity-resolution-algorithm)),
the verifier tries the next candidate and rejects the message only when
**every** candidate skips. `authenticated(key_source_url, public_key)`
authenticates the message and identifies the verified key source.

```text
// Shared helpers used by verify_rest_request and verify_rest_response.

// Resolve algorithm from JWK per security.md#cryptographic-policy, enforce
// expected_version policy, and check explicit ;alg= equivalence if present
// (never dispatch from sig_input.alg).
resolve_and_check_alg(public_key, sig_input, expected_version):
    alg = resolve_jwk_algorithm(public_key)
    if alg == "invalid":
        return error("signature_invalid")
    if not alg or not algorithm_permitted(alg, expected_version):
        return error("algorithm_unsupported")
    if sig_input.alg and not alg_equivalent(sig_input.alg, alg):
        return error("signature_invalid")
    return ok(alg)

// Verify Content-Digest as RFC 8941 Dictionary of Structured Field Byte
// Sequences: require sha-256, verify any other supported recognized member,
// ignore unsupported members, reject malformed or mismatched input.
verify_content_digest(header_value, body_bytes):
    digests = parse_rfc8941_byte_seq_dict(header_value)
    if not digests or "sha-256" not in digests:
        return false
    if digests["sha-256"] != sha256(body_bytes):
        return false
    for alg_name, digest_bytes in digests.items():
        if alg_name != "sha-256" and is_supported_digest(alg_name):
            if digest_bytes != compute_digest(alg_name, body_bytes):
                return false
    return true

verify_rest_request(request, label, sig_input, expected_version):
    // 1. Resolve signer's key set using label (for Signature-Agent matching;
    // see overview/index.md#identity-resolution-algorithm).
    (key_source_url, key_set) = resolve_signer_key_set(request.headers, label)
    if not key_set:
        return skip_signature("key_not_found")

    // sig_capable skips keys unusable for verification: use:"enc",
    // key_ops present without "verify" (RFC 7517 §4.2–§4.3), or any
    // IANA Private-class JWK member.
    public_key = find_key_by_kid(sig_capable(key_set), sig_input.keyid)
    if not public_key:
        return skip_signature("key_not_found")

    // 2. WBA-shape signatures bind key identity to key bytes:
    // keyid MUST equal the matched JWK's RFC 7638 thumbprint.
    if sig_input.tag == "web-bot-auth":
        if sig_input.keyid != rfc7638_thumbprint(public_key):
            return skip_signature("signature_invalid")

    // 3. Resolve and check algorithm against expected_version.
    (alg, err) = resolve_and_check_alg(public_key, sig_input, expected_version)
    if err:
        return skip_signature(err)

    // 4. Enforce exact required component identifiers (whole-field
    // content-digest; signature-agent;key="<label>" for WBA label).
    required = [comp("@method"), comp("@authority"), comp("@path")]
    if request.query:                          required += [comp("@query")]
    if request.has_body:                       required += [comp("content-digest"), comp("content-type")]
    if "Idempotency-Key" in request.headers:   required += [comp("idempotency-key")]
    if "UCP-Agent" in request.headers:         required += [comp("ucp-agent")]
    if "Webhook-Id" in request.headers:        required += [comp("webhook-id")]
    if "Webhook-Timestamp" in request.headers: required += [comp("webhook-timestamp")]
    if "Signature-Agent" in request.headers:
        sig_agent = parse_rfc8941_dictionary(request.headers["Signature-Agent"])
        if sig_agent and label in sig_agent:
            required += [comp("signature-agent", key=label)]
        else:
            required += [comp("signature-agent")]
    for identifier in required:
        if identifier not in sig_input.components:  // exact name + params match
            return skip_signature("coverage_insufficient")

    // 5. Verify Content-Digest (if covered).
    if comp("content-digest") in sig_input.components:
        if not verify_content_digest(request.headers["Content-Digest"], request.body_bytes):
            return skip_signature("digest_mismatch")

    // 6. Reconstruct signature base per RFC 9421 §2.5 from the exact parsed
    // sig_input (preserving created, expires, tag, alg, and other parameters).
    signature_base = build_signature_base(request, sig_input)

    // 7. Verify signature bytes for label using JWK-resolved algorithm (RFC 9421 §3.3.7).
    signature = parse_signature(request.headers["Signature"], label)
    if not signature or not verify(signature_base, signature, public_key, alg):
        return skip_signature("signature_invalid")

    return authenticated(key_source_url, public_key)
```

### REST Response Verification

Response verification mirrors request verification with `@status` replacing
`@method` and key resolution from the counterparty's `signer_profile_url`:

```text
verify_rest_response(response, label, sig_input, expected_version, signer_profile_url):
    // 1. Resolve signer's public key from signer_profile_url.
    profile = fetch_profile(signer_profile_url)
    if not profile:
        return skip_signature("key_not_found")
    public_key = find_key_by_kid(sig_capable(profile.keys), sig_input.keyid)
    if not public_key:
        return skip_signature("key_not_found")

    // 2. Resolve and check algorithm against expected_version.
    (alg, err) = resolve_and_check_alg(public_key, sig_input, expected_version)
    if err:
        return skip_signature(err)

    // 3. Enforce exact required component identifiers (whole-field content-digest).
    required = [comp("@status")]
    if response.has_body: required += [comp("content-digest"), comp("content-type")]
    for identifier in required:
        if identifier not in sig_input.components:  // exact name + params match
            return skip_signature("coverage_insufficient")

    // 4. Verify Content-Digest (if covered).
    if comp("content-digest") in sig_input.components:
        if not verify_content_digest(response.headers["Content-Digest"], response.body_bytes):
            return skip_signature("digest_mismatch")

    // 5. Reconstruct signature base per RFC 9421 §2.5 from the exact parsed sig_input.
    signature_base = build_signature_base(response, sig_input)

    // 6. Verify signature bytes for label using JWK-resolved algorithm (RFC 9421 §3.3.7).
    signature = parse_signature(response.headers["Signature"], label)
    if not signature or not verify(signature_base, signature, public_key, alg):
        return skip_signature("signature_invalid")

    return authenticated(signer_profile_url, public_key)
```

### Replay Protection

UCP handles replay protection at the **business layer** through idempotency keys,
not at the signature layer. This provides separation of concerns:

| Layer | Responsibility |
| :---- | :------------- |
| **Signature** | Authentication (who), Integrity (what) |
| **Idempotency** | Safe retries, Replay protection |

**How it works:**

1. State-changing operations include an `idempotency-key` in the request
2. The idempotency key is part of the signed payload
3. Attackers cannot modify the key without invalidating the signature
4. Duplicate requests return cached responses (no new side effects)

**Idempotency Key Placement:**

The `Idempotency-Key` header is included in the signed components:

```http
POST /checkout-sessions HTTP/1.1
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Signature-Input: sig1=("@method" "@authority" "@path" "idempotency-key" ...);keyid="platform-2027"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:
```

**Idempotency Key Requirements:**

| Requirement | Value |
| :---------- | :---- |
| **Entropy** | Minimum 128 bits (e.g., UUID v4, 22+ char alphanumeric) |
| **Uniqueness** | Per-client, per-operation type |
| **Server storage** | Minimum 24 hours, recommended 48 hours |
| **On duplicate (matching payload)** | Return cached response, do not re-execute |
| **On duplicate (mismatched payload)** | Reject with `409 Conflict` (REST) / `-32000` (MCP); do not execute |
| **On storage failure** | Fail closed (reject request with 503) |

**Payload Matching:** Businesses **MUST** detect whether the payload of
a duplicate-key request matches the payload of the original by
comparing the SHA-256 hash of the raw body bytes. Because `Content-Digest`
includes a `sha-256` member on signed bodies
([Security — Message and Feed Digests](security.md#message-and-feed-digests)),
Businesses can persist that verified digest alongside the idempotency key
even when additional digest members are present (computing SHA-256 from
the received body bytes for unsigned requests). Platforms therefore
**MUST** generate a fresh idempotency key whenever they modify the request
payload — including retries with modified payment instruments, updated
shipping addresses, swapped line items, or any other change to the request
body.

**Scope of replay protection:** Deduplication is bounded by server
retention (minimum 24 hours), and response signatures prove content
authenticity rather than freshness or correlation to a specific request.

**Note:** For **default UCP** signatures, the RFC 9421 `created`
parameter is **OPTIONAL** and replay protection is handled at the
business layer through idempotency keys, not signature timestamps.
**WBA-shape** signatures additionally carry `created`/`expires` (and
SHOULD carry a `nonce`) for WBA verifiers; enforcing that freshness
window is application-defined (RFC 9421 §3.2.1). See
[WBA Interop](#wba-interop).
Key rotation (removing compromised keys from the profile's published key
set) provides the mechanism
for invalidating old signatures.

### When Signatures Apply

**Requests:** Platforms **SHOULD** sign all requests when using HTTP Message
Signatures. Alternative authentication mechanisms (API keys, OAuth, mTLS) may
be used instead.

**Webhooks:** Businesses **MUST** sign webhook notifications per this
specification (asymmetric HTTP Message Signatures verified against the
Business's published profile keys). Recipients cannot otherwise verify
authenticity of server-initiated push messages.

**Other responses:** Signatures are **RECOMMENDED** for:

* Payment authorization responses
* Checkout completion responses

Signatures are **OPTIONAL** for:

* Cart operations (low-value, synchronous)
* Catalog queries (read-only)
* Error responses (4xx, 5xx)

## MCP Transport

UCP specifies **streamable HTTP** for MCP transport, replacing SSE-based transports.
Since MCP requests are standard HTTP requests with JSON-RPC bodies, the same
RFC 9421 signature mechanism applies:

* The `Content-Digest` header covers the JSON-RPC message body
* The `Signature-Input` and `Signature` headers provide authentication
* The `UCP-Agent` header works identically to REST; `Idempotency-Key` is
  signed when present, but since every MCP request is a POST, whether one
  is required follows the JSON-RPC operation (state-changing), not the
  HTTP method

**Example MCP Request with Signature:**

```http
POST /mcp HTTP/1.1
Host: business.example.com
Content-Type: application/json
UCP-Agent: profile="https://platform.example/.well-known/ucp"
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Content-Digest: sha-256=:RK/0qy18MlBSVnWgjwz6lZEWjP/lF5HF9bvEF8FabDg=:
Signature-Input: sig1=("@method" "@authority" "@path" "content-digest" "content-type" "ucp-agent" "idempotency-key");keyid="platform-2027"
Signature: sig1=:6G4i8TS6oUkGrx8KnCFUpsSPwd74...:

{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"complete_checkout","arguments":{"id":"chk_123","checkout":{...}}}}
```

The JSON-RPC message is the HTTP body. `Content-Digest` binds it to the signature.
No JSON canonicalization is required.

## Error Handling

Signature verification errors use standard UCP error codes. See
[Error Handling](overview/index.md#error-handling) in the specification overview for
the complete error code registry and transport bindings.

**Signature-specific errors:**

| Code                    | HTTP | Description                                          |
| :---------------------- | :--- | :--------------------------------------------------- |
| `signature_missing`     | 401  | Required signature header/field not present          |
| `signature_invalid`     | 401  | Signature verification failed                        |
| `key_not_found`         | 401  | Key ID not found in signer's published key set       |
| `digest_mismatch`       | 400  | Body digest doesn't match `Content-Digest` header    |
| `algorithm_unsupported` | 400  | Signature algorithm not supported                    |

**Profile-related errors** (also used for capability negotiation):

| Code                    | HTTP | Description                                               |
| :---------------------- | :--- | :-------------------------------------------------------- |
| `invalid_profile_url`   | 400  | Profile URL malformed or invalid scheme                   |
| `profile_unreachable`   | 424  | Unable to fetch signer's profile                          |
| `profile_not_trusted`   | 403  | Profile URL not in registry of pre-approved platforms     |

**Note:** Replay protection is handled at the business layer through idempotency
keys, not at the signature layer. Duplicate requests return cached responses
rather than signature errors.

### REST Error Response

```http
HTTP/1.1 401 Unauthorized
Content-Type: application/json

{
  "code": "signature_invalid",
  "content": "Request signature verification failed for key kid=platform-2027"
}
```

### MCP Error Response

<!-- ucp:example schema=transports/jsonrpc def=error_response -->
```json
{
  "jsonrpc": "2.0",
  "id": 42,
  "error": {
    "code": -32000,
    "message": "Signature verification failed",
    "data": {
      "code": "signature_invalid",
      "content": "Signature verification failed for key kid=platform-2027"
    }
  }
}
```

## References

* [Security & Cryptographic Policy](security.md) — UCP transport security, algorithm minimums, and post-quantum transition policy
* [RFC 7517](https://www.rfc-editor.org/rfc/rfc7517) — JSON Web Key (JWK)
* [RFC 7518](https://www.rfc-editor.org/rfc/rfc7518) — JSON Web Algorithms (JWA), §3.4 (ECDSA), §6.2 (EC public keys)
* [RFC 7638](https://www.rfc-editor.org/rfc/rfc7638) — JSON Web Key (JWK) Thumbprint
* [RFC 8032](https://www.rfc-editor.org/rfc/rfc8032) — Edwards-Curve Digital Signature Algorithm (EdDSA)
* [RFC 8037](https://www.rfc-editor.org/rfc/rfc8037) — CFRG Elliptic Curve Diffie-Hellman (ECDH) and Signatures in JOSE
* [RFC 9421](https://www.rfc-editor.org/rfc/rfc9421) — HTTP Message Signatures
* [RFC 9530](https://www.rfc-editor.org/rfc/rfc9530) — Digest Fields (`Content-Digest`)
* [RFC 9864](https://www.rfc-editor.org/rfc/rfc9864) — Fully-Specified Algorithms for JOSE and COSE
* [RFC 9964](https://www.rfc-editor.org/rfc/rfc9964) — ML-DSA for JSON Object Signing and Encryption (JOSE) and CBOR Object Signing and Encryption (COSE)
