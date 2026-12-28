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

# Security & Cryptographic Policy

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**,
**SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** are
interpreted per RFC 2119 and RFC 8174. **Signer** and **Verifier** refer to the
Business or Platform creating or verifying a message.

## Overview

Per RFC 7696 (BCP 201), upstream RFCs and IANA registries define cryptographic
syntax, encodings, and key-agreement mechanisms; this document sets UCP's
transport floor and signature/digest baseline in one place so transitions
update one specification rather than every capability and binding. Open
algorithm agility accommodates post-quantum evolution — including TLS 1.3
hybrid key agreement (RFC 10024) and post-quantum JSON Object Signing and
Encryption (JOSE) signatures such as ML-DSA (RFC 9964) — without baking
fast-moving parameters into UCP normative text.

## Transport Security

These requirements apply to every UCP network hop: REST, MCP, A2A, webhooks,
profile/schema/JWKS/feed fetches,
[Identity Linking](common/identity-linking/index.md), tokenization endpoints,
and embedded surfaces. TLS negotiates before protocol version selection.

Businesses and Platforms **MUST** use HTTPS with **TLS 1.3 or later**
(RFC 9846, obsoleting RFC 8446) and **MUST NOT** negotiate TLS 1.2 or earlier
— stricter than RFC 9852 §4 (BCP 195) because post-quantum key exchange will
not be specified for TLS 1.2 (RFC 9851 §2). Key-agreement group selection —
including hybrid post-quantum groups per RFC 10024 — is deferred to IETF TLS
guidance and deployment stacks.

Businesses and Platforms serving HTTPS endpoints **MUST** present certificate
chains that validate in their intended clients' trust stores, and server-side
HTTP clients (Businesses and Platforms) **SHOULD** keep TLS stacks and trust
stores current unless restricted to a private-trust environment.

## Cryptographic Policy

| Use-Site | Actor | Baseline / Default | Additional / Notes |
| :------- | :---- | :----------------- | :----------------- |
| HTTP Message Signatures (verify) | Verifiers | **MUST** implement `ES384` | **MAY** implement other asymmetric JOSE algorithms in the IANA registry; **MUST NOT** accept `ES256` in this release (`algorithm_unsupported`) |
| HTTP Message Signatures (sign) | Signers | **SHOULD** default to `ES384` (unless a counterparty requires another permitted asymmetric algorithm) | **MUST NOT** emit `ES256` in this release; **MAY** include multiple signatures per RFC 9421 §4.3 |
| HTTP `Content-Digest` | Signers & Verifiers | **MUST** support `sha-256`; Signers **MUST** include `sha-256` on signed bodies | Signers **MAY** include additional RFC 9530 digest algorithms alongside `sha-256` |
| Feed file `digest` | Businesses & Platforms | Businesses **MUST** include `sha-256`; Platforms **MUST** support `sha-256` | Businesses **MAY** include additional RFC 9530 digest algorithms alongside `sha-256` (unverifiable if no member is supported) |

### HTTP Message Signatures

- **Binding:** RFC 9421 §3.3.7 over asymmetric IANA JOSE algorithms
    ([Message Signatures](signatures.md)).
- **Governing version:** Algorithm requirements apply per the negotiated
    `ucp.version` ([Protocol Version](overview/index.md#protocol-version)) —
    the Platform's declared profile version on requests, and the Verifier's
    recorded session or order version on responses and webhooks. Verifiers
    **MUST NOT** derive the governing version from an unverified message
    body. Where a webhook endpoint cannot determine an order's version
    before parsing the body, Verifiers **MUST** verify using only algorithms
    permitted across their accepted versions and confirm after order lookup
    that a verified signature's algorithm is permitted by that order's
    recorded version, rejecting the delivery otherwise.
- **Forbidden classes:** UCP HTTP Message Signatures are strictly asymmetric;
    Verifiers **MUST NOT** accept `none`, IANA JOSE `Prohibited` algorithms, or
    symmetric/MAC algorithms (including `oct`, `HS*`, and RFC 9421
    `hmac-sha256`) (`algorithm_unsupported`).
- **Algorithm resolution:** Verifiers **MUST** read `alg` from the matched
    JSON Web Key (JWK) (RFC 7517, RFC 9864) and confirm consistency with
    `kty` and its parameters (`signature_invalid` on mismatch), accepting
    legacy `alg: "EdDSA"` on `OKP`/`Ed25519` as `Ed25519`. A UCP profile
    carrying a structurally malformed `EC`, `OKP`, or Algorithm Key Pair
    (AKP, RFC 9964) key — including an `AKP` key omitting `alg` — fails
    profile schema validation (`profile_malformed`). After profile
    validation, if `alg` is absent, Verifiers **MUST** infer `ES384` for
    `EC`/`P-384` and `Ed25519` for `OKP`/`Ed25519` only, and **MUST** skip
    any other key omitting `alg` (`algorithm_unsupported`).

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
accept JSON Web Tokens (JWTs) whose `alg` is `none` or symmetric when verifying
against `jwks_uri`.

### Sibling-Protocol Boundaries

- **AP2:** AP2 governs mandate algorithms and formats
    ([AP2 Mandates](payment/extensions/ap2-mandates.md)); UCP's HTTP policy
    does not override AP2, and HTTP Verifiers skip non-HTTP keys in `keys[]`
    under open-vocabulary tolerance.
- **Payment Handlers:** Payment handlers govern credential encryption and
    tokenization formats ([Payment Handler Guide](payment/guide.md)).

## Post-Quantum Transition

UCP's
[Identity Resolution Algorithm](overview/index.md#identity-resolution-algorithm)
authenticates a message when *any one* signature verifies (OR-semantics).
Co-publishing weaker and stronger keys in `keys[]`, dual-signing per RFC 9421
§4.3, or continuing to accept prior protocol releases via `supported_versions`
(or keeping prior-version profiles reachable or cached) provides **migration
interoperability, not stronger security** — effective strength on both requests
and webhooks remains bounded by the weakest release and key a Verifier still
trusts (accounting for profile caching) until those releases and keys are
retired, or Verifier policy requires a stronger algorithm.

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

**Informative:**

- [RFC 9851](https://www.rfc-editor.org/rfc/rfc9851) — Deprecating TLS 1.2 Feature Additions (feature freeze)
- [RFC 9964](https://www.rfc-editor.org/rfc/rfc9964) — ML-DSA for JSON Object Signing and Encryption (JOSE) and CBOR Object Signing and Encryption (COSE)
- [RFC 10024](https://www.rfc-editor.org/rfc/rfc10024) — Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3
- [NIST IR 8547](https://csrc.nist.gov/pubs/ir/8547/final) — Transition to Post-Quantum Cryptography Standards
