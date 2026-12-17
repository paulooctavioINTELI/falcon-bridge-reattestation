"""Recalcula as estatísticas da sensibilidade ML-DSA-44 a partir dos recibos."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def conferir(dados, vetores):
    origem = json.loads((HERE / "proveniencia.json").read_text())
    for nome, digest in origem["arquivos_sha256"].items():
        assert hashlib.sha256((HERE / "vendor" / "fireblocks" / nome).read_bytes()).hexdigest() == digest
    raiz_dados = json.loads(vetores.read_text())
    env = json.loads((dados/"ambiente.json").read_text())
    assert env["sha256_vetores"] == hashlib.sha256(vetores.read_bytes()).hexdigest()
    assert len(set(raiz_dados["chaves_publicas"])) == 3
    custos_chaves = None
    sigs = set()
    res = []
    for k in (1, 4, 8):
        rec = json.loads((dados / f"recibos_k{k}.json").read_text())
        caso = raiz_dados["cenarios"][str(k)]
        base_path = HERE.parents[1] / "experiments" / "replicas" / "resultados" / f"recibos_k{k}.json"
        base = json.loads(base_path.read_text())["replicas"][0]["entregas"]
        assert len(rec["replicas"]) == len(caso["assinaturas"]) == 30
        assert len(rec["entregas_conservadas"]) == 8-k
        assert all(r["status"] == 1 for r in rec["entregas_conservadas"])
        assert all(r["tamanho_runtime"] == 20545 for r in rec["chaves"])
        assert len({r["sha256_runtime"] for r in rec["chaves"]}) == 3
        custos = [r["gas"] for r in rec["chaves"]]
        if custos_chaves is not None:
            assert custos_chaves == custos
        custos_chaves = custos
        pubs, provas, extras = [], [], []
        bytes_pub = set()
        for i,r in enumerate(rec["replicas"]):
            p = r["publicacao"]
            assert p["block"] > rec["B"] and p["status"] == 1 and len(p["logs"]) == 1
            assert p["logs"][0]["topics"][1].removeprefix("0x") == caso["raiz"]
            assert sorted(d["id"] for d in r["entregas"] if d["status"] == 1) == list(range(1,k+1))
            campos = ("id", "gas_used", "calldata_sha256", "status")
            assert [[d[c] for c in campos] for d in r["entregas"]] == [[d[c] for c in campos] for d in base]
            assert all(len(sig)==2*2420 and sig not in sigs for sig in caso["assinaturas"][i])
            assert len(set(caso["assinaturas"][i])) == 2
            sigs.update(caso["assinaturas"][i])
            pub = p["gas_used"]
            entrega = sum(d["gas_used"] for d in r["entregas"])
            pubs.append(pub)
            provas.append(entrega)
            extras.append((pub+entrega)/k)
            bytes_pub.add(p["calldata_bytes"])
        assert len(set(provas))==len(bytes_pub)==1
        res.append(dict(k=k,n=len(pubs),mediana_publicacao=median(pubs),min_publicacao=min(pubs),
                        max_publicacao=max(pubs),bytes_publicacao=bytes_pub.pop(),
                        gas_entregas=provas[0], mediana_por_entrega=median(extras),
                        minimo_por_entrega=min(extras),maximo_por_entrega=max(extras),
                        custos_tres_chaves=sum(custos),
                        gas_helper=rec["helper"]["gas"],gas_deploy_verificador=rec["verificador"]["gas_used"],
                        gas_deploy_destino=rec["destino"]["gas_used"]))
    assert len(sigs) == 180
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--resultados",type=Path,default=HERE/"resultados")
    p.add_argument("--vetores",type=Path,default=HERE/"vetores.json")
    p.add_argument("--saida",type=Path)
    args = p.parse_args()
    rows = conferir(args.resultados,args.vetores)
    if args.saida is not None:
        with args.saida.open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    else:
        stored = list(csv.DictReader((HERE/"resumo.csv").open()))
        assert [{k:str(v) for k,v in r.items()} for r in rows] == stored
    for r in rows:
        print(f"k={r['k']}: {r['mediana_publicacao']} gas ao publicar; {r['mediana_por_entrega']} por entrega.")


if __name__ == "__main__":
    main()
