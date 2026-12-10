#!/usr/bin/env python3
"""Sign or independently verify a completed ProofCrew evidence package.

Sign:   python attest_receipts.py sign RECEIPTS DELIVERABLE PRIVATE_KEY OUT
Verify: python attest_receipts.py verify RECEIPTS DELIVERABLE ATTESTATION TRUSTED_PUBLIC_KEY

Multi-operator quorum (several independent operators must sign the same
evidence before it is accepted):
    python attest_receipts.py sign-quorum RECEIPTS DELIVERABLE OUT \
        --signer OPERATOR=PRIVATE_KEY [--signer OPERATOR=PRIVATE_KEY ...]
    python attest_receipts.py verify-quorum RECEIPTS DELIVERABLE BUNDLE \
        --threshold N --trust OPERATOR=PUBLIC_KEY [--trust OPERATOR=PUBLIC_KEY ...]

Key files are operator-managed; no keys are generated or committed here.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from proofcrew.attestation import load_attestation, sign_attestation, verify_attestation
from proofcrew.quorum import sign_quorum, verify_quorum
from proofcrew.receipts import load_receipts


def _operator_keys(pairs: list[str] | None, flag: str) -> dict[str, bytes]:
    """Parse repeatable OPERATOR=KEY_PATH options into {operator: key bytes}."""
    keys: dict[str, bytes] = {}
    for pair in pairs or []:
        operator, sep, path = pair.partition("=")
        if not sep or not operator.strip() or not path:
            raise ValueError(f"{flag} expects OPERATOR=KEY_PATH, got {pair!r}")
        if operator in keys:
            raise ValueError(f"{flag}: operator {operator!r} given twice")
        keys[operator] = Path(path).read_bytes()
    return keys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    for operation in ("sign", "verify"):
        command = sub.add_parser(operation)
        command.add_argument("receipts")
        command.add_argument("deliverable")
        command.add_argument("evidence_or_key")
        command.add_argument("output_or_key")
    quorum_sign = sub.add_parser("sign-quorum")
    quorum_sign.add_argument("receipts")
    quorum_sign.add_argument("deliverable")
    quorum_sign.add_argument("output")
    quorum_sign.add_argument(
        "--signer", action="append", required=True, metavar="OPERATOR=PRIVATE_KEY",
        help="one signing operator and its private key PEM path; repeat per operator",
    )
    quorum_verify = sub.add_parser("verify-quorum")
    quorum_verify.add_argument("receipts")
    quorum_verify.add_argument("deliverable")
    quorum_verify.add_argument("bundle")
    quorum_verify.add_argument("--threshold", type=int, required=True)
    quorum_verify.add_argument(
        "--trust", action="append", required=True, metavar="OPERATOR=PUBLIC_KEY",
        help="one trusted operator and its pinned public key PEM path; repeat per operator",
    )
    args = parser.parse_args(argv)
    try:
        receipts = load_receipts(args.receipts)
        deliverable = Path(args.deliverable).read_bytes()
        if args.operation == "sign":
            key = Path(args.evidence_or_key).read_bytes()
            attestation = sign_attestation(receipts, deliverable, key)
            with open(args.output_or_key, "x", encoding="utf-8") as fh:
                json.dump(attestation, fh, sort_keys=True, indent=2)
                fh.write("\n")
            print("ATTESTATION SIGNED (key identity must be independently trusted)")
        elif args.operation == "verify":
            attestation = load_attestation(args.evidence_or_key)
            key = Path(args.output_or_key).read_bytes()
            problems = verify_attestation(receipts, deliverable, attestation, key)
            if problems:
                print("ATTESTATION INVALID: " + "; ".join(problems), file=sys.stderr)
                return 1
            print("ATTESTATION VALID (signed bytes and pinned key; not model factuality)")
        elif args.operation == "sign-quorum":
            private_keys = _operator_keys(args.signer, "--signer")
            bundle = sign_quorum(receipts, deliverable, private_keys)
            with open(args.output, "x", encoding="utf-8") as fh:
                json.dump(bundle, fh, sort_keys=True, indent=2)
                fh.write("\n")
            print(
                f"QUORUM SIGNED ({len(bundle['attestations'])} operator(s); "
                "each key identity must be independently trusted)"
            )
        else:  # verify-quorum
            bundle = load_attestation(args.bundle)
            trusted_keys = _operator_keys(args.trust, "--trust")
            result = verify_quorum(
                receipts, deliverable, bundle, trusted_keys, args.threshold
            )
            if not result["accepted"]:
                print(
                    "QUORUM INVALID: "
                    f"{result['valid']} valid operator signature(s), "
                    f"threshold is {result['threshold']}"
                    + (f"; rejected: {', '.join(result.get('rejected', []))}" if result.get("rejected") else "")
                    + (f"; {result['reason']}" if result.get("reason") else ""),
                    file=sys.stderr,
                )
                return 1
            print(
                f"QUORUM VALID ({result['valid']} distinct pinned operator(s) "
                f"meet threshold {result['threshold']}: "
                f"{', '.join(result['operators'])}; not model factuality)"
            )
        return 0
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print("ATTESTATION ERROR: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
