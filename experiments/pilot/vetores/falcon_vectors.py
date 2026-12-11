"""Generate or verify public test vectors for the migration experiment.

Requires pqcrypto==0.3.4. No signing keys are written to disk.
"""
import argparse
import json
from hashlib import sha256, shake_256
from importlib.metadata import version
from pathlib import Path

from pqcrypto.sign import falcon_padded_512 as falcon


N = 512
Q = 12289
DOMAIN = b"IT3:AVAX-ETH:RECOVERY:v1"
SCENARIOS = (1, 4, 8)


def root_for(size):
    nodes = [sha256(b"\x00" + i.to_bytes(32, "big")).digest() for i in range(1, size + 1)]
    while len(nodes) > 1:
        nodes = [
            sha256(b"\x01" + min(a, b) + max(a, b)).digest()
            for a, b in zip(nodes[::2], nodes[1::2], strict=True)
        ]
    return nodes[0]


def unsigned_coefficients(encoded_public):
    if len(encoded_public) != 897 or encoded_public[0] != 9:
        raise ValueError("Unexpected Falcon-512 public key")
    bits = int.from_bytes(encoded_public[1:], "big")
    coefficients = [(bits >> (14 * (N - i - 1))) & 0x3fff for i in range(N)]
    if any(a >= Q for a in coefficients):
        raise ValueError("Public coefficient outside the field")
    return coefficients


def signature_coefficients(encoded_signature):
    if len(encoded_signature) != 666 or encoded_signature[0] != 0x39:
        raise ValueError("Unexpected padded Falcon-512 signature")
    bits = "".join(f"{b:08b}" for b in encoded_signature[41:])
    pos, coefficients = 0, []
    for _ in range(N):
        negative = bits[pos] == "1"
        lo = int(bits[pos + 1:pos + 8], 2)
        pos += 8
        end = bits.index("1", pos)
        hi = end - pos
        if hi > 15 or (negative and hi == lo == 0):
            raise ValueError("Noncanonical signature coefficient")
        value = (hi << 7) | lo
        coefficients.append(-value if negative else value)
        pos = end + 1
    if "1" in bits[pos:]:
        raise ValueError("Unexpected trailing signature bits")
    return coefficients


def compact(values):
    """16 little-endian 16-bit field residues per ABI big-endian hex word."""
    return [
        f"0x{sum((v % Q) << (16 * j) for j, v in enumerate(values[i:i + 16])):064x}"
        for i in range(0, N, 16)
    ]


def packed_public_key(encoded_public):
    # Evaluate h at the odd powers of 49 (primitive 1024th root mod q)
    # in bit-reversed order, matching the forward NTT of ZKNOX_falcon.sol.
    coefficients = unsigned_coefficients(encoded_public)
    evaluations = []
    for i in range(N):
        j = int(f"{i:09b}"[::-1], 2)
        x = pow(49, 2 * j + 1, Q)
        acc = 0
        for c in reversed(coefficients):
            acc = (x * acc + c) % Q
        evaluations.append(acc)
    return compact(evaluations)


def check_equation(public, message, signature):
    """Independent integer-domain check in Z_q[x]/(x^512+1), no NTT."""
    h = unsigned_coefficients(public)
    s2 = signature_coefficients(signature)
    xof = shake_256(signature[1:41] + message)
    prefix = xof.digest(4096)
    c = []
    offset = 0
    while len(c) < N:
        if offset + 2 > len(prefix):
            prefix = xof.digest(2 * len(prefix))
        val = int.from_bytes(prefix[offset:offset + 2], "big")
        offset += 2
        if val < 5 * Q:
            c.append(val % Q)
    product = [0] * (2 * N)
    for i, a in enumerate(h):
        for j, b in enumerate(s2):
            product[i + j] += a * b
    s1 = [(c[i] - product[i] + product[i + N] + Q // 2) % Q - Q // 2 for i in range(N)]
    return sum(a*a for a in s1) + sum(a*a for a in s2) <= 34034726


def hx(raw):
    return "0x" + raw.hex()


def make_vectors():
    pairs = [falcon.generate_keypair() for _ in range(3)]
    pubs = [p for p, _ in pairs]
    vector = {
        "algorithm": "Falcon-512 padded; SHAKE256 hash-to-point",
        "generator": "pqcrypto " + version("pqcrypto"),
        "domain_ascii": DOMAIN.decode(),
        "public_keys_encoded": [hx(p) for p in pubs],
        "keys": [packed_public_key(p) for p in pubs],
        "scenarios": {},
    }
    for size in SCENARIOS:
        root = root_for(size)
        digest = sha256(DOMAIN + root).digest()
        signatures = []
        for idx in (0, 1):
            raw = falcon.sign(pairs[idx][1], digest)
            signatures.append({"key": idx, "encoded": hx(raw), "salt": hx(raw[1:41]),
                               "s2": compact(signature_coefficients(raw))})
        vector["scenarios"][str(size)] = {"root": hx(root), "digest": hx(digest), "signatures": signatures}
    return vector


def verify_vectors(v):
    pubs = [bytes.fromhex(s[2:]) for s in v["public_keys_encoded"]]
    if len(set(pubs)) != 3 or len(pubs) != 3 or [packed_public_key(p) for p in pubs] != v["keys"]:
        raise ValueError("Incorrect public keys")
    if set(v["scenarios"]) != {str(s) for s in SCENARIOS}:
        raise ValueError("Incorrect scenarios")
    for size in SCENARIOS:
        s = v["scenarios"][str(size)]
        root = root_for(size)
        digest = sha256(DOMAIN + root).digest()
        if s["root"] != hx(root) or s["digest"] != hx(digest):
            raise ValueError("Unexpected root or digest")
        if [sig["key"] for sig in s["signatures"]] != [0, 1]:
            raise ValueError("Expected distinct signers 0 and 1")
        for sig in s["signatures"]:
            idx = sig["key"]
            raw = bytes.fromhex(sig["encoded"][2:])
            if not falcon.verify(pubs[idx], digest, raw) or not check_equation(pubs[idx], digest, raw):
                raise ValueError("Invalid signature")
            if falcon.verify(pubs[2], digest, raw):
                raise ValueError("Unexpected verification with a different public key")
            if falcon.verify(pubs[idx], bytes([digest[0] ^ 1]) + digest[1:], raw):
                raise ValueError("Unexpected verification of a different message")
            if sig["salt"] != hx(raw[1:41]) or sig["s2"] != compact(signature_coefficients(raw)):
                raise ValueError("Encoding does not match the captured signature")
    print("Verified 3 distinct keys and 6 signatures on 3 domain-bound roots with PQClean and the Falcon norm equation.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generate", metavar="OUTPUT", type=Path, help="Write fresh random vectors to a new file")
    cli.add_argument("--verify", type=Path, default=Path(__file__).with_name("falcon.json"))
    args = cli.parse_args()
    if args.generate:
        v = make_vectors()
        verify_vectors(v)
        with args.generate.open("x", encoding="utf-8") as out:
            json.dump(v, out, indent=2)
            out.write("\n")
    else:
        verify_vectors(json.loads(args.verify.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
