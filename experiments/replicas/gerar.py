"""Gera três chaves Falcon-512 e congela apenas os vetores públicos."""
import argparse
import hashlib
import json
import sys
from importlib.metadata import version
from pathlib import Path

from caminhos import BASE, HERE

sys.path.insert(0, str(BASE / "vetores"))
import falcon_vectors as fv


def gerar(n):
    pares = [fv.falcon.generate_keypair() for _ in range(3)]
    publicas = [p for p, _ in pares]
    assert len(set(publicas)) == 3
    dados = {
        "formato": 1, "n_por_raiz": n, "algoritmo": "Falcon-padded-512",
        "biblioteca": "pqcrypto " + version("pqcrypto"),
        "dominio": fv.DOMAIN.decode(), "chaves_publicas": [p.hex() for p in publicas],
        "chaves_ntt": [fv.packed_public_key(p) for p in publicas],
        "cenarios": {}
    }
    sais = set()
    for k in (1, 4, 8):
        raiz = fv.root_for(k)
        digest = hashlib.sha256(fv.DOMAIN + raiz).digest()
        replicas = []
        for _ in range(n):
            par = []
            for publica, privada in pares[:2]:
                sig = fv.falcon.sign(privada, digest)
                assert fv.falcon.verify(publica, digest, sig)
                assert fv.check_equation(publica, digest, sig)
                assert sig[1:41] not in sais
                sais.add(sig[1:41])
                par.append(sig.hex())
            replicas.append(par)
        dados["cenarios"][str(k)] = {"raiz": raiz.hex(), "digest": digest.hex(), "pares": replicas}
    return dados


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--n", type=int, default=30)
    cli.add_argument("--saida", type=Path, default=HERE / "vetores.json")
    args = cli.parse_args()
    if args.n < 1 or args.saida.exists():
        raise SystemExit("Use n >= 1 e um novo arquivo.")
    with args.saida.open("x") as f:
        json.dump(gerar(args.n), f, separators=(",", ":"))
        f.write("\n")
