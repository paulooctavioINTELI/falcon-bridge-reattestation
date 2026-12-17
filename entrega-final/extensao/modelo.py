"""Ajuste congelado a partir das três raízes originais, sem observar os novos recibos."""

import csv, hashlib, statistics as st
from pathlib import Path

P = Path(__file__).resolve().parent


def blocos(sig, d):
    b = bytes.fromhex(sig)[1:41]
    n = 8
    while True:
        x = hashlib.shake_256(b + d).digest(n * 136)
        if sum((a << 8 | c) < 61445 for a, c in zip(x[::2], x[1::2])) >= 512:
            return n
        n += 1


def ajustar():
    with (
        P.parent / "experimento/experiments/replicas/resultados/observacoes.csv"
    ).open() as f:
        t = [{k: int(float(v)) for k, v in row.items()} for row in csv.DictReader(f)]
    assert len(t) == 90
    coefs = {
        h: st.median(
            a["gas_publicacao"] for a in t if a["blocos_a"] + a["blocos_b"] == h
        )
        for h in (16, 17, 18)
    }
    fix = st.median(a["gas_publicacao"] for a in t)
    m = sorted(
        set(
            (a["k"].bit_length() - 1, a["gas_entregas_recuperadas"] / a["k"]) for a in t
        )
    )
    assert len(m) == 3
    return fix, coefs, st.linear_regression(*zip(*m))
