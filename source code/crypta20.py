#!/usr/bin/env python3
"""
CRYPTA-20 v0.1 — experimental 20-layer authenticated encryption prototype.

Requirements:
    python -m pip install cryptography argon2-cffi

Commands:
    python crypta20.py keygen my-secret.key
    python crypta20.py encrypt input.txt output.cr20 --keyfile my-secret.key
    python crypta20.py decrypt output.cr20 recovered.txt --keyfile my-secret.key

Both the password and key file are required for encryption and decryption.

IMPORTANT:
- Experimental learning prototype, not independently audited.
- 20 layers do not imply 20x security.
- This v0.1 implementation loads each file fully into memory.
- Losing either the password or key file makes recovery impossible.
"""

from __future__ import annotations

import argparse
import getpass
import os
import secrets
import struct
import sys
from pathlib import Path

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


MAGIC = b"CR20"
VERSION = 1
LAYER_COUNT = 20
SALT_SIZE = 16
NONCE_SIZE = 12
KEYFILE_SIZE = 32
TAG_SIZE = 16

# Header: magic (4) + version (1) + salt (16) + 20 nonces (12 each)
HEADER_SIZE = len(MAGIC) + 1 + SALT_SIZE + LAYER_COUNT * NONCE_SIZE

# Argon2id parameters: intentionally moderate for a first prototype.
ARGON2_TIME_COST = 3
ARGON2_MEMORY_KIB = 64 * 1024
ARGON2_PARALLELISM = 2
ARGON2_OUTPUT_SIZE = 32


class CryptaError(Exception):
    """Base exception for expected CRYPTA-20 errors."""


def derive_root_key(password: str, keyfile_bytes: bytes, salt: bytes) -> bytes:
    """Combine password-derived material and the independent key file."""
    if not password:
        raise CryptaError("Password cannot be empty.")
    if len(keyfile_bytes) != KEYFILE_SIZE:
        raise CryptaError("Invalid key file: expected exactly 32 bytes.")

    password_key = hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON2_TIME_COST,
        memory_cost=ARGON2_MEMORY_KIB,
        parallelism=ARGON2_PARALLELISM,
        hash_len=ARGON2_OUTPUT_SIZE,
        type=Type.ID,
    )

    # Both inputs are required to derive the root key.
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=b"CRYPTA-20/v1/root-key",
    ).derive(password_key + keyfile_bytes)


def derive_layer_key(root_key: bytes, salt: bytes, layer_number: int) -> bytes:
    """Derive a distinct 256-bit key for one numbered layer."""
    info = b"CRYPTA-20/v1/layer/" + layer_number.to_bytes(2, "big")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=info,
    ).derive(root_key)


def make_header(salt: bytes, nonces: list[bytes]) -> bytes:
    if len(salt) != SALT_SIZE or len(nonces) != LAYER_COUNT:
        raise CryptaError("Internal header construction error.")
    if any(len(nonce) != NONCE_SIZE for nonce in nonces):
        raise CryptaError("Internal nonce construction error.")
    return MAGIC + bytes([VERSION]) + salt + b"".join(nonces)


def parse_header(blob: bytes) -> tuple[bytes, list[bytes], bytes]:
    if len(blob) < HEADER_SIZE:
        raise CryptaError("File is too short to be a CRYPTA-20 container.")

    header = blob[:HEADER_SIZE]
    if header[:4] != MAGIC:
        raise CryptaError("This is not a CRYPTA-20 file.")
    if header[4] != VERSION:
        raise CryptaError("Unsupported CRYPTA-20 file version.")

    salt_start = 5
    salt = header[salt_start:salt_start + SALT_SIZE]
    nonce_start = salt_start + SALT_SIZE
    nonces = [
        header[nonce_start + i * NONCE_SIZE:
               nonce_start + (i + 1) * NONCE_SIZE]
        for i in range(LAYER_COUNT)
    ]
    return salt, nonces, header


def cipher_for_layer(layer_number: int, key: bytes):
    # Layer numbering starts at 1. Odd layers use AES; even use ChaCha.
    if layer_number % 2 == 1:
        return AESGCM(key)
    return ChaCha20Poly1305(key)


