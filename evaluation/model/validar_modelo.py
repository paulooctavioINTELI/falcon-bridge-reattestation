"""Compara o modelo de amortização com a previsão condicional aos blocos SHAKE256."""
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import mean, median

PASTA = Path(__file__).resolve().parent
REPLICAS = PASTA.parents[1] / "experiments" / "replicas"
SENSIBILIDADE = PASTA.parent / "sensitivity" / "recibos"
sys.path.insert(0, str(PASTA.parent))
from sensitivity.resumir import with_floor, with_floor_7976

TAMANHOS = (1, 4, 8)
COEFICIENTES = 512
CANDIDATOS_POR_BLOCO = 68
LIMIAR_FALCON = 61445


def carregar(caminho):
    return json.loads(caminho.read_text(encoding="utf-8"))


def blocos_da_assinatura(assinatura, resumo):
    """Conta candidatos aceitos segundo hashToPointNIST, incluindo o bloco final."""
    sal = bytes.fromhex(assinatura)[1:41]
    xof = hashlib.shake_256(sal + resumo)
    tamanho = 9 * 136
    aceitos = 0
    inicio = 0
    while aceitos < COEFICIENTES:
        dados = xof.digest(tamanho)
        for i in range(inicio, tamanho, 2):
            candidato = int.from_bytes(dados[i:i+2], byteorder="big")
            aceitos += candidato < LIMIAR_FALCON
            if aceitos == COEFICIENTES:
                return 1 + i // 136
        inicio = tamanho
        tamanho += 136


def coletar():
    """Lê gas dos recibos e calcula a variável explicativa sem usar o gas."""
    vetores = carregar(REPLICAS / "vetores.json")
    dados = []
    for k in TAMANHOS:
        cen = vetores["cenarios"][str(k)]
        resumo = bytes.fromhex(cen["digest"])
        arquivo = REPLICAS / "resultados" / f"recibos_k{k}.json"
        registros = carregar(arquivo)["replicas"]
        assert len(registros) == len(cen["pares"]) == 30
        for indice, (par, registro) in enumerate(zip(cen["pares"], registros, strict=True), 1):
            blocos = sum(blocos_da_assinatura(sig, resumo) for sig in par)
            pub = registro["publicacao"]["gas_used"]
            entregas = registro["entregas"]
            assert registro["publicacao"]["status"] == 1
            assert len(entregas) == k and all(tx["status"] == 1 for tx in entregas)
            custo_entregas = sum(tx["gas_used"] for tx in entregas)
            resumo_linha = registro["linha"]
            assert blocos == resumo_linha["blocos_a"] + resumo_linha["blocos_b"]
            assert custo_entregas + pub == resumo_linha["delta_gas"]
            assert registro["publicacao"]["logs"][0]["topics"][1] == "0x" + cen["raiz"]
            dados.append({"k": k, "replica": indice, "blocos_shake": blocos,
                          "publicacao_observada": pub, "soma_entregas": custo_entregas,
                          "entrega_media_observada": custo_entregas / k})
    return dados


def gas_do_recibo(tx):
    return tx["gas_used"]


def coletar_alternativa(variante, referencia, preco=gas_do_recibo):
    """As variantes publicam os mesmos pares, na ordem de vetores por raiz."""
    vetores = carregar(REPLICAS / "vetores.json")["cenarios"]
    dados = []
    for k in TAMANHOS:
        relatorio = carregar(SENSIBILIDADE / f"{variante}_{k}.json")
        assert relatorio["k"] == k and relatorio["variant"] == variante
        raiz = "0x" + vetores[str(k)]["raiz"]
        grupo = [linha for linha in referencia if linha["k"] == k]
        for linha, registro in zip(grupo, relatorio["records"], strict=True):
            assert registro["replica"] == linha["replica"]
            pub = registro["root"]
            entregas = registro["deliveries"]
            assert pub["status"] == 1 and pub["logs"][0]["topics"][1] == raiz
            assert sorted(tx["id"] for tx in entregas if tx["status"] == 1) == list(range(1, k+1))
            assert all(tx["logs"][0]["topics"][2] == raiz for tx in entregas)
            total = sum(preco(tx) for tx in entregas)
            dados.append({**linha, "publicacao_observada": preco(pub),
                          "soma_entregas": total, "entrega_media_observada": total / k})
    return dados


