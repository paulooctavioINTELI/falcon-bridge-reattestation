"""Confere integridade e refaz os cálculos offline em Python 3.12."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

pasta = Path(__file__).resolve().parent
if not __debug__:
    raise SystemExit("Execute sem -O nem PYTHONOPTIMIZE.")
with (pasta / "manifesto.json").open(encoding="utf-8") as arquivo:
    inventario = json.load(arquivo)
for nome, digest in inventario.items():
    if hashlib.sha256((pasta / nome).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Divergência no arquivo {nome}")
print(f"Manifesto válido. {len(inventario)} arquivos conferidos.", flush=True)
for local, cmd in [
    ("experimento", ["reproduzir.py", "conferir"]),
    ("extensao", ["conferir.py"]),
]:
    subprocess.run([sys.executable, "-B", *cmd], cwd=pasta / local, check=True)
print("Conferência concluída. Ensaio original, simulações, limites e quóruns consistentes.")
