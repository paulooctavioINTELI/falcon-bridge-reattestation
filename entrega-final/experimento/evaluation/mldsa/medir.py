"""Executa as publicações e provas com o verificador Fireblocks de revisão fixada."""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "experiments" / "pilot"
sys.path.insert(0, str(BASE))
from medir import (COHORT, DOMAIN_NEW, GAS_LIMIT, CancunVM, EthereumTester,
                   EthereumTesterProvider, PyEVMBackend, Web3, classic_proof, deploy,
                   recorder, sha, tree)
from pqcrypto.sign import ml_dsa_44

VENDOR = HERE / "vendor" / "fireblocks"
sys.path.insert(0, str(VENDOR / "prepare"))
from prepare import build

COMMIT = "cca262b537a5ac2ee55efb427e5c61de0308e566"
HELPER_HASH = "4afb4435879cdf8e50474c7aab2bc3a679caed432550ad6dba64f509309a817b"


def gerar(destino):
    keys = [ml_dsa_44.generate_keypair() for _ in range(3)]
    cases = {}
    for k in (1, 4, 8):
        root, _ = tree(COHORT[:k])
        digest = sha(DOMAIN_NEW + root)
        pairs = []
        for _ in range(30):
            sigs = [ml_dsa_44.sign(sk, digest) for _, sk in keys[:2]]
            assert all(ml_dsa_44.verify(pk, digest, sig) for (pk, _), sig in zip(keys[:2], sigs))
            pairs.append([sig.hex() for sig in sigs])
        cases[str(k)] = dict(raiz=root.hex(), digest=digest.hex(), assinaturas=pairs)
    vetores = dict(algoritmo="ML-DSA-44", dominio=DOMAIN_NEW.decode(), 
                   chaves_publicas=[pk.hex() for pk, _ in keys], cenarios=cases)
    with destino.open("x") as f:
        json.dump(vetores, f, separators=(",",":"))


def compilar(exe, versao, via_ir, fontes, source, name):
    check = subprocess.check_output([exe, "--version"], text=True)
    assert versao in check, check
    inp = {"language":"Solidity", "sources":fontes,
           "settings":{"optimizer":{"enabled":True,"runs":10000}, "viaIR":via_ir, "evmVersion":"cancun",
                       "outputSelection":{"*":{"*":["abi","evm.bytecode.object","evm.deployedBytecode.object"]}}}}
    result = subprocess.run([exe,"--standard-json"], input=json.dumps(inp), capture_output=True, text=True, check=True)
    out = json.loads(result.stdout)
    errors = [e["formattedMessage"] for e in out.get("errors", []) if e["severity"] == "error"]
    if errors:
        raise ValueError(errors)
    return out["contracts"][source][name]


def raw_deploy(w3, runtime, helper=False):
    ln = len(runtime).to_bytes(2,"big")
    if helper:
        stub = b"\x61" + ln + bytes.fromhex("8061000b5f395ff3")
    else:
        stub = b"\x61" + ln + bytes.fromhex("600e60003961") + ln + bytes.fromhex("6000f3")
    init = stub + runtime
    tx = w3.eth.send_transaction({"from":w3.eth.accounts[0],"data":init,"gas":GAS_LIMIT-1})
    rec = w3.eth.wait_for_transaction_receipt(tx)
    assert rec.status == 1 and bytes(w3.eth.get_code(rec.contractAddress)) == runtime
    return rec.contractAddress, dict(gas=rec.gasUsed,bloco=rec.blockNumber,hash_tx=tx.hex(),
                                    endereco=rec.contractAddress,bytes_init=len(init),
                                    tamanho_runtime=len(runtime),keccak_runtime=Web3.keccak(runtime).hex(),
                                    sha256_runtime=sha(runtime).hex())


