# Checkout Capability - EP Binding

## Introduction

Embedded Checkout Protocol (ECP) is a checkout-specific implementation of UCP's Embedded Protocol (EP) transport binding that enables a **host** to embed a **business's** checkout interface, receive events as the buyer interacts with the checkout, and delegate key user actions such as address and payment selection. ECP is a transport binding (like REST)—it defines **how** to communicate, not **what** data exists.

### W3C Payment Request Conceptual Alignment

ECP draws inspiration from the **[W3C Payment Request API](https://www.w3.org/TR/payment-request/)**, adapting its mental model for embedded checkout scenarios. Developers familiar with Payment Request will recognize similar patterns, though the execution model differs:

**W3C Payment Request:** Browser-controlled. The business calls `show()` and the browser renders a native payment sheet. Events flow from the payment handler to the business.

**Embedded Checkout:** Business-controlled. The host embeds the business's checkout UI in an iframe/webview. Events flow bidirectionally, with optional delegation allowing the host to handle specific interactions natively.

| Concept                   | W3C Payment Request              | Embedded Checkout                                                   |
| ------------------------- | -------------------------------- | ------------------------------------------------------------------- |
| **Initialization**        | `new PaymentRequest()`           | Load embedded context with `continue_url`                           |
| **UI Ready**              | `show()` returns Promise         | `ec.start` notification                                             |
| **Payment Method Change** | `paymentmethodchange` event      | `ec.payment.change` notification                                    |
| **Address Change**        | `shippingaddresschange` event    | `ec.fulfillment.change` and `ec.fulfillment.address_change_request` |
| **Submit Payment**        | User accepts → `PaymentResponse` | Delegated `ec.payment.credential_request`                           |
| **Completion**            | `response.complete()`            | `ec.complete` notification                                          |
| **Errors/Messages**       | Promise rejection                | `ec.messages.change` notification                                   |

**Key difference:** In W3C Payment Request, the browser orchestrates the payment flow. In Embedded Checkout, the business orchestrates within the embedded context, optionally delegating specific UI (payment method selection, address picker) to the host for native experiences.

## Terminology & Actors

### Commerce Roles

- **Business:** The seller providing goods/services and the checkout experience.
- **Buyer:** The end user making a purchase.

### Technical Components

- **Host:** The application embedding the checkout (e.g., AI Agent app, Super App, Browser). Responsible for the **Payment Handler** and user authentication.
- **Embedded Checkout:** The business's checkout interface rendered in an iframe or webview. Responsible for the checkout flow and order creation.
- **Payment Handler:** The secure component that performs user authentication (biometric/PIN) and credential issuance.

## Requirements

### Discovery

ECP availability is signaled at two levels: service-level discovery declares capability, checkout responses confirm availability and allowed per-session configuration.

#### Service-Level Discovery

When a business advertises the `embedded` transport in their `/.well-known/ucp` profile, they declare support for the Embedded Checkout Protocol.

**Service Discovery Example:**

```json
{
    "services": {
        "dev.ucp.shopping": [
            {
                "version": "draft",
                "transport": "rest",
                "schema": "https://ucp.dev/draft/services/shopping/rest.openapi.json",
                "endpoint": "https://merchant.example.com/ucp/v1"
            },
            {
                "version": "draft",
                "transport": "mcp",
                "schema": "https://ucp.dev/draft/services/shopping/mcp.openrpc.json",
                "endpoint": "https://merchant.example.com/ucp/mcp"
            },
            {
                "version": "draft",
                "transport": "embedded",
                "schema": "https://ucp.dev/draft/services/shopping/embedded.openrpc.json"
            }
        ]
    }
}
```

When `embedded` is absent from the service definition, the business only supports redirect-based checkout continuation via `continue_url`.

#### Per-Checkout Configuration

Service-level discovery declares that a business supports ECP, but does not guarantee that every checkout session will enable it. Businesses **MUST** include an embedded service binding with `config.delegate` in checkout responses to indicate ECP availability and allowed delegations for a specific session.

**Checkout Response Example:**

```json
{
    "id": "checkout_abc123",
    "status": "incomplete",
    "continue_url": "https://merchant.example.com/checkout/abc123",
    "ucp": {
        "version": "draft",
        "services": {
            "dev.ucp.shopping": [
                {
                    "version": "draft",
                    "transport": "embedded",
                    "config": {
                        "delegate": ["payment.credential", "fulfillment.address_change", "window.open"]
                    }
                }
            ]
        },
        "capabilities": {...},
        "payment_handlers": {...}
    }
}
```

The `config.delegate` array confirms the delegations the business accepted for this checkout session—the intersection of what the host requested via `ec_delegate` and what the business allows. This may vary based on:

- **Cart contents**: Some products may require business-handled payment flows
- **Agent authorization**: Authenticated agents may receive more delegations
- **Business policy**: Risk rules, regional restrictions, etc.

When an embedded service binding with `config.delegate` is present:

- ECP is available for this checkout via `continue_url`
- `config.delegate` confirms which delegations the business accepted
- This mirrors the `delegate` field in the `ec.ready` handshake

When the embedded service binding is absent from a checkout response (even if service-level discovery advertises embedded support), the checkout only supports redirect-based continuation via `continue_url`.

### Loading an Embedded Checkout URL

When a host receives a checkout response with an embedded service binding, it **MAY** initiate an ECP session by loading the `continue_url` in an embedded context.

Before loading the embedded context, the host **SHOULD**:

1. Check `config.delegate` for available delegations
1. Prepare handlers for delegations the host wants to support
1. Optionally prepare authentication credentials if required by the business

To initiate the session, the host **MUST** augment the `continue_url` with ECP query parameters using the `ec_` prefix.

All ECP parameters are passed via URL query string, not HTTP headers, to ensure maximum compatibility across different embedding environments. Parameters use the `ec_` prefix to avoid namespace pollution and clearly distinguish ECP parameters from business-specific query parameters:

- `ec_version` (string, **REQUIRED**): The UCP version for this session (format: `YYYY-MM-DD`). Must match the version from the checkout response. The version is negotiated at session initialization and **MUST** remain constant for the lifetime of the ECP session — neither party may change the version after the handshake.
- `ec_auth` (string, **OPTIONAL**): Authentication token in business-defined format
- `ec_delegate` (string, **OPTIONAL**): Comma-delimited list of delegations the host wants to handle. **SHOULD** be a subset of `config.delegate` from the embedded service binding.
- `ec_color_scheme` (string, **OPTIONAL**): The color scheme preference for the checkout UI. Valid values: `light`, `dark`. When not provided, the Embedded Checkout follows system preference.

#### Authentication

**Token Format:**

- The `auth` parameter format is entirely business-defined
- Common formats include JWT, OAuth tokens, API keys, or session identifiers
- Businesses **MUST** document their expected token format and validation process

**Example (Informative - JWT-based):**

```text
// One possible implementation using JWT
{
  "alg": "HS256",
  "typ": "JWT"
}
{
  "iat": 1234567890,
  "exp": 1234568190,
  "jti": "unique-id",
  // ... business-specific claims ...
}
```

Businesses **MUST** validate authentication according to their security requirements.

**Example initialization with authentication:**

```text
https://example.com/checkout/abc123?ec_version=2026-01-11&ec_auth=eyJ...
```

Note: All query parameter values must be properly URL-encoded per RFC 3986.

#### Delegation

The optional `ec_delegate` parameter declares which operations the host wants to handle natively, instead of having a buyer handle them in the Embedded Checkout UI. Each delegation identifier maps to a corresponding `_request` message following a consistent pattern: `ec.{delegation}_request`

**Example delegation identifiers:**

| `ec_delegate` value          | Corresponding message                   |
| ---------------------------- | --------------------------------------- |
| `payment.instruments_change` | `ec.payment.instruments_change_request` |
| `payment.credential`         | `ec.payment.credential_request`         |
| `fulfillment.address_change` | `ec.fulfillment.address_change_request` |
| `window.open`                | `ec.window.open_request`                |

Extensions define their own delegation identifiers; see each extension's specification for available options.

```text
?ec_version=2026-01-11&ec_delegate=payment.instruments_change,payment.credential,fulfillment.address_change,window.open
```

#### Color Scheme

The optional `ec_color_scheme` parameter allows the host to specify which color scheme the Embedded Checkout should use, enabling visual consistency between the host application and the checkout UI.

**Valid Values:**

| Value   | Description                                          |
| ------- | ---------------------------------------------------- |
| `light` | Use light color scheme (light background, dark text) |
| `dark`  | Use dark color scheme (dark background, light text)  |

**Default Behavior:**

When `ec_color_scheme` is not provided, the Embedded Checkout can use the buyer's system preference via the [`prefers-color-scheme`](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-color-scheme) media query or the [`Sec-CH-Prefers-Color-Scheme`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Sec-CH-Prefers-Color-Scheme) HTTP client hint, and **SHOULD** listen for changes and update accordingly.

**Implementation Notes:**

- By default, the Embedded Checkout **SHOULD** respect the buyer's system color scheme preference and listen for changes to update accordingly
- When `ec_color_scheme` is explicitly provided, it **MUST** override the system preference, be applied immediately upon load, and be enforced for the duration of the session.
- Businesses **MAY** ignore unsupported values

**Example:**

```text
https://example.com/checkout/abc123?ec_version=2026-01-11&ec_color_scheme=dark
```

#### Delegation Negotiation

Delegation follows a narrowing chain from business policy to final acceptance:

```text
config.delegate ⊇ ec_delegate ⊇ ec.ready delegate
```

1. **Business allows** (`config.delegate` in checkout response): The set of delegations the business permits for this checkout session
1. **Host requests** (`ec_delegate` URL parameter): The subset the host wants to handle natively
1. **ECP accepts** (`delegate` in `ec.ready`): The final subset the Embedded Checkout will actually delegate

Each stage is a subset of the previous:

- The host **SHOULD** only request delegations present in `config.delegate`
- The business **SHOULD NOT** accept delegations not present in `config.delegate` and **MUST** confirm accepted delegations in `ec.ready`

### Delegation Contract

Delegation creates a binding contract between the host and Embedded Checkout. However, the Embedded Checkout **MAY** restrict delegation to authenticated or approved hosts based on business policy.

#### Delegation Acceptance

The Embedded Checkout determines which delegations to honor based on:

- Authentication status (via `ec_auth` parameter)
- host authorization level
- Business policy

The Embedded Checkout **MUST** indicate accepted delegations in the `ec.ready` request via the `delegate` field (see [`ec.ready`](#ecready)). If a requested delegation is not accepted, the Embedded Checkout **MUST** handle that action using its own UI.

#### Binding Requirements

**Once delegation is accepted**, both parties enter a binding contract:

**Embedded Checkout responsibilities:**

1. **MUST** fire the appropriate `{action}_request` message when that action is triggered
1. **MUST** wait for the host's response before proceeding
1. **MUST NOT** show its own UI for that delegated action

**Host responsibilities:**

1. **MUST** respond to every `{action}_request` message it receives
1. **MUST** respond with an appropriate error if the user cancels
1. **SHOULD** show loading/processing states while handling delegation

#### 3.3.3 Delegation Flow

1. **Request**: Embedded Checkout sends an `ec.{domain}.{action}_request` message with current state (includes `id`)
1. **Native UI**: Host presents native UI for the delegated action
1. **Response**: host sends back a JSON-RPC response with matching `id` and `result` or `error`
1. **Update**: Embedded Checkout updates its state and may send subsequent change notifications

See [Payment Extension](#payment-extension), [Fulfillment Extension](#fulfillment-extension), and [Window Extension](#window-extension) for domain-specific delegation details.

### Navigation Constraints

When checkout is rendered in embedded mode, the implementation **SHOULD** prevent off-checkout navigation to maintain a focused checkout experience. The embedded view is intended to provide a checkout flow, not a general-purpose browser.

**Navigation Requirements:**

- The embedded checkout **SHOULD** block or intercept navigation attempts to URLs outside the checkout flow
- The embedded checkout **SHOULD** remove or disable UI elements that would navigate away from checkout (e.g., external links, navigation bars)
- The embedder **MAY** implement additional navigation restrictions at the container level

**Permitted Exceptions:** The following navigation scenarios **MAY** be allowed when required for checkout completion:

- Payment provider redirects: off-site payment flows
- 3D Secure verification: card authentication frames and redirects
- Bank authorization: open banking or similar authorization flows
- Identity verification: KYC/AML compliance checks when required

These exceptions **SHOULD** return the user to the checkout flow upon completion.

## Transport & Messaging

ECP uses the shared EP transport layer. See [Embedded Protocol — Transport & Messaging](https://ucp.dev/draft/specification/embedded-protocol/#transport-messaging) for message format, message types, and response handling conventions.

The `ucp.version` in all responses **MUST** echo the `ec_version` negotiated during session initialization and confirmed by the host in the `ec.ready` response. The version is session-bound — it **MUST NOT** change for the duration of the ECP session.

### Communication Channels

ECP follows the shared EP communication channel model. See [Embedded Protocol — Communication Channels](https://ucp.dev/draft/specification/embedded-protocol/#communication-channels) for the general pattern.

For native hosts, the checkout-specific globals are:

- `window.EmbeddedCheckoutProtocolConsumer` (preferred)
- `window.webkit.messageHandlers.EmbeddedCheckoutProtocolConsumer`
- `window.EmbeddedCheckoutProtocol` (Host → Embedded Checkout)

## Message API Reference

### Message Categories

#### Core Messages

Core messages are defined by the ECP specification and **MUST** be supported by all implementations. All messages are sent from Embedded Checkout to host.

| Category           | Purpose                                                             | Pattern      | Core Messages                                                                                            |
| ------------------ | ------------------------------------------------------------------- | ------------ | -------------------------------------------------------------------------------------------------------- |
| **Handshake**      | Establish connection between host and Embedded Checkout             | Request      | `ec.ready`                                                                                               |
| **Authentication** | Communicate auth data exchanges between Embedded Checkout and host. | Request      | `ec.auth`                                                                                                |
| **Lifecycle**      | Inform of checkout state transitions                                | Notification | `ec.start`, `ec.complete`                                                                                |
| **State Change**   | Inform of checkout field changes                                    | Notification | `ec.line_items.change`, `ec.buyer.change`, `ec.payment.change`, `ec.messages.change`, `ec.totals.change` |
| **Session Error**  | Signal a session-level error unrelated to the checkout resource     | Notification | `ec.error`                                                                                               |

#### Extension Messages

Extensions **MAY** extend the Embedded protocol by defining additional messages. Extension messages **MUST** follow the naming convention:

- **Notifications**: `ec.{domain}.change` — state change notifications (no `id`)
- **Delegation requests**: `ec.{domain}.{action}_request` — requires response (has `id`)

Where:

- `{domain}` matches the domain identifier from discovery (e.g., `payment`, `fulfillment`, `window`)
- `{action}` describes the specific action being delegated (e.g., `instruments_change`, `address_change`)
- `_request` suffix signals this is a delegation point requiring a response

### Handshake Messages

#### `ec.ready`

Upon rendering, the Embedded Checkout **MUST** broadcast readiness to the parent context using the `ec.ready` message. This message initializes a secure communication channel between the host and Embedded Checkout, communicates which delegations were accepted, communicates whether or not additional auth exchange is needed, and allows the host to provide additional, display-only state for the checkout that was not communicated over UCP checkout actions.

- **Direction:** Embedded Checkout → Host
- **Type:** Request
- **Payload:**
  - `delegate` (array of strings, **REQUIRED**): List of delegation identifiers accepted by the Embedded Checkout. **MUST** be a subset of both `ec_delegate` (what host requested) and `config.delegate` from the checkout response (what business allows). An empty array means no delegations were accepted.
  - `auth` (object, **OPTIONAL**): When `ec_auth` URL param is neither sufficient nor applicable due to additional considerations, business can request for authorization during initial handshake by specifying the `type` string within this object. This `type` string value is a mirror of the payload content included in [`ec.auth`](#ecauth).

**Example Message (no delegations accepted):**

```json
{
    "jsonrpc": "2.0",
    "id": "ready_1",
    "method": "ec.ready",
    "params": {
        "delegate": [],
        "auth": {
            "type": "oauth"
        }
    }
}
```

**Example Message (delegations accepted):**

```json
{
    "jsonrpc": "2.0",
    "id": "ready_1",
    "method": "ec.ready",
    "params": {
        "delegate": ["payment.credential", "fulfillment.address_change", "window.open"],
        "auth": {
            "type": "oauth"
        }
    }
}
```

The `ec.ready` message is a request, which means that the host **MUST** respond to complete the handshake.

- **Direction:** Host → Embedded Checkout
- **Type:** Response
- **Result Payload:**
  - `ucp` (object, **REQUIRED**): UCP protocol metadata. The `version` confirms the negotiated `ec_version` and `status` **MUST** be `"success"`. This version is session-bound — the host explicitly confirms the protocol version here, and it **MUST NOT** change for the duration of the session.
  - `upgrade` (object, **OPTIONAL**): An object describing how the Embedded Checkout should update the communication channel it uses to communicate with the host. When present, host **MUST NOT** include `credential` — the channel will be re-established and any credential sent here will be discarded.
  - `credential` (string, **OPTIONAL**): The requested authorization data, can be in the form of an OAuth token, JWT, API keys, etc. **MUST** be set if `auth` is present in the request. **MUST NOT** be set if `upgrade` is present.
  - `checkout` (object, **OPTIONAL**): Additional, display-only state for the checkout that was not communicated over UCP checkout actions. This is used to populate the checkout UI, and may only be used to populate the following fields, under specific conditions:
    - `payment.instruments`: can be overwritten when the host and Embedded Checkout both accept the `payment.instruments_change` delegation.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "id": "ready_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" },
        "credential": "fake_identity_linking_oauth_token"
    }
}
```

Hosts **MAY** respond with an `upgrade` field to update the communication channel between host and Embedded Checkout. Currently, this object only supports a `port` field, which **MUST** be a `MessagePort` object, and **MUST** be transferred to the embedded checkout context (e.g., with `{transfer: [port2]}` on the host's `iframe.contentWindow.postMessage()` call):

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "id": "ready_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" },
        "upgrade": {
            "port": "[Transferable MessagePort]"
        }
    }
}
```

When the host responds with an `upgrade` object, the Embedded Checkout **MUST** discard any other information in the message, send a new `ec.ready` message over the upgraded communication channel, and wait for a new response. All subsequent messages **MUST** be sent only over the upgraded communication channel.

The host **MAY** also respond with a `checkout` object, which will be used to populate the checkout UI according to the delegation contract between host and business.

**Example Message: Providing payment instruments, including display information:**

```json
{
    "jsonrpc": "2.0",
    "id": "ready_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" },
        "checkout": {
            "payment": {
                // The instrument structure is defined by the handler's instrument schema
                "instruments": [
                    {
                        "id": "payment_instrument_123",
                        "handler_id": "merchant_psp_handler_123",
                        "type": "card",
                        "selected": true,
                        "display": {
                            "brand": "visa",
                            "expiry_month": 12,
                            "expiry_year": 2026,
                            "last_digits": "1111",
                            "description": "Visa •••• 1111",
                            "card_art": "https://host.com/cards/visa-gold.png"
                        }
                    }
                ]
            }
        }
    }
}
```

**Example Error Response:**

If the host cannot complete the handshake (e.g., origin validation failure or protocol state violation), it **MUST** respond with an `error_response` result:

```json
{
    "jsonrpc": "2.0",
    "id": "ready_1",
    "result": {
        "ucp": { "version": "draft", "status": "error" },
        "messages": [
            {
                "type": "error",
                "code": "security_error",
                "content": "Host origin validation failed.",
                "severity": "unrecoverable"
            }
        ]
    }
}
```

When the host responds with an error, the session cannot proceed. The host **MUST** tear down the embedded context and **MAY** redirect the buyer to `continue_url` if present. The Embedded Checkout **MUST NOT** send further messages after receiving a handshake error.

### Authentication

#### `ec.auth`

`ec.auth` implements the shared EP authentication pattern — see [Embedded Protocol — Authentication](https://ucp.dev/draft/specification/embedded-protocol/#authentication) for the request/response contract, examples, and error escalation flow.

- **Method:** `ec.auth`
- **Direction:** Embedded Checkout → Host (request); Host → Embedded Checkout (response)

When error escalation is required, Embedded Checkout **MUST** issue an `ec.error` notification per the [session error pattern](https://ucp.dev/draft/specification/embedded-protocol/#session-error).

### Lifecycle Messages

Lifecycle notifications follow the shared EP pattern — see [Embedded Protocol — Lifecycle](https://ucp.dev/draft/specification/embedded-protocol/#lifecycle). All lifecycle notifications carry the full `checkout` object as their payload.

#### `ec.start`

Signals that checkout is visible and ready for interaction. Sent after a successful `ec.ready` handshake.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The full current state of the checkout.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.start",
    "params": {
        "checkout": {
            "id": "checkout_123",
            "status": "incomplete",
            "messages": [
                {
                    "type": "error",
                    "code": "missing",
                    "path": "$.buyer.shipping_address",
                    "content": "Shipping address is required",
                    "severity": "recoverable"
                }
            ],
            "totals": [ ... ],
            "line_items": [ ... ],
            "buyer": { ... },
            "payment": { ... }
            // ... other checkout fields
        }
    }
}
```

#### `ec.complete`

Indicates successful checkout completion.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The final state of the checkout, including the resulting `order` object.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.complete",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // ... other checkout fields
            "order": {
                "id": "ord_99887766",
                "permalink_url": "https://merchant.com/orders/ord_99887766"
            }
        }
    }
}
```

### State Change Messages

State change notifications follow the shared EP pattern — see [Embedded Protocol — State Change](https://ucp.dev/draft/specification/embedded-protocol/#state-change). All state change notifications are sent from the Embedded Checkout to the host and carry the full `checkout` object as their payload.

#### `ec.line_items.change`

Line items have been modified (quantity changed, items added/removed).

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The full current state of the checkout.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.line_items.change",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the updated line items and totals
            "totals": [ ... ],
            "line_items": [ ... ]
            // ...
        }
    }
}
```

#### `ec.buyer.change`

Buyer information has been updated (email, phone, address).

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The full current state of the checkout.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.buyer.change",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the updated buyer information
            "buyer": { ... }
            // ...
        }
    }
}
```

#### `ec.messages.change`

Checkout messages have been updated. Messages include errors, warnings, and informational notices about the checkout state.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The full current state of the checkout.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.messages.change",
    "params": {
        "checkout": {
            "id": "checkout_123",
            "messages": [
                {
                    "type": "error",
                    "code": "invalid_address",
                    "path": "$.buyer.shipping_address",
                    "content": "We cannot ship to this address",
                    "severity": "recoverable"
                },
                {
                    "type": "info",
                    "code": "free_shipping",
                    "content": "Free shipping applied!"
                }
            ]
            // ...
        }
    }
}
```

#### `ec.totals.change`

Checkout totals have been updated. This message covers all total line changes including taxes, fees, discounts, and fulfillment costs — many of which have no other domain-specific change message. Businesses **MUST** send this message whenever `checkout.totals` changes for any reason.

When a change also triggers a domain-specific message (e.g., `ec.line_items.change`, `ec.buyer.change`, or `ec.payment.change`), the business **MUST** send the domain-specific message first, then follow it with `ec.totals.change`.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The full current state of the checkout.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.totals.change",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the updated totals
            "totals": [
                {
                    "type": "subtotal",
                    "display_text": "Subtotal",
                    "amount": 4000
                },
                {
                    "type": "fulfillment",
                    "display_text": "Shipping",
                    "amount": 599
                },
                {
                    "type": "tax",
                    "display_text": "Tax",
                    "amount": 382
                },
                {
                    "type": "total",
                    "display_text": "Total",
                    "amount": 4981
                }
            ]
            // ...
        }
    }
}
```

#### `ec.payment.change`

Payment state has been updated. See the [Payment Extension](#payment-extension) for full documentation.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout` (object, **REQUIRED**): The full current state of the checkout.

### Session Error Messages

#### `ec.error`

`ec.error` implements the shared EP session error pattern — see [Embedded Protocol — Session Error](https://ucp.dev/draft/specification/embedded-protocol/#session-error) for the payload specification and host handling requirements.

## Payment Extension

The payment extension defines how a host can use state change notifications and delegation requests to orchestrate user escalation flows. When a checkout URL includes `ec_delegate=payment.instruments_change,payment.credential`, the host gains control over payment method selection and token acquisition, providing state updates to the Embedded Checkout in response.

### Payment Overview & Host Choice

Payment delegation allows for two different patterns of orchestrating the host and Embedded Checkout:

**Option A: Host Delegates to Embedded Checkout** The host does NOT include payment delegation in the URL. The Embedded Checkout handles payment selection and processing using its own UI and payment flows. This is the standard, non-delegated flow.

**Option B: Host Takes Control** The host includes `ec_delegate=payment.instruments_change,payment.credential` in the Checkout URL, informing the Embedded Checkout to delegate payment UI and token acquisition to the host. When delegated:

- **Embedded Checkout responsibilities**:
  - Display current payment method with a change intent (e.g., "Change Payment Method" button)
  - Wait for a response to the `ec.payment.credential_request` message before submitting the payment
- **Host responsibilities**:
  - Respond to the `ec.payment.instruments_change_request` by rendering native UI for the buyer to select alternative payment methods, then respond with the selected method
  - Respond to the `ec.payment.credential_request` by obtaining a payment token for the selected payment method, and sending that token to the Embedded Checkout

### Payment Message API Reference

#### `ec.payment.change`

Informs the host that something has changed in the payment section of the checkout UI, such as a new payment method being selected.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout`: The latest state of the checkout

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.payment.change",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the updated payment details
            "payment": {
                "instruments": [
                    {
                        "id": "payment_instrument_123",
                        "selected": true
                        // ... additional instrument fields
                    }
                ]
            }
            // ...
        }
    }
}
```

#### `ec.payment.instruments_change_request`

Requests the host to present payment instrument selection UI.

- **Direction:** Embedded Checkout → Host
- **Type:** Request
- **Payload:**
  - `checkout`: The latest state of the checkout

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "id": "payment_instruments_change_request_1",
    "method": "ec.payment.instruments_change_request",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the current payment details
            "payment": { ... }
            // ...
        }
    }
}
```

The host **MUST** respond with either an error, or the newly-selected payment instruments. In successful responses, the host **MUST** respond with a partial update to the `checkout` object, with only the `payment.instruments` field updated. The Embedded Checkout **MUST** treat this update as a PUT-style change by entirely replacing the existing state for the provided fields, rather than attempting to merge the new data with existing state.

- **Direction:** Host → Embedded Checkout
- **Type:** Response
- **Payload:**
  - `ucp`: UCP protocol metadata with `status: "success"`
  - `checkout`: The update to apply to the checkout object

**Example Success Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "payment_instruments_change_request_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" },
        "checkout": {
            "payment": {
                // The instrument structure is defined by the handler's instrument schema
                "instruments": [
                    {
                        "id": "payment_instrument_123",
                        "handler_id": "merchant_psp_handler_123",
                        "type": "card",
                        "selected": true,
                        "display": {
                            "brand": "visa",
                            "expiry_month": 12,
                            "expiry_year": 2026,
                            "last_digits": "1111",
                            "description": "Visa •••• 1111",
                            "card_art": "https://host.com/cards/visa-gold.png"
                        }
                        // No `credential` yet; it will be attached in the `ec.payment.credential_request` response
                    }
                ]
            }
        }
    }
}
```

**Example Error Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "payment_instruments_change_request_1",
    "result": {
        "ucp": { "version": "draft", "status": "error" },
        "messages": [
            {
                "type": "error",
                "code": "abort_error",
                "content": "User closed the payment sheet without authorizing.",
                "severity": "recoverable"
            }
        ]
    }
}
```

#### `ec.payment.credential_request`

Requests a credential for the selected payment instrument during checkout submission.

- **Direction:** Embedded Checkout → Host
- **Type:** Request
- **Payload:**
  - `checkout`: The latest state of the checkout

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "id": "payment_credential_request_1",
    "method": "ec.payment.credential_request",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the current payment details
            "payment": {
                "instruments": [
                    {
                        "id": "payment_instrument_123",
                        "selected": true
                        // ... additional instrument fields
                    }
                ]
            }
            // ...
        }
    }
}
```

The host **MUST** respond with either an error, or the credential for the selected payment instrument. In successful responses, the host **MUST** supply a partial update to the `checkout` object, updating the instrument with `selected: true` with the new `credentials` field. The Embedded Checkout **MUST** treat this update as a PUT-style change by entirely replacing the existing state for `payment.instruments`, rather than attempting to merge the new data with existing state.

- **Direction:** Host → Embedded Checkout
- **Type:** Response
- **Payload:**
  - `ucp`: UCP protocol metadata with `status: "success"`
  - `checkout`: The update to apply to the checkout object

**Example Success Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "payment_credential_request_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" },
        "checkout": {
            "payment": {
                "instruments": [
                    {
                        "id": "payment_instrument_123",
                        "handler_id": "merchant_psp_handler_123",
                        "type": "card",
                        "selected": true,
                        "display": {
                            "brand": "visa",
                            "expiry_month": 12,
                            "expiry_year": 2026,
                            "last_digits": "1111",
                            "description": "Visa •••• 1111",
                            "card_art": "https://host.com/cards/visa-gold.png"
                        },
                        // The credential structure is defined by the handler's instrument schema
                        "credential": {
                            "type": "token",
                            "token": "tok_123"
                        }
                    }
                ]
            }
        }
    }
}
```

**Example Error Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "payment_credential_request_1",
    "result": {
        "ucp": { "version": "draft", "status": "error" },
        "messages": [
            {
                "type": "error",
                "code": "abort_error",
                "content": "User closed the payment sheet without authorizing.",
                "severity": "recoverable"
            }
        ]
    }
}
```

