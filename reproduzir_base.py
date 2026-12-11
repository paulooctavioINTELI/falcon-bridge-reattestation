"""Reconstituir as tabelas e repetir os ensaios locais da ponte."""
import argparse
import csv
import hashlib
import json
import os
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import venv

RAIZ = Path(__file__).resolve().parent
BASE = Path("experiments/pilot")
FINAL = Path("experiments")
REPLICAS = FINAL / "replicas"
CLASSICO = FINAL / "ecdsa"
ANALISE = FINAL / "analysis"
TABELAS = ANALISE / "saidas"


def ler_json(caminho):
    return json.loads(caminho.read_text(encoding="utf-8"))


def executar(python, script, *argumentos, pasta, ambiente=None):
    subprocess.run([str(python), "-B", str(pasta / script), *map(str, argumentos)],
                   cwd=pasta, env=ambiente, check=True)


def ler_e_verificar_manifesto():
    arquivos = ler_json(RAIZ / "SHA256.json")
    for nome, esperado in arquivos.items():
        calculado = hashlib.sha256((RAIZ / nome).read_bytes()).hexdigest()
        if calculado != esperado:
            raise ValueError(f"SHA-256 divergente em {nome}")
    return arquivos


def copiar_evidencias(arquivos, destino):
    for nome in arquivos:
        caminho = Path(nome)
        if caminho.parts[0] == "experiments":
            saida = destino / caminho
            saida.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(RAIZ / caminho, saida)


def conferir_piloto(pasta):
    resultados = pasta / BASE / "resultados"
    dados = ler_json(resultados / "recibos.json")
    with (resultados / "resumo.csv").open(newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    for linha, caso in zip(linhas, dados, strict=True):
        k = int(linha["k"])
        assert k == caso["k"]
        for politica, total, n in (("baseline", "gas_base", "entregas_base"),
                                   ("recovery", "gas_rec", "entregas_rec")):
            operacoes = caso[politica]
            assert int(linha[total]) == sum(r["gas_used"] for r in operacoes["receipts"])
            assert int(linha[n]) == sum(operacoes["consumed"].values())
            assert all(r["status"] == 1 for r in operacoes["receipts"])
        publicacoes = [r for r in caso["recovery"]["receipts"] if r["action"] == "recovery_root"]
        entregas = [r for r in caso["recovery"]["receipts"] if r["action"] == "delivery_recovered"]
        assert int(linha["gas_raiz"]) == sum(r["gas_used"] for r in publicacoes)
        assert int(linha["gas_provas_rec"]) == sum(r["gas_used"] for r in entregas)
        delta = int(linha["gas_rec"]) - int(linha["gas_base"])
        assert delta == int(linha["delta_gas"]) == int(linha["gas_raiz"]) + int(linha["gas_provas_rec"])
        assert int(linha["delta_entregas"]) == int(linha["entregas_rec"]) - int(linha["entregas_base"]) == k
        if k:
            assert float(linha["gas_por_recuperada"]) == delta / k
        else:
            assert linha["gas_por_recuperada"] == ""
    diag = ler_json(pasta / BASE / "diagnostico/verificacoes.json")
    for caso in diag["cenarios"]:
        soma = sum(s["gas_execucao"] for s in diag["assinaturas"] if s["k"] == caso["k"])
        assert soma == caso["soma_execucao_verify_isolado"]
        assert caso["gas_publicacao"] == (soma + caso["gas_intrinseco_publicacao"] +
                                          caso["diferenca_publicacao_menos_intrinseco_menos_verificacoes"])


def conferir_classico(pasta):
    dados = ler_json(pasta / CLASSICO / "resultados/recibos.json")["scenarios"]
    with (pasta / CLASSICO / "resultados/resumo.csv").open(newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    for linha, caso in zip(linhas, dados, strict=True):
        k = int(linha["k"])
        pub = caso["publication"]
        entregas = caso["deliveries"]
        assert k == caso["k"] == len(entregas)
        assert all(r["status"] == 1 for r in [pub, *entregas])
        assert [r["id"] for r in entregas] == caso["ids"]
        assert pub["gas_used"] == int(linha["gas_publicacao_ecdsa"])
        soma = sum(r["gas_used"] for r in entregas)
        assert soma == int(linha["gas_entregas"])
        assert pub["gas_used"] + soma == int(linha["gas_total"])
        assert float(linha["gas_por_entrega"]) == int(linha["gas_total"]) / k


def apurar(pasta):
    executar(sys.executable, REPLICAS / "conferir_replicas.py",
             pasta / REPLICAS / "resultados", pasta=pasta)
    conferir_piloto(pasta)
    conferir_classico(pasta)
    saidas = pasta / TABELAS
    if saidas.exists():
        shutil.rmtree(saidas)
    executar(sys.executable, ANALISE / "analisar.py", pasta=pasta)
    return saidas


def python_para_evm(temporario):
    trava = RAIZ / BASE / "ambiente/requirements.lock.txt"
    extras = ["pqcrypto==0.3.4", "cffi==2.1.1", "pycparser==3.12"]
    requisitos = [*trava.read_text().splitlines(), *extras]
    try:
        confere = all(version(nome) == versao for nome, versao in
                      (r.split("==") for r in requisitos if r.strip()))
    except PackageNotFoundError:
        confere = False
    if confere:
        return Path(sys.executable)
    virtual = temporario / "venv"
    venv.create(virtual, with_pip=True)
    python = virtual / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check",
                    "-r", str(trava), *extras], check=True)
    return python


