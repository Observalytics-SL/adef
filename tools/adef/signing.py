"""
adef.signing — signatures on ADEF documents (SPECIFICATION §AC).

A signature is a JSON Web Signature (RFC 7515) in compact form with a detached
payload: ``<protected header>..<signature>``. The payload is the RFC 8785
canonical JSON of the document without its signature fields, so several
parties can sign the same document and a signature can be added later
without changing what the others signed.

    generate_key(kid)                  a new Ed25519 key pair, as JWKs
    sign(document, private_jwk)        the document with one more signature
    verify(document, keys)             one result per signature
    signing_payload(document)          the bytes that are signed

Signatures are kept in `signatures[]` at the root of an outcome verification
record or outcome summary, and in `provenance.signatures[]` of every other
document. This module signs and verifies EdDSA with Ed25519 (RFC 8037) and
needs the `cryptography` package for that; nothing else in `adef` does.

A valid signature shows that the holder of a key signed these bytes. Whether
that key belongs to the party it claims to be is decided by where the verifier
got the public key, never by the document.
"""
from __future__ import annotations

import base64
import binascii
import copy
import json
from typing import Any

from .outcomes import canonical_json, unsigned

ALGORITHM = "EdDSA"


class SigningError(ValueError):
    """A key or document that cannot be used for signing."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    if not isinstance(text, str) or not text or set(text) - set(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _ed25519():
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError as error:
        raise SigningError("signing and verifying need the 'cryptography' package: "
                           "pip install cryptography") from error
    return ed25519


def generate_key(kid: str) -> tuple[dict[str, str], dict[str, str]]:
    """Return a new Ed25519 key pair as (private JWK, public JWK)."""
    from cryptography.hazmat.primitives import serialization

    if not kid:
        raise SigningError("a key needs a key id (kid)")
    key = _ed25519().Ed25519PrivateKey.generate()
    secret = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                               serialization.NoEncryption())
    point = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    public = {"kty": "OKP", "crv": "Ed25519", "kid": kid, "x": _b64(point)}
    return {**public, "d": _b64(secret)}, public


def signing_payload(document: dict[str, Any]) -> bytes:
    """The bytes a signature covers: canonical JSON without the signature fields."""
    return canonical_json(unsigned(document)).encode("utf-8")


def _holder(document: dict[str, Any], create: bool = False) -> dict[str, Any] | None:
    """The object that carries `signatures`: the root for outcome documents, else `provenance`."""
    if "verification_id" in document or "summary_id" in document:
        return document
    if create:
        return document.setdefault("provenance", {})
    provenance = document.get("provenance")
    return provenance if isinstance(provenance, dict) else None


def signatures(document: dict[str, Any]) -> list[Any]:
    holder = _holder(document)
    found = holder.get("signatures") if holder else None
    return found if isinstance(found, list) else []


def _header(jws: Any) -> dict[str, Any]:
    protected, payload, _signature = jws.split(".")
    if payload:
        raise ValueError("payload is not detached")
    header = json.loads(_unb64(protected))
    if not isinstance(header, dict):
        raise ValueError("header is not an object")
    return header


def sign(document: dict[str, Any], private_jwk: dict[str, Any]) -> dict[str, Any]:
    """
    Return a copy of *document* with a signature by *private_jwk* added. An
    earlier signature with the same key id is replaced.
    """
    if private_jwk.get("kty") != "OKP" or private_jwk.get("crv") != "Ed25519" or "d" not in private_jwk:
        raise SigningError("the key must be a private Ed25519 JWK (kty OKP, crv Ed25519, with d)")
    kid = private_jwk.get("kid")
    if not kid:
        raise SigningError("the key has no key id (kid)")
    try:
        key = _ed25519().Ed25519PrivateKey.from_private_bytes(_unb64(private_jwk["d"]))
    except (ValueError, binascii.Error) as error:
        raise SigningError(f"the private key is not usable: {error}") from error

    signed = copy.deepcopy(document)
    protected = _b64(canonical_json({"alg": ALGORITHM, "kid": kid}).encode("utf-8"))
    message = f"{protected}.{_b64(signing_payload(signed))}".encode("ascii")
    jws = f"{protected}..{_b64(key.sign(message))}"

    def other(entry: Any) -> bool:
        try:
            return _header(entry).get("kid") != kid
        except (ValueError, AttributeError, binascii.Error):
            return True

    holder = _holder(signed, create=True)
    holder["signatures"] = [entry for entry in signatures(signed) if other(entry)] + [jws]
    return signed


def _keys(keys: Any) -> list[dict[str, Any]]:
    if isinstance(keys, dict):
        keys = keys.get("keys", [keys])
    return [key for key in keys or [] if isinstance(key, dict)]


def verify(document: dict[str, Any], keys: Any) -> list[dict[str, Any]]:
    """
    Check every signature in *document* against *keys* (a JWK, a list of JWKs,
    or a JWK Set). Returns one ``{"kid", "alg", "status"}`` per signature, with
    status ``valid``, ``invalid``, ``unknown_key``, ``unsupported`` or
    ``malformed``. An empty list means the document carries no signature.
    """
    by_kid = {key.get("kid"): key for key in _keys(keys)}
    payload = _b64(signing_payload(document))
    results = []
    for jws in signatures(document):
        result: dict[str, Any] = {"kid": None, "alg": None, "status": "malformed"}
        results.append(result)
        try:
            header = _header(jws)
            protected, _, signature = jws.split(".")
            raw = _unb64(signature)
        except (ValueError, AttributeError, binascii.Error):
            continue
        result["kid"], result["alg"] = header.get("kid"), header.get("alg")
        if not isinstance(result["kid"], str) or not isinstance(result["alg"], str):
            continue
        key = by_kid.get(result["kid"])
        if key is None:
            result["status"] = "unknown_key"
        elif result["alg"] != ALGORITHM or key.get("kty") != "OKP" or key.get("crv") != "Ed25519" \
                or header.get("crit") or header.get("b64") is False:
            result["status"] = "unsupported"
        else:
            try:
                public = _ed25519().Ed25519PublicKey.from_public_bytes(_unb64(key["x"]))
                public.verify(raw, f"{protected}.{payload}".encode("ascii"))
                result["status"] = "valid"
            except SigningError:
                raise
            except Exception:  # InvalidSignature, or a key that is not a valid point
                result["status"] = "invalid"
    return results


def accepted(results: list[dict[str, Any]]) -> bool:
    """At least one signature is valid and none is invalid or malformed."""
    statuses = [result["status"] for result in results]
    return "valid" in statuses and not {"invalid", "malformed"} & set(statuses)
