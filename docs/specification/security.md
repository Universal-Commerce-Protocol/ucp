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

<!-- cspell:ignore CNSA MLKEM -->

# Security & Cryptographic Policy

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**,
**SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** are
interpreted per RFC 2119 and RFC 8174. **Signer** and **Verifier** refer to the
Business or Platform creating or verifying a message.

## Overview

Per RFC 7696 (BCP 201), upstream RFCs and IANA registries define algorithm
syntax and wire encodings; this document sets UCP's transport minimums and
cryptographic policy in one place so future transitions update one
specification rather than every capability and binding.

This specification aligns UCP with browser, certificate authority, and
standards-body baselines (Commercial National Security Algorithm Suite (CNSA)
1.0 classical strength, TLS 1.3 hybrid key agreement per RFC 10024, and
ML-DSA): TLS 1.3 with `X25519MLKEM768` (**SHOULD**) protects recorded traffic
against harvest-now-decrypt-later exposure, `ES384` replaces `ES256` for HTTP
Message Signatures, and `ML-DSA-65` (**SHOULD**) stages post-quantum signing via
RFC 9421 §3.3.7 and RFC 9964.

## Transport Security

These requirements apply to every UCP network hop: REST, MCP, A2A, webhooks,
profile/schema/JWKS/feed fetches,
[Identity Linking](common/identity-linking/index.md), tokenization endpoints,
and embedded surfaces. TLS negotiates before protocol version selection, so
prior-release profiles govern signatures, not TLS.

Businesses and Platforms **MUST** use HTTPS with TLS 1.3 or later (RFC 9846,
obsoleting RFC 8446) and **MUST NOT** negotiate TLS 1.2 or earlier — stricter
than RFC 9852 §4 (BCP 195) because post-quantum key exchange will not be
specified for TLS 1.2 (RFC 9851 §2).

Businesses and Platforms **SHOULD** support and prefer post-quantum/traditional
(PQ/T) hybrid key agreement (`X25519MLKEM768`, RFC 10024) unless constrained by
a TLS stack pending upgrade, and **MAY** offer `SecP384r1MLKEM1024`.

Businesses and Platforms serving HTTPS endpoints **MUST** present certificate
chains that validate in their intended clients' trust stores, and server-side
HTTP clients (Businesses and Platforms) **SHOULD** keep TLS stacks and trust
stores current unless restricted to a private-trust environment.

## Cryptographic Policy

| Use-Site | Actor | Baseline / Default | Additional / Notes |
| :------- | :---- | :----------------- | :----------------- |
| HTTP Message Signatures (verify) | Verifiers | **MUST** implement `ES384`; **SHOULD** implement `ML-DSA-65` (unless constrained by library rollout) | **MAY** implement `ML-DSA-44`, `Ed25519`, `ES512`, `ML-DSA-87`, or other asymmetric JSON Object Signing and Encryption (JOSE) algorithms; **MUST NOT** accept `ES256` in this release (`algorithm_unsupported`; prior releases still permit it) |
| HTTP Message Signatures (sign) | Signers | **SHOULD** default to `ES384` (unless a counterparty requires another permitted algorithm such as `ML-DSA-65`, `ML-DSA-44`, or `Ed25519` for Web Bot Auth) | **MUST NOT** emit `ES256` in this release (prior releases still permit it); **MAY** dual-sign per RFC 9421 §4.3 |
| HTTP `Content-Digest` | Signers & Verifiers | **MUST** support `sha-256`; Signers **MUST** include `sha-256` on signed bodies | `sha-512` **MAY** accompany `sha-256` (RFC 9530) |
| Feed file `digest` | Businesses & Platforms | Businesses **MUST** include `sha-256`; Platforms **MUST** support `sha-256` | `sha-512` **MAY** accompany `sha-256` (RFC 9530 dictionary; unverifiable if no member is supported) |

### HTTP Message Signatures

- **Binding:** RFC 9421 §3.3.7 over asymmetric IANA JOSE algorithms
    ([Message Signatures](signatures.md)).
