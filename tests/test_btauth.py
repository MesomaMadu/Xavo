"""Cryptographic unit tests for normative Bittensor v11 btauth/1 authentication."""

from __future__ import annotations

import hashlib
import time

import pytest

from xavo.protocol.auth import (
    HEADER_CRYPTO,
    HEADER_HOTKEY,
    HEADER_NONCE,
    HEADER_RECEIVER,
    HEADER_SIGNATURE,
    HEADER_VERSION,
    BadSignatureError,
    BtAuthBackend,
    InMemoryNonceStore,
    LocalEd25519Identity,
    MalformedAuthError,
    ReplayedRequestError,
    StaleRequestError,
    WrongReceiverError,
    build_btauth_payload,
    decode_ss58,
    encode_ss58,
)


def test_ss58_roundtrip_and_checksum_validation() -> None:
    ident = LocalEd25519Identity.from_seed("ss58-test-key")
    decoded = decode_ss58(ident.ss58_address)
    assert decoded == ident.public_key_bytes
    assert encode_ss58(decoded) == ident.ss58_address

    # Mutate last character to break blake2b checksum.
    bad_char = "2" if ident.ss58_address[-1] != "2" else "3"
    corrupted = ident.ss58_address[:-1] + bad_char
    with pytest.raises(ValueError, match="checksum"):
        decode_ss58(corrupted)


def test_normative_btauth_payload_format() -> None:
    body = b'{"challenge_id":"abc"}'
    payload = build_btauth_payload(
        scheme="ed25519",
        method="post",
        path="/v1/challenge?x=1",
        body=body,
        nonce_ns=123456789,
        sender_ss58="5Sender",
        receiver_ss58="5Receiver",
    )
    expected = "\n".join(
        [
            "btauth/1",
            "ed25519",
            "POST",
            "/v1/challenge?x=1",
            hashlib.sha256(body).hexdigest(),
            "123456789",
            "5Sender",
            "5Receiver",
        ]
    ).encode("utf-8")
    assert payload == expected


def test_sign_verify_and_security_rejections() -> None:
    validator = LocalEd25519Identity.from_seed("validator-auth-1")
    miner = LocalEd25519Identity.from_seed("miner-auth-1")
    other_miner = LocalEd25519Identity.from_seed("miner-auth-2")

    auth = BtAuthBackend(prefer_native_bittensor=False)
    auth.register_trusted_sender(validator.ss58_address, "ed25519")

    body = b'{"hello":"world"}'
    now_ns = time.time_ns()
    headers = auth.sign_request(
        validator,
        method="POST",
        path="/v1/challenge",
        body=body,
        receiver_ss58=miner.ss58_address,
        nonce_ns=now_ns,
    )
    assert headers[HEADER_VERSION] == "1"
    assert headers[HEADER_HOTKEY] == validator.ss58_address
    assert headers[HEADER_RECEIVER] == miner.ss58_address
    assert headers[HEADER_CRYPTO] == "ed25519"
    assert headers[HEADER_SIGNATURE].startswith("0x")

    # 1. Tampered body must fail signature verification AND must not poison replay store.
    with pytest.raises(BadSignatureError):
        auth.verify_request(
            headers,
            b'{"hello":"tampered"}',
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns,
        )

    # 2. Tampered path or method must fail signature verification.
    with pytest.raises(BadSignatureError):
        auth.verify_request(
            headers,
            body,
            method="POST",
            path="/v1/challenge?evil=1",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns,
        )
    with pytest.raises(BadSignatureError):
        auth.verify_request(
            headers,
            body,
            method="GET",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns,
        )

    # 3. Wrong receiver must raise WrongReceiverError.
    with pytest.raises(WrongReceiverError):
        auth.verify_request(
            headers,
            body,
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=other_miner.ss58_address,
            now_ns=now_ns,
        )

    # 4. Stale (too old) and future (beyond skew) must raise StaleRequestError.
    with pytest.raises(StaleRequestError):
        auth.verify_request(
            headers,
            body,
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns + int(15 * 1e9),
        )
    with pytest.raises(StaleRequestError):
        auth.verify_request(
            headers,
            body,
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns - int(5 * 1e9),
        )

    # 5. Legitimate request with original nonce still succeeds (tampered attempt did not poison cache).
    caller = auth.verify_request(
        headers,
        body,
        method="POST",
        path="/v1/challenge",
        self_hotkey_ss58=miner.ss58_address,
        now_ns=now_ns,
    )
    assert caller.hotkey_ss58 == validator.ss58_address
    assert caller.nonce_ns == now_ns

    # 6. Immediate replay with identical nonce is rejected.
    with pytest.raises(ReplayedRequestError):
        auth.verify_request(
            headers,
            body,
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns,
        )


def test_fail_closed_untrusted_sender_and_malformed_headers() -> None:
    validator = LocalEd25519Identity.from_seed("untrusted-sender")
    miner = LocalEd25519Identity.from_seed("strict-miner")
    auth = BtAuthBackend(
        nonce_store=InMemoryNonceStore(retention=60.0),
        prefer_native_bittensor=False,
    )
    body = b"{}"
    now_ns = time.time_ns()
    headers = auth.sign_request(
        validator,
        method="POST",
        path="/v1/challenge",
        body=body,
        receiver_ss58=miner.ss58_address,
        nonce_ns=now_ns,
    )

    # Untrusted sender must fail closed even with a valid signature.
    with pytest.raises(BadSignatureError, match="no trusted signature scheme"):
        auth.verify_request(
            headers,
            body,
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            now_ns=now_ns,
        )

    # Missing required headers raise MalformedAuthError.
    bad_headers = dict(headers)
    del bad_headers[HEADER_NONCE]
    with pytest.raises(MalformedAuthError):
        auth.verify_request(
            bad_headers,
            body,
            method="POST",
            path="/v1/challenge",
            self_hotkey_ss58=miner.ss58_address,
            expected_scheme="ed25519",
            now_ns=now_ns,
        )
