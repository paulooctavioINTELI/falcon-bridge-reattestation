"""Diagnóstico separado da métrica de recuperação: seis verificações diretas em Cancun."""
import json
import sys
from hashlib import sha256, shake_256
from pathlib import Path

from eth_tester import EthereumTester, PyEVMBackend
from eth.vm.forks.cancun import CancunVM
from web3 import EthereumTesterProvider, Web3

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
from compilar import compile_contracts
from medir import GAS_LIMIT, deploy, falcon_proof, recorder


def hash_to_point_counts(salt, digest):
    # Reproduz a leitura de uint16 big-endian de hashToPointNIST.
    shake = shake_256(salt + digest)
    consumed = valid = 0
    blocks = 0
    while valid < 512:
        blocks += 1
        block = shake.digest(136 * blocks)[-136:]
        for start in range(0, 136, 2):
            consumed += 1
            if int.from_bytes(block[start:start + 2], "big") < 61445:
                valid += 1
                if valid == 512:
                    break
    return consumed, blocks


def intrinsic(length, zero_count):
    # Transações sem criação de contrato e sem access list, regras Cancun.
    return 21000 + 4 * zero_count + 16 * (length - zero_count)


def main():
    path = BASE / "vetores/falcon.json"
    vectors = json.loads(path.read_text())
    ensembles = json.loads((BASE / "resultados/recibos.json").read_text())
    data = {"vetores_sha256": sha256(path.read_bytes()).hexdigest(), "fork": "Cancun",
            "tipo": "diagnóstico separado da métrica por entrega", "assinaturas": [], "cenarios": []}
    backend = PyEVMBackend(vm_configuration=((0, CancunVM),),
                           genesis_parameters={"gas_limit": GAS_LIMIT, "timestamp": 1700000000})
    web = Web3(EthereumTesterProvider(EthereumTester(backend=backend)))
    sender = web.eth.accounts[0]
    record = recorder(web, sender)
    verifier, _ = deploy(web, compile_contracts()[0], [], record, "setup_diagnostico")
    function = verifier.get_function_by_signature("verify(bytes,bytes,uint256[],uint256[])")
    for scenario in ensembles:
        size = scenario["k"]
        if size == 0:
            continue
        pub = next(row for row in scenario["recovery"]["receipts"] if row["action"] == "recovery_root")
        _, sigs = falcon_proof(vectors, size)
        digest = bytes.fromhex(vectors["scenarios"][str(size)]["digest"][2:])
        execution_total = 0
        for member, salt, s2, pk in sigs:
            verify = function(digest, salt, s2, pk)
            if verify.call({"from": sender, "gas": GAS_LIMIT - 1}) is not True:
                raise ValueError("Assinatura do experimento não confere")
            rec = record(verify, "verify", "diagnostico")
            used = rec["gas_used"]
            base = intrinsic(rec["calldata_bytes"], rec["zero_bytes"])
            execution_total += used - base
            candidates, blocks = hash_to_point_counts(bytes(salt), digest)
            data["assinaturas"].append({"k": size, "membro": member, "recibo": rec,
                                        "gas_intrinseco": base,"gas_execucao": used - base,
                                        "candidatos_uint16": candidates,"blocos_shake256_de_136_bytes": blocks})
        pub_intrinsic = intrinsic(pub["calldata_bytes"], pub["zero_bytes"])
        data["cenarios"].append({"k": size, "gas_publicacao": pub["gas_used"],
                                 "gas_intrinseco_publicacao": pub_intrinsic,
                                 "soma_execucao_verify_isolado": execution_total,
                                 "diferenca_publicacao_menos_intrinseco_menos_verificacoes":
                                     pub["gas_used"] - pub_intrinsic - execution_total})
    out = HERE / "verificacoes.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    for row in data["cenarios"]:
        print(row)


if __name__ == "__main__":
    main()