**Host responsibilities during payment token delegation:**

1. **Confirmation:** Host displays the Trusted Payment UI (Payment Sheet / Biometric Prompt). The host **MUST NOT** silently release a token based solely on the message.
1. **Auth:** host performs User Authorization via the Payment Handler.
1. **AP2 Integration (Optional):** If `ucp.ap2_mandate` is active (see **[AP2 extension](https://ucp.dev/draft/specification/payment/extensions/ap2-mandates/index.md)**), the host generates the `payment_mandate` here using trusted user interface.

## Fulfillment Extension

The fulfillment extension defines how a host can delegate address selection to provide a native address picker experience. When a checkout URL includes `ec_delegate=fulfillment.address_change`, the host gains control over shipping address selection, providing address updates to the Embedded Checkout in response.

### Fulfillment Overview & Host Choice

Fulfillment delegation allows for two different patterns:

**Option A: Host Delegates to Embedded Checkout** The host does NOT include fulfillment delegation in the URL. The Embedded Checkout handles address input using its own UI and address forms. This is the standard, non-delegated flow.

**Option B: host Takes Control** The host includes `ec_delegate=fulfillment.address_change` in the Checkout URL, informing the Embedded Checkout to delegate address selection UI to the host. When delegated:

**Embedded Checkout responsibilities**:

- Display current shipping address with a change intent (e.g., "Change Address" button)
- Send `ec.fulfillment.address_change_request` when the buyer triggers address change
- Update shipping options based on the address returned by the host

**Host responsibilities**:

- Respond to the `ec.fulfillment.address_change_request` by rendering native UI for the buyer to select or enter a shipping address
- Respond with the selected address in UCP PostalAddress format

### Fulfillment Message API Reference

#### `ec.fulfillment.change`

Informs the host that the fulfillment details have been changed in the checkout UI.

- **Direction:** Embedded Checkout → Host
- **Type:** Notification
- **Payload:**
  - `checkout`: The latest state of the checkout

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "method": "ec.fulfillment.change",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the updated fulfillment details
            "fulfillment": { ... }
            // ...
        }
    }
}
```

#### `ec.fulfillment.address_change_request`

Requests the host to present address selection UI for a shipping fulfillment method.

- **Direction:** Embedded Checkout → Host
- **Type:** Request
- **Payload:**
  - `checkout`: The latest state of the checkout

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "id": "fulfillment_address_change_request_1",
    "method": "ec.fulfillment.address_change_request",
    "params": {
        "checkout": {
            "id": "checkout_123",
            // The entire checkout object is provided, including the current fulfillment details
            "fulfillment": {
                "methods": [
                    {
                        "id": "method_1",
                        "type": "shipping",
                        "line_item_ids": ["li_1"],
                        "selected_destination_id": "address_123",
                        "destinations": [
                            {
                                "id": "address_123",
                                "street_address": "456 Old Street"
                                // ...
                            }
                        ]
                        // ...
                    }
                ]
            }
            // ...
        }
    }
}
```

