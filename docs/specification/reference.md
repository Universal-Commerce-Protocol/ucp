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

# Schema Reference

This page provides a reference for all the capability data models and types used
within the UCP.

## Capability Schemas

{{ auto_generate_schema_reference('.', 'reference', include_extensions=False, base_dir='source/schemas/common') }}

{{ auto_generate_schema_reference('.', 'reference', include_extensions=False, base_dir='source/schemas/shopping') }}

{{ auto_generate_schema_reference('.', 'reference', include_extensions=False, base_dir='source/schemas/lodging') }}

{{ auto_generate_schema_reference('.', 'reference', include_extensions=False, base_dir='source/schemas/food') }}

### Location Search Response {: #location-search-search-response }

{{ extension_schema_fields('common/location_search.json#/$defs/search_response', 'reference') }}

### Location Lookup Response {: #location-lookup-lookup-response }

{{ extension_schema_fields('common/location_lookup.json#/$defs/lookup_response', 'reference') }}

### Ask Response {: #ask-ask-response }

{{ extension_schema_fields('common/ask.json#/$defs/ask_response', 'reference') }}

## Type Schemas

{{ auto_generate_schema_reference('types', 'reference', include_extensions=False, base_dir='source/schemas/common') }}

{{ auto_generate_schema_reference('types', 'reference', include_extensions=False, base_dir='source/schemas/shopping') }}

{{ auto_generate_schema_reference('types', 'reference', include_extensions=False, base_dir='source/schemas/lodging') }}

{{ auto_generate_schema_reference('types', 'reference', include_extensions=False, base_dir='source/schemas/food') }}

### Selected Payment Instrument {: #payment-instrument-selected-payment-instrument }

{{ extension_schema_fields('types/payment_instrument.json#/$defs/selected_payment_instrument', 'reference', direction='request') }}

### Pagination Request {: #pagination-request }

{{ extension_schema_fields('types/pagination.json#/$defs/request', 'reference') }}

### Pagination Response {: #pagination-response }

{{ extension_schema_fields('types/pagination.json#/$defs/response', 'reference') }}

### Error Code {: #error-code }

{{ schema_fields('types/error_code', 'reference') }}

### Warning Code {: #warning-code }

{{ schema_fields('types/warning_code', 'reference') }}

### Info Code {: #info-code }

{{ schema_fields('types/info_code', 'reference') }}

## Extension Schemas

{{ auto_generate_schema_reference('.', 'reference', include_capability=False, base_dir='source/schemas/common') }}

{{ auto_generate_schema_reference('.', 'reference', include_capability=False, base_dir='source/schemas/shopping') }}

{{ auto_generate_schema_reference('.', 'reference', include_capability=False, base_dir='source/schemas/lodging') }}

{{ auto_generate_schema_reference('.', 'reference', include_capability=False, base_dir='source/schemas/food') }}

## UCP Metadata <span id="services"></span> <span id="ap2-checkout-response"></span> <span id="ap2-complete-request"></span>

The following schemas define the structure of UCP metadata used in discovery
and responses.

### Platform Discovery Profile

The top-level structure of a platform profile document (hosted at a URI advertised by the platform).

{{ extension_schema_fields('ucp.json#/$defs/platform_schema', 'reference') }}

### Business Discovery Profile

The top-level structure of a business discovery document (`/.well-known/ucp`).

{{ extension_schema_fields('ucp.json#/$defs/business_schema', 'reference') }}

### Checkout Response Metadata {: #ucp-response-checkout-schema }

The `ucp` object included in checkout responses.

{{ extension_schema_fields('ucp.json#/$defs/response_checkout_schema', 'reference') }}

### Cart Response Metadata {: #ucp-response-cart-schema }

The `ucp` object included in cart responses.

{{ extension_schema_fields('ucp.json#/$defs/response_cart_schema', 'reference') }}

### Catalog Response Metadata {: #ucp-response-catalog-schema }

The `ucp` object included in catalog responses.

{{ extension_schema_fields('ucp.json#/$defs/response_catalog_schema', 'reference') }}

### Order Response Metadata {: #ucp-response-order-schema }

The `ucp` object included in order responses or events.

{{ extension_schema_fields('ucp.json#/$defs/response_order_schema', 'reference') }}

### Location Response Metadata {: #ucp-response-location-schema }

The `ucp` object included in location responses.

{{ extension_schema_fields('ucp.json#/$defs/response_location_schema', 'reference') }}

### Booking Response Metadata {: #ucp-response-booking-schema }

The `ucp` object included in booking responses.

{{ extension_schema_fields('ucp.json#/$defs/response_booking_schema', 'reference') }}

### Identity Response Metadata {: #ucp-response-identity-schema }

The `ucp` object included in identity responses.

{{ extension_schema_fields('ucp.json#/$defs/response_identity_schema', 'reference') }}

### Capability

This object describes a single capability or extension. It appears in the
`capabilities` array in discovery profiles and responses, with slightly
different required fields in each context.

#### Capability (Discovery) {: #discovery }

As seen in discovery profiles.

{{ extension_schema_fields('capability.json#/$defs/platform_schema', 'reference') }}

#### Capability (Response) {: #response }

As seen in response messages.

{{ extension_schema_fields('capability.json#/$defs/response_schema', 'reference') }}