- **Governing version:** Algorithm requirements apply per the negotiated
    `ucp.version` ([Protocol Version](overview/index.md#protocol-version)) —
    the Platform's declared profile version on requests, and the negotiated
    session or order version on responses and webhooks.
- **Forbidden classes:** Verifiers **MUST NOT** accept `none`, IANA JOSE
    `Prohibited` algorithms, or symmetric algorithms (`oct`, `HS*`) for
    `keys[]` signatures (`algorithm_unsupported`).
- **Algorithm resolution:** Verifiers **MUST** read `alg` from the matched JSON
    Web Key (JWK) (RFC 9864, RFC 9964) and confirm consistency with `kty` and
    its parameters (`signature_invalid` on mismatch).
- **Legacy omitted `alg`:** If a key omits `alg`, Verifiers **MUST** infer it
    only for `EC`/`P-384` (`ES384`), `OKP`/`Ed25519` (`Ed25519`), and — on
    prior protocol releases — `EC`/`P-256` (`ES256`). Legacy `alg: "EdDSA"` on
    `OKP`/`Ed25519` is accepted as `Ed25519`. A UCP profile carrying a
    structurally malformed `EC`, `OKP`, or Algorithm Key Pair (AKP, RFC 9964)
    key — including an `AKP` key omitting `alg` — fails profile schema
    validation (`profile_malformed`). For any other key type (or non-profile
    key sets), Verifiers **MUST** skip a key omitting `alg`
    (`algorithm_unsupported`).

> **Note:** `ES384` is UCP's mandatory non-quantum algorithm (aligning with
> CNSA 1.0 P-384 strength), while `Ed25519` remains optional for Web Bot Auth
> interoperability.

### Message and Feed Digests

On signed HTTP bodies, `sha-256` in `Content-Digest` (RFC 9530) preserves
raw-body SHA-256 replay matching
([Replay Protection](signatures.md#replay-protection)); Verifiers **MUST**
verify `sha-256` and every other supported recognized member present
(`digest_mismatch` on absence or mismatch). A feed `digest` with no supported
algorithm is treated as unverifiable per
[Feed — Partial Fetch](common/feed/index.md#partial-fetch).

### OAuth 2.0 and Identity Linking {: #oauth-and-identity-linking }

Businesses and Platforms implementing
[Identity Linking](common/identity-linking/index.md) **MUST** follow RFC 9700
(BCP 240) and [Transport Security](#transport-security), and **MUST NOT**
accept JWTs whose `alg` is `none` or symmetric when verifying against
`jwks_uri`. *(Non-normative: prefer compact or opaque Bearer tokens to avoid
HTTP header bloat with PQ signatures.)*

### Sibling-Protocol Boundaries

- **AP2:** AP2 governs mandate algorithms and formats
    ([AP2 Mandates](payment/extensions/ap2-mandates.md)); UCP's HTTP policy
    does not override AP2. An AP2-only key (such as a P-256 key) may coexist
    in `keys[]`; HTTP Verifiers skip it under open-vocabulary tolerance.
- **Payment Handlers:** Payment handlers govern credential encryption and
    tokenization formats ([Payment Handler Guide](payment/guide.md)).

## Post-Quantum Transition

UCP's
[Identity Resolution Algorithm](overview/index.md#identity-resolution-algorithm)
authenticates a message when *any one* signature verifies. Co-publishing
classical and PQ keys in `keys[]` or dual-signing (`ML-DSA-65` + `ES384` per
RFC 9421 §4.3) provides **migration interoperability, not hybrid security**;
post-quantum assurance takes effect only when the Verifier no longer trusts a
classical key for that principal (accounting for profile caching), or requires
a PQ signature.

### Prior-Version Compatibility

- Businesses supporting prior protocol versions publish those versions' keys
    (such as `ES256`) on their `supported_versions` leaf profiles
    ([Protocol Version](overview/index.md#protocol-version)). Where
    prior-version order webhooks resolve keys from `/.well-known/ucp`, a
    Business **MAY** retain a prior-version key there strictly for those
    verifiers (retaining exposure to that weaker algorithm until those versions
    are retired).
- Platforms supporting multiple protocol versions advertise a version-specific
    profile URL in `UCP-Agent`.
- Prior-version profile validators that require `alg: "EdDSA"` on `Ed25519`
    keys reject RFC 9864 `alg: "Ed25519"`; Businesses and Platforms publishing
    any `Ed25519` key in a profile read by prior-version validators **SHOULD**
    omit `alg` or keep `"EdDSA"` until all target validators accept
    `alg: "Ed25519"`.

## Security Controls Index

| Domain | Scope | Specification |
| :----- | :---- | :------------ |
| HTTP Message Signatures | RFC 9421 mechanics, JWK format, key rotation, replay | [Message Signatures](signatures.md) |
| Profile Fetching & SSRF | HTTPS, no redirects, special-use IP blocking, caching, response caps | [Overview — Fetching](overview/index.md#fetching) |
| OAuth 2.0 & Identity Linking | Authorization flow, PKCE, token handling, scopes | [Identity Linking](common/identity-linking/index.md) |
| Embedded Surfaces | Origin validation, `postMessage` channel binding, iframe/WebView sandboxing | [Embedded Protocol](embedded-protocol.md) |
| Payment Authentication | 3DS challenge and device data collection trust boundaries | [Payment Authentication](payment/extensions/authentication.md) |
| Payment Tokenization | Single-use tokens, TTL, session scoping, PCI-DSS scope reduction | [Tokenization Guide](payment/tokenization.md) |
| Durable Authorization | Checkout commitments, JCS canonicalization, verifiable digital credentials | [AP2 Mandates](payment/extensions/ap2-mandates.md) |

## References

**Normative:**

- [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) — Key words for use in RFCs
- [RFC 7517](https://www.rfc-editor.org/rfc/rfc7517) — JSON Web Key (JWK)
- [RFC 7696](https://www.rfc-editor.org/rfc/rfc7696) — Guidelines for Cryptographic Algorithm Agility (BCP 201)
- [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) — Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words
- [RFC 9421](https://www.rfc-editor.org/rfc/rfc9421) — HTTP Message Signatures
- [RFC 9530](https://www.rfc-editor.org/rfc/rfc9530) — Digest Fields
- [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700) — Best Current Practice for OAuth 2.0 Security (BCP 240)
- [RFC 9846](https://www.rfc-editor.org/rfc/rfc9846) — The Transport Layer Security (TLS) Protocol Version 1.3
- [RFC 9852](https://www.rfc-editor.org/rfc/rfc9852) — New Protocols Using TLS Must Require TLS 1.3 (BCP 195)
- [RFC 9864](https://www.rfc-editor.org/rfc/rfc9864) — Fully-Specified Algorithms for JOSE and COSE
- [RFC 9964](https://www.rfc-editor.org/rfc/rfc9964) — ML-DSA for JSON Object Signing and Encryption (JOSE) and CBOR Object Signing and Encryption (COSE)
- [RFC 10024](https://www.rfc-editor.org/rfc/rfc10024) — Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3

**Informative:**

- [RFC 9851](https://www.rfc-editor.org/rfc/rfc9851) — Deprecating TLS 1.2 Feature Additions (feature freeze)
- [NIST IR 8547](https://csrc.nist.gov/pubs/ir/8547/final) — Transition to Post-Quantum Cryptography Standards
