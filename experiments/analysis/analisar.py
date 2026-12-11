"""Audita as medições e gera estatísticas e figura, usando só a biblioteca padrão."""
import csv
import hashlib
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FINAL = HERE.parent
BASE = FINAL.parent / "experiments" / "pilot"
REPS = FINAL / "replicas"
OUT = HERE / "saidas"
KS = (1, 4, 8)
SEED = 251211
BOOT = 20000


def json_file(path):
    return json.loads(path.read_text())


def percentile(values, p):
    ordered = sorted(values)
    x = (len(ordered) - 1) * p
    low, high = math.floor(x), math.ceil(x)
    return ordered[low] + (x - low) * (ordered[high] - ordered[low])


def ci(values):
    return [percentile(values, .025), percentile(values, .975)]


def floor7623(receipt):
    zeros = receipt["zero_bytes"]
    nonzeros = receipt["calldata_bytes"] - zeros
    return 21000 + 10 * (zeros + 4 * nonzeros)


def read_rows():
    with (REPS / "resultados" / "observacoes.csv").open() as f:
        return {(int(r["k"]), int(r["replica"])): r for r in csv.DictReader(f)}


def shake_blocks(salt, digest):
    words = hashlib.shake_256(salt + digest).digest(1024 * 2)
    accepted = 0
    for off in range(0, len(words), 2):
        accepted += int.from_bytes(words[off:off+2], "big") < 61445
        if accepted == 512:
            candidates = off // 2 + 1
            return candidates, math.ceil(candidates / 68)
    raise ValueError("Saída SHAKE insuficiente para estes dados.")


def measure_data():
    vectors = json_file(REPS / "vetores.json")
    csvrows = read_rows()
    assert len(csvrows) == 90 and vectors["n_por_raiz"] == 30
    metadata = json_file(REPS / "resultados" / "ambiente.json")
    assert hashlib.sha256((REPS / "vetores.json").read_bytes()).hexdigest() == metadata["sha256_vetores"]
    gas = {}
    floor_margins = []
    public_salts = set()
    for k in KS:
        data = json_file(REPS / "resultados" / f"recibos_k{k}.json")
        gas[k] = []
        vec = vectors["cenarios"][str(k)]
        digest = bytes.fromhex(vec["digest"])
        assert len(vec["pares"]) == len(data["replicas"]) == 30
        legacy = sum(r["gas_used"] for r in data["entregas_com_raiz_anterior"])
        for i, report in enumerate(data["replicas"], 1):
            row = csvrows[k, i]
            pub = report["publicacao"]
            deliveries = report["entregas"]
            assert pub["status"] == 1 and pub["calldata_bytes"] == 4804
            assert sorted(r["id"] for r in deliveries if r["status"] == 1) == list(range(1, k+1))
            proofs = sum(r["gas_used"] for r in deliveries)
            commit = pub["gas_used"]
            assert commit == int(row["gas_publicacao"]) and proofs == int(row["gas_entregas_recuperadas"])
            assert int(row["gas_preservacao"]) == legacy and int(row["gas_recuperacao"]) == legacy + proofs + commit
            assert int(row["delta_gas"]) == commit + proofs and int(row["entregas_adicionais"]) == k
            assert math.isclose((commit + proofs)/k, float(row["gas_por_entrega"]))
            block_counts = []
            for sig, member in zip(vec["pares"][i-1], ("a", "b"), strict=True):
                salt = bytes.fromhex(sig)[1:41]
                assert salt not in public_salts
                public_salts.add(salt)
                candidates, blocks = shake_blocks(salt, digest)
                assert candidates == int(row["candidatos_"+member]) and blocks == int(row["blocos_"+member])
                block_counts.append(blocks)
            gas[k].append((commit, proofs, sum(block_counts)))
            for receipt in [pub, *deliveries]:
                floor_margins.append(receipt["gas_used"] - floor7623(receipt))
    assert len(public_salts) == 180 and len(floor_margins)==480
    return gas, floor_margins


