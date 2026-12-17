"""Reconstrói a sensibilidade desde os recibos armazenados. Requer apenas Python."""
import argparse
import csv
import io
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VARIANTS = ("ZKNOX_falcon","falcon8","ML-DSA-44","EIP-8052")


def receipts(variant,k,directory):
    if variant in ("ZKNOX_falcon","ML-DSA-44"):
        base = ROOT/"experiments"/"replicas" if variant=="ZKNOX_falcon" else HERE.parent/"mldsa"
        data = json.loads((base/"resultados"/f"recibos_k{k}.json").read_text())
        rows = [(r["publicacao"],r["entregas"]) for r in data["replicas"]]
    else:
        stem = "falcon8" if variant=="falcon8" else "eip8052"
        data = json.loads((directory/f"{stem}_{k}.json").read_text())
        rows = [(r["root"],r["deliveries"]) for r in data["records"]]
    return rows


def with_floor(receipt):
    # EIP-7623 applied transaction by transaction to ordinary (non-creation) calls.
    tokens = 4*receipt["calldata_bytes"] - 3*receipt["zero_bytes"]
    return max(receipt["gas_used"], 21000 + 10*tokens)


def with_floor_7976(receipt):
    """Aplica apenas o piso de 64 gas por byte da revisão 5ef38012."""
    return max(receipt["gas_used"], 21000 + 64 * receipt["calldata_bytes"])


def summarize(directory):
    rows = []
    for variant in VARIANTS:
        for k in (1,4,8):
            samples = receipts(variant,k,directory)
            assert len(samples) == 30
            publications, proofs, thresholds, floor_pubs, floor_thresholds = [], [], [], [], []
            alt_pubs, alt_deliveries, alt_costs, alt_shares = [], [], [], []
            roots_data = set()
            delivery_ids = set(range(1,k+1))
            for pub,delivs in samples:
                assert len(delivs) == k and {r["id"] for r in delivs} == delivery_ids
                assert pub["status"] == 1 and len(pub["logs"]) == 1
                assert all(r["status"] == 1 and len(r["logs"]) == 1 for r in delivs)
                assert pub["logs"][0]["topics"][1] == delivs[0]["logs"][0]["topics"][2]
                assert pub["calldata_sha256"] not in roots_data
                roots_data.add(pub["calldata_sha256"])
                proof = sum(r["gas_used"] for r in delivs)
                publications.append(pub["gas_used"])
                proofs.append(proof)
                thresholds.append((pub["gas_used"]+proof)/k)
                floor_pubs.append(with_floor(pub))
                floor_thresholds.append((floor_pubs[-1]+sum(with_floor(r) for r in delivs))/k)
                alt_pub = with_floor_7976(pub)
                alt_proof = sum(with_floor_7976(tx) for tx in delivs)
                alt_pubs.append(alt_pub)
                alt_deliveries.append(alt_proof)
                alt_costs.append((alt_pub + alt_proof) / k)
                alt_shares.append(100 * alt_pub / (alt_pub + alt_proof))
            assert len(set(proofs))==1
            rows.append(dict(verificador=variant,k=k,pares=len(samples),bytes_publicacao=samples[0][0]["calldata_bytes"],
                             mediana_publicacao=median(publications),gas_entregas=proofs[0],
                             minimo_limiar=min(thresholds),mediana_limiar=median(thresholds),maximo_limiar=max(thresholds),
                             mediana_publicacao_piso7623=median(floor_pubs),mediana_limiar_piso7623=median(floor_thresholds),
                             mediana_publicacao_piso7976=median(alt_pubs),
                             mediana_entregas_piso7976=median(alt_deliveries),
                             mediana_limiar_piso7976=median(alt_costs),
                             percentual_publicacao_piso7976=median(alt_shares)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recibos",type=Path,default=HERE/"recibos")
    parser.add_argument("--saida",type=Path,help="Grava a tabela recalculada. Por padrão confere a tabela arquivada.")
    args = parser.parse_args()
    rows = summarize(args.recibos)
    out = io.StringIO(newline="")
    w = csv.DictWriter(out,fieldnames=rows[0],lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    content = out.getvalue()
    if args.saida:
        args.saida.write_text(content)
    else:
        assert (HERE/"resumo.csv").read_text() == content
    print(content,end="")


if __name__ == "__main__":
    main()
