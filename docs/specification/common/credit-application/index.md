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

# Credit Application Capability

## Overview

Many Businesses that sell to other businesses let a buyer pay on terms, for
example 30 days after the invoice. Before a Business gives terms, the buying
organization completes a trade credit application, which some Businesses call
a new customer form. The Business checks the organization, asks its other
suppliers how it pays, and decides.

Today a person types that application into a different form for each
supplier. The Credit Application capability lets a Platform send the same
structured data to each Business:

- The Platform sends the organization, its representatives and its trade
    references as data.
- The Business declares what more it needs, including fields of its own.
- The Business names each step that a person must do on the Business's own
    surface, such as a signature, and reports the state of each one.
- The Business reviews the application in its own time and reports its
    decision as data.

The capability is named:

```text
dev.ucp.common.credit_application
```

It is a root capability of the Common service. It does not need a Cart or a
Checkout: an organization can apply before it orders.

## Discovery

Businesses advertise the capability in their profile:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.credit_application": [
        {
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/common/credit-application",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/common/credit_application.json"
        }
      ]
    }
  }
}
```

## Lifecycle

`status` names the state of the application. It is an open vocabulary with
these well-known values:

| Status | Meaning |
| :--- | :--- |
| `incomplete` | The Business needs more data that the Platform can send. `messages` name each gap. |
| `requires_escalation` | Only steps that a person must do remain. See [Steps](#steps). |
| `ready_for_complete` | The application has what the Business needs. It waits for the Complete operation. |
| `in_review` | The Buyer completed the application, and the Business reviews it. |
| `approved` | The Business granted terms. See [Decision](#decision). |
| `declined` | The Business did not grant terms. See [Decision](#decision). |
| `canceled` | The Buyer withdrew the application, or it expired. |

A Platform that receives a `status` it does not recognize **MUST** treat the
terms as not granted and **MUST NOT** send an Update or a Complete. It
**MAY** hand the Buyer to `continue_url`.

Transitions are driven by the Platform's requests, by a person on the
Business's surface, by the Business's review, or by the clock:

| From | Trigger | To |
| :--- | :--- | :--- |
| (none) | Platform creates the application | `incomplete` · `requires_escalation` · `ready_for_complete` |
| `incomplete` · `requires_escalation` · `ready_for_complete` | Platform updates the application | `incomplete` · `requires_escalation` · `ready_for_complete` |
| `requires_escalation` | A person finishes the last pending step | `ready_for_complete` |
| `ready_for_complete` | The Business needs something more, for example a completed step is no longer valid | `incomplete` · `requires_escalation` |
| `ready_for_complete` | Platform completes the application | `in_review` · `approved` · `declined` |
| `in_review` | The Business needs something more | `incomplete` · `requires_escalation` |
| `in_review` | The Business decides | `approved` · `declined` |
| `incomplete` · `requires_escalation` · `ready_for_complete` · `in_review` | Platform cancels the application | `canceled` |
| `incomplete` · `requires_escalation` · `ready_for_complete` | `expires_at` passes | `canceled` |

`approved`, `declined` and `canceled` are final. A Business that changes a
decision later does so in a new application.

A Business that decides at once, for example with an automated credit model,
answers the Complete operation with `approved` or `declined`. `in_review` is
for a Business that needs time.

## Application Data

The Platform sends what it holds about the applicant. Update is a full
replacement, as for Cart and Checkout: the Platform sends every
Platform-provided member again. The Platform **MUST** keep each
`representatives[].id` and each `trade_references[].id` the same across
Updates, because the Business refers to a person or a reference by it.

### Organization

`organization` is the business that applies. Only `legal_name` is required by
the schema. A Business states what else it needs through
[Request Constraints](#required-data).

{{ schema_fields('types/organization', 'common/credit-application') }}

#### Identifier

{{ extension_schema_fields('types/organization.json#/$defs/identifier', 'common/credit-application') }}

`identifiers[].scheme` is an open vocabulary. The Platform asserts each value
for the Buyer. The Business decides how it verifies an identifier, and
**MUST NOT** treat a value as verified because a Platform sent it.

Some identifiers are sensitive, and a Business can prefer that they do not
pass through a Platform. Such a Business **MUST NOT** require the identifier
through Request Constraints. It collects the value in a
[step](#steps) of type `identifier`.

### Representatives

`representatives` are the people who act for the organization. `roles` says
what each one does. The Platform assigns each `id`, and the Business refers
to a person by it, for example to say who must sign.

{{ schema_fields('types/representative', 'common/credit-application') }}

### Trade References

`trade_references` are suppliers that already sell to the organization on
terms. The Business asks them how the organization pays.

{{ schema_fields('types/trade_reference', 'common/credit-application') }}

In a response, `status` tells the Platform where the Business is with each
reference. The Business **MUST NOT** disclose what a supplier answered.

### Requested Terms

`requested` is what the organization asks for. The Business is free to grant
something different.

{{ extension_schema_fields('credit_application.json#/$defs/requested', 'common/credit-application') }}

## What the Business Declares

### Required Data

The schema requires little, because Businesses differ. A Business states the
members that it needs with
[`ucp.request_constraints`](../../overview/index.md#request-constraints). A
Platform can then check its next Update before it sends it.

Request Constraints apply to the next request, whatever its operation, and a
Complete request carries no application data. So a Business **MUST** emit
constraints on application data only while the status is `incomplete` or
`requires_escalation`, when the next request with a body is an Update. A
response with the status `ready_for_complete` **MUST NOT** carry a constraint
that a Complete request cannot satisfy. If the Platform sends an Update from
`ready_for_complete`, the Business checks it and reports each gap in
`messages`.

Request Constraints are the one way to say that a member is required. A
Business names a field of its own under `fields`, and it requires a consent
with a `const` of `true` on that purpose's `granted`. `field_definitions` and
`consent` carry no flag of their own for this.

Request Constraints cannot express every rule, for example a minimum number
of trade references. For each gap that remains after a request, the Business
**MUST** include an `error` message with code `field_required`, severity
`recoverable` and a `path` to the member, and it answers `incomplete`.

### Business-Defined Fields

A Business can need data that UCP does not define, such as a resale
certificate number or the name of its sales representative. It lists these in
`field_definitions`, and the Platform answers in `fields` by `key`.

{{ extension_schema_fields('credit_application.json#/$defs/field_definition', 'common/credit-application') }}

The answer types are a closed set: string, integer and boolean. A Business
**MUST** collect anything else, such as a file, in a [step](#steps).

A Platform **SHOULD** ask the Buyer for a Business-defined field unless it
holds the answer. It **MUST NOT** invent an answer.

### Consent

A Business needs the organization's permission for parts of its review.
`consent` is keyed by a reverse-domain purpose. UCP defines two purposes:

| Purpose | The organization permits the Business to |
| :--- | :--- |
| `dev.ucp.consent.credit_inquiry` | Obtain a report on the organization from a credit bureau or a data provider. |
| `dev.ucp.consent.trade_reference_inquiry` | Contact the trade references and ask how the organization pays. |

{{ extension_schema_fields('credit_application.json#/$defs/consent_purpose', 'common/credit-application') }}

In a response, the Business lists each purpose that it asks for, with a
`description` that the Platform can show. The Platform **MUST NOT** send
`granted: true` for a purpose unless the Buyer agreed to that purpose. The
Business **MUST NOT** act on a purpose that the organization did not grant.

## Steps

Some parts of an application need a person, and some must not pass through a
Platform: a signature, a personal guarantee, the connection of a bank
account, a payment method, an uploaded document. The Business keeps these on
its own surface and lists each one in `steps`.

{{ extension_schema_fields('credit_application.json#/$defs/step', 'common/credit-application') }}

The Business **MUST** list every step of the application, with its state, in
every response. A Platform can thus show the Buyer what is done and what is
left.

While a step is `pending`, the Business **MUST** give its `url`. The URL
**MUST** be an absolute `https` URL with no userinfo, and a Platform **MUST
NOT** hand a person a URL that breaks this rule. The Platform hands the URL
to the person who does the step. It **MUST NOT** load the URL for the person
or act on the page.

When the Business needs a specific person, it sets `representative_id`. For
example, a Business that requires a personal guarantee from each owner lists
one `personal_guarantee` step for each representative with the role `owner`.
The Platform routes each URL to that person.

A step URL is not proof of identity. The Platform asserted each
representative's name and contact data, and a link can reach the wrong
person. The Business **MUST** verify on its own surface the person who does a
step before it accepts a signature or a guarantee.

A completed step covers the data that the person saw. When an Update changes
data that a completed step covers, such as the legal name under a signed
guarantee, the Business **MUST** return that step to `pending`.

For each pending step, the Business **MUST** include an `error` message with
severity `requires_buyer_input` and a `path` to the step. When no
`recoverable` error remains and a step is pending, the status is
`requires_escalation`.

A person can refuse a step, for example a guarantee. The step is then
`declined`. The Business decides whether the application can continue without
it.

`continue_url` is the whole application on the Business's surface. It follows
the same rules as a step `url`: an absolute `https` URL with no userinfo,
which the Platform hands to a person and does not load. A Business that
cannot list its steps one by one gives `continue_url` and one step that
covers the rest.

## Signals and Attestations

`signals` carries Platform observations and third-party attestations, as it
does for Checkout (see [Signals](../../overview/index.md#signals)). A credit
network or a data provider can sign a statement about how an organization
pays its suppliers. The Platform passes that statement as a signal under the
provider's reverse-domain name. The provider defines its content.

A Business **MUST** verify an attestation with the provider's published keys
before it relies on it, and **MUST NOT** rely on a value that the Platform
itself asserts about creditworthiness.

## Review

A Business that routes an application to a person answers the Complete
operation with `in_review`. It **SHOULD** set a `message` that tells the Buyer
what to expect, and it **SHOULD** set `decision_expected_at` to the time by
which it expects to decide. That time is an estimate. The Business can decide
later, and the application stays `in_review` until it does.

`expires_at` is a different time: the Business keeps the application until
then. For an application in review, the Business **MUST** set `expires_at`
later than `decision_expected_at`, and it **MUST** keep an application with a
decision readable until `expires_at`, so that a Platform can still read a
decision that comes late.

A Platform **MAY** read the application again with the Get operation, with
bounded backoff, to learn the outcome. It **SHOULD** read less often after
`decision_expected_at`. It **MUST** stop repeated requests when the status is
final or at `expires_at`. A Business **MUST NOT** require the Platform to stay
in session, and it **SHOULD** also tell the organization about its decision
through its own channel, such as email.

During its review, a Business can find that it needs more. It then returns
the application to `incomplete` or `requires_escalation`, and the Platform
continues as before.

## Decision

`decision` is present when the status is `approved` or `declined`. An
approval **MUST** state the terms: `net_days`, `terms_description`, or both.

{{ extension_schema_fields('credit_application.json#/$defs/decision', 'common/credit-application') }}

`account` says whether the organization now has an account that it can buy
on. For many Businesses the application also opens the customer account, so a
decision has three outcomes, and a Platform needs to tell them apart:

| `status` | `account` | Outcome |
| :--- | :--- | :--- |
| `approved` | `open` | The account is open, and the organization can pay on the granted terms. |
| `declined` | `open` | The account is open with no terms. The organization can order and pays as `fallbacks` says. |
| `declined` | `not_open` | The Business did not open an account. |

A Business **SHOULD** set `account`. With the status `approved`, it **MUST
NOT** set `not_open`. With `not_open`, it gives no `fallbacks`.

`credit_limit` is optional. Many Businesses do not tell a buyer its limit, and
this capability does not ask them to.

A Business that approves less than the organization asked for answers
`approved` and gives `reasons`.

A Business that declines **SHOULD** give `fallbacks`, so that the Platform can
tell the Buyer how it can still order, for example with prepayment.

The decision describes the account. It is not a commitment for one order. The
Business offers the granted terms where it offers payment terms, for example
in the [Payment Terms](../../payment/extensions/terms.md) of a Checkout, and
it is free to hold an order for its own credit reasons.

## After the Decision

The reason to automate an application is that the buyer can order as soon as
the Business approves. The decision is thus not the end for the Buyer. What
happens next depends on whether the application is bound to an account (see
[Identity and Access](#identity-and-access)).

**The application is bound to an account.** The Platform linked the Buyer's
identity before it created the application, and the Create request carried
the token. A Buyer with no earlier relationship can do this, because the
Business is the authorization server and can let a new user sign up in that
flow. When the Business approves, it **MUST** apply the decision to that
account from then on:

1. The Platform links the Buyer's identity through Identity Linking.
2. The Platform creates the application with the token, and completes it.
3. The Business decides.
4. The next request with that token, in any capability, reflects the
    decision: the Catalog shows the account's prices, and a Checkout can
    offer the granted terms. The Business is still free to hold one order for
    its own credit reasons.

A Business that reports the state of an account in other capabilities, for
example that an account's terms are pending, **MUST** keep that report
consistent with the application: pending while the application is open or in
review, and not pending after an approval.

An extension can name a different account for two rules of this section: the
rule that applies an approval to the account, and the rule that keeps the
report of the account consistent.

A Platform **SHOULD** link the Buyer's identity before it creates an
application, when the Business supports Identity Linking. The approval then
takes effect with no further step.

**The application is not bound to an account.** The decision still stands,
but the Platform holds no token that the Business can apply it to. The Buyer
gets access through the Business's own onboarding, for example an invitation
by email, and links its identity after that. This capability does not define
how the Business connects that login to the organization that applied.

## Identity and Access

An organization can apply to a Business that it never bought from, so the
Create operation does not need a user identity token.

An application holds personal and financial data, so this capability is
stricter than the base protocol about who calls. A Business **MUST**
authenticate the Platform on every operation of this capability (see
[Identity & Authentication](../../overview/index.md#identity-authentication)).
It **MUST** bind each application to the authenticated Platform that created
it, and **MUST** reject a read or a write from another Platform. A
`UCP-Agent` header that the Business did not verify is not an identity.

An application `id` is not a secret. A Business **MUST NOT** treat knowledge
of the `id` as authorization.

When the Create request carries a user identity token from
[Identity Linking](../identity-linking/index.md), the Business binds the
application to that account also. Every later operation on that application
**MUST** carry a token for the same account.

### Scopes

The capability defines the following well-known scope for user-authenticated
access:

| Scope | Description |
| :--- | :--- |
| `dev.ucp.common.credit_application:manage` | All credit application operations on behalf of the authenticated user: create, read, update, complete, cancel. |

A Business that accepts applications from signed-in users only declares the
scope. A Business that also accepts an application from an organization with
no account does not declare it, and it still requires a token on each
operation of an application that it bound to an account.

Scope declaration, derivation, and rules for extending this set with custom
scopes are defined in
[Identity Linking — Scopes](../identity-linking/index.md#scopes).

## Privacy

An application holds data about an organization and about people.

- The Platform **MUST** send only data that the Buyer agreed to share with
    this Business.
- `trade_references` name people at other companies. The Business **MUST** use
    their contact data only to ask about this applicant.
- The Business **MUST NOT** return to the Platform what a trade reference, a
    credit bureau or a data provider reported.
- A Platform **MUST NOT** use `decision` from one Business in an application
    to another Business, unless the Buyer asks it to.

## Operations

| Operation | Description |
| :--- | :--- |
| **Create Credit Application** | Starts an application for a buying organization. |
| **Get Credit Application** | Retrieves the current state of an application, including the decision. |
| **Update Credit Application** | Replaces the Platform-provided data of an application. |
| **Complete Credit Application** | Submits the application to the Business for its decision. |
| **Cancel Credit Application** | Withdraws the application. |

### Create Credit Application

{{ method_fields('create_credit_application', 'common/rest.openapi.json', 'common/credit-application') }}

### Get Credit Application

{{ method_fields('get_credit_application', 'common/rest.openapi.json', 'common/credit-application') }}

### Update Credit Application

Update is a full replacement of the Platform-provided members. A Business
**MUST** reject an update once the status is `in_review` or a final state.

{{ method_fields('update_credit_application', 'common/rest.openapi.json', 'common/credit-application') }}

### Complete Credit Application

The Platform calls Complete when the status is `ready_for_complete` and the
Buyer agreed to submit. The request body is an empty object, or carries
`signals` only.

Complete and Cancel change the state of the application for good, so both
transports require an idempotency key for them. A Business **MUST** answer a
repeated request that has the same key with the same result, and it **MUST
NOT** start a second review or a second credit inquiry.

{{ method_fields('complete_credit_application', 'common/rest.openapi.json', 'common/credit-application') }}

### Cancel Credit Application

{{ method_fields('cancel_credit_application', 'common/rest.openapi.json', 'common/credit-application') }}

### Transport Bindings

| Operation | REST | MCP tool |
| :--- | :--- | :--- |
| Create | `POST /credit-applications` | `create_credit_application` |
| Get | `GET /credit-applications/{id}` | `get_credit_application` |
| Update | `PUT /credit-applications/{id}` | `update_credit_application` |
| Complete | `POST /credit-applications/{id}/complete` | `complete_credit_application` |
| Cancel | `POST /credit-applications/{id}/cancel` | `cancel_credit_application` |

## Credit Application Schema

{{ schema_fields('credit_application_resp', 'common/credit-application') }}

## Examples

### Create with what the Platform holds

The Platform creates an application for a restaurant. It holds the
restaurant's identity and its accounts payable contact:

<!-- ucp:example schema=common/credit_application op=create direction=request -->
```json
{
  "organization": {
    "legal_name": "Example Restaurant Group LLC",
    "trade_name": "Example Restaurant Group",
    "identifiers": [
      { "scheme": "duns", "value": "081234567" }
    ],
    "billing_address": {
      "street_address": "410 Front St",
      "address_locality": "Portland",
      "address_region": "OR",
      "postal_code": "97204",
      "address_country": "US"
    },
    "year_established": 2014,
    "website": "https://examplerestaurantgroup.example.com"
  },
  "representatives": [
    {
      "id": "rep_1",
      "name": "Dana Whitfield",
      "title": "Owner",
      "roles": ["primary", "owner"],
      "email": "dana@examplerestaurantgroup.example.com"
    },
    {
      "id": "rep_2",
      "name": "Luis Ortega",
      "title": "Bookkeeper",
      "roles": ["accounts_payable"],
      "email": "ap@examplerestaurantgroup.example.com"
    }
  ],
  "requested": {
    "net_days": 30
  }
}
```

### The Business needs more data

The Business needs a shipping address, two trade references, two consents and
one field of its own. It says so in three ways: Request Constraints for the
next Update, `field_definitions` to describe its own field, and one message
for each gap:

<!-- ucp:example schema=common/credit_application op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.credit_application": [{ "version": "{{ ucp_version }}" }]
    },
    "request_constraints": {
      "required": ["trade_references", "consent", "fields"],
      "properties": {
        "organization": {
          "required": ["billing_address", "shipping_address"]
        },
        "fields": {
          "required": ["resale_certificate_number"]
        },
        "consent": {
          "required": [
            "dev.ucp.consent.credit_inquiry",
            "dev.ucp.consent.trade_reference_inquiry"
          ],
          "properties": {
            "dev.ucp.consent.credit_inquiry": {
              "properties": { "granted": { "const": true } }
            },
            "dev.ucp.consent.trade_reference_inquiry": {
              "properties": { "granted": { "const": true } }
            }
          }
        }
      }
    }
  },
  "id": "ca_7f3a",
  "status": "incomplete",
  "organization": {
    "legal_name": "Example Restaurant Group LLC",
    "trade_name": "Example Restaurant Group",
    "identifiers": [
      { "scheme": "duns", "value": "081234567" }
    ],
    "billing_address": {
      "street_address": "410 Front St",
      "address_locality": "Portland",
      "address_region": "OR",
      "postal_code": "97204",
      "address_country": "US"
    },
    "year_established": 2014,
    "website": "https://examplerestaurantgroup.example.com"
  },
  "representatives": [
    {
      "id": "rep_1",
      "name": "Dana Whitfield",
      "title": "Owner",
      "roles": ["primary", "owner"],
      "email": "dana@examplerestaurantgroup.example.com"
    },
    {
      "id": "rep_2",
      "name": "Luis Ortega",
      "title": "Bookkeeper",
      "roles": ["accounts_payable"],
      "email": "ap@examplerestaurantgroup.example.com"
    }
  ],
  "requested": {
    "net_days": 30
  },
  "field_definitions": [
    {
      "key": "resale_certificate_number",
      "title": "Resale certificate number",
      "description": "We need it to sell to you without sales tax.",
      "type": "string"
    }
  ],
  "consent": {
    "dev.ucp.consent.credit_inquiry": {
      "granted": false,
      "description": "We obtain a business credit report on your company."
    },
    "dev.ucp.consent.trade_reference_inquiry": {
      "granted": false,
      "description": "We contact the suppliers that you list and ask how you pay."
    }
  },
  "steps": [
    {
      "id": "step_terms",
      "type": "terms_signature",
      "title": "Sign the credit terms",
      "status": "pending",
      "url": "https://business.example.com/credit/ca_7f3a/terms"
    }
  ],
  "messages": [
    {
      "type": "error",
      "code": "field_required",
      "severity": "recoverable",
      "path": "$.organization.shipping_address",
      "content": "Add the address that we deliver to."
    },
    {
      "type": "error",
      "code": "field_required",
      "severity": "recoverable",
      "path": "$.trade_references",
      "content": "Add two suppliers that sell to you on terms."
    },
    {
      "type": "error",
      "code": "field_required",
      "severity": "recoverable",
      "path": "$.consent",
      "content": "We need both consents to review the application."
    },
    {
      "type": "error",
      "code": "field_required",
      "severity": "recoverable",
      "path": "$.fields.resale_certificate_number",
      "content": "Add your resale certificate number."
    },
    {
      "type": "error",
      "code": "step_required",
      "severity": "requires_buyer_input",
      "path": "$.steps[0]",
      "content": "An owner or officer must sign the credit terms."
    }
  ],
  "links": [
    {
      "type": "terms_of_service",
      "url": "https://business.example.com/credit-terms",
      "title": "Credit terms"
    }
  ],
  "continue_url": "https://business.example.com/credit/ca_7f3a",
  "expires_at": "2027-01-15T00:00:00Z"
}
```

