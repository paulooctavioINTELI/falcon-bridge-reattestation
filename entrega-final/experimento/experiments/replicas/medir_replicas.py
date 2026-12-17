"""Mede publicação e entregas no mesmo estado inicial por tamanho de lote."""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path

from caminhos import BASE, HERE

sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "diagnostico"))
sys.path.insert(0, str(BASE / "vetores"))
from compilar import compile_contracts
from medir import (COHORT, DOMAIN_NEW, GAS_LIMIT, CancunVM, EthereumTester,
                   EthereumTesterProvider, PyEVMBackend, Web3, classic_proof, deploy,
                   encode, hex0, recorder, sha, tree, word_list)
from verificar_gas import hash_to_point_counts
import falcon_vectors as fv


def preparar(k, v, artefatos):
    backend = PyEVMBackend(vm_configuration=((0, CancunVM),),
                           genesis_parameters={"gas_limit": GAS_LIMIT, "timestamp": 1700000000})
    chain = EthereumTester(backend=backend)
    w3 = Web3(EthereumTesterProvider(chain))
    signers = backend.account_keys[1:4]
    old_addrs = [s.public_key.to_checksum_address() for s in signers]
    new_hashes = [Web3.keccak(encode(["uint256[]"], [word_list(p)])) for p in v["chaves_ntt"]]
    assert len(set(new_hashes)) == 3
    record = recorder(w3, w3.eth.accounts[0])
    verifier, ve = deploy(w3, artefatos[0], [], record, "deploy_falcon")
    B = 5
    dest, de = deploy(w3, artefatos[1], [B, verifier.address, old_addrs, new_hashes], record, "deploy_destino")
    setup = [ve, de]
    antigos = COHORT[k:]
    if antigos:
        raiz, paths = tree(antigos)
        setup.append(record(dest.functions.publishLegacy(raiz, classic_proof(raiz, signers)), "raiz_ecdsa", "preparacao"))
    chain.mine_blocks(B - w3.eth.block_number)
    assert w3.eth.block_number == B
    preexisting = []
    for msg in antigos:
        r = record(dest.functions.deliver(msg, raiz, paths[msg]), "entrega_anterior", "preservacao", msg)
        preexisting.append(r)
    return chain, w3, dest, record, setup, preexisting


def medir(k, v, artefatos):
    chain, w3, dest, record, setup, base = preparar(k, v, artefatos)
    initial_hash = hex0(w3.eth.get_block("latest").hash)
    root, paths = tree(COHORT[:k])
    sc = v["cenarios"][str(k)]
    assert root.hex() == sc["raiz"] and sha(DOMAIN_NEW + root).hex() == sc["digest"]
    digest = bytes.fromhex(sc["digest"])
    snap = chain.take_snapshot()
    reports = []
    for i, pair in enumerate(sc["pares"], 1):
        assert hex0(w3.eth.get_block("latest").hash) == initial_hash
        assert not dest.functions.accepted(root).call()
        assert [m for m in COHORT if dest.functions.consumed(m).call()] == list(COHORT[k:])
        atts, counters = [], []
        for membro, sighex in enumerate(pair):
            sig = bytes.fromhex(sighex)
            assert fv.falcon.verify(bytes.fromhex(v["chaves_publicas"][membro]), digest, sig)
            atts.append((membro, sig[1:41], word_list(fv.compact(fv.signature_coefficients(sig))),
                         word_list(v["chaves_ntt"][membro])))
            counters.append(hash_to_point_counts(sig[1:41], digest))
        pub = record(dest.functions.publishRecovery(root, atts), "publicacao", "recuperacao")
        assert dest.functions.accepted(root).call() and len(pub["logs"]) == 1
        deliveries = []
        for m in COHORT[:k]:
            delivery = record(dest.functions.deliver(m, root, paths[m]), "entrega_recuperada", "recuperacao", m)
            assert len(delivery["logs"]) == 1
            deliveries.append(delivery)
        assert all(dest.functions.consumed(m).call() for m in COHORT)
        provas = sum(r["gas_used"] for r in deliveries)
        delta = provas + pub["gas_used"]
        antiga = sum(r["gas_used"] for r in base)
        row = {
            "k": k, "replica": i, "gas_publicacao": pub["gas_used"], "gas_entregas_recuperadas": provas,
            "gas_preservacao": antiga, "gas_recuperacao": antiga + delta, "delta_gas": delta,
            "entregas_adicionais": k, "gas_por_entrega": delta/k, "bytes_publicacao": pub["calldata_bytes"],
            "bytes_zero_publicacao": pub["zero_bytes"], "candidatos_a": counters[0][0],
            "candidatos_b": counters[1][0], "blocos_a": counters[0][1], "blocos_b": counters[1][1]
        }
        reports.append({"linha": row, "publicacao": pub, "entregas": deliveries})
        chain.revert_to_snapshot(snap)
        print(f"k={k}, repetição {i}/{len(sc['pares'])}", flush=True)
    return {"k": k, "estado_antes_das_replicas": initial_hash, "preparacao": setup,
            "entregas_com_raiz_anterior": base, "replicas": reports}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--vetores", type=Path, default=HERE / "vetores.json")
    cli.add_argument("--saida", type=Path, required=True)
    cli.add_argument("--processos", type=int, default=3)
    args = cli.parse_args()
    args.saida.mkdir(parents=True, exist_ok=True)
    if any(args.saida.iterdir()):
        raise SystemExit("A saída deve estar vazia.")
    v = json.loads(args.vetores.read_text())
    artefatos = compile_contracts()
    env = {
        "python": platform.python_version(),
        "versoes": {p: version(p) for p in ("pqcrypto","web3","eth-tester","py-evm","eth-abi","eth-keys")},
        "solc": "0.8.25+commit.b61c2a91", "fork": "Cancun", "otimizacao_runs": 10000,
        "viaIR": False, "limite_gas": GAS_LIMIT, "bloco_corte": 5,
        "sha256_vetores": hashlib.sha256(args.vetores.read_bytes()).hexdigest(),
        "sha256_modelos_runtime": [sha(bytes.fromhex(a["evm"]["deployedBytecode"]["object"])).hex() for a in artefatos]
    }
    ref = json.loads((BASE / "resultados" / "ambiente.json").read_text())
    assert env["sha256_modelos_runtime"] == ref["sha256_unpatched_runtime_template"]
    (args.saida/"ambiente.json").write_text(json.dumps(env, indent=2) + "\n")
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.processos) as pool:
        futuros = [pool.submit(medir, k, v, artefatos) for k in (1, 4, 8)]
        linhas = []
        for futuro in concurrent.futures.as_completed(futuros):
            result = futuro.result()
            (args.saida/f"recibos_k{result['k']}.json").write_text(json.dumps(result, separators=(",", ":")) + "\n")
            linhas.extend(r["linha"] for r in result["replicas"])
    linhas.sort(key=lambda r: (r["k"], r["replica"]))
    with (args.saida/"observacoes.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(linhas[0]))
        writer.writeheader()
        writer.writerows(linhas)


if __name__ == "__main__":
    main()
