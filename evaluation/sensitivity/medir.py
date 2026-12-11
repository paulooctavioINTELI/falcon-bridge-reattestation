"""Reexecuta o verificador experimental falcon8 e o cenário contrafactual EIP-8052."""
import argparse, json, os, subprocess, sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from functools import partial

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]/"experiments"/"pilot"
REPS = HERE.parents[1]/"experiments"/"replicas"
sys.path[:0] = [str(BASE), str(BASE/"vetores")]
import medir as lab
import falcon_vectors as fv
from eth_abi import encode
from modelo8052 import Cancun8052, encode14, inverse_public_key

VENDOR = HERE/"vendor"/"falcon8"


def compile_one(exe, expected, sources, path, contract, via_ir, runs):
    version = subprocess.check_output([exe, "--version"], text=True)
    assert expected in version, version
    request = {"language":"Solidity", "sources":sources, "settings":{"viaIR":via_ir,"evmVersion":"cancun",
        "optimizer":{"enabled":True,"runs":runs},"outputSelection":{"*":{"*":["abi","evm.bytecode.object"]}}}}
    result = subprocess.run([exe,"--standard-json"], input=json.dumps(request),text=True,capture_output=True,check=True)
    data = json.loads(result.stdout)
    errors = [e["formattedMessage"] for e in data.get("errors",[]) if e["severity"]=="error"]
    if errors:
        raise ValueError(errors)
    return data["contracts"][path][contract]


def pack8(pk):
    a = fv.unsigned_coefficients(pk)
    m,t = 1,512
    while m < 64:
        t //= 2
        for i in range(m):
            z = pow(49, int(f"{m+i:09b}"[::-1],2), fv.Q)
            for j in range(2*i*t, 2*i*t+t):
                u, v = a[j], a[j+t] * z % fv.Q
                a[j], a[j+t] = (u+v)%fv.Q, (u-v)%fv.Q
        m *= 2
    return [sum(a[8*(2*u+s)+j] << (16*(2*j+s)) for j in range(8) for s in (0,1)) for u in range(32)]


def raw_helper(w3):
    code = bytes.fromhex((VENDOR/"test"/"f1600_zknox.hex").read_text().strip())
    assert lab.Web3.keccak(code).hex() == "3e4c343bb4881b86e89b9fa29f276ddb3f74e42efbacecc108ebe2b1925c2fc0"
    init = b"\x61" + len(code).to_bytes(2,"big") + bytes.fromhex("80600a5f395ff3") + code
    tx = w3.eth.send_transaction({"from":w3.eth.accounts[0],"data":init,"gas":lab.GAS_LIMIT-1})
    rec = w3.eth.wait_for_transaction_receipt(tx)
    assert rec.status == 1 and bytes(w3.eth.get_code(rec.contractAddress)) == code
    return rec.contractAddress, {"action":"deploy_helper","gas_used":rec.gasUsed,"transaction_hash":tx.hex()}