### Update with the missing data

The Platform asks the Buyer for what it does not hold, then sends the whole
application again:

<!-- ucp:example schema=common/credit_application op=update direction=request -->
```json
{
  "organization": {
    "legal_name": "Example Restaurant Group LLC",
    "trade_name": "Example Restaurant Group",
    "identifiers": [
      { "scheme": "duns", "value": "081234567" }
    ],
    "billing_address": {
      "street_address": "410 Front St",
      "address_locality": "Portland",
      "address_region": "OR",
      "postal_code": "97204",
      "address_country": "US"
    },
    "shipping_address": {
      "street_address": "410 Front St",
      "extended_address": "Rear dock",
      "address_locality": "Portland",
      "address_region": "OR",
      "postal_code": "97204",
      "address_country": "US"
    },
    "year_established": 2014,
    "website": "https://examplerestaurantgroup.example.com"
  },
  "representatives": [
    {
      "id": "rep_1",
      "name": "Dana Whitfield",
      "title": "Owner",
      "roles": ["primary", "owner"],
      "email": "dana@examplerestaurantgroup.example.com"
    },
    {
      "id": "rep_2",
      "name": "Luis Ortega",
      "title": "Bookkeeper",
      "roles": ["accounts_payable"],
      "email": "ap@examplerestaurantgroup.example.com"
    }
  ],
  "trade_references": [
    {
      "id": "ref_1",
      "company_name": "Example Seafood Co",
      "contact_name": "Maria Lopez",
      "email": "credit@exampleseafood.example.com",
      "account_number": "HT-2291"
    },
    {
      "id": "ref_2",
      "company_name": "Example Dairy",
      "phone_number": "+15035550142"
    }
  ],
  "requested": {
    "net_days": 30
  },
  "fields": {
    "resale_certificate_number": "OR-44-102938"
  },
  "consent": {
    "dev.ucp.consent.credit_inquiry": { "granted": true },
    "dev.ucp.consent.trade_reference_inquiry": { "granted": true }
  }
}
```

