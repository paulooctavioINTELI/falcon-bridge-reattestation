"""Ensaio pareado em EVM Cancun local. Escreve resultados somente após validar todos os cenários."""
import argparse
import csv
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path

from eth.vm.forks.cancun import CancunVM
from eth_abi import encode
from eth_tester import EthereumTester, PyEVMBackend
from eth_tester.exceptions import TransactionFailed
from hexbytes import HexBytes
from web3 import Web3, EthereumTesterProvider
from web3.exceptions import ContractLogicError

from compilar import BASE, compile_contracts

GAS_LIMIT = 30_000_000
COHORT = tuple(range(1, 9))
DOMAIN_OLD = b"IT3:AVAX-ETH:LEGACY:v1"
DOMAIN_NEW = b"IT3:AVAX-ETH:RECOVERY:v1"
OUTPUT = BASE / "resultados"


def sha(data):
    return hashlib.sha256(data).digest()


def hex0(data):
    return Web3.to_hex(data)


def encode_word(number):
    return number.to_bytes(32, "big")


def tree(ids):
    """Pares ordenados por hash; duplica o nó final quando um nível tem cardinalidade ímpar."""
    if not ids:
        return None, {}
    levels = [[sha(b"\0" + encode_word(index)) for index in ids]]
    while len(levels[-1]) > 1:
        pairs = list(levels[-1])
        if len(pairs) % 2:
            pairs.append(pairs[-1])
        levels.append([sha(b"\1" + min(a,b) + max(a,b)) for a,b in zip(pairs[::2],pairs[1::2])])
    proofs = {}
    for position, index in enumerate(ids):
        branch = []
        for level in levels[:-1]:
            sibling = position ^ 1
            branch.append(level[sibling] if sibling < len(level) else level[position])
            position //= 2
        proofs[index] = branch
    return levels[-1][0], proofs


def word_list(words):
    return [int(w,0) if isinstance(w,str) else w for w in words]


def classic_proof(root, privkeys):
    digest = sha(DOMAIN_OLD + root)
    proofs = []
    for idx, key in enumerate(privkeys[:2]):
        sig = key.sign_msg_hash(digest)
        proofs.append((idx, sig.v + 27, encode_word(sig.r), encode_word(sig.s)))
    return proofs


def falcon_proof(vectors, k):
    item = vectors["scenarios"][str(k)]
    root, _ = tree(COHORT[:k])
    assert hex0(root).lower() == item["root"].lower()
    assert hex0(sha(DOMAIN_NEW + root)).lower() == item["digest"].lower()
    result = []
    for att in item["signatures"]:
        i = att["key"]
        result.append((i,HexBytes(att["salt"]),word_list(att["s2"]),word_list(vectors["keys"][i])))
    assert [s[0] for s in result] == [0,1] and all(len(s[1])==40 and len(s[2])==len(s[3])==32 for s in result)
    return root, result


def recorder(w3, sender):
    def record(f, action, phase, msg_id=None):
        tx_hash = f.transact({"from": sender, "gas": GAS_LIMIT - 1})
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        assert receipt.status == 1, f"Transaction {action} reverted: {hex0(tx_hash)}"
        tx = w3.eth.get_transaction(tx_hash)
        raw = bytes(tx.input)
        logs = [{"address":l.address, "topics":[hex0(t) for t in l.topics], "data":hex0(l.data)} for l in receipt.logs]
        return {
            "action":action,"phase":phase,"id":msg_id,"block":receipt.blockNumber,"block_hash":hex0(receipt.blockHash),
            "transaction_hash":hex0(tx_hash),"from":tx["from"],"to":tx.to,"contract_address":receipt.contractAddress,
            "gas_used":receipt.gasUsed,"calldata_bytes":len(raw),"zero_bytes":raw.count(0),
            "calldata_sha256":sha(raw).hex(),"status":receipt.status,"logs":logs,
        }
    return record


