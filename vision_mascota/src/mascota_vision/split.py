"""Candado del split ajuste/prueba del experimento 02 (contexto 7.8).

Si se ajustan umbrales y se mide con los mismos datos, el resultado no vale. Por eso:
  * los scripts de ajuste llaman a `exigir_ajuste(rutas)`: falla si alguna sesión es de
    prueba o no está en el split;
  * las sesiones de prueba solo se abren con `abrir_prueba(rutas, quien)`: exige que el
    código esté en commit (umbrales congelados) y deja registro en `aperturas_prueba.log`.

Una sesión se reconoce por el nombre del archivo: `AAAAMMDD_Pnn_<sesion>[...].csv`. Los
derivados (p. ej. `..._frames_replay_stai.csv`) heredan el conjunto de su sesión.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPLIT_PATH = ROOT / "data" / "exp02" / "split.json"
LOG_NAME = "aperturas_prueba.log"
_NOMBRE = re.compile(r"^(\d{8}_(P\d{2})_[A-Za-z0-9]+)")

AJUSTE, PRUEBA, FUERA = "ajuste", "prueba", "fuera"


class CandadoError(RuntimeError):
    pass


def cargar(path: Path | None = None) -> dict:
    path = Path(path or SPLIT_PATH)
    if not path.exists():
        raise CandadoError(f"No existe {path}: sin split no se puede ajustar ni evaluar.")
    s = json.loads(path.read_text())
    aj, pr = set(s["ajuste"]), s["prueba"]
    part_aj = {_NOMBRE.match(x).group(2) for x in aj}
    choque = part_aj & set(pr["participantes"])
    if choque or aj & set(pr["sesiones"]):
        raise CandadoError(f"split.json inválido: {sorted(choque)} está en ajuste y en prueba.")
    return s


def conjunto(ruta, split: dict | None = None) -> str:
    """'ajuste', 'prueba' o 'fuera' para un archivo de sesión."""
    split = split or cargar()
    m = _NOMBRE.match(Path(ruta).name)
    if not m:
        return FUERA
    sesion, participante = m.group(1), m.group(2)
    # La persona manda: cualquier archivo de un participante de prueba es de prueba.
    if participante in split["prueba"]["participantes"] or sesion in split["prueba"]["sesiones"]:
        return PRUEBA
    return AJUSTE if sesion in split["ajuste"] else FUERA


def exigir_ajuste(rutas, split: dict | None = None) -> None:
    split = split or cargar()
    malas = [(Path(r).name, conjunto(r, split)) for r in rutas]
    malas = [(n, c) for n, c in malas if c != AJUSTE]
    if malas:
        raise CandadoError(
            "Candado del split: solo se ajusta con sesiones de 'ajuste'. No permitidas: "
            + ", ".join(f"{n} ({c})" for n, c in malas)
            + ". Las de prueba se abren con --abrir-prueba y el código en commit.")


def abrir_prueba(rutas, quien: str, git: dict, split: dict | None = None,
                 log_dir: Path | None = None) -> None:
    """Permite medir con sesiones de prueba. `git` = exp02.git_info(ROOT)."""
    split = split or cargar()
    otras = [Path(r).name for r in rutas if conjunto(r, split) != PRUEBA]
    if otras:
        raise CandadoError(f"--abrir-prueba solo acepta sesiones de prueba; sobran: {', '.join(otras)}")
    if not git.get("hash") or git.get("dirty"):
        raise CandadoError("Para medir con 'prueba' el código debe estar en commit (umbrales "
                           "congelados): hay cambios sin commit.")
    log = Path(log_dir or SPLIT_PATH.parent) / LOG_NAME
    with open(log, "a") as fh:
        for r in rutas:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{quien}\t{git['hash']}\t{Path(r).name}\n")


def sesiones_ajuste(split: dict | None = None, data_dir: Path | None = None) -> list[Path]:
    split = split or cargar()
    d = Path(data_dir or SPLIT_PATH.parent)
    return [d / f"{s}.csv" for s in split["ajuste"]]