### Only a person's step remains

The data is complete. The signature is still pending, so the status is
`requires_escalation`. The Platform hands the step's URL to the owner:

<!-- ucp:example schema=common/credit_application op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "id": "ca_7f3a",
  "status": "requires_escalation",
  "organization": {
    "legal_name": "Example Restaurant Group LLC"
  },
  "steps": [
    {
      "id": "step_terms",
      "type": "terms_signature",
      "title": "Sign the credit terms",
      "status": "pending",
      "url": "https://business.example.com/credit/ca_7f3a/terms",
      "representative_id": "rep_1"
    }
  ],
  "messages": [
    {
      "type": "error",
      "code": "step_required",
      "severity": "requires_buyer_input",
      "path": "$.steps[0]",
      "content": "Dana Whitfield must sign the credit terms."
    }
  ],
  "continue_url": "https://business.example.com/credit/ca_7f3a",
  "expires_at": "2027-01-15T00:00:00Z"
}
```

For brevity, this example and the ones after it show only the members that
the example is about. A Business returns the whole application in every
response.

### Complete

After the owner signs, the status is `ready_for_complete`. The Buyer agrees to
submit, and the Platform completes the application:

<!-- ucp:example schema=common/credit_application op=complete direction=request -->
```json
{}
```

### In review

The Business routes the application to its credit team:

<!-- ucp:example schema=common/credit_application op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "id": "ca_7f3a",
  "status": "in_review",
  "organization": {
    "legal_name": "Example Restaurant Group LLC"
  },
  "trade_references": [
    {
      "id": "ref_1",
      "company_name": "Example Seafood Co",
      "email": "credit@exampleseafood.example.com",
      "status": "received"
    },
    {
      "id": "ref_2",
      "company_name": "Example Dairy",
      "phone_number": "+15035550142",
      "status": "requested"
    }
  ],
  "steps": [
    {
      "id": "step_terms",
      "type": "terms_signature",
      "title": "Sign the credit terms",
      "status": "completed",
      "representative_id": "rep_1"
    }
  ],
  "messages": [
    {
      "type": "info",
      "code": "credit_application_in_review",
      "content": "Our credit team reviews applications within two business days. You can order now and pay by card."
    }
  ],
  "continue_url": "https://business.example.com/credit/ca_7f3a",
  "decision_expected_at": "2026-12-16T00:00:00Z",
  "expires_at": "2027-03-14T00:00:00Z"
}
```

