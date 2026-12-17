"""Auditoria local e tabelas do ensaio complementar. Só biblioteca padrão."""

import csv, hashlib, json, sys, math, statistics as st
from collections import Counter
from modelo import P, ajustar, blocos


def sha(x):
    return hashlib.sha256(x).digest()


def root(ids):
    a = [sha(b"\0" + i.to_bytes(32, "big")) for i in ids]
    while len(a) > 1:
        a = [
            sha(b"\1" + min(x, y) + max(x, y))
            for x, y in zip(a[::2], a[1::2], strict=True)
        ]
    return a[0]


def ler(p):
    with p.open() as f:
        return [json.loads(s) for s in f]


def resumo(rows):
    def met(col):
        errors = [a[col] - a["observado"] for a in rows]
        return dict(
            epam=100 * st.mean(abs(e) / a["observado"] for e, a in zip(errors, rows)),
            eam=st.mean(map(abs, errors)),
            max_abs=max(map(abs, errors)),
        )

    return dict(
        n=len(rows),
        **{c: met(c) for c in ["antes", "com_H", "rpc_entrega_modelada", "simulado"]}
    )


def limites(x):
    return [min(x), st.median(x), max(x)]


def calcular(p1, p2):
    fit, faixas, (b, d0) = ajustar()
    vs = json.loads((P / "vetores.json").read_text())
    dados = ler(p1)
    sim = ler(p2)
    assert len(dados) == 330 and len(sim) == 300
    assert len(set(x for v in vs for x in v["publicas"])) == 8
    series = {(v["grupo"], s["k"], s["r"]): s for v in vs for s in v["series"]}
    assert len(series) == 30 and len({s["raiz"] for s in series.values()}) == 15
    linhas = []
    quoruns = {}
    indices = set()
    for pos, a in enumerate(dados):
        q, g, k, r, j = [a[i] for i in ("q", "grupo", "k", "r", "j")]
        assert (q, g, k, r, j) not in indices
        indices.add((q, g, k, r, j))
        assert 1 <= j <= 10 and a["cliente"] == "anvil/v1.7.1"
        sc = series[g, k, r]
        raiz = root(sc["ids"])
        assert a["raiz"] == sc["raiz"] == raiz.hex() and len(sc["ids"]) == k
        d = sha(b"IT3:AVAX-ETH:RECOVERY:v1" + raiz)
        hs = [blocos(s, d) for s in sc["assinaturas"][j - 1][:q]]
        assert len(hs) == q
        h = sum(hs)
        rec = [a["pub"]] + a["entregas"]
        assert len(rec) == k + 1 and all(x["status"] == "0x1" for x in rec)
        assert a["pub"]["logs"][0]["topics"][1] == "0x" + raiz.hex()
        for tx, m in zip(a["entregas"], sc["ids"], strict=True):
            assert (
                tx["logs"][0]["topics"][2] == "0x" + raiz.hex()
                and int(tx["logs"][0]["topics"][1], 16) == m
            )
        if j == 1:
            assert a["duplicata"]["code"] == 3
        gases = [int(x["gasUsed"], 16) for x in rec]
        F = gases[0]
        assert a["rpc"] >= F
        assert all(a[n]["code"] == 3 for n in ["limite_consumo", "rpc_menos_um"])
        if (g, k, r) == ("A", 1, 1):
            quoruns.setdefault(q, []).append(F)
        if q > 2:
            assert (g, k, r) == ("A", 1, 1) and q in (3, 4, 5)
            continue
        s = sim[pos]
        assert all(
            a[c] == s[c] for c in ["grupo", "k", "r", "j", "raiz", "calldata_sha256"]
        )
        assert s["H"] == h and s["limite"] == math.ceil(faixas[h])
        assert all(x["status"] == "0x1" for x in s["chamadas"])
        gas_sim = [int(x["gasUsed"], 16) for x in s["chamadas"]]
        assert len(gas_sim) == len(gases)
        entrega = d0 + b * (k.bit_length() - 1)
        linhas.append(
            dict(
                grupo=g,
                k=k,
                r=r,
                j=j,
                raiz=a["raiz"],
                a=hs[0],
                b=hs[1],
                H=h,
                F=F,
                rpc=a["rpc"],
                folga=a["rpc"] - F,
                entregas=sum(gases[1:]),
                observado=sum(gases) / k,
                antes=fit / k + entrega,
                com_H=faixas[h] / k + entrega,
                rpc_entrega_modelada=a["rpc"] / k + entrega,
                simulado=sum(gas_sim) / k,
                iguais=sum(x == y for x, y in zip(gases, gas_sim)),
                falhou_limite_H=isinstance(s["teste"], dict)
                and s["teste"]["code"] == 3,
                ns_rpc=a["ns"],
                ns_H=s["ns_h"],
                ns_sim=s["ns_sim"],
            )
        )
    assert len(linhas) == 300 and all(len(quoruns[q]) == 10 for q in (2, 3, 4, 5))
    assert Counter((a["grupo"], a["k"], a["r"]) for a in linhas) == Counter(
        {(g, k, r): 10 for g in "AB" for k in (1, 4, 8) for r in range(1, 6)}
    )
    res = dict(
        ajuste=dict(fixo=fit, H=faixas, b=b, d0=d0),
        geral=resumo(linhas),
        por_k={k: resumo([a for a in linhas if a["k"] == k]) for k in (1, 4, 8)},
        por_dupla={g: resumo([a for a in linhas if a["grupo"] == g]) for g in "AB"},
        por_raiz={
            root: resumo([a for a in linhas if a["raiz"] == root])
            for root in sorted({a["raiz"] for a in linhas})
        },
        custo_medio_entrega_por_k={
            k: limites([a["entregas"] / k for a in linhas if a["k"] == k])
            for k in (1, 4, 8)
        },
        faixas=Counter(a["H"] for a in linhas),
        RPC_menos_F=limites([a["folga"] for a in linhas]),
        frequencia_ordem=Counter(str((a["a"], a["b"])) for a in linhas),
        por_ordem={
            str((i, j)): limites(
                [a["folga"] for a in linhas if a["a"] == i and a["b"] == j]
            )
            for i in (8, 9)
            for j in (8, 9)
        },
        ns={c: limites([a[c] for a in linhas]) for c in ("ns_rpc", "ns_H", "ns_sim")},
        simulacoes_iguais=sum(x["iguais"] for x in linhas),
        limite_H_reverteu=sum(x["falhou_limite_H"] for x in linhas),
        maximo_rpc={
            q: max(a["rpc"] for a in dados if a["q"] == q) for q in (2, 3, 4, 5)
        },
        subestima_F=sum(faixas[a["H"]] < a["F"] for a in linhas),
        quoruns={q: limites(c) for q, c in quoruns.items()},
    )
    return linhas, res


if __name__ == "__main__":
    assert __debug__
    a, b = sys.argv[1:3] if len(sys.argv) > 2 else ["recibos.jsonl", "simulacoes.jsonl"]
    rows, res = calcular(P / a, P / b)
    if "--gravar" in sys.argv:
        with (P / "previsoes.csv").open("w") as f:
            w = csv.DictWriter(f, fieldnames=rows[0])
            w.writeheader()
            w.writerows(rows)
        (P / "resumo.json").write_text(json.dumps(res, indent=2) + "\n")
    elif (P / "resumo.json").exists():
        saved = json.loads((P / "resumo.json").read_text())
        clean = json.loads(json.dumps(res))
        for d in [saved, clean]:
            d.pop("ns")
        assert saved == clean
        with (P / "previsoes.csv").open() as f:
            for x, y in zip(csv.DictReader(f), rows, strict=True):
                assert all(
                    x[k] == str(v) for k, v in y.items() if not k.startswith("ns_")
                )
    print(json.dumps({k: v for k, v in res.items() if k != "por_raiz"}, indent=1))