def compilador(pasta, python):
    definido = os.environ.get("SOLC") or shutil.which("solc")
    if definido:
        encontrado = shutil.which(definido) or str(Path(definido).resolve())
        return encontrado
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "amd64"):
        raise RuntimeError("Indique em SOLC o compilador Solidity 0.8.25+commit.b61c2a91 da sua plataforma.")
    executar(python, BASE / "ambiente/solc_setup.py", pasta=pasta)
    return str(pasta / BASE / "ambiente/solc")


def repetir_evm(pasta, temporario, processos):
    python = python_para_evm(temporario)
    env = dict(os.environ, SOLC=compilador(pasta, python), BASE_EXPERIMENTO=str(pasta / BASE))
    executar(python, BASE / "medir.py", pasta=pasta, ambiente=env)
    executar(python, BASE / "conferir.py", RAIZ / BASE / "resultados", pasta / BASE / "resultados",
             pasta=pasta, ambiente=env)
    executar(python, BASE / "diagnostico/verificar_gas.py", pasta=pasta, ambiente=env)
    atual = ler_json(pasta / BASE / "diagnostico/verificacoes.json")
    referencia = ler_json(RAIZ / BASE / "diagnostico/verificacoes.json")
    if atual["cenarios"] != referencia["cenarios"]:
        raise ValueError("A decomposição do diagnóstico difere da publicada")
    executar(python, CLASSICO / "medir_classico.py", "--base", pasta / BASE,
             "--saida", pasta / CLASSICO / "resultados", pasta=pasta, ambiente=env)
    if (pasta / CLASSICO / "resultados/resumo.csv").read_bytes() != (RAIZ / CLASSICO / "resultados/resumo.csv").read_bytes():
        raise ValueError("O controle ECDSA difere do publicado")
    nova = pasta / REPLICAS / "resultados"
    shutil.rmtree(nova)
    executar(python, REPLICAS / "medir_replicas.py", "--saida", nova, "--processos", processos,
             pasta=pasta, ambiente=env)
    executar(python, REPLICAS / "conferir_replicas.py", RAIZ / REPLICAS / "resultados", nova,
             "--salvar", nova / "repeticao.json", pasta=pasta, ambiente=env)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("modo", choices=("conferir", "evm"), default="conferir", nargs="?")
    cli.add_argument("--saida", type=Path, help="Pasta nova para as tabelas recalculadas e, em evm, os recibos.")
    cli.add_argument("--processos", type=int, default=3, choices=(1, 2, 3),
                     help="Número de cenários medidos em paralelo no modo evm.")
    args = cli.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        cli.error("Execute com as verificações do Python habilitadas (sem -O e sem PYTHONOPTIMIZE).")
    if args.saida and args.saida.exists():
        cli.error("--saida deve indicar uma pasta nova")
    arquivos = ler_e_verificar_manifesto()
    with tempfile.TemporaryDirectory(prefix="reatestacao-") as temporario:
        local = Path(temporario)
        pasta = local / "ensaio"
        copiar_evidencias(arquivos, pasta)
        if args.modo == "evm":
            repetir_evm(pasta, local, args.processos)
        saidas = apurar(pasta)
        publicados = {p.name for p in (RAIZ / TABELAS).glob("*") if p.is_file()}
        if not publicados or {p.name for p in saidas.iterdir() if p.is_file()} != publicados:
            raise ValueError("Arquivos da análise recalculada divergentes")
        for nome in publicados:
            if (saidas / nome).read_bytes() != (RAIZ / TABELAS / nome).read_bytes():
                raise ValueError(f"A análise recalculada difere em {nome}")
        if args.saida:
            shutil.copytree(saidas, args.saida)
            if args.modo == "evm":
                for subdir in (BASE / "resultados", REPLICAS / "resultados", CLASSICO / "resultados"):
                    shutil.copytree(pasta / subdir, args.saida / subdir)
                shutil.copy2(pasta / BASE / "diagnostico/verificacoes.json", args.saida / "diagnostico.json")
        print("Tabelas, intervalos e figura conferidos a partir dos recibos.")


if __name__ == "__main__":
    main()