### Approved

The Business grants terms and does not disclose a limit:

<!-- ucp:example schema=common/credit_application op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "id": "ca_7f3a",
  "status": "approved",
  "organization": {
    "legal_name": "Example Restaurant Group LLC"
  },
  "decision": {
    "account": "open",
    "net_days": 14,
    "terms_description": "Payment is due 14 days after the invoice date. We review terms after six months.",
    "reasons": ["insufficient_history"],
    "decided_at": "2026-12-14T17:20:00Z"
  }
}
```

The organization asked for 30 days and the Business granted 14, so the
Business gives a reason.

### Declined, with a way to order

The Business grants no terms, but it opens the account. The organization can
order and pay by card or in advance:

<!-- ucp:example schema=common/credit_application op=read -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.common.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "id": "ca_91c2",
  "status": "declined",
  "organization": {
    "legal_name": "Example Bistro Inc"
  },
  "decision": {
    "account": "open",
    "reasons": ["incomplete_references"],
    "fallbacks": ["card", "prepayment"],
    "reapply_after": "2027-03-14T00:00:00Z",
    "decided_at": "2026-12-14T17:20:00Z"
  }
}
```

### An application that cannot start

When the Business cannot create an application, the response has no resource.
Here the organization applied again before the Business accepts a new
application:

