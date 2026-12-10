import hashlib
import json
import os
import subprocess
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from proofcrew.quorum import sign_quorum, verify_quorum
from proofcrew.receipts import ReceiptChain

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _evidence():
    """A genuine, complete chain whose final receipt pins the deliverable."""
    deliverable = b"quorum deliverable"
    chain = ReceiptChain()
    chain.append("planner", "plan", {"task": "quorum test"})
    chain.append(
        "crew",
        "final",
        {"deliverable_sha256": hashlib.sha256(deliverable).hexdigest()},
    )
    return chain.receipts, deliverable


def _operator():
    key = Ed25519PrivateKey.generate()
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def _two_operators():
    priv_a, pub_a = _operator()
    priv_b, pub_b = _operator()
    return {"alice": priv_a, "bob": priv_b}, {"alice": pub_a, "bob": pub_b}


def test_empty_quorum_fails_closed():
    assert verify_quorum([], b"artifact", {"version": 1, "attestations": {}}, {}, 2)["accepted"] is False

def test_unknown_operator_cannot_satisfy_quorum():
    assert verify_quorum([], b"artifact", {"version": 1, "attestations": {"unknown": {}}}, {}, 1)["valid"] == 0

def test_same_public_key_does_not_count_twice():
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    # No valid signed receipt exists here: fail closed regardless of aliases.
    result = verify_quorum([], b"artifact", {"version": 1, "attestations": {"a": {}, "b": {}}}, {"a": pem, "b": pem}, 2)
    assert result["accepted"] is False


def test_two_distinct_operators_meet_threshold_two():
    # Positive acceptance — the case the rejection-only suite never proved:
    # two distinct pinned operators sign the same genuine evidence and a
    # threshold of 2 accepts, naming both operators.
    receipts, deliverable = _evidence()
    private_keys, public_keys = _two_operators()
    bundle = sign_quorum(receipts, deliverable, private_keys)
    result = verify_quorum(receipts, deliverable, bundle, public_keys, 2)
    assert result["accepted"] is True
    assert result["valid"] == 2
    assert sorted(result["operators"]) == ["alice", "bob"]
    assert result["rejected"] == []


def test_two_operators_do_not_meet_threshold_three():
    receipts, deliverable = _evidence()
    private_keys, public_keys = _two_operators()
    bundle = sign_quorum(receipts, deliverable, private_keys)
    result = verify_quorum(receipts, deliverable, bundle, public_keys, 3)
    assert result["accepted"] is False
    assert result["valid"] == 2


def test_one_of_two_signatures_meets_threshold_one_only():
    receipts, deliverable = _evidence()
    private_keys, public_keys = _two_operators()
    bundle = sign_quorum(receipts, deliverable, {"alice": private_keys["alice"]})
    assert verify_quorum(receipts, deliverable, bundle, public_keys, 1)["accepted"] is True
    assert verify_quorum(receipts, deliverable, bundle, public_keys, 2)["accepted"] is False


def test_quorum_rejects_tampered_deliverable():
    receipts, deliverable = _evidence()
    private_keys, public_keys = _two_operators()
    bundle = sign_quorum(receipts, deliverable, private_keys)
    result = verify_quorum(receipts, b"tampered deliverable", bundle, public_keys, 2)
    assert result["accepted"] is False
    assert result["valid"] == 0


def test_quorum_cli_sign_and_verify_round_trip(tmp_path):
    # The shipped CLI wiring (attest_receipts.py sign-quorum/verify-quorum):
    # two operators sign a real package on disk; verification against the
    # pinned public keys accepts at threshold 2 and refuses at threshold 3.
    receipts, deliverable = _evidence()
    private_keys, public_keys = _two_operators()
    chain = ReceiptChain()
    chain.receipts = receipts
    receipts_path = tmp_path / "receipts.jsonl"
    receipts_path.write_text(chain.to_jsonl(), encoding="utf-8")
    deliverable_path = tmp_path / "deliverable.md"
    deliverable_path.write_bytes(deliverable)
    signer_args = []
    for operator, pem in sorted(private_keys.items()):
        key_path = tmp_path / f"{operator}-private.pem"
        key_path.write_bytes(pem)
        signer_args += ["--signer", f"{operator}={key_path}"]
    bundle_path = tmp_path / "quorum.json"
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "attest_receipts.py"),
         "sign-quorum", str(receipts_path), str(deliverable_path),
         str(bundle_path), *signer_args],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "QUORUM SIGNED" in proc.stdout
    trust_args = []
    for operator, pem in sorted(public_keys.items()):
        key_path = tmp_path / f"{operator}-public.pem"
        key_path.write_bytes(pem)
        trust_args += ["--trust", f"{operator}={key_path}"]
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "attest_receipts.py"),
         "verify-quorum", str(receipts_path), str(deliverable_path),
         str(bundle_path), "--threshold", "2", *trust_args],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "QUORUM VALID" in proc.stdout
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "attest_receipts.py"),
         "verify-quorum", str(receipts_path), str(deliverable_path),
         str(bundle_path), "--threshold", "3", *trust_args],
        capture_output=True, text=True,
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "QUORUM INVALID" in proc.stderr
    # The bundle on disk really carries both operators' attestations.
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert sorted(bundle["attestations"]) == ["alice", "bob"]
