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

# Catalog - MCP Binding

This document specifies the Model Context Protocol (MCP) binding for the
[Catalog Capability](index.md).

## Protocol Fundamentals

### Discovery

Businesses advertise MCP transport availability through their UCP profile at
`/.well-known/ucp`.

<!-- ucp:example schema=profile def=business_schema -->
```json
{
  "ucp": {
    "version": "{{ ucp_version }}",
    "services": {
      "dev.ucp.shopping": [
        {
          "version": "{{ ucp_version }}",
          "spec": "https://ucp.dev/{{ ucp_version }}/specification/overview",
          "transport": "mcp",
          "schema": "https://ucp.dev/{{ ucp_version }}/services/shopping/mcp.openrpc.json",
          "endpoint": "https://business.example.com/ucp/mcp"
        }
      ]
    },
    "capabilities": {
      "dev.ucp.shopping.catalog.search": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/catalog/search",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/catalog_search.json"
      }],
      "dev.ucp.shopping.catalog.lookup": [{
        "version": "{{ ucp_version }}",
        "spec": "https://ucp.dev/{{ ucp_version }}/specification/shopping/catalog/lookup",
        "schema": "https://ucp.dev/{{ ucp_version }}/schemas/shopping/catalog_lookup.json"
      }]
    },
    "payment_handlers": {}
  }
}
```

### Request Metadata

MCP clients **MUST** include a `meta` object in every request containing
protocol metadata:

<!-- ucp:example schema=shopping/catalog_search op=search direction=request extract=$.params.arguments.catalog -->
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "search_catalog",
    "arguments": {
      "meta": {
        "ucp-agent": {
          "profile": "https://platform.example/profiles/v2026-01/shopping-agent.json"
        }
      },
      "catalog": {
        "query": "blue running shoes",
        "context": {
          "address_country": "US",
          "intent": "looking for comfortable everyday shoes"
        }
      }
    }
  }
}
```

The `meta["ucp-agent"]` field is **required** on all requests to enable
version compatibility checking and capability negotiation.

## Tools

| Tool | Capability | Description |
| :--- | :--- | :--- |
| `search_catalog` | [Search](search.md) | Search for products. |
| `lookup_catalog` | [Lookup](lookup.md) | Lookup one or more products or variants by identifier. |
| `get_product` | [Lookup](lookup.md#get-product-get_product) | Get full product detail by identifier. |

### `search_catalog`

Maps to the [Catalog Search](search.md) capability.

#### Search Request

{{ extension_schema_fields(
  'catalog_search.json#/$defs/search_request', 'shopping/catalog/mcp'
) }}

### Search Response

{{ extension_schema_fields(
  'catalog_search.json#/$defs/search_response', 'shopping/catalog/mcp'
) }}

#### Search Example

=== "Request"

    <!-- ucp:example schema=shopping/catalog_search op=search direction=request extract=$.params.arguments.catalog -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 1,
      "method": "tools/call",
      "params": {
        "name": "search_catalog",
        "arguments": {
          "meta": {
            "ucp-agent": {
              "profile": "https://platform.example/profiles/v2026-01/shopping-agent.json"
            }
          },
          "catalog": {
            "query": "blue running shoes",
            "context": {
              "address_country": "US",
              "address_region": "CA",
              "intent": "looking for comfortable everyday shoes"
            },
            "filters": {
              "categories": ["Footwear"],
              "price": {
                "max": 15000
              }
            },
            "pagination": {
              "limit": 20
            }
          }
        }
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/catalog_search op=search direction=response extract=$.result.structuredContent -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 1,
      "result": {
        "structuredContent": {
          "ucp": {
            "version": "{{ ucp_version }}",
            "capabilities": {
              "dev.ucp.shopping.catalog.search": [
                {"version": "{{ ucp_version }}"}
              ]
            }
          },
          "products": [
            {
              "id": "prod_abc123",
              "handle": "blue-runner-pro",
              "title": "Blue Runner Pro",
              "description": {
                "plain": "Lightweight running shoes with responsive cushioning."
              },
              "url": "https://business.example.com/products/blue-runner-pro",
              "categories": [
                { "value": "187", "taxonomy": "google_product_category" },
                { "value": "aa-8-1", "taxonomy": "shopify" },
                { "value": "Footwear > Running", "taxonomy": "merchant" }
              ],
              "price_range": {
                "min": { "amount": 12000, "currency": "USD" },
                "max": { "amount": 12000, "currency": "USD" }
              },
              "media": [
                {
                  "type": "image",
                  "url": "https://cdn.example.com/products/blue-runner-pro.jpg",
                  "alt_text": "Blue Runner Pro running shoes"
                }
              ],
              "options": [
                {
                  "name": "Size",
                  "values": [
                    {"label": "8"},
                    {"label": "9"},
                    {"label": "10"},
                    {"label": "11"},
                    {"label": "12"}
                  ]
                }
              ],
              "variants": [
                {
                  "id": "prod_abc123_size10",
                  "sku": "BRP-BLU-10",
                  "title": "Size 10",
                  "description": { "plain": "Size 10 variant" },
                  "price": { "amount": 12000, "currency": "USD" },
                  "availability": { "available": true },
                  "options": [
                    { "name": "Size", "label": "10" }
                  ],
                  "tags": ["running", "road", "neutral"],
                  "seller": {
                    "name": "Example Store",
                    "links": [
                      {
                        "type": "refund_policy",
                        "url": "https://business.example.com/refunds"
                      }
                    ]
                  }
                }
              ],
              "rating": {
                "value": 4.5,
                "scale_max": 5,
                "count": 128
              },
              "metadata": {
                "collection": "Winter 2026",
                "technology": {
                  "midsole": "React foam",
                  "outsole": "Continental rubber"
                }
              }
            }
          ],
          "pagination": {
            "cursor": "eyJwYWdlIjoxfQ==",
            "has_next_page": true,
            "total_count": 47
          }
        }
      }
    }
    ```

