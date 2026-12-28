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

# Credit Application Extension

## Overview

Many Businesses that sell to other businesses let a buyer pay on terms, for
example 30 days after the invoice. Before a Business gives terms, the buyer
completes a trade credit application, which some Businesses call a new
customer form. The Business then reviews the application and decides.

The [Account Status](account-status.md) extension lets a Business say that a
signed-in buyer does not see its account's terms yet, and gives the buyer a
hosted step to finish. This extension builds on it for one kind of step, the
trade credit application. It changes no rule of Account Status. It tells the
Platform that an Account Status step is a trade credit application, and it
also covers the buyer whose account is active and who can apply for terms at
any time.

It declares one [Action type](../../overview/index.md#actions) and defines
three info codes:

| Name | Kind | Meaning |
| :--- | :--- | :--- |
| `credit_application_required` | Info code | The account's terms wait for a trade credit application. The message points to the Account Status step that holds it. |
| `credit_application_available` | Info code | This account can buy now, and it can start or continue an optional trade credit application. |
| `credit_application_pending` | Info code | The Business reviews this account's trade credit application. |
| `dev.ucp.shopping.credit_application.apply` | Action type | The hosted trade credit application of an account that can buy now. |

The Action and the codes describe the signed-in account. They never describe a
product.

The extension is named:

```text
dev.ucp.shopping.credit_application
```

It extends `dev.ucp.shopping.account_status`, and it adds to the responses of
Catalog Search and Catalog Lookup, as Account Status does.

**Dependencies:**

- Account Status (see [Activation](#activation))
- Catalog Search, Catalog Lookup, or both
- Identity Linking

## Discovery and Negotiation

Businesses advertise credit application support in their profile:

<!-- ucp:example schema=profile def=business_schema extract=$.ucp.capabilities target=$.ucp.capabilities -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.credit_application": [
        {
          "version": "{{ ucp_version }}",
          "extends": "dev.ucp.shopping.account_status",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/extensions/credit-application",
          "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/credit_application.json"
        }
      ]
    }
  }
}
```

A Business adopts this extension when it offers payment on terms to accounts
that it approves, and it has a hosted application for those terms.

### Activation

This extension declares Account Status as its parent. The
[Intersection Algorithm](../../overview/index.md#intersection-algorithm)
removes an extension when its parent is not in the negotiated intersection, so
this extension is active only together with `dev.ucp.shopping.account_status`.

Account Status requires `dev.ucp.common.identity_linking` (see its
[Activation](account-status.md#activation) rule). That rule applies to this
extension too.

When a Platform negotiates Account Status without this extension, the Business
follows Account Status alone. An application that the account's terms wait
for is still a
[`dev.ucp.shopping.account_status.step`](account-status.md#step-action)
Action, with no code from this extension. The Business does not offer an
optional application.

## Two Kinds of Application

A Business uses this extension in one of two ways for a given account. The
Business decides which one applies. The Platform learns it from the code in
the response.

**The application gates the account.** The Business does not apply the
account's terms until it approves the application. This is common where the
application also creates the customer record. The account is pending in the
sense of [Account Status](account-status.md#account-status-codes), and the
application is a hosted step of that extension. The Business follows Account
Status in full: it sends `account_pending` or `account_ineligible`, and it
sends the application as a `dev.ucp.shopping.account_status.step` Action. This
extension adds a code that names the step. See
[Required Application](#required-application).

**The application is optional.** The account's terms already apply, and the
buyer pays at the time of the order, for example by card. The buyer can apply
for trade credit at any time. The account is not pending, so Account Status
has nothing to report and no step to give. The Business sends the `apply`
Action and the codes that this extension defines. See
[Apply Action](#apply-action).

## Required Application

While the account's terms wait for a trade credit application that the buyer
did not complete, Account Status requires an `account_pending` message and a
`step` Action whose `config.url` is the application. The Business **MUST**
also include an `info` message with code `credit_application_required`. Its
`path` **MUST** point to the same `step` Action as the `account_pending`
message.

A Platform that knows this extension can thus tell the buyer what the step
is. A Platform that does not know it sees a normal Account Status step.

When other Account Status steps are outstanding, their order is the order
that Account Status defines. This extension adds no Action in this case and
changes no order.

After the buyer submits the application, the Business removes the step, as
Account Status requires for a step that is done. While the Business reviews
the application, it sends `account_pending` together with
`credit_application_pending`.

When the Business declines the application, it sends `account_ineligible`,
and no code from this extension.

## Apply Action

The `apply` Action is for an optional application only. A Business decides
which accounts it offers an optional application to. When it offers one to
this account, and the account can start or continue it, the Business **MUST**
include both of these:

- An Action of type `dev.ucp.shopping.credit_application.apply`, with
    `config.url` set to the hosted application.
- An `info` message with code `credit_application_available`, whose `path`
    points to that Action.

A Business that does not offer the application to an account sends neither.

The effect this Action gates is payment on terms for the account. It gates no
product and no price.

The Business **MUST NOT** send the `apply` Action in a response that carries
`account_pending` or `account_ineligible`.

The Business **MUST** include at most one `apply` Action in a response. An
application with several parts, such as a signature and a bank connection, is
one Action. The hosted application guides the buyer through its parts.

The application is for a person, so the Platform hands `config.url` to the
buyer. The buyer can be a different person from the one who placed the
request, for example an owner who must sign.

`config.url` **MUST** be an absolute `https` URL with no userinfo. A Platform
**MUST NOT** hand the buyer an application URL that breaks this rule.

`config.url` **MUST NOT** differ by product. The Business **MUST NOT** use it
to carry an OAuth authorization request. These are the rules of the Account
Status [step Action](account-status.md#step-action).

The URL passes through the Platform, and the Platform can hand it to a person
other than the one who signed in. So `config.url` **MUST NOT** carry a
credential or a token that gives access to the data of an application. The
Business authenticates each person on its own surface.

After the buyer submits the application, the Business **MUST** stop sending
the `apply` Action and `credit_application_available`, and it sends
`credit_application_pending`. A Business that needs more from the buyer
during its review sends the Action and `credit_application_available` again,
in place of `credit_application_pending`.

After the buyer finishes, the Platform repeats the request. As for every
Catalog Action, the later Business response is authoritative (see
[Catalog Actions](../catalog/index.md#actions)).

### Apply Config

{{ extension_schema_fields('credit_application.json#/$defs/apply_config', 'shopping/extensions/credit-application') }}

## Credit Application Codes

When a request carries a valid user identity token, the Business reports the
state of the application with these `info` codes. While a state in this table
holds, the Business **MUST** include its code on every successful response,
whatever the response contains:

| Code | Sent with | Meaning |
| :--- | :--- | :--- |
| `credit_application_required` | `account_pending` and a `step` Action | The account's terms wait for an application that the buyer did not complete. The message's `path` **MUST** point to the `step` Action. |
| `credit_application_available` | An `apply` Action | The account can buy now, and it can start or continue an optional application. The message's `path` **MUST** point to the `apply` Action. |
| `credit_application_pending` | `account_pending`, or no Account Status code | The buyer submitted the application, and the Business did not decide yet. |

The Business **MUST NOT** send `credit_application_available` together with
`account_pending` or `account_ineligible`. An account that is pending or
ineligible has no terms to add trade credit to.

The Business sends at most one code from this extension in a response.

The Business sends no code from this extension after it decides on an
optional application. When it approves the application, the buyer sees the
result where the Business offers payment terms, for example in the
[Payment Terms](../../payment/extensions/terms.md) of a Checkout. When it
declines, the account's terms stay as they were.

A response with no code from this extension thus says nothing about an
application. The Business did not offer one to this account, or it decided on
one. This version does not tell the Platform which.

## Privacy

The `apply` Action and the codes of this extension never change the products,
the prices or the terms that a response shows.

The codes, their `content` and the Action **MUST NOT** differ by product. So
they tell the token holder about its own account, and nothing about which
products the Business sells on terms.

The application itself does not pass through the Platform. The Business
collects each field, document and signature on its own surface.

## Platform Behavior

What a Platform does in each state, with the extension active:

| State | Signal | Platform |
| :--- | :--- | :--- |
| Must apply | `account_pending` and `credit_application_required`, with a `step` Action | Tell the buyer that the Business needs a trade credit application, hand over the step, then repeat the request |
| Can apply | `credit_application_available` with an `apply` Action | Offer the application. The buyer can buy without it |
| In review, account waits | `account_pending` and `credit_application_pending`, no Action | Explain that the Business reviews the application, and repeat later |
| In review, account active | `credit_application_pending` | Explain that the Business reviews the application. The buyer can buy without it |
| Declined, account waits | `account_ineligible` | Do not offer the application again for this account. The decision can change later |
| Nothing to report, account active | No Account Status code and no code from this extension | Show nothing about an application. The Business did not offer one, or it decided on one |

A Platform **MUST NOT** treat the absence of a code or of an `apply` Action
as a decision on an application.

## Examples

### Must apply

A signed-in buyer searches the catalog of a distributor that it did not buy
from before. The distributor opens an account only after it approves a trade
credit application. The response follows Account Status: it carries the
application as a `step` Action and an `account_pending` message that points
to it. The `credit_application_required` message points to the same step and
tells the Platform what the step is:

<!-- ucp:example schema=shopping/credit_application def=search_response op=search -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.identity_linking": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.account_status": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "products": [ ... ],
  "actions": {
    "dev.ucp.shopping.account_status.step": [
      {
        "id": "credit-application",
        "config": { "url": "https://business.example.com/apply/new-customer" }
      }
    ]
  },
  "messages": [
    {
      "type": "info",
      "code": "account_pending",
      "content": "Complete the trade credit application to open this account. Account prices and payment terms appear after the business approves it.",
      "path": "$.actions['dev.ucp.shopping.account_status.step'][0]"
    },
    {
      "type": "info",
      "code": "credit_application_required",
      "content": "This step is a trade credit application.",
      "path": "$.actions['dev.ucp.shopping.account_status.step'][0]"
    }
  ]
}
```

