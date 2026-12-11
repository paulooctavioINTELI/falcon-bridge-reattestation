"""Mede o custo da rota ECDSA para os mesmos IDs e árvores da recuperação Falcon."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path

from eth.vm.forks.cancun import CancunVM
from eth_abi import encode
from eth_tester import EthereumTester, PyEVMBackend
from web3 import EthereumTesterProvider, Web3

HERE = Path(__file__).resolve().parent


def measure(k, original, artifacts, vectors, reference):
    ids = original.COHORT[:k]
    root, proofs = original.tree(ids)
    assert original.hex0(root) == vectors["scenarios"][str(k)]["root"]
    backend = PyEVMBackend(
        vm_configuration=((0, CancunVM),),
        genesis_parameters={"gas_limit": original.GAS_LIMIT, "timestamp": 1700000000},
    )
    tester = EthereumTester(backend=backend)
    w3 = Web3(EthereumTesterProvider(tester))
    record = original.recorder(w3, w3.eth.accounts[0])
    old = backend.account_keys[1:4]
    classic_keys = [key.public_key.to_checksum_address() for key in old]
    new_hashes = [Web3.keccak(encode(["uint256[]"], [original.word_list(pk)])) for pk in vectors["keys"]]
    verifier, init_f = original.deploy(w3, artifacts[0], [], record, "deploy_falcon")
    cutoff = 5
    bridge, init_b = original.deploy(
        w3, artifacts[1], [cutoff, verifier.address, classic_keys, new_hashes], record, "deploy_bridge"
    )

    quorum = original.classic_proof(root, old)
    assert [q[0] for q in quorum] == [0, 1]
    registration = record(bridge.functions.publishLegacy(root, quorum), "legacy_root", "classic")
    assert registration["block"] < cutoff
    assert bridge.functions.accepted(root).call()
    events = bridge.events.RootAccepted().process_receipt(w3.eth.get_transaction_receipt(registration["transaction_hash"]))
    assert len(events) == 1 and bytes(events[0].args.root) == root and not events[0].args.postQuantum

    tester.mine_blocks(cutoff - w3.eth.block_number)
    deliveries = []
    previous = {r["id"]: r for r in reference["recovery"]["receipts"] if r["action"] == "delivery_recovered"}
    for i in ids:
        receipt = record(bridge.functions.deliver(i, root, proofs[i]), "delivery_legacy", "classic", i)
        assert receipt["block"] > cutoff
        assert bridge.functions.consumed(i).call()
        logs = bridge.events.Delivered().process_receipt(w3.eth.get_transaction_receipt(receipt["transaction_hash"]))
        assert len(logs) == 1 and logs[0].args.messageId == i and bytes(logs[0].args.root) == root
        for field in ("gas_used", "calldata_sha256", "calldata_bytes", "zero_bytes"):
            assert receipt[field] == previous[i][field], (k, i, field)
        deliveries.append(receipt)
    assert sum(bridge.functions.consumed(i).call() for i in original.COHORT) == k
    tx = w3.eth.get_transaction(registration["transaction_hash"])
    gas_delivery = sum(rec["gas_used"] for rec in deliveries)
    total = registration["gas_used"] + gas_delivery
    summary = {
        "k": k, "root": original.hex0(root), "gas_publicacao_ecdsa": registration["gas_used"],
        "bytes_publicacao": registration["calldata_bytes"], "gas_entregas": gas_delivery,
        "gas_total": total, "gas_por_entrega": total / k,
    }
    evidence = {
        "k": k, "B": cutoff, "ids": list(ids), "root": original.hex0(root),
        "legacy_addresses": classic_keys, "legacy_domain": original.DOMAIN_OLD.decode(),
        "signer_indices": [0, 1], "setup_receipts": [init_f, init_b],
        "publish_calldata": original.hex0(tx.input), "publication": registration, "deliveries": deliveries,
    }
    return summary, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, help="Diretório do experimento original com medir.py, vendor e resultados")
    parser.add_argument("--saida", type=Path, default=HERE / "resultados")
    args = parser.parse_args()
    candidates = [HERE.parent / "experimento", HERE.parent.parent / "experiments" / "pilot"]
    if args.base:
        candidates.insert(0, args.base)
    base = next((p.resolve() for p in candidates if (p / "medir.py").is_file()), None)
    if base is None:
        parser.error("informe --base com o diretório do experimento original")
    sys.path.insert(0, str(base))
    import medir as original

    artifacts = original.compile_contracts()
    runtime_hashes = [
        hashlib.sha256(bytes.fromhex(a["evm"]["deployedBytecode"]["object"])).hexdigest() for a in artifacts
    ]
    original_environment = json.loads((base / "resultados" / "ambiente.json").read_text())
    assert runtime_hashes == original_environment["sha256_unpatched_runtime_template"]
    vectors = json.loads((base / "vetores" / "falcon.json").read_text())
    references = {run["k"]: run for run in json.loads((base / "resultados" / "recibos.json").read_text())}
    summaries, details = [], []
    for k in (1, 4, 8):
        summary, detail = measure(k, original, artifacts, vectors, references[k])
        summaries.append(summary)
        details.append(detail)
        print(json.dumps(summary), flush=True)
    args.saida.mkdir(exist_ok=True, parents=True)
    with (args.saida / "resumo.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summaries[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(summaries)
    metadata = {
        "fork": "Cancun", "solc": original_environment["solc"], "optimizer_runs": 10000, "viaIR": False,
        "gas_limit": original.GAS_LIMIT, "runtime_template_sha256": runtime_hashes,
        "packages": {n: importlib.metadata.version(n) for n in ("eth-keys", "web3", "py-evm", "eth-tester")},
    }
    original.dump(args.saida / "recibos.json", {"environment": metadata, "scenarios": details})


if __name__ == "__main__":
    main()