### `lookup_catalog`

Maps to the [Catalog Lookup](lookup.md) capability. See capability documentation
for supported identifiers, resolution behavior, and client correlation requirements.

The `catalog.ids` parameter accepts an array of identifiers and optional context.

#### Lookup Request

{{ extension_schema_fields(
  'catalog_lookup.json#/$defs/lookup_request', 'shopping/catalog/mcp'
) }}

### Lookup Response

{{ extension_schema_fields(
  'catalog_lookup.json#/$defs/lookup_response', 'shopping/catalog/mcp'
) }}

#### Lookup Example

=== "Request"

    <!-- ucp:example schema=shopping/catalog_lookup op=lookup direction=request extract=$.params.arguments.catalog -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 2,
      "method": "tools/call",
      "params": {
        "name": "lookup_catalog",
        "arguments": {
          "meta": {
            "ucp-agent": {
              "profile": "https://platform.example/profiles/v2026-01/shopping-agent.json"
            }
          },
          "catalog": {
            "ids": ["prod_abc123", "var_xyz789"],
            "context": {
              "address_country": "US"
            }
          }
        }
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/catalog_lookup op=lookup direction=response extract=$.result.structuredContent -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 2,
      "result": {
        "structuredContent": {
          "ucp": {
            "version": "{{ ucp_version }}",
            "capabilities": {
              "dev.ucp.shopping.catalog.lookup": [
                {"version": "{{ ucp_version }}"}
              ]
            }
          },
          "products": [
            {
              "id": "prod_abc123",
              "title": "Blue Runner Pro",
              "description": {
                "plain": "Lightweight running shoes with responsive cushioning."
              },
              "price_range": {
                "min": { "amount": 12000, "currency": "USD" },
                "max": { "amount": 12000, "currency": "USD" }
              },
              "variants": [
                {
                  "id": "prod_abc123_size10",
                  "sku": "BRP-BLU-10",
                  "title": "Size 10",
                  "description": { "plain": "Size 10 variant" },
                  "price": { "amount": 12000, "currency": "USD" },
                  "availability": { "available": true },
                  "inputs": [
                    { "id": "prod_abc123", "match": "featured" }
                  ],
                  "tags": ["running", "road", "neutral"],
                  "seller": {
                    "name": "Example Store",
                    "links": [
                      {
                        "type": "refund_policy",
                        "url": "https://business.example.com/policies/refunds"
                      }
                    ]
                  }
                }
              ],
              "metadata": {
                "collection": "Winter 2026",
                "technology": {
                  "midsole": "React foam",
                  "outsole": "Continental rubber"
                }
              }
            },
            {
              "id": "prod_def456",
              "title": "Trail Master X",
              "description": {
                "plain": "Rugged trail running shoes with aggressive tread."
              },
              "price_range": {
                "min": { "amount": 15000, "currency": "USD" },
                "max": { "amount": 15000, "currency": "USD" }
              },
              "variants": [
                {
                  "id": "var_xyz789",
                  "sku": "TMX-GRN-11",
                  "title": "Size 11 - Green",
                  "description": { "plain": "Size 11 Green variant" },
                  "price": { "amount": 15000, "currency": "USD" },
                  "availability": { "available": true },
                  "inputs": [
                    { "id": "var_xyz789", "match": "exact" }
                  ],
                  "tags": ["trail", "waterproof"],
                  "seller": {
                    "name": "Example Store"
                  }
                }
              ]
            }
          ]
        }
      }
    }
    ```

#### Partial Success

When some identifiers are not found, the response includes the found products. The
response MAY include informational messages indicating which identifiers were not found.

<!-- ucp:example schema=shopping/catalog_lookup op=lookup extract=$.result.structuredContent -->
```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "structuredContent": {
      "ucp": {
        "version": "{{ ucp_version }}",
        "capabilities": {
          "dev.ucp.shopping.catalog.lookup": [
            {"version": "{{ ucp_version }}"}
          ]
        }
      },
      "products": [
        {
          "id": "prod_abc123",
          "title": "Blue Runner Pro",
          "description": {
            "plain": "A comfortable everyday running shoe."
          },
          "price_range": {
            "min": { "amount": 12000, "currency": "USD" },
            "max": { "amount": 12000, "currency": "USD" }
          },
          "variants": [ ... ]
        }
      ],
      "messages": [
        {
          "type": "info",
          "code": "not_found",
          "content": "prod_notfound1"
        },
        {
          "type": "info",
          "code": "not_found",
          "content": "prod_notfound2"
        }
      ]
    }
  }
}
```

### `get_product`

Maps to the [Catalog Lookup](lookup.md#get-product-get_product) capability. Returns a singular
`product` object for full product detail with interactive option selection.

#### Get Product Request

{{ extension_schema_fields(
  'catalog_lookup.json#/$defs/get_product_request', 'shopping/catalog/mcp'
) }}

#### Get Product Response

{{ extension_schema_fields(
  'catalog_lookup.json#/$defs/get_product_response', 'shopping/catalog/mcp'
) }}

#### Get Product Example

=== "Request"

    <!-- ucp:example schema=shopping/catalog_lookup op=get_product direction=request extract=$.params.arguments.catalog -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 3,
      "method": "tools/call",
      "params": {
        "name": "get_product",
        "arguments": {
          "meta": {
            "ucp-agent": {
              "profile": "https://platform.example/profiles/v2026-01/shopping-agent.json"
            }
          },
          "catalog": {
            "id": "prod_abc123",
            "selected": [
              { "name": "Color", "label": "Blue" }
            ],
            "preferences": ["Color", "Size"],
            "context": {
              "address_country": "US"
            }
          }
        }
      }
    }
    ```

