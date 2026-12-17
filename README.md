# Falcon bridge reattestation

## Final study (December 2026)

**[Read the final paper (PDF)](entrega-final/Artigo_Falcon_512.pdf)** · [LaTeX source](entrega-final/Artigo_Falcon_512.tex) · [Reproduction guide (Portuguese)](entrega-final/README.md) · [Additional experiments and raw data](entrega-final/extensao/)

The final submission evaluates gas predictability on 15 new Merkle roots, 300 publications and 1,300 recovered deliveries using two new signer pairs. The mean absolute percentage error per recovered message falls from **1.731%** before signing to **0.014%** with the SHAKE256 output-block count. For the same sample, using the RPC gas limit as a consumption forecast yields 0.465% error; sequential simulation agrees with the consumption recorded in all 1,600 receipts. The count is a budgeting model, not a safe execution gas limit. Additional experiments assess quorums of three, four and five signatures; all ten five-signature publications exceeded the Fusaka per-transaction cap when applied to the Cancun measurements.

Reproduce the original and final results offline with Python 3.12 (standard library only):

```sh
cd entrega-final
python3.12 conferir_tudo.py
```

This checks the recorded artifacts and recomputes the tables; it does not execute EVM bytecode. See the [final guide](entrega-final/README.md) for local replay instructions. The original experiment is preserved below and as an immutable snapshot in `entrega-final/experimento/`.

## Original experiment (baseline)

**How much gas does a bridge need to recover messages that are still awaiting authorization when it retires ECDSA?**

[Reproduction guide in Portuguese](docs/reproduction.pt-BR.md) · [Bridge contract](experiments/pilot/contratos/Destino.sol) · [Prediction errors](evaluation/model/saidas/resumo.json) · [Gas by verifier](evaluation/sensitivity/resumo.csv)

This research artifact accompanies *Custo e previsibilidade da reatestação com Falcon-512 em pontes entre blockchains*, by Paulo Octavio de Paula at Inteli. It models a planned transition in which previously accepted Merkle roots remain trustworthy. A two-of-three committee signs a new root for messages without an accepted commitment.

The pilot exposed a discrepancy. Registering a one-message root cost **468,743 more gas** than registering a four-message root with the same calldata length. Both signatures for the first root required a ninth SHAKE256 output block. Repeating the experiment with 30 signature pairs per root put every batch size in all three cost bands.

## Reproduce the tables offline

Use Python 3.12 from the repository root. This check requires only the standard library. No wallet, RPC endpoint, compiler or package installation is needed.

```sh
python3.12 reproduzir.py conferir
```

The command verifies [SHA256.json](SHA256.json), checks the recorded receipts and recomputes the statistics, model validation, figure and sensitivity tables in a temporary directory. It exits with a nonzero status on a mismatch. The success message is `Ensaios, modelo e cenários de sensibilidade conferidos.`

To keep a copy of the outputs, choose a new directory.

```sh
python3.12 reproduzir.py conferir --saida verified
```

## What the results mean

Eight messages are pending at the cutoff. The number without an accepted root is `k`. The preservation policy completes the other `8 − k` messages. Recovery adds one publication and one inclusion proof per recovered message when `k > 0`. The incremental cost is the gas difference between these policies divided by the additional deliveries. At `k = 0` the policies coincide and that ratio is undefined.

Each of the three roots covers 1, 4 or 8 messages. The same two signers produced 30 pairs per root. The main experiment records 90 root publications and 390 recovered deliveries. Each validation fold holds out all 30 pairs for one root. Both predictors account for proof depth. The second also uses `H`, the sum of SHAKE256 output blocks read across the two signatures, computable from the salts and signed digest before submission.

| Mean absolute percentage error per recovered message | Before signing | With H |
| --- | ---: | ---: |
| ZKNOX_falcon, Solidity | 1.634% | 0.016% |
| falcon8, Solidity | 1.511% | 0.063% |
| EIP-8052 simulation with EIP-7623 floor | 0.0217% | 0.0225% |

The two Solidity implementations charge for the extra computation, while the simulated native verifier charges a fixed tariff. A more accurate prediction does not reduce the gas consumed. These estimates concern one root per size and fixed signers. They have not been benchmarked against `eth_estimateGas`.

## Evidence map

| Paper | Inputs and outputs |
| --- | --- |
| Table 1 · pilot | [Policy receipts](experiments/pilot/resultados/recibos.json) and [isolated verification costs](experiments/pilot/diagnostico/verificacoes.json) |
| Table 2 · bootstrap intervals | [Public Falcon vectors](experiments/replicas/vetores.json), [observations](experiments/replicas/resultados/observacoes.csv) and [medians](experiments/analysis/saidas/medianas.csv) |
| Figure 2 and Table 3 · cost bands | [Figure source](experiments/analysis/saidas/figura.tex) and [grouped statistics](experiments/analysis/saidas/estatisticas.json) |
| Table 4 · prediction errors | [Model](evaluation/model/validar_modelo.py), [held-out predictions](evaluation/model/saidas/validacao.csv) and [metrics](evaluation/model/saidas/resumo.json) |
| Table 5 · sensitivity | [Comparative results](evaluation/sensitivity/resumo.csv), [ML-DSA-44](evaluation/mldsa/) and [native pricing assumptions](evaluation/sensitivity/README.md) |
| Controls and scale | [ECDSA control](experiments/ecdsa/) and [CCIP traffic sample](evaluation/traffic/) |

The CCIP logs provide a scale reference for normal traffic. The bridge experiment uses synthetic identifiers. All contract measurements use a local Cancun EVM. EIP-8052 is simulated, and the two calldata floors are applied separately to individual receipts. The EIP-7976 scenario isolates the floor change and does not model an entire network upgrade.

## Replay the contracts locally

```sh
python3.12 reproduzir.py evm --saida replay
```

The runner checks for pinned Python packages and can install them in a temporary virtual environment. To prepare an environment manually, use `python3.12 -m pip install -r requirements.txt` inside an active virtual environment. Full replay uses Solidity 0.8.25 and 0.8.30. On Linux x86-64 the runner can download and verify the compiler binaries. To supply local binaries, set `SOLC` and `SOLC30` to their respective paths. Initial setup may require internet access.

Run without Python optimization flags. Choose an output folder that does not already exist. Replaying the frozen public vectors keeps the signatures fixed. Freshly generated keys and signatures constitute a new sample and can change the costs. Local timestamps and block hashes may differ between runs.

## Provenance and scope

- [ETHFALCON source inventory](experiments/pilot/vendor/ethfalcon/sources.json) and [license](experiments/pilot/vendor/ethfalcon/LICENSE.txt)
- [falcon8 revision and hashes](evaluation/sensitivity/proveniencia.json) and [license](evaluation/sensitivity/vendor/falcon8/LICENSE.txt)
- [Fireblocks ML-DSA revision and hashes](evaluation/mldsa/proveniencia.json) and [license](evaluation/mldsa/vendor/fireblocks/LICENSE)

These contracts are research prototypes for a local EVM. The experiment ends when the destination records a delivery. It does not transfer assets, validate a live source chain or establish the security of a deployed bridge.

The scripts and detailed experiment notes retain their original Portuguese terminology. Repository paths are organized by experiment. The public vectors, raw receipts and contract sources retain the bytes distributed with the study. See [CITATION.cff](CITATION.cff) for attribution. Codex assisted with implementation, analysis and editing.
