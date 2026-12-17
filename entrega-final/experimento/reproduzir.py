"""Reproduz o ensaio e recompõe as tabelas da avaliação de modelos e de verificadores."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
import reproduzir_base as base

EXTRAS = Path("evaluation")
SOLC30_NAME = "solc-linux-amd64-v0.8.30+commit.73712a01"
SOLC30_SHA = "f3e987dc6ecebd4bd350c48edcbc320b46cf9e3109bd3fc3d88f1acaf4c428f7"


def solc30(temp):
    indicado = (os.environ.get("SOLC30") or os.environ.get("SOLC_MLDSA") or
                os.environ.get("SOLC_30") or shutil.which("solc-0.8.30"))
    if indicado:
        path = Path(shutil.which(indicado) or indicado).resolve()
    else:
        if platform.system() != "Linux" or platform.machine() not in ("x86_64","amd64"):
            raise ValueError("Defina SOLC30 com o compilador 0.8.30+commit.73712a01 da plataforma.")
        path = temp / SOLC30_NAME
        for origin in ("https://binaries.soliditylang.org/linux-amd64/",
                       "https://raw.githubusercontent.com/ethereum/solc-bin/gh-pages/linux-amd64/"):
            try:
                with urlopen(origin + SOLC30_NAME, timeout=60) as stream:
                    data = stream.read()
                if hashlib.sha256(data).hexdigest() != SOLC30_SHA:
                    raise ValueError("SHA-256 divergente para solc 0.8.30.")
                path.write_bytes(data)
                path.chmod(0o755)
                break
            except OSError:
                if origin.startswith("https://raw."):
                    raise
    version = subprocess.check_output([path, "--version"], text=True)
    if "0.8.30+commit.73712a01" not in version:
        raise ValueError(f"Compilador incorreto em {path}: {version}")
    return str(path)


def validar_arquivos(pasta, arquivos):
    for rel in arquivos:
        if (pasta / rel).read_bytes() != (RAIZ / rel).read_bytes():
            raise ValueError(f"Diferença entre reprodução e artefato publicado em {rel}")


def rodar_extensoes(pasta, config):
    saidas = []
    for child in config["offline"]:
        script = pasta / child["script"]
        expected = [Path(nome) for nome in child.get("saidas",[])]
        for rel in expected:
            (pasta/rel).unlink(missing_ok=True)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        args = [sys.executable, "-B", str(script), *child.get("args",[])]
        stdout = subprocess.PIPE if "stdout" in child else None
        r = subprocess.run(args, cwd=pasta, env=env, check=True, stdout=stdout)
        if stdout is not None:
            dest = pasta / child["stdout"]
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(r.stdout)
            expected.append(Path(child["stdout"]))
        validar_arquivos(pasta, expected)
        saidas.extend(expected)
    return saidas


def rodar_evm_adicional(pasta, temporario, config):
    candidate = temporario / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = candidate if candidate.is_file() else base.python_para_evm(temporario)
    # O compilador do ensaio-base fica em sua pasta de dados ou no ambiente SOLC.
    first = os.environ.get("SOLC") or shutil.which("solc") or str(pasta/base.BASE/"ambiente"/"solc")
    second = solc30(temporario)
    env = dict(os.environ, SOLC=first, SOLC30=second, SOLC_30=second,
               SOLC_MLDSA=second, BASE_EXPERIMENTO=str(pasta/base.BASE),
               PYTHONDONTWRITEBYTECODE="1")
    for item in config["evm"]:
        local = pasta / item["saida"]
        if local.exists():
            shutil.rmtree(local)
        args = [str(python), "-B", str(pasta/item["script"])]
        args.extend(item.get("args",[]))
        args.extend(["--saida",str(local)])
        subprocess.run(args, cwd=pasta,env=env,check=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("modo", choices=("conferir","evm"), nargs="?", default="conferir")
    cli.add_argument("--saida", type=Path, help="Pasta nova para os resultados conferidos.")
    cli.add_argument("--processos", type=int, default=3, choices=(1,2,3))
    args=cli.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        cli.error("Execute o Python com as verificações habilitadas.")
    if args.saida and args.saida.exists():
        cli.error("--saida deve indicar uma pasta nova.")
    manifesto = base.ler_e_verificar_manifesto()
    config=base.ler_json(RAIZ/"roteiro.json")
    with tempfile.TemporaryDirectory(prefix="ensaio-falcon-") as tmp:
        temporario=Path(tmp)
        pasta=temporario/"ensaio"
        base.copiar_evidencias(manifesto,pasta)
        shutil.copytree(RAIZ/EXTRAS,pasta/EXTRAS)
        if args.modo=="evm":
            base.repetir_evm(pasta,temporario,args.processos)
            rodar_evm_adicional(pasta,temporario,config)
        tab=base.apurar(pasta)
        base_files=[base.TABELAS/p.name for p in (RAIZ/base.TABELAS).iterdir() if p.is_file()]
        validar_arquivos(pasta,base_files)
        novos=rodar_extensoes(pasta,config)
        if args.saida:
            shutil.copytree(tab,args.saida)
            for rel in novos:
                dest=args.saida/rel
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(pasta/rel,dest)
            if args.modo=="evm":
                for rel in [base.BASE/"resultados",base.REPLICAS/"resultados",base.CLASSICO/"resultados",
                            *(Path(i["saida"]) for i in config["evm"])]:
                    shutil.copytree(pasta/rel,args.saida/rel,dirs_exist_ok=True)
        print("Ensaios, modelo e cenários de sensibilidade conferidos.")


if __name__=="__main__":
    main()