=== "Response"

    <!-- ucp:example schema=shopping/catalog_lookup op=get_product direction=response extract=$.result.structuredContent -->
    ```json
    {
      "jsonrpc": "2.0",
      "id": 3,
      "result": {
        "structuredContent": {
          "ucp": {
            "version": "{{ ucp_version }}",
            "capabilities": {
              "dev.ucp.shopping.catalog.lookup": [
                {"version": "{{ ucp_version }}"}
              ]
            }
          },
          "product": {
            "id": "prod_abc123",
            "handle": "runner-pro",
            "title": "Runner Pro",
            "description": {
              "plain": "Lightweight running shoes with responsive cushioning."
            },
            "url": "https://business.example.com/products/runner-pro",
            "price_range": {
              "min": { "amount": 12000, "currency": "USD" },
              "max": { "amount": 15000, "currency": "USD" }
            },
            "media": [
              {
                "type": "image",
                "url": "https://cdn.example.com/products/runner-pro-blue.jpg",
                "alt_text": "Runner Pro in Blue",
                "width": 1600,
                "height": 1600,
                "sources": [
                  {
                    "url": "https://cdn.example.com/products/runner-pro-blue.avif",
                    "mime_type": "image/avif",
                    "format": "avif",
                    "width": 1600,
                    "height": 1600
                  },
                  {
                    "url": "https://cdn.example.com/products/runner-pro-blue.jpg",
                    "mime_type": "image/jpeg",
                    "format": "jpg",
                    "width": 1600,
                    "height": 1600
                  }
                ]
              },
              {
                "type": "video",
                "url": "https://cdn.example.com/products/runner-pro-demo-720p.mp4",
                "name": "Runner Pro flex demo",
                "alt_text": "Runner Pro shoe flexing to show sole cushioning",
                "duration": 24,
                "preview": {
                  "url": "https://cdn.example.com/products/runner-pro-demo-poster.jpg",
                  "width": 1280,
                  "height": 720
                },
                "sources": [
                  {
                    "url": "https://cdn.example.com/products/runner-pro-demo-720p.mp4",
                    "mime_type": "video/mp4",
                    "format": "mp4",
                    "width": 1280,
                    "height": 720,
                    "filesize": 4200000
                  },
                  {
                    "url": "https://cdn.example.com/products/runner-pro-demo-1080p.mp4",
                    "mime_type": "video/mp4",
                    "format": "mp4",
                    "width": 1920,
                    "height": 1080,
                    "filesize": 8480000
                  },
                  {
                    "url": "https://cdn.example.com/products/runner-pro-demo.m3u8",
                    "mime_type": "application/vnd.apple.mpegurl",
                    "format": "m3u8"
                  }
                ]
              },
              {
                "type": "model_3d",
                "url": "https://cdn.example.com/products/runner-pro.glb",
                "alt_text": "Runner Pro 3D model",
                "preview": {
                  "url": "https://cdn.example.com/products/runner-pro-3d-thumb.jpg"
                },
                "sources": [
                  {
                    "url": "https://cdn.example.com/products/runner-pro.glb",
                    "mime_type": "model/gltf-binary",
                    "format": "glb",
                    "filesize": 4200000
                  },
                  {
                    "url": "https://cdn.example.com/products/runner-pro.usdz",
                    "mime_type": "model/vnd.usdz+zip",
                    "format": "usdz",
                    "filesize": 5100000
                  }
                ]
              },
              {
                "type": "external_video",
                "url": "https://videos.example.com/embed/123",
                "name": "Runner Pro trail review",
                "alt_text": "Reviewer running a trail in the Runner Pro",
                "duration": 212,
                "preview": {
                  "url": "https://cdn.example.com/products/runner-pro-review-poster.jpg",
                  "width": 1280,
                  "height": 720
                }
              }
            ],
            "options": [
              {
                "name": "Color",
                "values": [
                  {
                    "label": "Blue",
                    "available": true,
                    "exists": true,
                    "swatch": {"color": "#1F4E9C"}
                  },
                  {
                    "label": "Red",
                    "available": true,
                    "exists": true,
                    "swatch": {"color": "#C62828"}
                  },
                  {
                    "label": "Green",
                    "available": false,
                    "exists": true,
                    "swatch": {
                      "color": "#2E7D32",
                      "image_url": "https://cdn.example.com/swatches/runner-pro-green.jpg"
                    }
                  }
                ]
              },
              {
                "name": "Size",
                "values": [
                  {"label": "8", "available": true, "exists": true},
                  {"label": "9", "available": true, "exists": true},
                  {"label": "10", "available": true, "exists": true},
                  {"label": "11", "available": false, "exists": false},
                  {"label": "12", "available": true, "exists": true}
                ]
              }
            ],
            "selected": [
              { "name": "Color", "label": "Blue" }
            ],
            "variants": [
              {
                "id": "prod_abc123_blu_10",
                "sku": "BRP-BLU-10",
                "title": "Blue, Size 10",
                "description": { "plain": "Blue, Size 10" },
                "price": { "amount": 12000, "currency": "USD" },
                "availability": { "available": true },
                "options": [
                  { "name": "Color", "label": "Blue" },
                  { "name": "Size", "label": "10" }
                ]
              },
              {
                "id": "prod_abc123_blu_12",
                "sku": "BRP-BLU-12",
                "title": "Blue, Size 12",
                "description": { "plain": "Blue, Size 12" },
                "price": { "amount": 15000, "currency": "USD" },
                "availability": { "available": true },
                "options": [
                  { "name": "Color", "label": "Blue" },
                  { "name": "Size", "label": "12" }
                ]
              }
            ],
            "rating": {
              "value": 4.5,
              "scale_max": 5,
              "count": 128
            }
          }
        }
      }
    }
    ```

