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

"""In-process ASGI network, recorded Platform client, and wire validators.

Nothing here opens a socket. Requests to `https://business.example` and
`https://platform.example` are routed to the two applications in memory,
which keeps runs identical and lets both sides use the HTTPS origins the
specification requires.
"""

import copy
import json
import re
import subprocess
import tempfile
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from reference import build
from reference.business.app import Business
from reference.platform.client import Platform, RejectedError

VERSION = build.ucp_version()
BUSINESS = "https://business.example"
PLATFORM = "https://platform.example"

SEARCH = "dev.ucp.shopping.catalog.search"
CART = "dev.ucp.shopping.cart"
CHECKOUT = "dev.ucp.shopping.checkout"
DISCOUNT = "dev.ucp.shopping.discount"
BUYER = {
  "first_name": "Ada",
  "last_name": "Lovelace",
  "email": "ada@example.com",
}

# The capabilities each sample Platform must see in responses, by kind of
# operation. Written out by hand so the check does not lean on the
# negotiation code it is checking.
EXPECTED = {
  "core": {"catalog": [SEARCH], "cart": [CART], "checkout": [CHECKOUT]},
  "discount": {
    "catalog": [SEARCH],
    "cart": [CART, DISCOUNT],
    "checkout": [CHECKOUT, DISCOUNT],
  },
}


def expect(condition, message: str) -> None:
  """Fail the check with a message that says what the wire got wrong."""
  if not condition:
    raise AssertionError(message)


def first_message(reply: dict) -> tuple[str, str]:
  """Return the type and code of the first message in a response."""
  message = reply["messages"][0]
  return message["type"], message["code"]


def kind(operation: str) -> str:
  """Return `catalog`, `cart` or `checkout` for an operation name."""
  return operation.rsplit("_", 1)[-1]


class Network(httpx2.AsyncBaseTransport):
  """Routes each request to an application by host name, and records it."""

  def __init__(self):
    """Start with no hosts."""
    self.hosts: dict[str, httpx2.ASGITransport] = {}
    self.log: list[tuple[httpx2.Request, httpx2.Response]] = []

  async def handle_async_request(self, request):
    """Deliver a request to the application registered for its host."""
    transport = self.hosts.get(request.url.host)
    if transport is None:
      raise httpx2.ConnectError(f"No such host: {request.url.host}")
    response = await transport.handle_async_request(request)
    await response.aread()
    self.log.append((request, response))
    return response


def platform_host() -> Starlette:
  """Serve the sample Platform profiles, and a few broken ones."""
  profiles = build.platform_profiles()
  old = copy.deepcopy(profiles["core"])
  old["ucp"]["version"] = "2025-01-01"
  stranger = copy.deepcopy(profiles["core"])
  stranger["ucp"]["capabilities"] = {}
  no_payment = copy.deepcopy(profiles["core"])
  no_payment["ucp"]["payment_handlers"] = {}
  profiles |= {
    "old": old,
    "stranger": stranger,
    "malformed": {"hello": 1},
    "no_payment": no_payment,
  }

  async def profile(request):
    found = profiles.get(request.path_params["name"])
    return JSONResponse(found) if found else Response(status_code=404)

  return Starlette(routes=[Route("/profiles/{name}.json", profile)])