def estimar(treino):
    """Uma média por profundidade no ajuste da entrega, para evitar pseudorreplicação."""
    pontos = sorted({(linha["k"].bit_length()-1, linha["entrega_media_observada"])
                     for linha in treino})
    assert len(pontos) == 2 and pontos[0][0] != pontos[1][0]
    (d1, custo1), (d2, custo2) = pontos
    beta = (custo2-custo1) / (d2-d1)
    intercepto = custo1 - beta*d1
    fixo = median(linha["publicacao_observada"] for linha in treino)
    categorias = sorted({linha["blocos_shake"] for linha in treino})
    condicional = {h: median(linha["publicacao_observada"] for linha in treino
                             if linha["blocos_shake"] == h) for h in categorias}
    return {"F": fixo, "D0": intercepto, "beta": beta, "F_por_H": condicional}


def prever(teste, modelo):
    saida = []
    for linha in teste:
        k = linha["k"]
        d = k.bit_length()-1
        assert 2**d == k
        e = modelo["D0"] + modelo["beta"]*d
        custo = (linha["publicacao_observada"] + linha["soma_entregas"])/k
        obs = {**linha, "profundidade": d, "entrega_media_prevista": e,
               "residuo_entrega": linha["entrega_media_observada"]-e, "c_observado": custo}
        previstos = {"fixo": modelo["F"], "shake": modelo["F_por_H"][linha["blocos_shake"]]}
        for nome, raiz in previstos.items():
            c = raiz/k + e
            obs[f"publicacao_{nome}"] = raiz
            obs[f"residuo_publicacao_{nome}"] = linha["publicacao_observada"] - raiz
            obs[f"c_{nome}"] = c
            obs[f"residuo_c_{nome}"] = custo-c
        saida.append(obs)
    return saida


def erros(registros, coluna):
    es = [l[coluna] for l in registros]
    return {"min": min(es), "max": max(es), "media_absoluta": mean(abs(e) for e in es),
            "mediana_absoluta": median(abs(e) for e in es)}


def descrever(registros):
    colunas = ["residuo_entrega", "residuo_publicacao_fixo", "residuo_publicacao_shake",
               "residuo_c_fixo", "residuo_c_shake"]
    return {col: erros(registros, col) for col in colunas}


def erro_relativo(registros, modelo):
    return 100 * mean(abs(linha[f"residuo_c_{modelo}"]) / linha["c_observado"]
                      for linha in registros)


def resumir_comparacao(registros):
    faixas = {}
    for linha in registros:
        faixas.setdefault(linha["blocos_shake"], []).append(linha["publicacao_observada"])
    return {
        "n": len(registros),
        "eam_gas": {m: erros(registros, f"residuo_c_{m}")["media_absoluta"]
                    for m in ("fixo", "shake")},
        "epam_percentual": {m: erro_relativo(registros, m) for m in ("fixo", "shake")},
        "faixas_publicacao": {
            h: {"n": len(valores), "min": min(valores),
                "media": mean(valores), "mediana": median(valores), "max": max(valores)}
            for h, valores in sorted(faixas.items())
        },
    }


def rejeicao_menos_de_512(n):
    """P(X<512) para X binomial com n palavras e p=61445/65536."""
    p = LIMIAR_FALCON / 65536
    return math.fsum(math.comb(n, i)*p**i*(1-p)**(n-i)
                     for i in range(min(n+1, COEFICIENTES)))


