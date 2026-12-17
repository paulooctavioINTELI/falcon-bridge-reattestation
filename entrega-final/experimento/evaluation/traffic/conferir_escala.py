"""Recalcula a ocupação observada entre envio e execução a partir dos logs do suplemento."""
import gzip
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SELETOR_AVALANCHE = 6433500567565415381


def instante(texto):
    return int(datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp())


def ler_eventos(nome, config, janela_bruta):
    dados = gzip.decompress((BASE / config["arquivo"]).read_bytes())
    if hashlib.sha256(dados).hexdigest() != config["sha256_json_descomprimido"]:
        raise ValueError("Digest do arquivo divergente.")
    bruto = json.loads(dados)
    correcao = json.loads((BASE / "recibo_parcial.json").read_bytes())
    posicoes = {}
    mensagens = {}
    for item in bruto:
        if not item.get("data") or not item.get("blockHash"):
            log = correcao["log"]
            bloco = correcao["cabecalho"]
            recibo = correcao["recibo"]
            if (not all(item[k] == log[k] for k in ("address", "topics", "transactionHash", "blockNumber"))
                    or recibo["transactionHash"] != log["transactionHash"]
                    or recibo["status"] != "0x1"
                    or recibo["blockNumber"] != log["blockNumber"] or log["blockNumber"] != bloco["number"]
                    or recibo["blockHash"] != log["blockHash"] or log["blockHash"] != bloco["hash"]):
                raise ValueError("Recibo incompatível com o registro parcial.")
            item = dict(log, timeStamp=bloco["timestamp"])
        topicos = item["topics"]
        if item["address"].lower() != config["contrato"] or topicos[0] != config["topico"]:
            raise ValueError("Contrato ou tópico inesperado.")
        altura = int(item["blockNumber"], 16)
        horario = int(item["timeStamp"], 16)
        lo, hi = config["blocos_inclusivos"]
        if not (lo <= altura <= hi and janela_bruta[0] <= horario < janela_bruta[1]):
            raise ValueError("Registro fora dos limites da fonte.")
        pos = (altura, int(item["logIndex"], 16))
        campos = (item["blockHash"], item["transactionHash"], horario, item["data"], tuple(topicos))
        if pos in posicoes:
            if posicoes[pos] != campos:
                raise ValueError("Dados conflitantes para um log.")
            continue
        posicoes[pos] = campos
        dados_abi = bytes.fromhex(item["data"][2:])
        if len(dados_abi) % 32 != 0:
            raise ValueError("Palavra ABI incompleta.")
        palavras = [int.from_bytes(dados_abi[i:i+32], "big") for i in range(0, len(dados_abi), 32)]
        if nome == "sends":
            if len(topicos) != 1 or palavras[0:2] != [32, SELETOR_AVALANCHE]:
                raise ValueError("Seletor da origem ou formato de envio inesperado.")
            seq, ident = palavras[4], f"0x{palavras[13]:064x}"
        else:
            if len(topicos) != 3 or palavras[0] not in (0, 1, 2, 3):
                raise ValueError("Formato ou estado de execução inesperado.")
            if palavras[0] != 2:
                continue
            seq, ident = int(topicos[1], 16), topicos[2]
        if seq in mensagens:
            raise ValueError("Sequência duplicada.")
        mensagens[seq] = (ident, horario)
    return mensagens


def calcular():
    fontes = json.loads((BASE / "fontes.json").read_bytes())
    datas = fontes["janelas_utc"]
    janela_bruta = tuple(map(instante, datas["arquivo"]))
    inicio, fim = map(instante, datas["indicadores"])
    envio = ler_eventos("sends", fontes["fontes"]["sends"], janela_bruta)
    execucao = ler_eventos("executions", fontes["fontes"]["executions"], janela_bruta)
    if envio.keys() != execucao.keys() or max(envio)-min(envio)+1 != len(envio):
        raise ValueError("A coorte arquivada contém lacunas ou sequências sem par.")
    if len({ident for ident, t in envio.values()}) != len(envio):
        raise ValueError("ID duplicado na origem.")
    deltas = Counter({inicio: 0, fim: 0})
    for seq, (ident, s) in envio.items():
        ident_destino, e = execucao[seq]
        if ident != ident_destino or e < s:
            raise ValueError("ID ou instante de execução incompatível com o envio.")
        l, u = max(s, inicio), min(e, fim)
        if l < u:
            deltas[l] += 1
            deltas[u] -= 1
    ocupacao, anterior = 0, inicio
    segundos = Counter()
    for t in sorted(deltas):
        if t > anterior:
            segundos[ocupacao] += t-anterior
        ocupacao += deltas[t]
        anterior = t
    if ocupacao != 0 or sum(segundos.values()) != fim-inicio:
        raise ValueError("Partição temporal inconsistente.")
    return {"pares_na_janela_ampliada": len(envio),
            "primeira_e_ultima_sequencia": [min(envio), max(envio)],
            "envios_na_semana": sum(inicio <= s < fim for _, s in envio.values()),
            "maximo_simultaneo_observado": max(segundos),
            "segundos_por_ocupacao": dict(sorted(segundos.items()))}


if __name__ == "__main__":
    print(json.dumps(calcular(), indent=2, ensure_ascii=False))