def describe(gas):
    rows = []
    boot_pubs = {}
    classes = {}
    for k in KS:
        runs = gas[k]
        rng = random.Random(SEED + k)
        pubs = [x[0] for x in runs]
        proof_cost = runs[0][1]
        assert all(x[1] == proof_cost for x in runs)
        med = statistics.median(pubs)
        boot = [statistics.median(rng.choices(pubs, k=len(runs))) for _ in range(BOOT)]
        boot_pubs[k] = boot
        lo, hi = ci(boot)
        cnt = Counter(x[2] for x in runs)
        rows.append(dict(k=k, n=len(runs), pub_min=min(pubs), pub_med=med, pub_max=max(pubs),
                         pub_ic_inf=lo, pub_ic_sup=hi, provas=proof_cost,
                         custo_min=(min(pubs)+proof_cost)/k, custo_med=(med+proof_cost)/k,
                         custo_max=(max(pubs)+proof_cost)/k,
                         custo_ic_inf=(lo+proof_cost)/k, custo_ic_sup=(hi+proof_cost)/k,
                         blocos16=cnt[16], blocos17=cnt[17], blocos18=cnt[18]))
        for pub, _, total in runs:
            classes.setdefault(total, []).append(pub)
    stats = {str(t): dict(n=len(vals), min=min(vals), med=statistics.median(vals), max=max(vals))
             for t, vals in sorted(classes.items())}
    return rows, stats, boot_pubs


def draw(runs):
    """Distribuições empíricas ao custo de publicação, por tamanho da raiz e quórum."""
    s = [r"\begingroup\setlength{\unitlength}{1mm}\small",r"\begin{picture}(147,58)"]
    xmin,xmax = 6.98e6,7.55e6
    def xat(g):
        return 19 + 116 * (g-xmin)/(xmax-xmin)
    for val in (7,7.1,7.2,7.3,7.4,7.5):
        x = xat(val*1e6)
        s.extend([rf"\put({x:.2f},8){{\color{{black!20}}\line(0,1){{43}}}}",
                  rf"\put({x:.2f},4){{\makebox(0,2){{\scriptsize {str(float(val)).replace('.',',')}}}}}"])
    s.append(r"\put(77,0){\makebox(0,2){\footnotesize Publicação de uma raiz (milhões de unidades de \textit{gas})}}")
    for h in (16, 17, 18):
        valores = [pub for grupo in runs.values() for pub, _, total in grupo if total == h]
        x = xat(statistics.median(valores))
        s.append(rf"\put({x:.2f},54){{\makebox(0,3){{\footnotesize $H={h}$}}}}")
    for k,y in zip(KS, [43,28,13],strict=True):
        s.append(rf"\put(15,{y}){{\makebox(0,0)[r]{{$k={k}$}}}}")
        s.append(rf"\put(19,{y}){{\color{{black!15}}\line(1,0){{116}}}}")
        # Empilhamento dos pontos próximos, mantendo a abscissa de cada recibo.
        prior = []
        for pub, _, _ in sorted(runs[k]):
            x=xat(pub)
            assert 19 <= x <= 135
            offsets = [0] + [sign * level * .78 for level in range(1, 11) for sign in (1,-1)]
            for offset in offsets:
                if all((x-px)**2+(offset-py)**2 > .755**2 for px,py in prior):
                    prior.append((x,offset))
                    s.append(rf"\put({x:.3f},{y+offset:.2f}){{\color{{azul}}\circle*{{0.73}}}}")
                    break
            else:
                raise ValueError("Pontos demais para a escala da figura.")
    s.extend([r"\end{picture}",r"\endgroup"])
    return "\n".join(s)+"\n"


def main():
    OUT.mkdir(exist_ok=True)
    runs, margins = measure_data()
    rows, classes, boots = describe(runs)
    a,b = rows[0],rows[-1]
    diff=[x-y for x,y in zip(boots[1], boots[4],strict=True)]
    above=sum(x[0]>y[0] for x in runs[1] for y in runs[4])
    ties=sum(x[0]==y[0] for x in runs[1] for y in runs[4])
    res=dict(n_boot=BOOT, semente_por_k=f"{SEED}+k", grupos=rows, por_blocos=classes,
             reducao_medianas_1_8=1-b["custo_med"]/a["custo_med"],
             pares_pub_1_maior_4=above,pares_pub_1_igual_4=ties,
             diferenca_mediana_pub_1_4=a["pub_med"]-rows[1]["pub_med"],ic_diferenca_pub_1_4=ci(diff),
             teste_piso_7623=dict(recibos=len(margins),acionados=sum(x<0 for x in margins),folga_minima=min(margins)))
    (OUT/"estatisticas.json").write_text(json.dumps(res,indent=2,ensure_ascii=False)+"\n")
    with (OUT/"medianas.csv").open("w",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(a))
        out.writeheader()
        out.writerows(rows)
    (OUT/"figura.tex").write_text(draw(runs))
    print(f"{sum(r['n'] for r in rows)} publicações e 390 entregas verificadas. Saída em {OUT}.")


if __name__ == "__main__":
    main()
