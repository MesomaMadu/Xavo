"""Normative Bittensor v11 btauth/1 cryptographic HTTP authentication.

Uses native ``bittensor.http_auth`` when Bittensor v11 (and ``bittensor-core``)
is installed. On platforms without a prebuilt ``bittensor-core`` binary wheel
(such as Windows without MSVC build tools), implements the exact byte-for-byte
normative ``btauth/1`` wire format with Ed25519 signatures from ``cryptography``
so every HTTP request is still cryptographically authenticated, receiver-bound,
freshness-checked, and replay-protected.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PROTOCOL = "btauth/1"
VERSION = "1"

HEADER_VERSION = "X-Bittensor-Version"
HEADER_HOTKEY = "X-Bittensor-Hotkey"
HEADER_RECEIVER = "X-Bittensor-Receiver"
HEADER_NONCE = "X-Bittensor-Nonce"
HEADER_CRYPTO = "X-Bittensor-Crypto"
HEADER_SIGNATURE = "X-Bittensor-Signature"

DEFAULT_MAX_AGE = 10.0
DEFAULT_ALLOWED_SKEW = 2.0
_NO_RECEIVER = "-"

_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58encode(raw: bytes) -> str:
    """Encode bytes as Base58 (for deterministic Substrate-style SS58 addresses)."""
    num = int.from_bytes(raw, "big")
    chars: list[str] = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(_BASE58_ALPHABET[rem])
    leading_zeros = len(raw) - len(raw.lstrip(b"\x00"))
    return ("1" * leading_zeros) + "".join(reversed(chars))


def _b58decode(encoded: str) -> bytes:
    """Decode Base58 text into raw bytes."""
    if not encoded:
        raise ValueError("Empty Base58 string")
    num = 0
    for ch in encoded:
        idx = _BASE58_ALPHABET.find(ch)
        if idx < 0:
            raise ValueError(f"Invalid Base58 character: {ch!r}")
        num = num * 58 + idx
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    leading_ones = len(encoded) - len(encoded.lstrip("1"))
    return (b"\x00" * leading_ones) + raw


def encode_ss58(public_key_bytes: bytes, ss58_format: int = 42) -> str:
    """Encode a 32-byte Ed25519/SR25519 public key into a valid SS58 address."""
    if len(public_key_bytes) != 32:
        raise ValueError("SS58 public key must be exactly 32 bytes")
    if not (0 <= ss58_format < 64):
        raise ValueError("Simple SS58 format must be in 0..63")
    prefix = bytes([ss58_format])
    checksum_input = b"SS58PRE" + prefix + public_key_bytes
    checksum = hashlib.blake2b(checksum_input, digest_size=64).digest()[:2]
    return _b58encode(prefix + public_key_bytes + checksum)


def decode_ss58(address: str) -> bytes:
    """Decode and checksum-verify a simple SS58 address back to its 32-byte public key."""
    raw = _b58decode(address)
    if len(raw) != 35:
        raise ValueError(f"Invalid SS58 address length: {len(raw)}")
    prefix = raw[:1]
    pubkey = raw[1:33]
    checksum = raw[33:35]
    expected = hashlib.blake2b(b"SS58PRE" + prefix + pubkey, digest_size=64).digest()[:2]
    if checksum != expected:
        raise ValueError("Invalid SS58 checksum")
    return pubkey


class AuthError(Exception):
    """Base authentication error for btauth/1 verification."""


class MalformedAuthError(AuthError):
    """Required authentication header is missing or malformed."""


class WrongReceiverError(AuthError):
    """Request was signed for a different receiver hotkey."""


class StaleRequestError(AuthError):
    """Request nonce falls outside the allowed freshness window."""


class ReplayedRequestError(AuthError):
    """(hotkey, nonce) pair was already consumed within the replay window."""


class BadSignatureError(AuthError):
    """Cryptographic signature verification failed or sender scheme is untrusted."""


@dataclass(frozen=True)
class VerifiedCaller:
    """Authenticated caller returned after cryptographic btauth/1 verification."""

    hotkey_ss58: str
    nonce_ns: int
    scheme: str


class NonceStore(Protocol):
    """Replay protection state for consumed (hotkey, nonce_ns) pairs."""

    retention: float

    def check_and_store(self, hotkey_ss58: str, nonce_ns: int) -> bool: ...


class InMemoryNonceStore:
    """Thread-safe in-memory nonce replay cache with monotonic expiry."""

    def __init__(self, retention: float = 60.0) -> None:
        if retention <= 0:
            raise ValueError("retention must be positive")
        self.retention = retention
        self._seen: set[tuple[str, int]] = set()
        self._expiry: deque[tuple[float, tuple[str, int]]] = deque()
        self._lock = threading.Lock()

    def check_and_store(self, hotkey_ss58: str, nonce_ns: int) -> bool:
        key = (hotkey_ss58, nonce_ns)
        now = time.monotonic()
        with self._lock:
            while self._expiry and self._expiry[0][0] <= now:
                self._seen.discard(self._expiry.popleft()[1])
            if key in self._seen:
                return False
            self._seen.add(key)
            self._expiry.append((now + self.retention, key))
            return True


@dataclass(frozen=True)
class LocalEd25519Identity:
    """Real Ed25519 keypair encoded with a valid SS58 address for btauth/1."""

    private_key: Ed25519PrivateKey
    public_key_bytes: bytes
    ss58_address: str
    scheme: str = "ed25519"

    @classmethod
    def generate(cls) -> LocalEd25519Identity:
        priv = Ed25519PrivateKey.generate()
        pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        return cls(
            private_key=priv,
            public_key_bytes=pub_bytes,
            ss58_address=encode_ss58(pub_bytes),
        )

    @classmethod
    def from_seed(cls, seed_label: str) -> LocalEd25519Identity:
        """Deterministically derive an Ed25519 identity from a seed string (for reproducible tests)."""
        seed = hashlib.sha256(seed_label.encode("utf-8")).digest()
        priv = Ed25519PrivateKey.from_private_bytes(seed)
        pub_bytes = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        return cls(
            private_key=priv,
            public_key_bytes=pub_bytes,
            ss58_address=encode_ss58(pub_bytes),
        )

    def sign(self, message: bytes) -> bytes:
        return self.private_key.sign(message)


def build_btauth_payload(
    *,
    scheme: str,
    method: str,
    path: str,
    body: bytes,
    nonce_ns: int,
    sender_ss58: str,
    receiver_ss58: str | None,
) -> bytes:
    """Build the exact normative 8-line UTF-8 btauth/1 signed payload."""
    lines = (
        PROTOCOL,
        scheme,
        method.upper(),
        path,
        hashlib.sha256(body).hexdigest(),
        str(nonce_ns),
        sender_ss58,
        receiver_ss58 or _NO_RECEIVER,
    )
    return "\n".join(lines).encode("utf-8")


def _try_import_bittensor_http_auth() -> Any | None:
    try:
        import bittensor as bt

        return getattr(bt, "http_auth", None)
    except Exception:
        return None


class BtAuthBackend:
    """Unified btauth/1 signer and verifier supporting native Bittensor v11 and local Ed25519."""

    def __init__(
        self,
        *,
        nonce_store: NonceStore | None = None,
        max_age: float = DEFAULT_MAX_AGE,
        allowed_skew: float = DEFAULT_ALLOWED_SKEW,
        prefer_native_bittensor: bool = True,
    ) -> None:
        self._nonce_store: NonceStore = nonce_store or InMemoryNonceStore(
            retention=max(60.0, max_age + allowed_skew + 10.0)
        )
        self._max_age = max_age
        self._allowed_skew = allowed_skew
        self._bt_http_auth = _try_import_bittensor_http_auth() if prefer_native_bittensor else None
        self._trusted_schemes: dict[str, str] = {}
        self._lock = threading.Lock()

    @property
    def using_native_bittensor(self) -> bool:
        return self._bt_http_auth is not None

    def register_trusted_sender(self, sender_ss58: str, scheme: str = "ed25519") -> None:
        """Register a sender's trusted signature scheme from metagraph or static config."""
        if scheme not in {"ed25519", "sr25519"}:
            raise ValueError(f"Unsupported btauth/1 signature scheme: {scheme}")
        decode_ss58(sender_ss58)
        with self._lock:
            self._trusted_schemes[sender_ss58] = scheme

    def replace_trusted_senders(self, mapping: Mapping[str, str]) -> None:
        """Atomically replace the trusted sender scheme snapshot."""
        validated: dict[str, str] = {}
        for sender, scheme in mapping.items():
            if scheme not in {"ed25519", "sr25519"}:
                raise ValueError(f"Unsupported btauth/1 signature scheme: {scheme}")
            decode_ss58(sender)
            validated[sender] = scheme
        with self._lock:
            self._trusted_schemes = validated

    def sign_request(
        self,
        signer: Any,
        *,
        method: str,
        path: str,
        body: bytes = b"",
        receiver_ss58: str | None = None,
        nonce_ns: int | None = None,
    ) -> dict[str, str]:
        """Sign an HTTP request with either a Bittensor Wallet or a LocalEd25519Identity."""
        if isinstance(signer, LocalEd25519Identity):
            nonce = time.time_ns() if nonce_ns is None else int(nonce_ns)
            payload = build_btauth_payload(
                scheme=signer.scheme,
                method=method,
                path=path,
                body=body,
                nonce_ns=nonce,
                sender_ss58=signer.ss58_address,
                receiver_ss58=receiver_ss58,
            )
            signature = signer.sign(payload)
            headers = {
                HEADER_VERSION: VERSION,
                HEADER_HOTKEY: signer.ss58_address,
                HEADER_NONCE: str(nonce),
                HEADER_SIGNATURE: "0x" + signature.hex(),
                HEADER_CRYPTO: signer.scheme,
            }
            if receiver_ss58 is not None:
                headers[HEADER_RECEIVER] = receiver_ss58
            return headers

        if self._bt_http_auth is not None:
            result: dict[str, str] = self._bt_http_auth.sign(
                signer,
                method=method,
                path=path,
                body=body,
                receiver_ss58=receiver_ss58,
                nonce_ns=nonce_ns,
            )
            return result

        raise RuntimeError(
            "Native bittensor.http_auth is unavailable for non-LocalEd25519Identity signers"
        )

    def verify_request(
        self,
        headers: Mapping[str, str],
        body: bytes,
        *,
        method: str,
        path: str,
        self_hotkey_ss58: str,
        expected_scheme: str | None = None,
        require_receiver: bool = True,
        now_ns: int | None = None,
    ) -> VerifiedCaller:
        """Verify btauth/1 request headers against raw body bytes, freshness, and replay cache."""
        lowered = {k.lower(): v for k, v in headers.items()}
        declared_scheme = lowered.get(HEADER_CRYPTO.lower(), "sr25519")
        sender = lowered.get(HEADER_HOTKEY.lower(), "")

        # Resolve expected scheme from explicit arg or trusted registry (fail closed).
        resolved_scheme = expected_scheme
        if resolved_scheme is None:
            with self._lock:
                resolved_scheme = self._trusted_schemes.get(sender)

        # Delegate to native bittensor.http_auth when available and using sr25519 or native verifier.
        if self._bt_http_auth is not None and (
            resolved_scheme == "sr25519" or declared_scheme == "sr25519"
        ):
            return self._verify_native(
                headers=headers,
                body=body,
                method=method,
                path=path,
                self_hotkey_ss58=self_hotkey_ss58,
                expected_scheme=resolved_scheme,
                require_receiver=require_receiver,
                now_ns=now_ns,
            )

        return self._verify_ed25519(
            lowered=lowered,
            body=body,
            method=method,
            path=path,
            self_hotkey_ss58=self_hotkey_ss58,
            expected_scheme=resolved_scheme,
            require_receiver=require_receiver,
            now_ns=now_ns,
        )

    def _verify_native(
        self,
        *,
        headers: Mapping[str, str],
        body: bytes,
        method: str,
        path: str,
        self_hotkey_ss58: str,
        expected_scheme: str | None,
        require_receiver: bool,
        now_ns: int | None,
    ) -> VerifiedCaller:
        bt_auth = self._bt_http_auth
        assert bt_auth is not None
        expected_crypto_type: int | None = None
        if expected_scheme is not None:
            import bittensor as bt

            expected_crypto_type = (
                bt.CRYPTO_SR25519 if expected_scheme == "sr25519" else bt.CRYPTO_ED25519
            )
        try:
            caller = bt_auth.verify(
                headers,
                body,
                method=method,
                path=path,
                self_hotkey_ss58=self_hotkey_ss58,
                expected_crypto_type=expected_crypto_type,
                max_age=self._max_age,
                allowed_skew=self._allowed_skew,
                require_receiver=require_receiver,
                nonce_store=self._nonce_store,
                now_ns=now_ns,
            )
            scheme_name = "sr25519" if expected_scheme != "ed25519" else "ed25519"
            return VerifiedCaller(
                hotkey_ss58=caller.hotkey_ss58,
                nonce_ns=caller.nonce_ns,
                scheme=scheme_name,
            )
        except bt_auth.MalformedAuth as exc:
            raise MalformedAuthError(str(exc)) from None
        except bt_auth.WrongReceiver as exc:
            raise WrongReceiverError(str(exc)) from None
        except bt_auth.StaleRequest as exc:
            raise StaleRequestError(str(exc)) from None
        except bt_auth.ReplayedRequest as exc:
            raise ReplayedRequestError(str(exc)) from None
        except bt_auth.BadSignature as exc:
            raise BadSignatureError(str(exc)) from None
        except bt_auth.AuthError as exc:
            raise AuthError(str(exc)) from None

    def _verify_ed25519(
        self,
        *,
        lowered: dict[str, str],
        body: bytes,
        method: str,
        path: str,
        self_hotkey_ss58: str,
        expected_scheme: str | None,
        require_receiver: bool,
        now_ns: int | None,
    ) -> VerifiedCaller:
        version = lowered.get(HEADER_VERSION.lower())
        if version != VERSION:
            raise MalformedAuthError(
                f"missing or unsupported {HEADER_VERSION} (expected {VERSION!r})"
            )

        sender = lowered.get(HEADER_HOTKEY.lower())
        if not sender:
            raise MalformedAuthError(f"missing {HEADER_HOTKEY}")

        raw_nonce = lowered.get(HEADER_NONCE.lower())
        if raw_nonce is None:
            raise MalformedAuthError(f"missing {HEADER_NONCE}")
        try:
            nonce = int(raw_nonce)
        except ValueError:
            raise MalformedAuthError(f"{HEADER_NONCE} is not a decimal integer") from None

        declared_scheme = lowered.get(HEADER_CRYPTO.lower(), "sr25519").strip().lower()
        if declared_scheme not in {"ed25519", "sr25519"}:
            raise MalformedAuthError(f"unsupported {HEADER_CRYPTO}")

        if expected_scheme is None:
            raise BadSignatureError("no trusted signature scheme configured for sender")
        if declared_scheme != expected_scheme:
            raise BadSignatureError(
                "declared signature scheme does not match the trusted sender scheme"
            )
        if declared_scheme != "ed25519":
            raise BadSignatureError(
                "sr25519 verification requires native bittensor-core runtime"
            )

        raw_sig = lowered.get(HEADER_SIGNATURE.lower())
        if raw_sig is None:
            raise MalformedAuthError(f"missing {HEADER_SIGNATURE}")
        try:
            signature = bytes.fromhex(raw_sig.removeprefix("0x"))
        except ValueError:
            raise MalformedAuthError(f"{HEADER_SIGNATURE} is not hex") from None

        receiver = lowered.get(HEADER_RECEIVER.lower())
        if receiver is None:
            if require_receiver:
                raise WrongReceiverError(
                    f"missing {HEADER_RECEIVER}: server requires receiver-bound requests"
                )
        elif receiver != self_hotkey_ss58:
            raise WrongReceiverError("request was signed for a different receiving hotkey")

        now = time.time_ns() if now_ns is None else now_ns
        if now - nonce > self._max_age * 1e9:
            raise StaleRequestError(f"nonce is older than the {self._max_age:g}s window")
        if nonce - now > self._allowed_skew * 1e9:
            raise StaleRequestError(f"nonce is more than {self._allowed_skew:g}s in the future")

        try:
            pubkey_bytes = decode_ss58(sender)
            if len(signature) != 64:
                raise ValueError("Ed25519 signature must be 64 bytes")
            pubkey = Ed25519PublicKey.from_public_bytes(pubkey_bytes)
        except ValueError:
            raise MalformedAuthError("invalid hotkey address or signature encoding") from None

        payload = build_btauth_payload(
            scheme=declared_scheme,
            method=method,
            path=path,
            body=body,
            nonce_ns=nonce,
            sender_ss58=sender,
            receiver_ss58=receiver,
        )
        try:
            pubkey.verify(signature, payload)
        except InvalidSignature:
            raise BadSignatureError("signature does not verify against the claimed hotkey") from None

        if self._max_age + self._allowed_skew > self._nonce_store.retention:
            raise ValueError("nonce store retention must cover max_age + allowed_skew")
        if not self._nonce_store.check_and_store(sender, nonce):
            raise ReplayedRequestError("this nonce was already accepted from this hotkey")

        return VerifiedCaller(hotkey_ss58=sender, nonce_ns=nonce, scheme=declared_scheme)