#### Product Not Found

When the identifier does not resolve to a product, the server returns a
successful JSON-RPC result with `ucp.status: "error"` and a descriptive
message. This is an application outcome, not a transport error.

<!-- ucp:example schema=common/types/error_response op=read direction=response extract=$.result.structuredContent -->
```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "structuredContent": {
      "ucp": {
        "version": "{{ ucp_version }}",
        "status": "error",
        "capabilities": {
          "dev.ucp.shopping.catalog.lookup": [
            {"version": "{{ ucp_version }}"}
          ]
        }
      },
      "messages": [
        {
          "type": "error",
          "code": "not_found",
          "content": "Product not found: prod_invalid",
          "severity": "unrecoverable"
        }
      ]
    }
  }
}
```

## Error Handling

UCP uses a two-layer error model separating transport errors from business outcomes.

### Transport Errors

Transport-level failures (authentication, rate limiting, unavailability) that
prevent request processing are returned as JSON-RPC `error`. See the
[Core Specification](../../overview/index.md#error-codes) for the complete error code
registry and JSON-RPC error code mappings.

### Business Outcomes

All application-level outcomes return a successful JSON-RPC result with the UCP
envelope and optional `messages` array. See [Catalog Overview](index.md#messages-and-error-handling)
for message semantics and common scenarios.

#### Example: All Products Not Found

When all requested identifiers fail to resolve, the response contains an empty `products`
array. The response MAY include informational messages indicating which identifiers were
not found.

<!-- ucp:example schema=shopping/catalog_lookup op=lookup direction=response extract=$.result.structuredContent -->
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "structuredContent": {
      "ucp": {
        "version": "{{ ucp_version }}",
        "capabilities": {
          "dev.ucp.shopping.catalog.lookup": [
            {"version": "{{ ucp_version }}"}
          ]
        }
      },
      "products": [],
      "messages": [
        {
          "type": "info",
          "code": "not_found",
          "content": "prod_invalid"
        }
      ]
    }
  }
}
```

Business outcomes use the JSON-RPC `result` field with messages in the response
payload. See the [Partial Success](#partial-success) section for handling mixed
results.

## Entities

### Detail Product {: #detail-product }

{{ extension_schema_fields('catalog_lookup.json#/$defs/detail_product', 'shopping/catalog/mcp') }}

### Get Product Response {: #catalog-lookup-get-product-response }

{{ extension_schema_fields('catalog_lookup.json#/$defs/get_product_response', 'shopping/catalog/mcp') }}

### Error Response {: #error-response }

{{ schema_fields('types/error_response', 'shopping/catalog/mcp') }}

## Conformance

A conforming MCP transport implementation **MUST**:

1. Implement JSON-RPC 2.0 protocol correctly.
2. Implement tools for each catalog capability advertised in the business's UCP profile, per their respective capability requirements ([Search](search.md), [Lookup](lookup.md)). Each capability may be adopted independently. When the Lookup capability is advertised, both `lookup_catalog` and `get_product` tools MUST be available.
3. Use JSON-RPC errors for transport issues; use `messages` array for business outcomes.
4. Return successful result for lookup requests; unknown identifiers result in fewer products returned (MAY include informational `not_found` messages).
5. Validate tool inputs against UCP schemas.
6. Return products with valid `Price` objects (amount + currency).
7. Support cursor-based pagination for Search according to the shared
    pagination contract (see [Pagination](search.md#pagination)).
8. Return `-32602` (Invalid params) for requests exceeding batch size limits.