def encrypt_bytes(plaintext: bytes, password: str, keyfile_bytes: bytes) -> bytes:
    salt = secrets.token_bytes(SALT_SIZE)
    nonces = [secrets.token_bytes(NONCE_SIZE) for _ in range(LAYER_COUNT)]
    header = make_header(salt, nonces)
    root_key = derive_root_key(password, keyfile_bytes, salt)

    data = plaintext
    for layer_number in range(1, LAYER_COUNT + 1):
        key = derive_layer_key(root_key, salt, layer_number)
        cipher = cipher_for_layer(layer_number, key)
        aad = header + layer_number.to_bytes(2, "big")
        data = cipher.encrypt(nonces[layer_number - 1], data, aad)

    return header + data


def decrypt_bytes(container: bytes, password: str, keyfile_bytes: bytes) -> bytes:
    salt, nonces, header = parse_header(container)
    root_key = derive_root_key(password, keyfile_bytes, salt)
    data = container[HEADER_SIZE:]

    try:
        for layer_number in range(LAYER_COUNT, 0, -1):
            key = derive_layer_key(root_key, salt, layer_number)
            cipher = cipher_for_layer(layer_number, key)
            aad = header + layer_number.to_bytes(2, "big")
            data = cipher.decrypt(nonces[layer_number - 1], data, aad)
    except InvalidTag as exc:
        # Do not reveal which layer or credential failed.
        raise CryptaError(
            "Decryption failed: wrong password/key file or damaged data."
        ) from exc

    return data


def read_keyfile(path: Path) -> bytes:
    try:
        key = path.read_bytes()
    except OSError as exc:
        raise CryptaError(f"Cannot read key file: {exc}") from exc
    if len(key) != KEYFILE_SIZE:
        raise CryptaError("Key file must be exactly 32 bytes. Generate a new one.")
    return key


def write_new_file(path: Path, data: bytes) -> None:
    """Create output without silently overwriting an existing file."""
    try:
        with path.open("xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise CryptaError(f"Output already exists: {path}") from exc
    except OSError as exc:
        raise CryptaError(f"Cannot write output file: {exc}") from exc


def command_keygen(args) -> None:
    path = Path(args.keyfile)
    key = secrets.token_bytes(KEYFILE_SIZE)
    write_new_file(path, key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    print(f"Generated 256-bit key file: {path}")
    print("Keep it private and make a secure backup. It cannot be regenerated.")


def command_encrypt(args) -> None:
    source = Path(args.input)
    destination = Path(args.output)
    if source.resolve() == destination.resolve():
        raise CryptaError("Input and output paths must be different.")

    keyfile = read_keyfile(Path(args.keyfile))
    password = getpass.getpass("Encryption password: ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        raise CryptaError("Passwords do not match.")

    plaintext = source.read_bytes()
    encrypted = encrypt_bytes(plaintext, password, keyfile)
    write_new_file(destination, encrypted)
    print(f"Encrypted {len(plaintext)} bytes into {destination}.")


def command_decrypt(args) -> None:
    source = Path(args.input)
    destination = Path(args.output)
    if source.resolve() == destination.resolve():
        raise CryptaError("Input and output paths must be different.")

    keyfile = read_keyfile(Path(args.keyfile))
    password = getpass.getpass("Decryption password: ")

    container = source.read_bytes()
    plaintext = decrypt_bytes(container, password, keyfile)
    write_new_file(destination, plaintext)
    print(f"Decrypted {len(plaintext)} bytes into {destination}.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CRYPTA-20 v0.1 — experimental 20-layer encryption."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    keygen_parser = subparsers.add_parser("keygen", help="Generate a key file.")
    keygen_parser.add_argument("keyfile", help="Output path for the .key file.")
    keygen_parser.set_defaults(func=command_keygen)

    for name, help_text, func in (
        ("encrypt", "Encrypt a file.", command_encrypt),
        ("decrypt", "Decrypt a CRYPTA-20 file.", command_decrypt),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        sub.add_argument("input", help="Input file path.")
        sub.add_argument("output", help="New output file path.")
        sub.add_argument("--keyfile", required=True, help="32-byte .key file.")
        sub.set_defaults(func=func)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
        return 0
    except (CryptaError, OSError) as exc:
        print(f"CRYPTA-20 error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
