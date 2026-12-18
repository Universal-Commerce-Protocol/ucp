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

"""Check the local run: `python -m reference.check.serve`.

`make check` runs both sides in memory at HTTPS origins, so it cannot see a
fault that only `make serve` has. This starts the Business the way
`make serve` does, on a free port, and runs `make shop` against it over REST
and MCP. It also asks for a checkout that does not exist, so an error
response has to reach the wire too.
"""

import asyncio
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx2

from reference import build
from reference.business import local
from reference.check.harness import expect
from reference.platform.client import OutcomeError, Platform

TIMEOUT = 60


def _free_port() -> int:
  with socket.socket() as probe:
    probe.bind(("localhost", 0))
    return probe.getsockname()[1]


async def _wait(url: str, server: subprocess.Popen) -> None:
  """Wait until the Business answers discovery over HTTPS."""
  deadline = time.monotonic() + TIMEOUT
  while time.monotonic() < deadline:
    expect(server.poll() is None, "the Business exited")
    # A new context each time: the Business writes its certificate on start.
    async with httpx2.AsyncClient(verify=local.context()) as http:
      try:
        if (await http.get(f"{url}/.well-known/ucp")).status_code == 200:
          return
      except httpx2.TransportError:
        pass
    await asyncio.sleep(0.5)
  raise AssertionError(f"the Business did not start in {TIMEOUT}s")


def _make_shop(url: str, transport: str, env: dict[str, str]) -> None:
  """Run the example Platform against the Business, as `make shop` does."""
  run = subprocess.run(
    [
      sys.executable,
      "-m",
      "reference.platform.client",
      "--business",
      url,
      "--transport",
      transport,
    ],
    cwd=build.REPO,
    env=env,
    capture_output=True,
    text=True,
    timeout=TIMEOUT,
    check=False,
  )
  if run.returncode != 0:
    lines = run.stderr.strip().splitlines() or [f"exit {run.returncode}"]
    raise AssertionError(f"make shop failed: {lines[-1]}")
  status = json.loads(run.stdout)["status"]
  expect(status == "completed", f"the purchase ended {status}")


async def _missing(http: httpx2.AsyncClient, url: str, transport: str) -> None:
  """Ask for a checkout that does not exist."""
  profile = f"{url}/platform/discount.json"
  platform = Platform(http, "discount", profile, transport)
  try:
    await platform.connect(url)
    await platform.call("get_checkout", id="chk_missing")
  except OutcomeError as error:
    code = error.response.messages[0].code
    expect(code == "not_found", f"a missing checkout answered {code}")
  else:
    raise AssertionError("a missing checkout was found")
  finally:
    await platform.close()


async def check_serve() -> None:
  """Shop at a Business started as `make serve` starts it."""
  port = _free_port()
  url = f"https://localhost:{port}"
  env = {k: v for k, v in os.environ.items() if k != "REFERENCE_BASE_URL"}
  with tempfile.TemporaryDirectory() as scratch:
    log = Path(scratch) / "business.log"
    with log.open("wb") as output:
      server = subprocess.Popen(
        [sys.executable, "-m", "reference.business.local", "--port", str(port)],
        cwd=build.REPO,
        env=env,
        stdout=output,
        stderr=subprocess.STDOUT,
      )
    try:
      await _wait(url, server)
      async with httpx2.AsyncClient(verify=local.context()) as http:
        for transport in ("rest", "mcp"):
          try:
            _make_shop(url, transport, env)
            await _missing(http, url, transport)
          except Exception as error:
            detail = str(error) or type(error).__name__
            raise AssertionError(f"{transport}: {detail}") from error
    except AssertionError as failure:
      lines = log.read_text(errors="replace").splitlines()[-40:]
      raise AssertionError(
        "\n".join([str(failure), "The Business logged:", *lines])
      ) from failure
    finally:
      server.terminate()
      try:
        server.wait(timeout=10)
      except subprocess.TimeoutExpired:
        server.kill()
        server.wait()


if __name__ == "__main__":
  try:
    asyncio.run(check_serve())
  except AssertionError as failure:
    sys.exit(f"FAILED  {failure}")
  print("ok  make serve: the example Platform shops over REST and MCP")
