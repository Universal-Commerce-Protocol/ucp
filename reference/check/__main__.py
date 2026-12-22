#   Copyright 2026 UCP Authors
#
#   Licensed under the Apache License, Version 2.0 (the "License");
#   you may not use this file except in compliance with the License.
#   You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
#   Unless required by applicable law or agreed to in writing, software
#   distributed under the License is distributed on an "AS IS" BASIS,
#   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#   See the License for the specific language governing permissions and
#   limitations under the License.

"""Run the integration checks: `python -m reference.check`."""

import asyncio
import sys

import httpx2

from reference.business.app import Business
from reference.check.flows import edges, funnel
from reference.check.harness import BUSINESS, expect
from reference.check.negotiation import (
  check_generated,
  check_negotiation,
  check_payment_handlers,
)
from reference.check.regressions import (
  check_cart_conversion,
  check_component_lines,
  check_empty_checkout,
  check_extension_layers,
  check_idempotency,
  check_mcp_metadata,
  check_payment_readiness,
  check_quantity_units,
)
from reference.check.transcripts import check_readme, check_transcripts


async def main(update: bool) -> None:
  """Run every check; `update` rewrites the transcripts instead."""
  bundles = check_generated()
  print("ok  generated routes and types are consistent; profiles are valid")
  check_negotiation()
  print("ok  negotiation matches the cases worked out by hand")
  check_payment_handlers()
  print("ok  payment handlers preserve both sides' instrument restrictions")
  await check_mcp_metadata()
  print("ok  MCP tool schemas are self-contained; metadata requires HTTPS")

  calls, logs = {}, {}
  for transport in ("rest", "mcp"):
    for name in ("core", "discount"):
      run = f"{transport}-{name}"
      calls[run], logs[run] = await funnel(transport, name, bundles[name])
      print(f"ok  {run}: funnel completed, {len(calls[run])} calls valid")
    calls[f"{transport}-errors"], logs[f"{transport}-errors"] = await edges(
      transport, bundles
    )
    print(f"ok  {transport}-errors: protocol errors and error responses")
    await check_idempotency(transport, bundles["core"])
    print(f"ok  {transport}-idempotency: invalid keys rejected; retries safe")
    calls[f"{transport}-payment"] = await check_payment_readiness(
      transport, bundles["core"]
    )
    print(f"ok  {transport}-payment: readiness follows payment support")
    calls[f"{transport}-empty"] = await check_empty_checkout(
      transport, bundles["discount"]
    )
    print(f"ok  {transport}-empty: empty cannot complete; free items can")
    await check_extension_layers(transport, bundles["discount"])
    print(
      f"ok  {transport}-layers: 1 + N extension validation and shared models"
    )
    calls[f"{transport}-conversion"] = await check_cart_conversion(
      transport, bundles["discount"]
    )
    print(
      f"ok  {transport}-conversion: reference-only conversion and lifecycle"
    )
    calls[f"{transport}-units"] = await check_quantity_units(
      transport, bundles["core"]
    )
    print(f"ok  {transport}-units: a sale basis is never reinterpreted")
    calls[f"{transport}-components"] = await check_component_lines(
      transport, bundles["core"]
    )
    print(f"ok  {transport}-components: lines with parent_id are ignored")

  for name in (
    "core",
    "discount",
    "errors",
    "payment",
    "empty",
    "conversion",
    "units",
    "components",
  ):
    same = calls[f"rest-{name}"] == calls[f"mcp-{name}"]
    expect(same, f"{name}: REST and MCP carried different payloads")
  print("ok  REST and MCP carried identical payloads")

  business = Business(httpx2.AsyncClient(), BUSINESS, resolver=None)
  made = {call["operation"] for run in calls.values() for call in run}
  unused = sorted(set(business.routes) - made)
  expect(not unused, f"operations never called: {unused}")
  print(f"ok  all {len(business.routes)} operations were called")

  check_transcripts(logs, business.routes, update)
  print("ok  transcripts " + ("rewritten" if update else "are up to date"))
  check_readme()
  print("ok  the README quotes code that is in the source")


if __name__ == "__main__":
  try:
    asyncio.run(main("--update" in sys.argv))
  except AssertionError as failure:
    sys.exit(f"FAILED  {failure}")
