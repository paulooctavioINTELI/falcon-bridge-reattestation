"""Modelo de custo, somente entradas válidas do experimento. Endereços locais."""
from hashlib import shake_256
from functools import lru_cache

from eth.vm.forks.cancun import CancunVM
from eth.vm.forks.cancun.computation import CancunComputation
from eth.vm.forks.cancun.state import CancunState
from eth.exceptions import VMError
from falcon_vectors import Q, N, unsigned_coefficients, signature_coefficients


def encode14(coeffs):
    packed = 0
    for c in coeffs:
        packed = (packed << 14) | c
    return packed.to_bytes(896, "big")


@lru_cache(maxsize=3)
def inverse_public_key(packed):
    # The draft supplies the 896-byte public key already in the NTT domain.
    a = unsigned_coefficients(b"\x09" + packed)
    m, t = N, 1
    while m > 1:
        h = m // 2
        for i in range(h):
            z_inv = pow(49, -int(f"{h+i:09b}"[::-1],2), Q)
            for j in range(2*i*t, 2*i*t+t):
                u, v = a[j], a[j+t]
                a[j], a[j+t] = (u+v)%Q, (u-v)*z_inv%Q
        m, t = h, t*2
    n_inv = pow(N,-1,Q)
    return [v*n_inv % Q for v in a]


def hash_point(comp):
    comp.consume_gas(1000, reason="EIP-8052 SHAKE")
    data = comp.msg.data_as_bytes
    if len(data) != 698:
        raise VMError("length")
    stream = shake_256(data[32:72] + data[:32])
    size = 2048
    while True:
        raw = stream.digest(size)
        candidates = [int.from_bytes(raw[i:i+2], "big") for i in range(0,size,2)]
        coeffs = [x % Q for x in candidates if x < 5*Q][:N]
        if len(coeffs) == N:
            break
        size *= 2
    comp.output = encode14(coeffs)
    return comp


def core(comp):
    comp.consume_gas(2000, reason="EIP-8052 CORE")
    data = comp.msg.data_as_bytes
    if len(data) != 2458 or data[665] != 0:
        raise VMError("encoding")
    s2 = signature_coefficients(b"\x39" + data[:665])
    h = inverse_public_key(data[666:1562])
    c = unsigned_coefficients(b"\x09" + data[1562:])
    product = [0] * (2*N)
    for i, x in enumerate(h):
        for j, y in enumerate(s2):
            product[i+j] += x*y
    s1 = [(c[i]-product[i]+product[i+N]+Q//2) % Q-Q//2 for i in range(N)]
    if sum(v*v for v in s1) + sum(v*v for v in s2) < 34034726:
        comp.output = (1).to_bytes(32, "big")
    return comp


class NativeComputation(CancunComputation):
    _precompiles = {**CancunComputation._precompiles,
                    (0x100).to_bytes(20,"big"): hash_point, (0x102).to_bytes(20,"big"): core}


class NativeState(CancunState):
    computation_class = NativeComputation


class Cancun8052(CancunVM):
    _state_class = NativeState
