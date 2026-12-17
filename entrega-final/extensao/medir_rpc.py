"""Gera vetores públicos ou reproduz o ensaio em uma instância Anvil local descartável."""

import argparse, json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
import requests

P = Path(__file__).resolve().parent
BASE = P.parent / "experimento" / "experiments" / "pilot"
sys.path[:0] = [str(BASE), str(BASE / "vetores")]
import falcon_vectors as fv
from medir import tree, sha, word_list, Web3, encode
import compilar
from eth_keys import keys
from contextlib import contextmanager


def amostra():
    for k in (1, 4, 8):
        for r in range(1, 6):
            yield k, r, list(range(1000 * k + 10 * r + 1, 1000 * k + 10 * r + 1 + k))


def gerar():
    out = []
    for grupo in ("A", "B"):
        chaves = [fv.falcon.generate_keypair() for _ in range(5 if grupo == "A" else 3)]
        v = {"grupo": grupo, "publicas": [pk.hex() for pk, _ in chaves], "series": []}
        for k, r, ids in amostra():
            root, _ = tree(ids)
            d = sha(fv.DOMAIN + root)
            n = 5 if (grupo, k, r) == ("A", 1, 1) else 2
            series = [
                [fv.falcon.sign(sk, d).hex() for pk, sk in chaves[:n]]
                for _ in range(10)
            ]
            v["series"].append(
                dict(k=k, r=r, ids=ids, raiz=root.hex(), assinaturas=series)
            )
        out.append(v)
    with (P / "vetores.json").open("x") as f:
        json.dump(out, f, separators=(",", ":"))


def contratos(q):
    if q == 2:
        return compilar.compile_contracts()
    s = (BASE / "contratos/Destino.sol").read_text()
    s = s.replace(
        "Attestation[2] calldata sigs) external {\n        require(block.number >=",
        f"Attestation[{q}] calldata sigs) external {{\n        require(block.number >=",
    )
    pre, post = s.split("function publishRecovery")
    pre = pre.replace("[3]", f"[{q}]").replace("i < 3;", f"i < {q};")
    post = (
        post.replace(
            "sigs[0].member < sigs[1].member && sigs[1].member < 3",
            f"sigs[{q-1}].member < {q}",
        )
        .replace("i < 2;", f"i < {q};")
        .replace(
            "Attestation calldata s = sigs[i];",
            "Attestation calldata s = sigs[i];\n            if (i > 0) require(sigs[i-1].member < s.member);",
        )
    )
    with tempfile.TemporaryDirectory() as t:
        compilar.BASE = Path(t)
        (Path(t) / "contratos").mkdir()
        (Path(t) / "contratos/Destino.sol").write_text(
            pre + "function publishRecovery" + post
        )
        try:
            return compilar.compile_contracts()
        finally:
            compilar.BASE = BASE