The host **MUST** respond with either an error, or the newly-selected address. In successful responses, the host **MUST** respond with an updated `fulfillment.methods` object, updating the `selected_destination_id` and `destinations` fields for fulfillment methods, and otherwise preserving the existing state. The Embedded Checkout **MUST** treat this update as a PUT-style change by entirely replacing the existing state for `fulfillment.methods`, rather than attempting to merge the new data with existing state.

- **Direction:** Host → Embedded Checkout
- **Type:** Response
- **Payload:**
  - `ucp`: UCP protocol metadata with `status: "success"`
  - `checkout`: The update to apply to the checkout object

**Example Success Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "fulfillment_address_change_request_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" },
        "checkout": {
            "fulfillment": {
                "methods": [
                    {
                        "id": "method_1",
                        "type": "shipping",
                        "line_item_ids": ["li_1"],
                        "selected_destination_id": "address_789",
                        "destinations": [
                            {
                                "id": "address_789",
                                "first_name": "John",
                                "last_name": "Doe",
                                "street_address": "123 New Street"
                            }
                        ]
                    }
                ]
            }
        }
    }
}
```

**Example Error Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "fulfillment_address_change_request_1",
    "result": {
        "ucp": { "version": "draft", "status": "error" },
        "messages": [
            {
                "type": "error",
                "code": "abort_error",
                "content": "User cancelled address selection.",
                "severity": "recoverable"
            }
        ]
    }
}
```