def deploy(w3, artifact, args, record, name):
    t = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["evm"]["bytecode"]["object"])
    rec = record(t.constructor(*args), name, "setup")
    return w3.eth.contract(address=rec["contract_address"], abi=artifact["abi"]), rec


def reject(f, args):
    try:
        f.call(args)
    except (TransactionFailed, ContractLogicError) as exc:
        return str(exc)
    raise AssertionError("Pré-condição inválida foi aceita")


def simulate(k, vectors, artifacts):
    backend = PyEVMBackend(vm_configuration=((0,CancunVM),),
        genesis_parameters={"gas_limit":GAS_LIMIT, "timestamp":1700000000})
    chain = EthereumTester(backend=backend)
    w3 = Web3(EthereumTesterProvider(chain))
    sender = w3.eth.accounts[0]
    old = backend.account_keys[1:4]
    old_addrs = [key.public_key.to_checksum_address() for key in old]
    new_hashes = [Web3.keccak(encode(["uint256[]"],[word_list(pk)])) for pk in vectors["keys"]]
    assert len(set(new_hashes)) == 3
    control_args = {"from":sender,"gas":GAS_LIMIT - 1}
    record = recorder(w3, sender)
    verifier, deploy_f = deploy(w3, artifacts[0], [], record, "deploy_falcon")
    cutoff = w3.eth.block_number + 4
    contract, deploy_b = deploy(w3, artifacts[1], [cutoff,verifier.address,old_addrs,new_hashes], record, "deploy_bridge")
    fn = contract.functions
    setup = [deploy_f, deploy_b]
    checks = {}
    new_ids, old_ids = COHORT[:k], COHORT[k:]
    legacy, legacy_paths = tree(old_ids)
    if old_ids:
        old_atts = classic_proof(legacy,old)
        checks["legacy_duplicate_rejected"] = reject(fn.publishLegacy(legacy,[old_atts[0]]*2),control_args)
        setup.append(record(fn.publishLegacy(legacy,old_atts),"legacy_root","setup"))
        assert fn.accepted(legacy).call()
    root_reference, sigs_reference = falcon_proof(vectors, k or 1)
    while w3.eth.block_number < cutoff - 1:
        chain.mine_blocks(1)
    assert w3.eth.block_number == cutoff-1
    checks["falcon_before_cut_rejected"] = reject(fn.publishRecovery(root_reference,sigs_reference),control_args)
    chain.mine_blocks(1)
    assert w3.eth.block_number == cutoff
    checks["legacy_at_cut_rejected"] = reject(fn.publishLegacy(root_reference,classic_proof(root_reference,old)),control_args)
    prehash = hex0(w3.eth.get_block("latest").hash)
    if k:
        assert not fn.accepted(root_reference).call()
    assert not any(fn.consumed(i).call() for i in COHORT)
    snapshot = chain.take_snapshot()

    def run_policy(recovery):
        records = []
        assert hex0(w3.eth.get_block("latest").hash) == prehash
        for i in old_ids:
            rec = record(fn.deliver(i,legacy,legacy_paths[i]),"delivery_legacy","policy",i)
            records.append(rec)
        if recovery and k:
            root, sigs = falcon_proof(vectors,k)
            new_root, new_paths = tree(new_ids)
            assert root == new_root
            checks["falcon_duplicate_rejected"] = reject(fn.publishRecovery(root,[sigs[0]]*2), control_args)
            if k == 1:
                checks["falcon_wrong_message_rejected"] = reject(fn.publishRecovery(sha(root),sigs), control_args)
            records.append(record(fn.publishRecovery(root,sigs),"recovery_root","policy"))
            assert fn.accepted(root).call()
            checks["wrong_leaf_rejected"] = reject(fn.deliver(9,root,new_paths[new_ids[0]]),control_args)
            for i in new_ids:
                records.append(record(fn.deliver(i,root,new_paths[i]),"delivery_recovered","policy",i))
            checks["duplicate_delivery_rejected"] = reject(fn.deliver(new_ids[0],root,new_paths[new_ids[0]]),control_args)
        flags = {i:fn.consumed(i).call() for i in COHORT}
        expected = set(COHORT) if recovery else set(old_ids)
        assert {i for i,done in flags.items() if done}==expected
        assert all(len(rec["logs"]) == 1 for rec in records)
        assert sum(rec["action"].startswith("delivery") for rec in records)==len(expected)
        return {"deliveries":len(expected),"consumed":flags,"gas_used":sum(r["gas_used"] for r in records),"receipts":records}

    baseline = run_policy(False)
    chain.revert_to_snapshot(snapshot)
    recovery = run_policy(True)
    # A prova e as mensagens já elegíveis têm o mesmo custo nas duas execuções.
    old_costs = lambda p: [r["gas_used"] for r in p["receipts"] if r["action"] == "delivery_legacy"]
    assert old_costs(baseline) == old_costs(recovery)
    delta_n = recovery["deliveries"] - baseline["deliveries"]
    delta_g = recovery["gas_used"] - baseline["gas_used"]
    assert delta_n == k
    summary = {"k":k,"q_exec":8-k,"entregas_base":baseline["deliveries"],"entregas_rec":recovery["deliveries"],
       "gas_base":baseline["gas_used"],"gas_rec":recovery["gas_used"],"delta_gas":delta_g,"delta_entregas":delta_n,
       "gas_raiz":sum(r["gas_used"] for r in recovery["receipts"] if r["action"]=="recovery_root"),
       "gas_provas_rec":sum(r["gas_used"] for r in recovery["receipts"] if r["action"]=="delivery_recovered"),
       "gas_por_recuperada":delta_g/delta_n if delta_n else None}
    assert summary["delta_gas"]==summary["gas_raiz"]+summary["gas_provas_rec"]
    return summary, {"k":k,"B":cutoff,"initial_block_hash":prehash,"setup_receipts":setup,
       "check_mode":"eth_call (no mined transaction)","rejection_checks":checks,"baseline":baseline,"recovery":recovery}


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=OUTPUT)
    args=parser.parse_args()
    output=args.output
    vectors_path=BASE/"vetores/falcon.json"
    vectors=json.loads(vectors_path.read_bytes())
    compiled = compile_contracts()
    summaries,details=[],[]
    for k in (0,1,4,8):
        summary,detail=simulate(k,vectors,compiled)
        summaries.append(summary)
        details.append(detail)
        print(json.dumps(summary),flush=True)
    output.mkdir(parents=True,exist_ok=True)
    dump(output/"resumo.json",summaries)
    dump(output/"recibos.json", details)
    buf=io.StringIO()
    csvout=csv.DictWriter(buf,fieldnames=list(summaries[0]),lineterminator="\n")
    csvout.writeheader()
    csvout.writerows(summaries)
    (output/"resumo.csv").write_text(buf.getvalue())
    versions={k:importlib.metadata.version(k) for k in ("web3","eth-tester","py-evm","eth-abi","eth-keys")}
    dump(output/"ambiente.json", {"versions":versions,"solc":"0.8.25+commit.b61c2a91","fork":"Cancun",
           "optimizer_runs":10000,"viaIR":False,"gas_limit":GAS_LIMIT,
           "vectors_sha256":sha(vectors_path.read_bytes()).hex(),
           "sha256_unpatched_runtime_template":[sha(bytes.fromhex(a["evm"]["deployedBytecode"]["object"])).hex() for a in compiled],
           "parameters":{"ids":list(COHORT),"quorum":2,"members":3,"new_batch_sizes":[0,1,4,8],"domains":[DOMAIN_OLD.decode(),DOMAIN_NEW.decode()]}})


if __name__ == "__main__":
    main()