@contextmanager
def local():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    node = subprocess.Popen(
        [
            os.getenv("ANVIL", "anvil"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--hardfork",
            "cancun",
            "--gas-limit",
            "30000000",
            "--silent",
        ],
        stdout=subprocess.DEVNULL,
    )
    try:
        with requests.Session() as client:
            client.trust_env = False

            def rpc(method, *args, fail=False):
                res = client.post(
                    url,
                    json=dict(id=1, jsonrpc="2.0", method=method, params=args),
                    timeout=60,
                ).json()
                if fail:
                    assert "error" in res, res
                    return res["error"]
                if "error" in res:
                    raise ValueError(res["error"])
                return res["result"]

            for _ in range(100):
                try:
                    version = rpc("web3_clientVersion")
                    break
                except requests.ConnectionError:
                    time.sleep(0.05)
            assert "1.7.1" in version, version
            yield rpc, version
    finally:
        node.terminate()
        node.wait()


def medir(arquivo, simular):
    from modelo import blocos, ajustar
    from math import ceil

    _, faixas, _ = ajustar()
    v = json.loads((P / "vetores.json").read_text())
    with local() as (rpc, version), arquivo.open("x") as f:
        sender = rpc("eth_accounts")[0]

        def enviar(tx, g):
            h = rpc("eth_sendTransaction", {**tx, "gas": hex(g)})
            rec = rpc("eth_getTransactionReceipt", h)
            for _ in range(1000):
                if rec:
                    break
                time.sleep(0.002)
                rec = rpc("eth_getTransactionReceipt", h)
            assert rec["status"] == "0x1", rec
            return rec

        def deploy(art, *args):
            api = Web3().eth.contract(
                abi=art["abi"], bytecode=art["evm"]["bytecode"]["object"]
            )
            rec = enviar(
                {"from": sender, "data": api.constructor(*args).data_in_transaction},
                29999999,
            )
            return Web3().eth.contract(
                address=Web3.to_checksum_address(rec["contractAddress"]), abi=art["abi"]
            )

        def tx(fn):
            return {
                "from": sender,
                "to": dest.address,
                "data": fn._encode_transaction_data(),
            }

        for q in [2, 3, 4, 5]:
            if simular and q > 2:
                break
            a, b = contratos(q)
            ver = deploy(a)
            for g in v[: 2 if q == 2 else 1]:
                n = max(q, 3)
                pk = [bytes.fromhex(x) for x in g["publicas"][:n]]
                words = [word_list(fv.packed_public_key(p)) for p in pk]
                hashes = [Web3.keccak(encode(["uint256[]"], [w])).hex() for w in words]
                old = [keys.PrivateKey(i.to_bytes(32, "big")) for i in range(1, n + 1)]
                cutoff = int(rpc("eth_blockNumber"), 16) + 4
                dest = deploy(
                    b,
                    cutoff,
                    ver.address,
                    [s.public_key.to_checksum_address() for s in old],
                    ["0x" + x for x in hashes],
                )
                rpc("anvil_mine", "0x3")
                for serie in g["series"][: 15 if q == 2 else 1]:
                    ids = serie["ids"]
                    root, paths = tree(ids)
                    digest = sha(fv.DOMAIN + root)
                    assert root.hex() == serie["raiz"]
                    for j, sigs in enumerate(serie["assinaturas"], 1):
                        snap = rpc("evm_snapshot")
                        att = []
                        for i, h in enumerate(sigs[:q]):
                            s = bytes.fromhex(h)
                            assert fv.falcon.verify(pk[i], digest, s)
                            att.append(
                                (
                                    i,
                                    s[1:41],
                                    word_list(fv.compact(fv.signature_coefficients(s))),
                                    words[i],
                                )
                            )
                        t = tx(dest.functions.publishRecovery(root, att))
                        if simular:
                            tic = time.perf_counter_ns()
                            H = sum(blocos(h, digest) for h in sigs[:q])
                            limite = ceil(faixas[H])
                            ns_h = time.perf_counter_ns() - tic
                            bundle = [{**t, "gas": hex(16000000)}] + [
                                {
                                    **tx(dest.functions.deliver(m, root, paths[m])),
                                    "gas": hex(200000),
                                }
                                for m in ids
                            ]
                            tic = time.perf_counter_ns()
                            sim = rpc(
                                "eth_simulateV1",
                                {
                                    "blockStateCalls": [{"calls": bundle}],
                                    "validation": False,
                                },
                                "latest",
                            )
                            ns_sim = time.perf_counter_ns() - tic
                            chamadas = sim[0]["calls"]
                            assert len(chamadas) == len(ids) + 1 and all(
                                x["status"] == "0x1" for x in chamadas
                            ), chamadas
                            try:
                                teste = rpc(
                                    "eth_call", {**t, "gas": hex(limite)}, "latest"
                                )
                            except ValueError as e:
                                teste = e.args[0]
                            print(
                                json.dumps(
                                    dict(
                                        grupo=g["grupo"],
                                        k=len(ids),
                                        r=serie["r"],
                                        j=j,
                                        raiz=root.hex(),
                                        H=H,
                                        limite=limite,
                                        ns_h=ns_h,
                                        ns_sim=ns_sim,
                                        teste=teste,
                                        calldata_sha256=sha(
                                            bytes.fromhex(t["data"][2:])
                                        ).hex(),
                                        chamadas=chamadas,
                                    ),
                                    separators=(",", ":"),
                                ),
                                file=f,
                                flush=True,
                            )
                            assert rpc("evm_revert", snap)
                            continue
                        tic = time.perf_counter_ns()
                        estimativa = int(rpc("eth_estimateGas", t, "latest"), 16)
                        ns = time.perf_counter_ns() - tic
                        pub = enviar(t, estimativa)
                        assert pub["logs"][0]["topics"][1] == "0x" + root.hex()

                        def consultar(lim):
                            try:
                                return rpc(
                                    "eth_call",
                                    {**t, "gas": hex(lim)},
                                    hex(int(pub["blockNumber"], 16) - 1),
                                )
                            except ValueError as e:
                                return e.args[0]

                        no_consumo = consultar(int(pub["gasUsed"], 16))
                        um_abaixo = consultar(estimativa - 1)
                        rejeicao = (
                            rpc("eth_estimateGas", t, "latest", fail=True)
                            if j == 1
                            else None
                        )
                        entregas = [
                            enviar(
                                tx(dest.functions.deliver(m, root, paths[m])), 200000
                            )
                            for m in ids
                        ]
                        assert rpc("evm_revert", snap)
                        linha = dict(
                            cliente=version,
                            q=q,
                            grupo=g["grupo"],
                            k=len(ids),
                            r=serie["r"],
                            j=j,
                            raiz=root.hex(),
                            rpc=estimativa,
                            ns=ns,
                            duplicata=rejeicao,
                            limite_consumo=no_consumo,
                            rpc_menos_um=um_abaixo,
                            calldata_sha256=sha(bytes.fromhex(t["data"][2:])).hex(),
                            pub=pub,
                            entregas=entregas,
                        )
                        print(
                            json.dumps(linha, separators=(",", ":")), file=f, flush=True
                        )
                    print(q, g["grupo"], len(ids), serie["r"], flush=True)


if __name__ == "__main__":
    assert __debug__
    cli = argparse.ArgumentParser()
    cli.add_argument("--gerar", action="store_true")
    cli.add_argument("--saida", type=Path, required=True)
    cli.add_argument("--simular", action="store_true")
    a = cli.parse_args()
    if a.gerar:
        gerar()
    medir(a.saida, a.simular)
