"""Confere as identidades das transações de política e os resultados de duas execuções pareadas."""
import argparse
import hashlib
import json
from pathlib import Path


def load(folder, name):
    return json.loads((folder / name).read_bytes())


def compare(a, b):
    s1 = load(a, "resumo.json")
    s2 = load(b, "resumo.json")
    assert s1 == s2 and [s["k"] for s in s1] == [0, 1, 4, 8]
    runs = [load(p, "recibos.json") for p in (a, b)]
    checked = 0
    for d1, d2, s in zip(*runs,s1,strict=True):
        assert d1["k"]==d2["k"]==s["k"] and d1["B"]==d2["B"]
        for policy in ("baseline", "recovery"):
            one, two = d1[policy], d2[policy]
            expected = 8 if policy == "recovery" else 8-s["k"]
            assert one["deliveries"] == two["deliveries"] == expected
            assert one["consumed"] == two["consumed"] and sum(one["consumed"].values())==expected
            for r1, r2 in zip(one["receipts"],two["receipts"],strict=True):
                for field in ("transaction_hash","calldata_sha256","gas_used","status","action","from","to","logs"):
                    assert r1[field]==r2[field], (s["k"],policy,field)
                assert r1["status"]==1 and r1["block"]>d1["B"]
                checked+=1
        assert s["delta_gas"] == sum(r["gas_used"] for r in d1["recovery"]["receipts"] if r["action"] in {"recovery_root","delivery_recovered"})
        for who in (d1,d2):
            assert all("execution reverted" in msg for msg in who["rejection_checks"].values())
    return {"cenarios":[s["k"] for s in s1],"execucoes_por_cenario":2,
            "recibos_pos_corte_comparados":checked,
            "resultado":"resumos, estados finais e transações de política coincidentes",
            "resumo_csv_sha256":hashlib.sha256((a/"resumo.csv").read_bytes()).hexdigest(),
            "resumo_csv_repeticao_sha256":hashlib.sha256((b/"resumo.csv").read_bytes()).hexdigest()}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("pastas",type=Path,nargs=2)
    out = compare(*p.parse_args().pastas)
    print(json.dumps(out,indent=2,ensure_ascii=False))