### Can apply

A signed-in buyer already buys from the business and pays by card. The
business offers payment on terms to accounts that apply. The account is not
pending, so the response has no Account Status code:

<!-- ucp:example schema=shopping/credit_application def=search_response op=search -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.identity_linking": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.account_status": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "products": [ ... ],
  "actions": {
    "dev.ucp.shopping.credit_application.apply": [
      {
        "id": "credit-application",
        "config": { "url": "https://business.example.com/apply/terms" }
      }
    ]
  },
  "messages": [
    {
      "type": "info",
      "code": "credit_application_available",
      "content": "Apply for payment on terms. You can continue to order and pay by card.",
      "path": "$.actions['dev.ucp.shopping.credit_application.apply'][0]"
    }
  ]
}
```

### Can apply, on one product

The codes and the Action are on every successful response, so a Get Product
response for the same buyer carries them too:

<!-- ucp:example schema=shopping/credit_application def=get_product_response op=get_product -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.catalog.lookup": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.identity_linking": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.account_status": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "product": { ... },
  "actions": {
    "dev.ucp.shopping.credit_application.apply": [
      {
        "id": "credit-application",
        "config": { "url": "https://business.example.com/apply/terms" }
      }
    ]
  },
  "messages": [
    {
      "type": "info",
      "code": "credit_application_available",
      "content": "Apply for payment on terms. You can continue to order and pay by card.",
      "path": "$.actions['dev.ucp.shopping.credit_application.apply'][0]"
    }
  ]
}
```

