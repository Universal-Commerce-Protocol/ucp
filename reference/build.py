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

"""Generate routes and types from a profile: `make generate`.

A profile names capabilities. `ucp-schema` turns it into an OpenAPI
document (the operations those capabilities expose, bound to composed
types) and a JSON Schema bundle (the types themselves). A stock generator
turns the bundle into Pydantic models.

Output lands in `reference/generated/`, which is not committed. Because a
Business negotiates a different subset of extensions per request, types
are generated in 1 + N layers rather than 2^N combinations:

    base/                    core capabilities (no extensions) + core models
    extensions/<name>/       one layer per declared extension + its delta models
    full/                    the full advertised profile (OpenAPI + schemas)

At runtime the Business validates a request against `base` and each
negotiated extension independently — equivalent to JSON Schema `allOf`
composition, scaling linearly in the number of extensions with zero
name-collision rules.
"""

import copy
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).parent
REPO = ROOT.parent
OUT = ROOT / "generated"

# `main` carries the label "draft", which is not a legal protocol version, so
# on `main` the sample stands in the latest released version. Release
# branches carry their own date in mkdocs.yml and do not use this. Doc
# examples use the same stand-in: UCP_VERSION_PLACEHOLDER in
# scripts/validate_examples.py. Change the two together.
DRAFT_VERSION = "2026-08-25"

_EXTENSION_MODELS: dict[str, ModuleType] = {}


def ucp_version() -> str:
  """Return the protocol version this checkout of the specification is."""
  text = (REPO / "mkdocs.yml").read_text()
  version = re.search(r'ucp_version: "([^"]+)"', text).group(1)
  return (
    version if re.fullmatch(r"\d{4}-\d{2}-\d{2}", version) else DRAFT_VERSION
  )


def load(path: Path) -> dict:
  """Read a profile template, filling in the protocol version."""
  return json.loads(
    path.read_text().replace("{{ ucp_version }}", ucp_version())
  )


def operations(openapi: dict):
  """Yield `(method, path, operation)` for every operation in a document."""
  for path, item in openapi["paths"].items():
    for method, operation in item.items():
      if method in ("get", "post", "put", "patch", "delete"):
        yield method.upper(), path, operation


def models() -> ModuleType:
  """Import the generated Pydantic models for core capabilities."""
  return importlib.import_module("reference.generated.base.models")


def extension_models(name: str) -> ModuleType:
  """Load the generated delta Pydantic models for one extension by name."""
  if name not in _EXTENSION_MODELS:
    path = OUT / "extensions" / name / "models.py"
    module_name = f"reference.generated.extensions.{name.replace('.', '_')}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    _EXTENSION_MODELS[name] = module
  return _EXTENSION_MODELS[name]


def response_type(operation: dict, reply: dict) -> str:
  """Name the model of a response: the operation's resource, or an error.

  `operation` is an entry of the generated OpenAPI document. An operation
  answers with its resource, or with an error response when there is none
  to return, which `ucp.status` says.
  """
  if reply["ucp"].get("status") == "error":
    return "ErrorResponse"
  response = next(iter(operation["responses"].values()))
  schema = response["content"]["application/json"]["schema"]
  return schema.get("oneOf", [schema])[0]["$ref"].rsplit("/", 1)[-1]


def wire(model) -> dict:
  """Serialize a model to the JSON that goes on the wire.

  Only what was set is sent: no nulls, and no defaults filled in.
  """
  return model.model_dump(
    mode="json", by_alias=True, exclude_unset=True, exclude_none=True
  )


def platform_profiles() -> dict[str, dict]:
  """Return the sample Platform profiles by name."""
  return {
    path.stem: load(path)
    for path in sorted((ROOT / "platform" / "profiles").glob("*.json"))
  }


def extension_parents(profile: dict) -> dict[str, list[str]]:
  """Map each declared extension name to the capabilities it extends."""
  parents: dict[str, list[str]] = {}
  for name, entries in sorted(profile["ucp"]["capabilities"].items()):
    found: list[str] = []
    for entry in entries:
      extends = entry.get("extends", [])
      items = [extends] if isinstance(extends, str) else list(extends)
      for parent in items:
        if parent not in found:
          found.append(parent)
    if found:
      parents[name] = found
  return parents


def _localize(node, published: str, local: str):
  """Point published schema URLs at this checkout's `source/` directory.

  A served profile carries `https://ucp.dev/...` URLs. Generation must read
  the schemas of this commit, so each such URL becomes a relative path.
  """
  if isinstance(node, dict):
    return {k: _localize(v, published, local) for k, v in node.items()}
  if isinstance(node, list):
    return [_localize(v, published, local) for v in node]
  if isinstance(node, str) and node.startswith(published):
    tail = node[len(published) :]
    if tail.startswith(("schemas/", "services/")):
      return f"{local}/{tail}"
  return node


def _delta_defs(base_defs: dict, extended_defs: dict) -> dict:
  """Extract only the `$defs` added by an extension plus referenced leaves."""
  added = {
    name: extended_defs[name] for name in extended_defs if name not in base_defs
  }
  found = dict(added)
  pending = list(added.values())
  while pending:
    node = pending.pop()
    if isinstance(node, dict):
      ref = node.get("$ref", "")
      target = ref.removeprefix("#/$defs/")
      if ref.startswith("#/$defs/") and target not in found:
        found[target] = extended_defs[target]
        pending.append(extended_defs[target])
      pending.extend(node.values())
    elif isinstance(node, list):
      pending.extend(node)
  return dict(sorted(found.items()))


