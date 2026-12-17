"""Compile os contratos experimentais e as fontes oficiais do verificador via JSON padrão."""
import json
import os
from pathlib import Path
import subprocess

BASE = Path(__file__).resolve().parent
VENDOR = BASE / "vendor" / "ethfalcon"
SOLC = os.environ.get("SOLC", "solc")


def compile_contracts():
    version = subprocess.check_output([SOLC, "--version"], text=True)
    if "0.8.25+commit.b61c2a91" not in version:
        raise ValueError(f"solc 0.8.25 exigido; versão encontrada: {version}")
    sources = {p.relative_to(VENDOR).as_posix(): {"content": p.read_text()} for p in sorted(VENDOR.rglob("*.sol"))}
    sources["experimento/Destino.sol"] = {"content": (BASE / "contratos/Destino.sol").read_text()}
    settings = {
        "optimizer": {"enabled": True, "runs": 10000}, "viaIR": False, "evmVersion": "cancun",
        "remappings": ["sstore2/=lib/sstore2/contracts/", "InterfaceVerifier/=lib/InterfaceVerifier/src/"],
        "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object", "evm.deployedBytecode.object"]}},
    }
    compiler_input = {"language": "Solidity", "sources": sources, "settings": settings}
    completed = subprocess.run([SOLC, "--standard-json"], input=json.dumps(compiler_input), capture_output=True, text=True, check=True)
    output = json.loads(completed.stdout)
    errors = [item["formattedMessage"] for item in output.get("errors", []) if item["severity"] == "error"]
    if errors:
        raise ValueError("\n".join(errors))
    contracts = output["contracts"]
    return contracts["src/ZKNOX_falcon.sol"]["ZKNOX_falcon"], contracts["experimento/Destino.sol"]["Destino"]


if __name__ == "__main__":
    for artifact in compile_contracts():
        print(len(artifact["evm"]["deployedBytecode"]["object"]) // 2, "runtime bytes")