<!-- ucp:example schema=common/types/error_response op=read -->
```json
{
  "ucp": { "version": "{{ ucp_version }}", "status": "error" },
  "messages": [
    {
      "type": "error",
      "code": "credit_application_unavailable",
      "severity": "unrecoverable",
      "content": "We accept a new application from this organization after March 14, 2027."
    }
  ]
}
```

## Platform Responsibilities

- Send only data that the Buyer agreed to share with this Business.
- Send `granted: true` for a consent purpose only when the Buyer agreed to it.
- Hand each pending step's `url` to the person who must do it. Do not act on
    the Business's surface for that person.
- Call Complete only when the Buyer agreed to submit the application.
- Stop repeated reads when the status is final or at `expires_at`.
- Treat an unrecognized `status` as terms not granted.

## Business Responsibilities

- State required members with Request Constraints where they can express the
    rule, and with `field_required` messages for each gap that remains.
- List every step of the application in every response, with its state.
- Authenticate the Platform on every operation, and bind each application to
    the authenticated Platform that created it.
- Keep an application readable until `expires_at`, also after the decision.
- Verify each identifier and each attestation. Do not treat a value as
    verified because a Platform sent it.
- Do not return what a trade reference, a credit bureau or a data provider
    reported.
- Do not require the Platform to stay in session during the review.

