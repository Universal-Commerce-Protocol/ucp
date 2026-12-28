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

# cspell:ignore SECP

"""Run the Business on https://localhost: `make serve`, local only.

The specification requires HTTPS for the URLs a Business publishes and for
profile URLs, so the local Business uses HTTPS too. Each start issues a new
certificate authority and a `localhost` certificate signed by it, under
`generated/localhost/`. The authority's private key is never written, so it
can sign nothing else. A client on this machine trusts the Business by
trusting `generated/localhost/ca.pem`; `context()` does that for the example
Platform. Do not deploy this.
"""

import argparse
import datetime
import ipaddress
import os
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
import uvicorn

from reference import build

DIR = build.OUT / "localhost"
CA = DIR / "ca.pem"
CERT = DIR / "cert.pem"
KEY = DIR / "key.pem"
PORT = 8182
LIFETIME = datetime.timedelta(days=30)


def _name(common_name: str) -> x509.Name:
  return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def _usage(**allowed: bool) -> x509.KeyUsage:
  flags = dict.fromkeys(
    (
      "digital_signature",
      "content_commitment",
      "key_encipherment",
      "data_encipherment",
      "key_agreement",
      "key_cert_sign",
      "crl_sign",
      "encipher_only",
      "decipher_only",
    ),
    False,
  )
  return x509.KeyUsage(**{**flags, **allowed})


def issue() -> None:
  """Write a new authority (`ca.pem`) and a localhost certificate and key."""
  now = datetime.datetime.now(datetime.UTC)
  authority_key = ec.generate_private_key(ec.SECP256R1())
  authority_name = _name("UCP reference implementation, local only")
  authority = (
    x509.CertificateBuilder()
    .subject_name(authority_name)
    .issuer_name(authority_name)
    .public_key(authority_key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(minutes=5))
    .not_valid_after(now + LIFETIME)
    .add_extension(x509.BasicConstraints(ca=True, path_length=0), True)
    .add_extension(_usage(key_cert_sign=True, crl_sign=True), True)
    .add_extension(
      x509.SubjectKeyIdentifier.from_public_key(authority_key.public_key()),
      False,
    )
    .sign(authority_key, hashes.SHA256())
  )
  key = ec.generate_private_key(ec.SECP256R1())
  hosts = [
    x509.DNSName("localhost"),
    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    x509.IPAddress(ipaddress.ip_address("::1")),
  ]
  certificate = (
    x509.CertificateBuilder()
    .subject_name(_name("localhost"))
    .issuer_name(authority_name)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(minutes=5))
    .not_valid_after(now + LIFETIME)
    .add_extension(x509.SubjectAlternativeName(hosts), False)
    .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
    .add_extension(_usage(digital_signature=True), True)
    .add_extension(
      x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False
    )
    .add_extension(
      x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
    )
    .add_extension(
      x509.AuthorityKeyIdentifier.from_issuer_public_key(
        authority_key.public_key()
      ),
      False,
    )
    .sign(authority_key, hashes.SHA256())
  )
  DIR.mkdir(parents=True, exist_ok=True)
  pem = serialization.Encoding.PEM
  CA.write_bytes(authority.public_bytes(pem))
  CERT.write_bytes(certificate.public_bytes(pem))
  KEY.write_bytes(
    key.private_bytes(
      pem,
      serialization.PrivateFormat.PKCS8,
      serialization.NoEncryption(),
    )
  )
  KEY.chmod(0o600)


def context() -> ssl.SSLContext:
  """Return TLS settings that trust public authorities and the local one."""
  settings = ssl.create_default_context()
  if CA.exists():
    settings.load_verify_locations(CA)
  return settings


def main() -> None:
  """Issue the certificate, then serve the Business with it."""
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--port", type=int, default=PORT)
  args = parser.parse_args()
  issue()
  os.environ.setdefault("REFERENCE_BASE_URL", f"https://localhost:{args.port}")
  uvicorn.run(
    "reference.business.app:serve",
    factory=True,
    port=args.port,
    ssl_certfile=CERT,
    ssl_keyfile=KEY,
  )


if __name__ == "__main__":
  main()