INSTALL = """\
{problem}

The generate-types and generate-openapi commands need ucp-schema 2.0.0
or newer. Install the latest release with:

    cargo install --locked ucp-schema

That replaces the ucp-schema on your PATH. To keep the one you have, add
`--root <dir>` to the command and set UCP_SCHEMA_BIN=<dir>/bin/ucp-schema.
"""


def ucp_schema() -> str:
  """Locate a `ucp-schema` binary that has the generate commands."""
  binary = os.environ.get("UCP_SCHEMA_BIN") or shutil.which("ucp-schema")
  usable = binary and not any(
    subprocess.run([binary, command, "--help"], capture_output=True).returncode
    for command in ("generate-openapi", "generate-types")
  )
  if not usable:
    problem = (
      f"{binary} does not have the commands this needs."
      if binary
      else "ucp-schema is not installed."
    )
    sys.exit(INSTALL.format(problem=problem))
  return binary


def generate(profile: dict, out: Path) -> None:
  """Write `openapi.json` and `types.json` for `profile` into `out`."""
  out.mkdir(parents=True, exist_ok=True)
  published = f"https://ucp.dev/{ucp_version()}/"
  local = os.path.relpath(REPO / "source", out)
  local_profile = out / "profile.json"
  local_profile.write_text(
    json.dumps(_localize(profile, published, local), indent=2) + "\n"
  )
  for command, name in (
    ("generate-openapi", "openapi.json"),
    ("generate-types", "types.json"),
  ):
    subprocess.run(
      [ucp_schema(), command, "--profile", local_profile, "-o", out / name],
      check=True,
    )


def generate_mcp_meta(out: Path) -> None:
  """Inline OpenRPC metadata references before embedding it in tool schemas."""
  openrpc = REPO / "source" / "services" / "shopping" / "mcp.openrpc.json"
  wrapper = out / "mcp-meta-source.json"
  wrapper.write_text(
    json.dumps(
      {"$ref": f"{os.path.relpath(openrpc, out)}#/components/schemas/meta"}
    )
    + "\n"
  )
  target = out / "mcp-meta.json"
  # Metadata has no operation-specific applicability annotations.
  subprocess.run(
    [ucp_schema(), "resolve", wrapper, "--request", "--op", "create"]
    + ["--bundle", "--output", target],
    check=True,
  )
  # Nested bundle definitions would resolve against the tool schema's root.
  pending = [json.loads(target.read_text())]
  while pending:
    node = pending.pop()
    if isinstance(node, dict):
      if "$ref" in node:
        raise ValueError("MCP metadata must be fully inlined")
      pending.extend(node.values())
    elif isinstance(node, list):
      pending.extend(node)


def python_models(bundle: Path, out: Path) -> None:
  """Turn a type bundle into Pydantic models with an off-the-shelf generator.

  The models parse requests and serialize responses. They are used as
  generated; the only tuning is in the flags below.
  """
  subprocess.run(
    [sys.executable, "-W", "ignore", "-m", "datamodel_code_generator"]
    + ["--input", bundle, "--input-file-type", "jsonschema"]
    + ["--output", out, "--output-model-type", "pydantic_v2.BaseModel"]
    + ["--use-title-as-name", "--use-standard-collections"]
    + ["--use-union-operator", "--enum-field-as-literal", "all"]
    + ["--disable-timestamp"]
    # Named string types become plain `str`, so that they can key a dict.
    + ["--collapse-root-models"]
    # URLs and timestamps stay as the strings that were sent. The default
    # types rewrite them on the way out (a trailing slash, a new offset).
    + ["--type-mappings", "string+uri=string", "string+date-time=string"],
    check=True,
  )


def _narrow(profile: dict, declared: dict[str, list[str]], keep: set[str]):
  """Return a copy of `profile` keeping only root capabilities and `keep`."""
  narrowed = copy.deepcopy(profile)
  narrowed["ucp"]["capabilities"] = {
    name: entries
    for name, entries in profile["ucp"]["capabilities"].items()
    if name not in declared or name in keep
  }
  return narrowed


def main() -> None:
  """Generate the 1 + N schema layers and Pydantic models."""
  shutil.rmtree(OUT, ignore_errors=True)
  business = load(ROOT / "business" / "profile.json")
  declared = extension_parents(business)

  # 1. Core capabilities with no extensions: the single shared model base.
  base_dir = OUT / "base"
  generate(_narrow(business, declared, set()), base_dir)
  python_models(base_dir / "types.json", base_dir / "models.py")
  base_doc = json.loads((base_dir / "types.json").read_text())

  # 2. One layer per declared extension: validation schema + delta-only models.
  for name in declared:
    ext_dir = OUT / "extensions" / name
    generate(_narrow(business, declared, {name}), ext_dir)
    ext_doc = json.loads((ext_dir / "types.json").read_text())
    delta = {
      "$schema": base_doc["$schema"],
      "title": f"{name} delta types",
      "$defs": _delta_defs(base_doc["$defs"], ext_doc["$defs"]),
    }
    delta_path = ext_dir / "delta.json"
    delta_path.write_text(json.dumps(delta, indent=2) + "\n")
    if delta["$defs"]:
      python_models(delta_path, ext_dir / "models.py")

  # 3. Full advertised profile: OpenAPI routes and full schemas for MCP tools.
  generate(business, OUT / "full")
  generate_mcp_meta(OUT / "full")
  print(f"Generated {OUT.relative_to(REPO)}/ for UCP {ucp_version()}")


if __name__ == "__main__":
  main()