### In review, account waits

The buyer submitted the application that opens the account. The same search
returns `account_pending` and `credit_application_pending`, with no Action
and no `path`:

<!-- ucp:example schema=shopping/credit_application def=search_response op=search -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.identity_linking": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.account_status": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "products": [ ... ],
  "messages": [
    {
      "type": "info",
      "code": "account_pending",
      "content": "The business is reviewing this account. Account prices and payment terms appear once it is approved."
    },
    {
      "type": "info",
      "code": "credit_application_pending",
      "content": "The business is reviewing your trade credit application."
    }
  ]
}
```

### In review, account active

The buyer who pays by card submitted an application for terms. The response
says so, and the buyer can continue to order:

<!-- ucp:example schema=shopping/credit_application def=search_response op=search -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.identity_linking": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.account_status": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "products": [ ... ],
  "messages": [
    {
      "type": "info",
      "code": "credit_application_pending",
      "content": "The business is reviewing your application for payment on terms. You can continue to order and pay by card."
    }
  ]
}
```

### Declined, account waits

The business declined the application that opens the account. The code is on
every response, including a lookup that finds no products:

<!-- ucp:example schema=shopping/credit_application def=lookup_response op=lookup -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "capabilities": {
      "dev.ucp.shopping.catalog.lookup": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.common.identity_linking": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.account_status": [{ "version": "{{ ucp_version }}" }],
      "dev.ucp.shopping.credit_application": [{ "version": "{{ ucp_version }}" }]
    }
  },
  "products": [],
  "messages": [
    {
      "type": "info",
      "code": "account_ineligible",
      "content": "The business did not approve this account. Public terms apply."
    },
    {
      "type": "info",
      "code": "not_found",
      "content": "prod_unknown"
    }
  ]
}
```

## Scope

This version covers Catalog only, as Account Status does. It does not extend
Cart or Checkout.

The application stays on the Business's own surface. This version does not
carry the fields of an application, the documents, the signatures or the
decision. A Platform cannot complete an application for the buyer, and it
cannot read the terms that the Business grants or the reason for a decline.

This version covers a signed-in buyer only. A Business that wants an anonymous
buyer to apply uses
[`identity_optional`](../../common/identity-linking/index.md#identity_optional)
and its own sign-up.

## Open Questions

1. An application that the account's terms wait for is an Account Status
    `step`, and a second message names it. Account Status could instead give
    its `step` Action an optional type, so that one message is sufficient.
2. Whether the review states of an optional application belong here as info
    codes, or in a field of the `apply` Action.
3. Whether a Business needs a way to say when it expects to decide.