def medir(k, vetores, art, output):
    backend = PyEVMBackend(vm_configuration=((0,CancunVM),),
                           genesis_parameters={"gas_limit":GAS_LIMIT,"timestamp":1700000000})
    chain=EthereumTester(backend=backend)
    w3=Web3(EthereumTesterProvider(chain))
    run=recorder(w3, w3.eth.accounts[0])
    raw=bytes.fromhex((VENDOR/"helpers/f1600_170.hex").read_text().strip())
    assert Web3.keccak(raw).hex().removeprefix("0x") == HELPER_HASH
    helper,hrec=raw_deploy(w3, raw, True)
    verifier,vrec=deploy(w3,art[0],[helper],run,"verificador")
    key_blobs=[]; key_receipts=[]
    public_keys=[bytes.fromhex(pk) for pk in vetores["chaves_publicas"]]
    for pk in public_keys:
        blob=build(pk)
        assert len(blob)==20545
        address,entry=raw_deploy(w3,blob)
        key_blobs.append(address)
        key_receipts.append(entry)
    assert len(set(key_blobs))==3
    classical=backend.account_keys[1:4]
    corte=w3.eth.block_number+4
    dest,drec=deploy(w3, art[1], [corte,verifier.address,[x.public_key.to_checksum_address() for x in classical],key_blobs],run,"destino")
    older=COHORT[k:]
    receipt_old=None; pre=[]
    if older:
        ro,patho=tree(older)
        receipt_old=run(dest.functions.publishLegacy(ro,classic_proof(ro,classical)),"raiz_anterior","preparo")
    chain.mine_blocks(corte-w3.eth.block_number)
    for i in older:
        pre.append(run(dest.functions.deliver(i,ro,patho[i]),"entrega_anterior","preservacao",i))
    ids=COHORT[:k]
    root,paths=tree(ids)
    digest=sha(DOMAIN_NEW+root)
    case=vetores["cenarios"][str(k)]
    assert case["digest"]==digest.hex() and root.hex()==case["raiz"]
    snap=chain.take_snapshot()
    reps=[]
    for index,pair in enumerate(case["assinaturas"],1):
        sigs=[bytes.fromhex(x) for x in pair]
        for j,s in enumerate(sigs):
            assert ml_dsa_44.verify(public_keys[j],digest,s)
            assert len(s) == 2420
        if index==1:
            for j,s in enumerate(sigs):
                assert verifier.functions.verify(key_blobs[j],digest,s).call()
            assert not verifier.functions.verify(key_blobs[1],digest,sigs[0]).call()
        assert not dest.functions.accepted(root).call()
        pub=run(dest.functions.publishRecovery(root, list(enumerate(sigs))),"raiz_mldsa","recuperacao")
        assert dest.functions.accepted(root).call() and len(pub["logs"])==1
        dels=[run(dest.functions.deliver(i, root, paths[i]),"entrega","recuperacao",i) for i in ids]
        assert all(dest.functions.consumed(i).call() for i in COHORT)
        reps.append(dict(replica=index,publicacao=pub,entregas=dels))
        chain.revert_to_snapshot(snap)
    result=dict(k=k,B=corte,helper=hrec,verificador=vrec,chaves=key_receipts,destino=drec,
                publica_anterior=receipt_old,entregas_conservadas=pre,replicas=reps)
    (output/f"recibos_k{k}.json").write_text(json.dumps(result,separators=(",",":"))+"\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gerar",type=Path,help="Gera nova amostra em arquivo ainda inexistente.")
    p.add_argument("--vetores",type=Path,default=HERE/"vetores.json")
    p.add_argument("--saida",type=Path)
    args=p.parse_args()
    if args.gerar:
        gerar(args.gerar)
        return
    if not args.saida:
        p.error("Use --saida para definir um diretório vazio.")
    args.saida.mkdir(parents=True,exist_ok=True)
    assert not list(args.saida.iterdir())
    verify_sources={p.relative_to(VENDOR).as_posix():{"content":p.read_text()} for p in (VENDOR/"src").glob("*.sol")}
    ver=compilar(os.getenv("SOLC_30","solc-0.8.30"),"0.8.30+commit.73712a01",True,
                 verify_sources,"src/MLDSA44Verifier.sol","MLDSA44Verifier")
    source=(HERE/"DestinoMLDSA.sol").read_text()
    dest=compilar(os.getenv("SOLC","solc"),"0.8.25+commit.b61c2a91",False,
                  {"DestinoMLDSA.sol":{"content":source}},"DestinoMLDSA.sol","DestinoMLDSA")
    vetores=json.loads(args.vetores.read_text())
    with ProcessPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(medir,k,vetores,(ver,dest),args.saida) for k in (1,4,8)]
        for f in futures:
            f.result()
    env=dict(revisao_fireblocks=COMMIT,versao_solc_ponte="0.8.25",versao_solc_verificador="0.8.30",
             fork="Cancun",viaIR_ponte=False,viaIR_verificador=True,otimizador=10000,
             sha256_vetores=sha(args.vetores.read_bytes()).hex(),
             modelos_runtime_sha256=[sha(bytes.fromhex(a["evm"]["deployedBytecode"]["object"])).hex() for a in (ver,dest)])
    (args.saida/"ambiente.json").write_text(json.dumps(env,indent=2)+"\n")


if __name__=="__main__":
    main()
