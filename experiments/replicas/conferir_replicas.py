"""Reconstitui cada observação dos recibos e compara duas execuções opcionais."""
import argparse
import csv
import json
from hashlib import sha256, shake_256
from pathlib import Path

from caminhos import HERE


def conta_candidatos(sal, digest):
    """Segunda implementação: percorre um prefixo do XOF, sem percorrer blocos externos."""
    n = 0
    validos = 0
    tamanho = 1200
    xof = shake_256(sal + digest)
    dados = xof.digest(tamanho)
    while validos < 512:
        if 2*n + 2 > len(dados):
            tamanho *= 2
            dados = xof.digest(tamanho)
        valor = (dados[2*n] << 8) | dados[2*n+1]
        n += 1
        if valor < 5*12289:
            validos += 1
    return n, (n + 67) // 68


def conferir(origem, vetores):
    env = json.loads((origem/"ambiente.json").read_text())
    assert env["fork"] == "Cancun"
    assert env["sha256_vetores"] == sha256(vetores.read_bytes()).hexdigest()
    v = json.loads(vetores.read_text())
    assert len(set(v["chaves_publicas"])) == 3
    dados = {}
    todos_sais = set()
    for k in (1, 4, 8):
        cenario = json.loads((origem/f"recibos_k{k}.json").read_text())
        sc = v["cenarios"][str(k)]
        assert cenario["k"] == k
        assert len(cenario["replicas"]) == v["n_por_raiz"] == len(sc["pares"])
        antigas = cenario["entregas_com_raiz_anterior"]
        assert [r["id"] for r in antigas] == list(range(k+1, 9))
        assert all(r["status"] == len(r["logs"]) == 1 for r in antigas)
        digest = bytes.fromhex(sc["digest"])
        for i,r in enumerate(cenario["replicas"], 1):
            vrow = r["linha"]
            raiz = r["publicacao"]
            novas = r["entregas"]
            assert [n["id"] for n in novas] == list(range(1, k+1))
            assert all(x["status"] == len(x["logs"]) == 1 for x in [raiz, *novas])
            assert raiz["logs"][0]["topics"][1].lower() == "0x" + sc["raiz"].lower()
            assert int(raiz["logs"][0]["data"], 16) == 1
            for x in novas:
                log = x["logs"][0]
                assert int(log["topics"][1],16) == x["id"] and int(log["topics"][2],16) == int(sc["raiz"],16)
            assert vrow["k"] == k and vrow["replica"] == i
            assert vrow["bytes_publicacao"] == raiz["calldata_bytes"] == 4804
            assert vrow["bytes_zero_publicacao"] == raiz["zero_bytes"]
            assert vrow["gas_publicacao"] == raiz["gas_used"]
            assert vrow["gas_entregas_recuperadas"] == sum(x["gas_used"] for x in novas)
            assert vrow["gas_preservacao"] == sum(x["gas_used"] for x in antigas)
            assert vrow["gas_recuperacao"] == sum(x["gas_used"] for x in [*antigas, raiz, *novas])
            assert vrow["delta_gas"] == vrow["gas_recuperacao"] - vrow["gas_preservacao"]
            assert vrow["entregas_adicionais"] == k and vrow["gas_por_entrega"] == vrow["delta_gas"]/k
            for membro, sufixo in enumerate("ab"):
                sig = bytes.fromhex(sc["pares"][i-1][membro])
                sal = sig[1:41]
                assert len(sig) == 666 and sal not in todos_sais
                todos_sais.add(sal)
                candidatos, blocos = conta_candidatos(sal, digest)
                assert vrow[f"candidatos_{sufixo}"] == candidatos and vrow[f"blocos_{sufixo}"] == blocos
            dados[(k,i)] = vrow
    with (origem/"observacoes.csv").open() as f:
        csv_rows = list(csv.DictReader(f))
        assert len(csv_rows) == len(dados)
        assert all(r == {nome:str(n) for nome,n in obs.items()} for r,obs in zip(csv_rows,dados.values(),strict=True))
    return dados


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resultados", type=Path, nargs="+", help="Uma ou duas pastas a conferir")
    parser.add_argument("--vetores", type=Path, default=HERE/"vetores.json")
    parser.add_argument("--salvar", type=Path)
    a = parser.parse_args()
    if len(a.resultados) > 2:
        raise SystemExit("Use uma ou duas pastas.")
    leituras = [conferir(p, a.vetores) for p in a.resultados]
    assert all(d == leituras[0] for d in leituras)
    dados = leituras[0]
    resumo = {"pastas_conferidas":len(leituras),"publicacoes_por_execucao":len(dados),
              "entregas_recuperadas_por_execucao":sum(k for k,_ in dados),
              "entregas_com_raiz_anterior_por_execucao":sum(8-k for k in {k for k,_ in dados}),
              "sha256_observacoes_csv":sha256((a.resultados[0]/"observacoes.csv").read_bytes()).hexdigest(),
              "campos_identicos_em_duas_execucoes":list(next(iter(dados.values()))) if len(leituras)==2 else []}
    mensagem = json.dumps(resumo, indent=2, ensure_ascii=False) + "\n"
    if a.salvar:
        a.salvar.write_text(mensagem)
    print(mensagem)