def probabilidades():
    # Sete blocos contêm somente 476 palavras. Assim, B >= 8 por construção.
    tail8, tail9, tail10 = [rejeicao_menos_de_512(n*CANDIDATOS_POR_BLOCO) for n in (8, 9, 10)]
    p8, p9, p10 = 1-tail8, tail8-tail9, tail9-tail10
    return {"hipotese": "palavras de 16 bits uniformes e independentes nos dois fluxos",
            "p_aceitar": LIMIAR_FALCON/65536, "p_B8": p8, "p_B9": p9, "p_B_maior9": tail9,
            "p_H16": p8*p8, "p_H17": 2*p8*p9, "p_H18": p9*p9 + 2*p8*p10}


def validar(dados):
    previsoes = []
    resultados = {}
    for k in TAMANHOS:
        treino = [l for l in dados if l["k"] != k]
        teste = [l for l in dados if l["k"] == k]
        modelo = estimar(treino)
        p = prever(teste, modelo)
        previsoes.extend(p)
        resultados[k] = {"treino_k": sorted({l["k"] for l in treino}), "n_treino":len(treino),
                         "n_teste":len(teste), "parametros":modelo, "residuos":descrever(p),
                         "epam_percentual": {m: erro_relativo(p, m) for m in ("fixo", "shake")}}
    return previsoes, resultados


def contraste_sais(faixas, probabilidades):
    """Pondera as médias amostrais pelas probabilidades das três classes observadas."""
    pesos = {h: probabilidades[f"p_H{h}"] for h in (16, 17, 18)}
    esperado = sum(pesos[h] * faixas[h]["media"] for h in pesos) / sum(pesos.values())
    diferenca = esperado - faixas[16]["media"]
    return {"media_ponderada": esperado, "media_H16": faixas[16]["media"],
            "diferenca_gas": diferenca, "percentual": 100 * diferenca / esperado}


def main():
    dados = coletar()
    previsoes, resultados = validar(dados)
    comparacao = {"ZKNOX_falcon": resumir_comparacao(previsoes)}
    cenarios = [
        ("falcon8", "falcon8", gas_do_recibo),
        ("EIP-8052", "eip8052", gas_do_recibo),
        ("EIP-8052 + piso 7623", "eip8052", with_floor),
        ("EIP-8052 + piso 7976", "eip8052", with_floor_7976),
    ]
    for nome, variante, preco in cenarios:
        registros = coletar_alternativa(variante, dados, preco)
        previsoes_variante, _ = validar(registros)
        comparacao[nome] = resumir_comparacao(previsoes_variante)
    modelo_prob = probabilidades()
    sais = {nome: contraste_sais(comparacao[nome]["faixas_publicacao"], modelo_prob)
            for nome in ("ZKNOX_falcon", "falcon8")}
    observado = comparacao["ZKNOX_falcon"]["faixas_publicacao"]
    resumo = {"metodo": "uma raiz de teste por rodada, duas raizes de treino; observado menos previsto",
              "contraste_sais": sais, "rodadas": resultados, "agrupado":descrever(previsoes),
              "modelo_probabilistico": modelo_prob, "comparacao": comparacao,
              "frequencias_shake": {
                  h: {"observado": observado[h]["n"], "esperado": len(previsoes) * modelo_prob[f"p_H{h}"]}
                  for h in (16, 17, 18)
              }}
    saidas = PASTA / "saidas"
    saidas.mkdir(exist_ok=True)
    with (saidas/"validacao.csv").open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(previsoes[0]))
        escritor.writeheader()
        escritor.writerows(previsoes)
    (saidas/"resumo.json").write_text(json.dumps(resumo, indent=2, ensure_ascii=False)+"\n",
                                      encoding="utf-8")
    print(f"{len(previsoes)} previsões por verificador, com uma raiz excluída do ajuste por rodada.")


if __name__ == "__main__":
    main()
