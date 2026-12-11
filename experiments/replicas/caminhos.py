"""Localização do ensaio-base distribuído com este suplemento."""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASES = [HERE.parent / "experimento", HERE.parents[1] / "experiments" / "pilot"]
if "BASE_EXPERIMENTO" in os.environ:
    BASES.insert(0, Path(os.environ["BASE_EXPERIMENTO"]))
BASE = next((p for p in BASES if (p / "medir.py").exists()), None)
if BASE is None:
    raise FileNotFoundError("Informe BASE_EXPERIMENTO para localizar o diretório com medir.py.")
