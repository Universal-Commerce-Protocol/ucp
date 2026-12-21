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

# Discounts

## Code Submission

<!-- --8<-- [start:submission] -->
**Request behavior:**

- **Replacement semantics**: Submitting `discounts.codes` replaces any previously submitted codes
- **Clear codes**: Send empty array `"codes": []` to remove all discount codes
- **Case-insensitive**: Codes are matched case-insensitively by business

**Response behavior:**

- `discounts.applied` contains all active discounts (code-based + automatic)
- Rejected codes communicated via `messages[]` (see below)
- Discount amounts reflected in `totals[]` and `line_items[].totals[]`
<!-- --8<-- [end:submission] -->

## Rejected Codes

<!-- --8<-- [start:rejections] -->
> **Implementation guidance:** Operations that affect order totals, or the
> user's expectation of the total, **SHOULD** use `type: "warning"` to ensure
> they are surfaced to the user rather than silently handled by platforms.
> Rejected discounts are a prime example—the user expects a discount but won't
> receive it, so they should be informed.

**Error codes for rejected discounts:**

| Code                                   | Description                                 |
| -------------------------------------- | ------------------------------------------- |
| `discount_code_expired`                | Code has expired                            |
| `discount_code_invalid`                | Code not found or malformed                 |
| `discount_code_already_applied`        | Code is already applied                     |
| `discount_code_combination_disallowed` | Cannot combine with another active discount |
| `discount_code_user_not_logged_in`     | Code requires authenticated user            |
| `discount_code_user_ineligible`        | User does not meet eligibility criteria     |
<!-- --8<-- [end:rejections] -->

## Applied Discounts

<!-- --8<-- [start:allocations] -->
### Allocations Array

The `allocations` array breaks down where each discount dollar landed, using
JSONPath to identify targets:

| Path Pattern                         | Target            |
| ------------------------------------ | ----------------- |
| `$.line_items[0]`                    | First line item   |
| `$.line_items[1]`                    | Second line item  |
| `$.totals[?@.type == "fulfillment"]` | Fulfillment total |

This enables platforms to explain exactly how much each discount contributed to
each line item, even when multiple discounts stack.

**Invariant:** When `allocations` is present, the sum of `allocations[].amount`
equals `applied_discount.amount`. `allocations` is optional; a discount that
omits it is reported in `totals[]` as a single `discount` entry.
<!-- --8<-- [end:allocations] -->

### Provisional Discounts

<!-- --8<-- [start:provisional] -->
Eligibility-triggered discounts use the following fields:

| Field         | Value                      | Purpose                                 |
| ------------- | -------------------------- | --------------------------------------- |
| `automatic`   | `true`                     | No code required                        |
| `provisional` | `true`                     | Requires verification at completion     |
| `eligibility` | `"com.example.store_card"` | The accepted claim                      |
| `code`        | *(omitted)*                | Not code-based                          |

Standard `priority`, `method`, and `allocations` fields apply for stacking with
other discounts.
<!-- --8<-- [end:provisional] -->