def run(job, arts, out, limit):
    variant, k = job
    f8 = variant == "falcon8"
    backend = lab.PyEVMBackend(vm_configuration=((0,lab.CancunVM if f8 else Cancun8052),),
                               genesis_parameters={"gas_limit":lab.GAS_LIMIT,"timestamp":1700000000})
    chain = lab.EthereumTester(backend=backend)
    w3 = lab.Web3(lab.EthereumTesterProvider(chain))
    record = lab.recorder(w3,w3.eth.accounts[0])
    if f8:
        helper, r1 = raw_helper(w3)
        verifier, r2 = lab.deploy(w3, arts["falcon8"],[helper],record,"deploy_verifier")
        setup = [r1,r2]
        address = verifier.address
    else:
        setup = []
        address = lab.Web3.to_checksum_address((0x100).to_bytes(20,"big"))
    vec = json.loads((REPS/"vetores.json").read_text())
    pubs = [bytes.fromhex(v) for v in vec["chaves_publicas"]]
    if f8:
        key_arg = [pack8(v) for v in pubs]
        hashes = [lab.Web3.keccak(encode(["uint256[]"],[v])) for v in key_arg]
    else:
        key_arg = []
        for pk in pubs:
            words = lab.word_list(fv.packed_public_key(pk))
            packed = encode14([(word >> (16*j)) & 0xffff for word in words for j in range(16)])
            assert inverse_public_key(packed) == fv.unsigned_coefficients(pk)
            key_arg.append(packed)
        hashes = [lab.Web3.keccak(v) for v in key_arg]
    old = backend.account_keys[1:4]
    args = [5,address,[v.public_key.to_checksum_address() for v in old],hashes]
    dest, rec = lab.deploy(w3,arts["bridge8" if f8 else "bridge8052"],args,record,"deploy_bridge")
    setup.append(rec)
    fn = dest.functions
    old_ids, new_ids = lab.COHORT[k:], lab.COHORT[:k]
    legacy, old_paths = lab.tree(old_ids)
    root, paths = lab.tree(new_ids)
    scenario = vec["cenarios"][str(k)]
    digest = lab.sha(lab.DOMAIN_NEW+root)
    assert scenario["raiz"] == root.hex() and scenario["digest"] == digest.hex()
    if old_ids:
        setup.append(record(fn.publishLegacy(legacy,lab.classic_proof(legacy,old)),"legacy_root","setup"))
    while w3.eth.block_number < 5:
        chain.mine_blocks(1)
    assert not fn.accepted(root).call()
    base = [record(fn.deliver(i,legacy,old_paths[i]),"old_delivery","common",i) for i in old_ids]
    assert all(fn.consumed(i).call() for i in old_ids)
    records = []
    for n,sigs in enumerate(scenario["pares"][:limit],1):
        snap = chain.take_snapshot()
        attest = []
        for i,s in enumerate(sigs):
            sig = bytes.fromhex(s)
            assert fv.falcon.verify(pubs[i],digest,sig)
            if f8:
                attest.append((i,sig[1:41],lab.word_list(fv.compact(fv.signature_coefficients(sig))),key_arg[i]))
            else:
                attest.append((i,sig[1:]+b"\0",key_arg[i]))
        pub = record(fn.publishRecovery(root,attest),"root","recovery")
        assert fn.accepted(root).call()
        deliveries = [record(fn.deliver(i,root,paths[i]),"delivery","recovery",i) for i in new_ids]
        assert all(fn.consumed(i).call() for i in lab.COHORT)
        records.append(dict(replica=n,root=pub,deliveries=deliveries))
        if n == 1:
            print(variant,k,"first",pub["gas_used"],sum(r["gas_used"] for r in deliveries),flush=True)
        chain.revert_to_snapshot(snap)
    (out/f"{variant}_{k}.json").write_text(json.dumps(dict(k=k,variant=variant,setup=setup,common=base,records=records),separators=(",",":"))+"\n")
    return (variant,k,len(records))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida",type=Path,required=True)
    parser.add_argument("--pares",type=int,default=30,choices=range(1,31),metavar="1..30")
    parser.add_argument("--jobs",type=int,default=3)
    args = parser.parse_args()
    args.saida.mkdir(parents=True,exist_ok=True)
    compiler = os.environ.get("SOLC","solc")
    compiler30 = os.environ.get("SOLC30","solc-0.8.30")
    src8 = {p.relative_to(VENDOR).as_posix():{"content":p.read_text()} for p in VENDOR.rglob("*.sol")}
    arts = {"falcon8":compile_one(compiler30,"0.8.30+commit.73712a01",src8,"src/ZKNOX_falcon8.sol","ZKNOX_falcon8",True,1000000)}
    for tag,path in (("bridge8",BASE/"contratos/Destino.sol"),("bridge8052",HERE/"Destino8052.sol")):
        src = {"experimento/Destino.sol":{"content":path.read_text()}}
        arts[tag] = compile_one(compiler,"0.8.25+commit.b61c2a91",src,"experimento/Destino.sol","Destino",False,10000)
    jobs = [(v,k) for k in (1,4,8) for v in ("falcon8","eip8052")]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for ans in pool.map(partial(run,arts=arts,out=args.saida,limit=args.pares),jobs):
            print(*ans,flush=True)


if __name__ == "__main__":
    main()