## Out of Scope

**How the Business decides.** Credit models, score thresholds and the weight
of each trade reference are the Business's own. The capability carries the
application and the decision, not the reasoning.

**The content of a step.** A signature, a guarantee, a bank connection and an
uploaded file stay on the Business's surface. The capability carries each
step's state.

**The account's ledger.** The balance, the open invoices and a hold on an
order are not part of an application.

**How a Platform finds a Business's customer record for an existing
buyer.** An organization that already buys from the Business applies as any
other does. Linking a user to a buying organization belongs to
[Identity Linking](../identity-linking/index.md).

**The content of an attestation.** A provider defines its own signal.

## Open Questions

1. Whether `organization` and `representative` belong here, or in a shared
    definition of a buying organization that Catalog, Cart and Checkout also
    use.
2. Whether hosted steps should be [Actions](../../overview/index.md#actions).
    This draft uses `steps` because an Action is present only while it is
    outstanding, and a Buyer benefits from the state of each step.
3. Whether UCP should register identifier schemes, or leave them to an open
    vocabulary.
4. Whether a Business needs a way to push its decision to the Platform, as
    the Order capability does with a webhook.
5. What happens after approval for an application that is not bound to an
    account. The Buyer needs a login that the Business connects to the
    organization that applied. A grant that the Platform exchanges for a
    token would remove a step, but it gives a user's access to software for
    an identity that the software asserted, and the Business approved an
    organization and not a person.
