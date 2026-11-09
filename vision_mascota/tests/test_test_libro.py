"""Pruebas de scripts/test_libro.py: tabla() y --tabla --out con un CSV sintético (sin cámara)."""
import csv
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "test_libro.py"


def _cargar():
    spec = importlib.util.spec_from_file_location("test_libro_script", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TL = _cargar()

# (caso, altura, clase, book_conf, bw, bh, phone_conf, pw, ph)
FILAS = [
    ("libro_plano", 12, "book", 0.6, 100, 80, 0.0, 0, 0),
    ("libro_plano", 12, "book", 0.7, 120, 90, 0.0, 0, 0),
    ("libro_plano", 12, "book", 0.1, 110, 85, 0.0, 0, 0),       # 2/3 >= 0.25 -> "a veces"
    ("libro_plano", 20, "book", 0.8, 200, 150, 0.0, 0, 0),
    ("libro_plano", 20, "book", 0.9, 210, 160, 0.1, 30, 40),
    ("celular_mano", 12, "cell phone", 0.0, 0, 0, 0.3, 40, 70),
    ("celular_mano", 12, "cell phone", 0.0, 0, 0, 0.5, 50, 90),
    ("celular_mesa", 20, "cell phone", 0.0, 0, 0, 0.0, 0, 0),    # nunca se ve -> "no", caja "—"
    ("vacio", 12, "-", 0.0, 0, 0, 0.3, 20, 20),
    ("vacio", 12, "-", 0.0, 0, 0, 0.0, 0, 0),                    # falsos 50 %
    ("vacio", 20, "-", 0.0, 0, 0, 0.0, 0, 0),                    # falsos 0 %
]


def _csv(path: Path, filas=FILAS):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(TL.COLS)
        for i, (caso, alt, clase, bc, bw, bh, pc, pw, ph) in enumerate(filas):
            w.writerow([f"20261108_1200{i:02d}_000", caso, alt, clase, f"{bc:.3f}", bw, bh,
                        "completo" if bc else "", f"{pc:.3f}", pw, ph, "zona" if pc else "", ""])
    return path


def _parse(texto: str):
    lineas = [ln for ln in texto.splitlines() if ln.startswith("|")]
    celdas = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lineas]
    return celdas[0], celdas[1], celdas[2:]


def _check(texto: str):
    header, sep, rows = _parse(texto)
    assert len(header) == 8 and len(sep) == 8 and all(set(s) == {"-"} for s in sep)
    assert all(len(r) == 8 for r in rows)
    por_clave = {(r[0], r[1]): r for r in rows}
    assert len(rows) == 6 == len(por_clave)
    # orden: por altura y luego por caso
    assert [(r[1], r[0]) for r in rows] == sorted((r[1], r[0]) for r in rows)
    assert "umbral 0.25" in texto

    lp12 = por_clave[("libro_plano", "12 cm")]
    assert lp12[2] == "3" and lp12[3] == "a veces (67%)" and lp12[4] == "0.60"
    assert lp12[5] == "110×85" and lp12[6] == "0.70" and lp12[7] == "0.00"

    lp20 = por_clave[("libro_plano", "20 cm")]
    assert lp20[3] == "sí (100%)" and lp20[4] == "0.85" and lp20[5] == "205×155"
    assert lp20[7] == "0.10"

    cm12 = por_clave[("celular_mano", "12 cm")]
    assert cm12[3] == "sí (100%)" and cm12[4] == "0.40" and cm12[5] == "45×80"
    assert cm12[6] == "0.00" and cm12[7] == "0.50"

    cme = por_clave[("celular_mesa", "20 cm")]
    assert cme[3] == "no (0%)" and cme[4] == "0.00" and cme[5] == "—"

    v12 = por_clave[("vacio", "12 cm")]
    assert v12[3].startswith("falsos: 50%") and v12[5] == "—" and v12[4] == "0.15"
    v20 = por_clave[("vacio", "20 cm")]
    assert v20[3].startswith("falsos: 0%") and v20[2] == "1"


def test_tabla_markdown(tmp_path, capsys):
    TL.tabla(_csv(tmp_path / "v2.csv"), 0.25)
    _check(capsys.readouterr().out)


def test_tabla_csv_vacio(tmp_path, capsys):
    TL.tabla(_csv(tmp_path / "vacio.csv", []), 0.25)
    out = capsys.readouterr().out
    assert "CSV vacío" in out and "|" not in out


def test_tabla_umbral_cambia_decision(tmp_path, capsys):
    TL.tabla(_csv(tmp_path / "v2.csv"), 0.65)
    _, _, rows = _parse(capsys.readouterr().out)
    lp12 = next(r for r in rows if r[0] == "libro_plano" and r[1] == "12 cm")
    assert lp12[3] == "a veces (33%)"
    cm12 = next(r for r in rows if r[0] == "celular_mano")
    assert cm12[3] == "no (0%)"


def test_mejor_sin_detecciones():
    assert TL.mejor([], 73) == (0.0, 0, 0, "")


def test_cli_tabla_out(tmp_path):
    p = _csv(tmp_path / "v2.csv")
    r = subprocess.run([sys.executable, str(SCRIPT), "--tabla", "--out", str(p)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    _check(r.stdout)


@pytest.mark.parametrize("umbral", ["0.25"])
def test_cli_tabla_umbral(tmp_path, umbral):
    p = _csv(tmp_path / "v2.csv")
    r = subprocess.run([sys.executable, str(SCRIPT), "--tabla", "--out", str(p), "--umbral", umbral],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and f"umbral {umbral}" in r.stdout