### Address Format

The address object uses the UCP [PostalAddress](/draft/specification/reference/#postal-address) format:

### Postal Address

| Name             | Type   | Requirement | Description                                                                                                                                                                                                                               |
| ---------------- | ------ | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| extended_address | string | Optional    | An address extension such as an apartment number, C/O or alternative name.                                                                                                                                                                |
| street_address   | string | Optional    | The street address.                                                                                                                                                                                                                       |
| address_locality | string | Optional    | The locality in which the street address is, and which is in the region. For example, Mountain View.                                                                                                                                      |
| address_region   | string | Optional    | The region in which the locality is, and which is in the country. Required for applicable countries (i.e. state in US, province in CA). For example, California or another appropriate first-level Administrative division.               |
| address_country  | string | Optional    | The country. Recommended to be in 2-letter ISO 3166-1 alpha-2 format, for example "US". For backward compatibility, a 3-letter ISO 3166-1 alpha-3 country code such as "SGP" or a full country name such as "Singapore" can also be used. |
| postal_code      | string | Optional    | The postal code. For example, 94043.                                                                                                                                                                                                      |
| first_name       | string | Optional    | Optional. First name of the contact associated with the address.                                                                                                                                                                          |
| last_name        | string | Optional    | Optional. Last name of the contact associated with the address.                                                                                                                                                                           |
| company          | string | Optional    | Optional. Name of the company or organization associated with the address.                                                                                                                                                                |
| phone_number     | string | Optional    | Optional. Phone number of the contact associated with the address.                                                                                                                                                                        |

## Window Extension

The window extension defines how the Embedded Checkout notifies the host when the buyer activates a link presented by the business. When a checkout URL includes `ec_delegate=window.open`, the host **MUST** handle every `ec.window.open_request` and acknowledge the request.

This is distinct from [Navigation Constraints](#navigation-constraints), which the Embedded Checkout enforces unconditionally to prevent navigation to unrelated pages.

### Window Overview & Host Choice

Window delegation allows for two different patterns:

**Option A: Host Delegates to Embedded Checkout** The host does NOT include `window.open` in `ec_delegate`. The Embedded Checkout handles link presentation using its own inline UI. This is the standard, non-delegated flow.

**Option B: Host Takes Control** The host includes `ec_delegate=window.open` in the Checkout URL, informing the Embedded Checkout to send `ec.window.open_request` when the buyer activates a link. When delegated:

**Embedded Checkout responsibilities**:

- **MUST** send `ec.window.open_request` when the buyer activates an HTTPS link presented by the business

**Host responsibilities**:

- **MUST** validate that the requested URL uses the `https` scheme
- **SHOULD** apply additional host security policies (e.g., verifying origins)
- **MUST** present the content to the buyer for every approved request (e.g., in a modal, new tab, or similar)
- **MUST** respond with a JSON-RPC success result when the request was processed, or a `window_open_rejected_error` error if host policy prevented the navigation
- **MAY** notify the buyer if the request was rejected

By accepting `window.open` delegation, the host assumes responsibility for handling the buyer's link interactions. The Embedded Checkout **MUST NOT** present its own UI for the link.

The `ec.window.open_request` payload contains only the URL. Hosts that need richer context (e.g., link type or label) **MAY** cross-reference the requested URL against the `checkout.links` array from the checkout session to obtain additional metadata.

### Window Message API Reference

#### `ec.window.open_request`

Requests the host to handle a link activated by the buyer within the checkout.

- **Direction:** Embedded Checkout → Host
- **Type:** Request
- **Payload:**
  - `url` (string, HTTPS URL, **REQUIRED**): The URL of the resource to present.

**Example Message:**

```json
{
    "jsonrpc": "2.0",
    "id": "window_1",
    "method": "ec.window.open_request",
    "params": {
        "url": "https://merchant.com/privacy-policy"
    }
}
```

- **Direction:** Host → Embedded Checkout
- **Type:** Response
- **Payload:**
  - `ucp`: UCP protocol metadata with `status: "success"`

**Example Success Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "window_1",
    "result": {
        "ucp": { "version": "draft", "status": "success" }
    }
}
```

**Example Error Response:**

```json
{
    "jsonrpc": "2.0",
    "id": "window_1",
    "result": {
        "ucp": { "version": "draft", "status": "error" },
        "messages": [
            {
                "type": "error",
                "code": "window_open_rejected_error",
                "content": "Window open rejected by host.",
                "severity": "unrecoverable"
            }
        ]
    }
}
```

## Security & Error Handling

### Error Codes

See [Embedded Protocol — Error Codes](https://ucp.dev/draft/specification/embedded-protocol/#error-codes) for the shared error codes. Embedded Checkout defines the following additional codes for delegation-specific scenarios:

| Code                         | Severity        | Description                                                                                                                                    |
| ---------------------------- | --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `not_allowed_error`          | `recoverable`   | The request was missing valid User Activation (see [Prevention of Unsolicited Payment Requests](#prevention-of-unsolicited-payment-requests)). |
| `window_open_rejected_error` | `unrecoverable` | Host policy prevented the navigation. The host **MAY** notify the buyer that their request was rejected.                                       |

For `not_allowed_error`, recovery requires a new [user activation](https://html.spec.whatwg.org/multipage/interaction.html#activation) gesture before re-attempting the delegation.

### Security for Web-Based Hosts

ECP inherits the shared EP security requirements for CSP, iframe sandboxing, credentialless iframes, and strict origin validation. See [Embedded Protocol — Security](https://ucp.dev/draft/specification/embedded-protocol/#security) for the full specification.

### Prevention of Unsolicited Payment Requests

**Vulnerability:** A malicious or compromised business could programmatically trigger `ec.payment.credential_request` without user interaction.

**Mitigation (Host-Controlled Execution):** To eliminate this risk, the host is designated as the sole trusted initiator of the payment execution. The host SHOULD display a User Confirmation UI before releasing the token. Silent tokenization is strictly PROHIBITED when the trigger originates from the Embedded Checkout.

## Schema Definitions

The following schemas define the data structures used within the Embedded Checkout protocol and its extensions.

### Checkout

The core object representing the current state of the transaction, including line items, totals, and buyer information.

| Name         | Type                                                                                         | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ------------ | -------------------------------------------------------------------------------------------- | ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ucp          | [UCP Checkout Response Schema](/draft/specification/reference/#ucp-response-checkout-schema) | **Required** | UCP metadata for checkout responses.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| id           | string                                                                                       | **Required** | Unique identifier of the checkout session.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| line_items   | Array\[[Line Item Response](/draft/specification/shopping/checkout/#line-item)\]             | **Required** | List of line items being checked out. In create requests, the Platform MUST include line_items or cart_id and MAY include both. The Platform MUST include line_items in update requests and omits it from complete requests. The Business MUST include line_items in checkout responses.                                                                                                                                                                                                                                                                                                                                                                                |
| buyer        | [Buyer](/draft/specification/shopping/checkout/#buyer)                                       | Optional     | Representation of the buyer.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| context      | [Context](/draft/specification/reference/#context)                                           | Optional     | Provisional buyer signals for relevance and localization—not authoritative data. Businesses SHOULD use these values when verified inputs (e.g., shipping address) are absent, and MAY ignore or down-rank them if inconsistent with higher-confidence signals (authenticated account, risk detection) or regulatory constraints (export controls). Eligibility and policy enforcement MUST occur at checkout time using binding transaction data. Context SHOULD be non-identifying and can be disclosed progressively—coarse signals early, finer resolution as the session progresses. Higher-resolution data (shipping address, billing address) supersedes context. |
| signals      | [Signals](/draft/specification/reference/#signals)                                           | Optional     | Environment data provided by the platform to support authorization and abuse prevention. Values MUST NOT be buyer-asserted claims — platforms provide signals based on direct observation or independently verifiable third-party attestations. All signal keys MUST use reverse-domain naming to ensure provenance and prevent collisions when multiple extensions contribute to the shared namespace.                                                                                                                                                                                                                                                                 |
| attribution  | [Attribution](/draft/specification/shopping/checkout/#attribution)                           | Optional     | Platform-emitted referral and conversion-event context — campaign identifiers, click IDs, source/medium markers, etc. The same parameters platforms communicate via URL query parameters in browser-based flows.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| status       | string                                                                                       | **Required** | Checkout state indicating the current phase and required processing. See Checkout Status lifecycle documentation for state transition details. **Enum:** `incomplete`, `requires_escalation`, `ready_for_complete`, `complete_in_progress`, `completed`, `canceled`                                                                                                                                                                                                                                                                                                                                                                                                     |
| currency     | string                                                                                       | **Required** | ISO 4217 currency code reflecting the merchant's market determination. Derived from address, context, and geo IP—buyers provide signals, merchants determine currency.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| totals       | [Totals](/draft/specification/reference/#totals)                                             | **Required** | Different cart totals.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| actions      | [Actions](/draft/specification/reference/#actions)                                           | Optional     | Outstanding extension-defined Actions for this checkout.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| messages     | Array\[[Message](/draft/specification/reference/#message)\]                                  | Optional     | List of messages with error and info about the checkout session state.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| links        | Array\[[Link](/draft/specification/reference/#link)\]                                        | **Required** | Links to be displayed by the platform (Privacy Policy, TOS). Mandatory for legal compliance.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| policies     | Array\[[Policy](/draft/specification/reference/#policy)\]                                    | Optional     | Policies (e.g., return/refund terms) that apply to the items in this checkout. `applies_to` targets are relative to the response root; when absent or empty, refer to the URLs in `links[]`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| expires_at   | string                                                                                       | Optional     | RFC 3339 expiry timestamp. Default TTL is 6 hours from creation if not sent.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| continue_url | [Https Url](/draft/specification/reference/#https-url)                                       | Optional     | URL for checkout handoff and session recovery. MUST be provided when status is requires_escalation. See specification for format and availability requirements.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| payment      | [Payment](/draft/specification/reference/#payment)                                           | Optional     | Payment configuration containing handlers.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| order        | [Order Confirmation](/draft/specification/shopping/checkout/#order-confirmation)             | Optional     | Details about an order created for this checkout session.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |

### Order

The object returned upon successful completion of a checkout, containing confirmation details.

| Name          | Type                                                                                   | Requirement  | Description                                                                                                                                                        |
| ------------- | -------------------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ucp           | [UCP Order Response Schema](/draft/specification/reference/#ucp-response-order-schema) | **Required** | UCP metadata for order responses. No payment handlers needed post-purchase.                                                                                        |
| id            | string                                                                                 | **Required** | Unique order identifier.                                                                                                                                           |
| label         | string                                                                                 | Optional     | Human-readable label for identifying the order. MUST only be provided by the business.                                                                             |
| checkout_id   | string                                                                                 | **Required** | Associated checkout ID for reconciliation.                                                                                                                         |
| permalink_url | [Https Url](/draft/specification/reference/#https-url)                                 | **Required** | Permalink to access the order on merchant site.                                                                                                                    |
| line_items    | Array\[[Order Line Item](/draft/specification/shopping/order/#order-line-item)\]       | **Required** | Line items representing what was purchased — can change post-order via edits or exchanges.                                                                         |
| fulfillment   | [Order Fulfillment](#order-fulfillment)                                                | **Required** | Fulfillment data: buyer expectations and what actually happened.                                                                                                   |
| adjustments   | Array\[[Adjustment](/draft/specification/shopping/order/#adjustment)\]                 | Optional     | Post-order events (refunds, returns, credits, disputes, cancellations, etc.) that exist independently of fulfillment.                                              |
| currency      | string                                                                                 | **Required** | ISO 4217 currency code. MUST match the currency from the originating checkout session.                                                                             |
| totals        | [Totals](/draft/specification/reference/#totals)                                       | **Required** | Different totals for the order.                                                                                                                                    |
| policies      | Array\[[Policy](/draft/specification/reference/#policy)\]                              | Optional     | Snapshot of the policies that applied to the items at checkout, captured on the order as a durable record. `applies_to` targets are relative to the response root. |
| messages      | Array\[[Message](/draft/specification/reference/#message)\]                            | Optional     | Business outcome messages (errors, warnings, informational). Present when the business needs to communicate status or issues to the platform.                      |
| attribution   | [Attribution](/draft/specification/shopping/checkout/#attribution)                     | Optional     | Snapshot of the attribution associated with the originating checkout. Read-only on the order.                                                                      |

#### Order Fulfillment

| Name         | Type                                                                                 | Requirement | Description                                                                                                      |
| ------------ | ------------------------------------------------------------------------------------ | ----------- | ---------------------------------------------------------------------------------------------------------------- |
| expectations | Array\[[Expectation](/draft/specification/shopping/order/#expectation)\]             | Optional    | Buyer-facing groups representing when/how items will be delivered. Can be split, merged, or adjusted post-order. |
| events       | Array\[[Fulfillment Event](/draft/specification/shopping/order/#fulfillment-event)\] | Optional    | Append-only event log of actual shipments. Each event references line items by ID.                               |

### Payment

| Name        | Type                                                                                                                                      | Requirement | Description                                                                                                                                                                                                                |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| instruments | Array\[[Payment Instrument Selected Payment Instrument](/draft/specification/reference/#payment-instrument-selected-payment-instrument)\] | Optional    | The payment instruments available for this payment. Each instrument is associated with a specific handler via the handler_id field. Handlers can extend the base payment_instrument schema to add handler-specific fields. |

### Payment Instrument

Represents a specific method of payment (e.g., a specific credit card, bank account, or wallet credential) available to the buyer.

| Name            | Type                                                                     | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                           |
| --------------- | ------------------------------------------------------------------------ | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id              | string                                                                   | **Required** | A unique identifier for this instrument instance. Typically assigned by the platform for instruments it collects. For a business-owned saved instrument returned on an identity-linked response, this identifier is assigned by the business; the platform MUST treat it as an opaque, business-scoped reference, and the business resolves it server-side when the buyer selects it. |
| handler_id      | string                                                                   | **Required** | The unique identifier for the handler instance that produced this instrument. This corresponds to the 'id' field in the Payment Handler definition.                                                                                                                                                                                                                                   |
| type            | string                                                                   | **Required** | The broad category of the instrument (e.g., 'card', 'tokenized_card'). Specific schemas will constrain this to a constant value.                                                                                                                                                                                                                                                      |
| billing_address | [Postal Address](/draft/specification/reference/#postal-address)         | Optional     | The billing address associated with this payment method.                                                                                                                                                                                                                                                                                                                              |
| credential      | [Payment Credential](/draft/specification/reference/#payment-credential) | Optional     | The payment credential for this instrument. Sent from platform to business only; businesses do not return it in responses.                                                                                                                                                                                                                                                            |
| display         | object                                                                   | Optional     | Display information for this payment instrument. Each payment instrument schema defines its specific display properties, as outlined by the payment handler.                                                                                                                                                                                                                          |

#### Selected Payment Instrument

A payment instrument with selection state.

| Name            | Type                                                                     | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                           |
| --------------- | ------------------------------------------------------------------------ | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id              | string                                                                   | **Required** | A unique identifier for this instrument instance. Typically assigned by the platform for instruments it collects. For a business-owned saved instrument returned on an identity-linked response, this identifier is assigned by the business; the platform MUST treat it as an opaque, business-scoped reference, and the business resolves it server-side when the buyer selects it. |
| handler_id      | string                                                                   | **Required** | The unique identifier for the handler instance that produced this instrument. This corresponds to the 'id' field in the Payment Handler definition.                                                                                                                                                                                                                                   |
| type            | string                                                                   | **Required** | The broad category of the instrument (e.g., 'card', 'tokenized_card'). Specific schemas will constrain this to a constant value.                                                                                                                                                                                                                                                      |
| billing_address | [Postal Address](/draft/specification/reference/#postal-address)         | Optional     | The billing address associated with this payment method.                                                                                                                                                                                                                                                                                                                              |
| credential      | [Payment Credential](/draft/specification/reference/#payment-credential) | Optional     | The payment credential for this instrument. Sent from platform to business only; businesses do not return it in responses.                                                                                                                                                                                                                                                            |
| display         | object                                                                   | Optional     | Display information for this payment instrument. Each payment instrument schema defines its specific display properties, as outlined by the payment handler.                                                                                                                                                                                                                          |
| selected        | boolean                                                                  | Optional     | Whether this instrument is selected by the user.                                                                                                                                                                                                                                                                                                                                      |

### Card Payment Instrument

| Name            | Type                                                                     | Requirement  | Description                                                                                                                                                                                                                                                                                                                                                                           |
| --------------- | ------------------------------------------------------------------------ | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| id              | string                                                                   | **Required** | A unique identifier for this instrument instance. Typically assigned by the platform for instruments it collects. For a business-owned saved instrument returned on an identity-linked response, this identifier is assigned by the business; the platform MUST treat it as an opaque, business-scoped reference, and the business resolves it server-side when the buyer selects it. |
| handler_id      | string                                                                   | **Required** | The unique identifier for the handler instance that produced this instrument. This corresponds to the 'id' field in the Payment Handler definition.                                                                                                                                                                                                                                   |
| type            | string                                                                   | **Required** | **Constant = card**. Indicates this is a card payment instrument. The broad category of the instrument (e.g., 'card', 'tokenized_card'). Specific schemas will constrain this to a constant value.                                                                                                                                                                                    |
| billing_address | [Postal Address](/draft/specification/reference/#postal-address)         | Optional     | The billing address associated with this payment method.                                                                                                                                                                                                                                                                                                                              |
| credential      | [Payment Credential](/draft/specification/reference/#payment-credential) | Optional     | The payment credential for this instrument. Sent from platform to business only; businesses do not return it in responses.                                                                                                                                                                                                                                                            |
| display         | [Card Payment Instrument Display](#card-payment-instrument-display)      | Optional     | Display information for this card payment instrument. Display information for this payment instrument. Each payment instrument schema defines its specific display properties, as outlined by the payment handler.                                                                                                                                                                    |
| network         | string                                                                   | Optional     | Card network elected for this transaction, typically a co-badged selection. When present, the business MAY decline if the card cannot route over it and MUST NOT substitute another.                                                                                                                                                                                                  |

#### Card Payment Instrument Display

| Name         | Type                                                   | Requirement | Description                                                                                                          |
| ------------ | ------------------------------------------------------ | ----------- | -------------------------------------------------------------------------------------------------------------------- |
| brand        | string                                                 | Optional    | The card brand/network shown to the buyer (e.g., visa, mastercard, amex). Presentational only.                       |
| last_digits  | string                                                 | Optional    | Last 4 digits of the card number.                                                                                    |
| expiry_month | integer                                                | Optional    | The month of the card's expiration date (1-12).                                                                      |
| expiry_year  | integer                                                | Optional    | The year of the card's expiration date.                                                                              |
| description  | string                                                 | Optional    | An optional rich text description of the card to display to the user (e.g., 'Visa ending in 1234, expires 12/2025'). |
| card_art     | [Https Url](/draft/specification/reference/#https-url) | Optional    | An optional URI to a rich image representing the card (e.g., card art provided by the issuer).                       |

### Payment Credential

| Name | Type   | Requirement  | Description                                                                                  |
| ---- | ------ | ------------ | -------------------------------------------------------------------------------------------- |
| type | string | **Required** | The credential type discriminator. Specific schemas will constrain this to a constant value. |

### Token Credential

| Name | Type   | Requirement  | Description                                                                                                                                                             |
| ---- | ------ | ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| type | string | **Required** | The specific type of token produced by the handler (e.g., 'stripe_token'). The credential type discriminator. Specific schemas will constrain this to a constant value. |

### Card Credential

| Name             | Type    | Requirement  | Description                                                                                                                                                                                                          |
| ---------------- | ------- | ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| type             | string  | **Required** | **Constant = card**. The credential type identifier for card credentials. The credential type discriminator. Specific schemas will constrain this to a constant value.                                               |
| card_number_type | string  | **Required** | Deprecated: the credential type now carries this distinction. The type of card number. Network tokens are preferred with fallback to FPAN. See PCI Scope for more details. **Enum:** `fpan`, `network_token`, `dpan` |
| number           | string  | Optional     | Card number.                                                                                                                                                                                                         |
| expiry_month     | integer | Optional     | The month of the card's expiration date (1-12).                                                                                                                                                                      |
| expiry_year      | integer | Optional     | The year of the card's expiration date.                                                                                                                                                                              |
| name             | string  | Optional     | Cardholder name.                                                                                                                                                                                                     |
| cvc              | string  | Optional     | Card CVC number.                                                                                                                                                                                                     |
| cryptogram       | string  | Optional     | Cryptogram provided with network tokens.                                                                                                                                                                             |
| eci_value        | string  | Optional     | Electronic Commerce Indicator / Security Level Indicator provided with network tokens.                                                                                                                               |

### Payment Handler

Represents the processor or wallet provider responsible for authenticating and processing a specific payment instrument (e.g., Google Pay, Stripe, or a Bank App).

Handler reference in responses. May include full config state for runtime usage of the handler.

| Name                  | Type                                                                                                  | Requirement  | Description                                                                                                                                                            |
| --------------------- | ----------------------------------------------------------------------------------------------------- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| version               | string                                                                                                | **Required** | Entity version in YYYY-MM-DD format.                                                                                                                                   |
| spec                  | [Https Url](/draft/specification/reference/#https-url)                                                | Optional     | URL to human-readable specification document.                                                                                                                          |
| schema                | [Https Url](/draft/specification/reference/#https-url)                                                | Optional     | URL to the machine-readable definition for this entity. For payment handlers, this is a JSON Schema defining handler configuration, instrument, and credential shapes. |
| id                    | string                                                                                                | **Required** | Unique identifier for this entity instance. Used to disambiguate when multiple instances exist.                                                                        |
| config                | object                                                                                                | Optional     | Entity-specific configuration. Structure defined by each entity's schema.                                                                                              |
| available_instruments | Array\[[Available Payment Instrument](/draft/specification/reference/#available-payment-instrument)\] | Optional     | Instrument types this handler supports, with optional constraints. When absent, every instrument should be considered available.                                       |
