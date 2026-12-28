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

"""Guardrail keeping transport and cryptographic policy in security.md.

Three inverted deny-list checks (multi-line, case-insensitive):
  1. inline TLS policy: block TLS/SSL version strings and "strong cipher
     suites" outside docs/specification/security.md.
  2. retired primitive: block disallowed/weak algorithms in specification
     docs outside security.md and signatures.md.
  3. algorithm in schema: block hardcoded algorithm/curve names in source
     JSON Schemas and OpenAPI/OpenRPC definitions.
"""

from __future__ import annotations

from pathlib import Path
import re
import sys

# cspell:ignore MLKEM secp

POLICY_DOC = "docs/specification/security.md"
SIGNATURES_DOC = "docs/specification/signatures.md"

Rule = tuple[str, re.Pattern[str], tuple[str, ...], frozenset[str]]

RULES: tuple[Rule, ...] = (
  (
    "inline TLS policy (link to security.md#transport-security)",
    re.compile(
      r"\b(?:"
      r"TLS\s*v?\s*(?:version\s+(?:of\s+)?)?1\.[0-3]\+?|"
      r"SSL\s*v?\s*[23](?:\.0)?|"
      r"strong\s+cipher\s+suites?"
      r")\b",
      re.IGNORECASE,
    ),
    ("docs/specification", "source/schemas", "source/services"),
    frozenset({POLICY_DOC}),
  ),
  (
    "retired or weak primitive (see security.md#cryptographic-policy)",
    re.compile(
      r"\b(?:"
      r"ES256K?|ESP256|P-256|secp256r1|ecdsa-p256-sha256|"
      r"RSA-1024|RSA-2048|SHA-?1|MD5"
      r")\b",
      re.IGNORECASE,
    ),
    ("docs/specification",),
    frozenset({POLICY_DOC, SIGNATURES_DOC}),
  ),
  (
    "hardcoded algorithm in schema (define policy in security.md)",
    re.compile(
      r"\b(?:"
      r"ES256K?|ES384|ES512|ESP(?:256|384|512)|"
      r"RS(?:256|384|512)|PS(?:256|384|512)|HS(?:256|384|512)|"
      r"EdDSA|Ed25519|Ed448|"
      r"P-256|P-384|P-521|secp256r1|secp384r1|secp521r1|X25519|"
      r"ML-DSA(?:-(?:44|65|87))?|ML-KEM(?:-(?:512|768|1024))?|SLH-DSA|"
      r"X25519MLKEM\d*|SecP(?:256|384)r1MLKEM\d*|"
      r"RSA-OAEP(?:-(?:256|384|512))?|RSA-(?:1024|2048|3072|4096)|"
      r"ecdsa-p(?:256-sha256|384-sha384)|hmac-sha256|"
      r"rsa-pss-sha512|rsa-v1_5-sha256|SHA-?1|MD5"
      r")\b",
      re.IGNORECASE,
    ),
    ("source/schemas", "source/services"),
    frozenset(),
  ),
)


def _iter_files(repo_root: Path) -> list[Path]:
  """Return all repo-relative specification docs and source schemas."""
  paths: list[Path] = []
  for tree, ext in (
    ("docs/specification", "*.md"),
    ("source/schemas", "*.json"),
    ("source/services", "*.json"),
  ):
    base = repo_root / tree
    if base.exists():
      paths.extend(sorted(p.relative_to(repo_root) for p in base.rglob(ext)))
  return paths


def main() -> int:
  """Run deny-list checks across the repository and exit non-zero on match."""
  repo_root = Path.cwd()
  violations: list[str] = []

  for rel in _iter_files(repo_root):
    posix = rel.as_posix()
    applicable = [
      (label, pattern)
      for label, pattern, roots, exempt in RULES
      if posix not in exempt and any(posix.startswith(f"{r}/") for r in roots)
    ]
    if not applicable:
      continue
    text = (repo_root / rel).read_text(encoding="utf-8")
    for label, pattern in applicable:
      for match in pattern.finditer(text):
        lineno = text.count("\n", 0, match.start()) + 1
        snippet = " ".join(match.group(0).split())
        violations.append(f"{posix}:{lineno}: '{snippet}' — {label}")

  if violations:
    for item in violations:
      print(item, file=sys.stderr)
    return 1
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
