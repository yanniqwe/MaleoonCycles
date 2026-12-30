# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare a private, short-lived TLS pair offline. Never print or commit its contents."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import ipaddress
import json
import os
from pathlib import Path
import secrets

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID as EKU

PEM = serialization.Encoding.PEM


def create(root, ip, port, library_id, days=7):
    ip = ipaddress.IPv4Address(ip)
    if ip.is_multicast or ip.is_unspecified or ip.is_reserved or ip.is_link_local:
        raise ValueError("Use the tablet's unicast IPv4 address on a trusted network")
    if not (1024 <= port <= 65535 and 1 <= days <= 30 and len(library_id) == 32):
        raise ValueError("Check port, duration and library digest")
    root = root.resolve()
    if any((p/".git").exists() for p in (root, *root.parents)):
        raise ValueError("Keep pairing data outside version control")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    now = datetime.now(timezone.utc)

    def issue(label, authority=None, purpose=None):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label)])
        ca = authority is None
        issuer, signer = (name, key) if ca else (authority[0].subject, authority[1])
        builder = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer)
                   .public_key(key.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=days))
                   .add_extension(x509.BasicConstraints(ca, 0 if ca else None), True)
                   .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
                   .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False)
                   .add_extension(x509.KeyUsage(True, False, not ca, False, False, ca, ca, None, None), True))
        if not ca:
            builder = builder.add_extension(x509.ExtendedKeyUsage([purpose]), False)
        if purpose == EKU.SERVER_AUTH:
            builder = builder.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), False)
        return builder.sign(signer, hashes.SHA256()), key

    authority = issue("Render pair")
    server, sk = issue("Tablet", authority, EKU.SERVER_AUTH)
    client, ck = issue("Blender", authority, EKU.CLIENT_AUTH)

    def private(k):
        return k.private_bytes(PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())

    def save(name, content):
        with os.fdopen(os.open(root/name, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                              getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
            f.write(content)

    ca = authority[0].public_bytes(PEM)
    save("ca.pem", ca)
    save("client.pem", client.public_bytes(PEM))
    save("client-key.pem", private(ck))
    common = dict(version=1, address=str(ip), port=port, library=library_id.hex(), token=secrets.token_hex(32))
    desktop = dict(common, certificate=server.fingerprint(hashes.SHA256()).hex())
    tablet = dict(common, ca=ca.decode(), cert=server.public_bytes(PEM).decode(), key=private(sk).decode())
    save("peer.json", json.dumps(desktop).encode())
    save("tablet.json", json.dumps(tablet).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--lib", required=True, type=Path)
    parser.add_argument("--ip", required=True)
    parser.add_argument("--port", type=int, default=48261)
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    create(args.out, args.ip, args.port, sha256(args.lib.read_bytes()).digest(), args.days)
    print("Created private pairing files. Transfer only tablet.json through a trusted channel.")