class Traced(Platform):
  """A Platform that remembers every call it made."""

  def __init__(self, network: Network, *args):
    """Record calls made through `network`."""
    super().__init__(*args)
    self.network, self.calls, self.statuses = network, [], []
    self._sent = 0

  def _uuid(self, purpose: str) -> str:
    """Return the same UUID on every run, so transcripts do not change."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{purpose}-{self._sent}"))

  async def send(self, operation, body=None, id=None, key=None):
    """Send the call, then record what was sent and what came back."""
    self._sent += 1
    # Copies, so that later changes to a body cannot rewrite the record.
    record = {"operation": operation, "id": id, "body": copy.deepcopy(body)}
    try:
      reply = await super().send(operation, body, id, key)
      record["reply"] = copy.deepcopy(reply)
      if self.transport == "rest":
        # A REST reply's status is one the service definition declares.
        status = self.network.log[-1][1].status_code
        declared = self.operations[operation][2]["responses"]
        expect(
          str(status) in declared, f"{operation}: HTTP {status} is not declared"
        )
      return reply
    except RejectedError as rejection:
      record["rejected"] = rejection.body
      raise
    finally:
      self.status = self.network.log[-1][1].status_code
      self.statuses.append(self.status)
      self.calls.append(record)


@asynccontextmanager
async def world(transport: str, name: str, profile: str | None = None):
  """Start a fresh Business and connect one Platform to it."""
  network = Network()
  http_client = httpx2.AsyncClient(transport=network)
  business = Business(http_client, BUSINESS, resolver=None).app()
  network.hosts = {
    "business.example": httpx2.ASGITransport(app=business),
    "platform.example": httpx2.ASGITransport(app=platform_host()),
  }
  url = f"{PLATFORM}/profiles/{profile or name}.json"
  platform = Traced(network, http_client, name, url, transport)
  failure = None
  async with business.lifespan():
    try:
      yield await platform.connect(BUSINESS)
    except AssertionError as error:
      # Raised again below: inside the SDK's task group it would be wrapped
      # in an exception group and lose its message.
      failure = error
    finally:
      await platform.close()
  if failure:
    raise failure


async def rejected(
  platform: Traced, status: int, code: str | None, *call
) -> None:
  """Expect a call to be rejected at the protocol level."""
  try:
    await platform.send(*call)
  except RejectedError as rejection:
    got = (platform.status, rejection.body.get("code"))
    expect(got == (status, code), f"{call[0]}: rejected with {got}")
    return
  expect(False, f"{call[0]}: expected HTTP {status} {code}, but it succeeded")


class Bundle:
  """The routes and types `ucp-schema` generated for one schema layer."""

  def __init__(self, directory: Path, extensions: tuple[str, ...] = ()):
    """Load `openapi.json` and `types.json` from a generated directory."""
    self.openapi = json.loads((directory / "openapi.json").read_text())
    self.types = json.loads((directory / "types.json").read_text())["$defs"]
    self.base_models = build.models()
    self.extensions = {
      name: build.extension_models(name) for name in extensions
    }
    self.operations = {
      operation["operationId"]: operation
      for _, _, operation in build.operations(self.openapi)
    }

  def validate(self, schema: dict, payload, what: str) -> None:
    """Check a payload against a schema that refers into the bundle."""
    text = json.dumps(schema).replace("#/components/schemas/", "#/$defs/")
    validator = Draft202012Validator({**json.loads(text), "$defs": self.types})
    error = best_match(validator.iter_errors(payload))
    where = error and "/".join(str(part) for part in error.absolute_path)
    expect(error is None, f"{what}: /{where}: {error and error.message}")

  def check_call(self, call: dict, what: str) -> None:
    """Validate the request and the response of one recorded call."""
    operation = self.operations[call["operation"]]
    if "requestBody" in operation:
      schema = operation["requestBody"]["content"]["application/json"]["schema"]
      self.validate(schema, call["body"], f"{what} request")
    response = next(iter(operation["responses"].values()))
    schema = response["content"]["application/json"]["schema"]
    self.validate(schema, call["reply"], f"{what} response")

  def check_models(self, call: dict, what: str) -> None:
    """Check that payloads survive a trip through the generated models.

    Each request and response is parsed into its core Pydantic model (and
    negotiated extension delta models, when present) and serialized again.
    What comes out must be what went in.
    """
    operation = self.operations[call["operation"]]
    payloads = [
      (build.response_type(operation, call["reply"]), call["reply"], False)
    ]
    if "requestBody" in operation:
      schema = operation["requestBody"]["content"]["application/json"]["schema"]
      payloads.append((schema["$ref"].rsplit("/", 1)[-1], call["body"], True))
    for name, payload, is_request in payloads:
      model = getattr(self.base_models, name).model_validate(payload)
      same = build.wire(model) == payload
      expect(same, f"{what}: {name} changed in a round trip")
      if DISCOUNT in self.extensions and isinstance(
        payload.get("discounts"), dict
      ):
        kind_name = (
          "DiscountsObjectUpdateRequest"
          if is_request and "Update" in name
          else "DiscountsObjectCreateRequest"
          if is_request
          else "DiscountsObject"
        )
        ext = getattr(self.extensions[DISCOUNT], kind_name).model_validate(
          payload["discounts"]
        )
        expect(
          build.wire(ext) == payload["discounts"],
          f"{what}: {kind_name} changed in a round trip",
        )

  def check_consistent(self, what: str) -> None:
    """Check that the OpenAPI components and the bundle hold the same types.

    Every reference in openapi.json must also resolve inside it.
    """
    for name, schema in self.openapi["components"]["schemas"].items():
      text = json.dumps(schema).replace("#/components/schemas/", "#/$defs/")
      same = json.loads(text) == self.types.get(name)
      expect(
        same, f"{what}: {name} differs between openapi.json and types.json"
      )
    refs = re.findall(r'"\$ref": "([^"]*)"', json.dumps(self.openapi))
    for ref in sorted(set(refs)):
      target = self.openapi if ref.startswith("#/") else None
      for part in ref[2:].split("/"):
        target = target.get(part) if isinstance(target, dict) else None
      expect(target is not None, f"{what}: {ref} does not resolve")


def check_envelope(call: dict, name: str, what: str) -> None:
  """Check the `ucp` envelope and the negotiated shape of a response."""
  reply, ucp = call["reply"], call["reply"]["ucp"]
  expect(ucp["version"] == VERSION, f"{what}: version is {ucp['version']}")
  wanted = {
    capability: [{"version": VERSION}]
    for capability in EXPECTED[name][kind(call["operation"])]
  }
  expect(
    ucp.get("capabilities") == wanted,
    f"{what}: ucp.capabilities is {ucp.get('capabilities')}, not {wanted}",
  )
  # Schemas allow additional properties, so validation alone would let an
  # extension field through when the extension was not negotiated.
  if DISCOUNT not in wanted:
    expect("discounts" not in reply, f"{what}: discounts without the extension")
  if kind(call["operation"]) == "checkout" and ucp["status"] == "success":
    expect("payment_handlers" in ucp, f"{what}: no ucp.payment_handlers")
    expect("cart_id" not in reply, f"{what}: cart_id must not be returned")


def check_totals(call: dict, what: str) -> None:
  """Totals must add up: lines to the resource, and parts to the total."""
  reply = call["reply"]
  if "totals" not in reply:
    return

  def amounts(totals: list[dict]) -> dict[str, int]:
    return {total["type"]: total["amount"] for total in totals}

  resource = amounts(reply["totals"])
  parts = sum(v for k, v in resource.items() if k != "total")
  expect(parts == resource["total"], f"{what}: totals do not sum to total")
  for part in resource:
    lines = sum(
      amounts(line["totals"]).get(part, 0) for line in reply["line_items"]
    )
    expect(lines == resource[part], f"{what}: line {part}s do not sum up")


def check_resolver(call: dict, business: dict, what: str) -> None:
  """Validate a response a second way: the `ucp-schema validate` command.

  The bundle comes from the code generator and this from the resolver, two
  separate paths through `ucp-schema`. They must agree. The resolver finds
  schemas through `schema` URLs on the capabilities, which responses do not
  carry, so a copy of the response is annotated from the Business profile.
  """
  reply = copy.deepcopy(call["reply"])
  if kind(call["operation"]) == "catalog" or reply["ucp"]["status"] == "error":
    return
  for capability, entries in reply["ucp"]["capabilities"].items():
    declared = business["ucp"]["capabilities"][capability][0]
    for entry in entries:
      entry |= {k: declared[k] for k in ("schema", "extends") if k in declared}
  with tempfile.NamedTemporaryFile("w", suffix=".json") as payload:
    json.dump(reply, payload)
    payload.flush()
    result = subprocess.run(
      [build.ucp_schema(), "validate", payload.name, "--response", "--json"]
      + ["--op", "read", "--schema-local-base", build.REPO / "source/schemas"]
      + ["--schema-remote-base", f"https://ucp.dev/{VERSION}/schemas"],
      capture_output=True,
      text=True,
    )
  expect(
    result.returncode == 0, f"{what}: ucp-schema validate: {result.stdout}"
  )


def check_wire(log, what: str) -> None:
  """Check the things that only show at the HTTP level."""
  for request, response in log:
    if request.url.path == "/.well-known/ucp":
      # Profiles must be cacheable for at least a minute.
      cache = response.headers.get("cache-control", "")
      age = re.search(r"max-age=(\d+)", cache)
      cacheable = "public" in cache and age and int(age.group(1)) >= 60
      expect(cacheable, f"{what}: profile Cache-Control is '{cache}'")
    result = response.content and json.loads(response.content)
    result = result.get("result", {}) if isinstance(result, dict) else {}
    if "structuredContent" in result:
      # MCP: the text content must repeat the structured payload.
      text = json.loads(result["content"][0]["text"])
      expect(text == result["structuredContent"], f"{what}: content differs")
