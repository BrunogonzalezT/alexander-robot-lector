"""Pruebas de punta a punta de scripts/replay_frames.py con cuadros sintéticos 640x480 (sin cámara).

Usa el backend de pose tflite y el detector onnx reales (modelos en models/).
"""
import csv
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "replay_frames.py"
sys.path.insert(0, str(ROOT / "src"))
from mascota_vision.exp02 import COLUMNS, HEAD_FEATURES  # noqa: E402

MODELOS = [ROOT / "models" / "yolov8n_256_quant_pt_uf_pose_coco-st.tflite",
           ROOT / "models" / "yolo26_320_qdq_int8_od_coco_80.onnx"]
pytestmark = pytest.mark.skipif(not all(m.exists() for m in MODELOS), reason="faltan modelos en models/")

COPIAR = ["t", "ts", "paso", "paso_nombre", "t_paso", "etiqueta_guion", "etiqueta", "corregida"]


def _cargar():
    spec = importlib.util.spec_from_file_location("replay_frames_script", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RF = _cargar()


def _cuadros(d: Path, n=5):
    d.mkdir()
    rng = np.random.default_rng(1)
    for i in range(n):
        img = np.full((480, 640, 3), 40 + 30 * i, np.uint8)
        cv2.rectangle(img, (100 + 10 * i, 300), (400, 460), (240, 240, 240), -1)
        img = np.clip(img.astype(int) + rng.integers(-10, 10, img.shape), 0, 255).astype(np.uint8)
        cv2.imwrite(str(d / f"{i:06d}.jpg"), img)
    (d / "LEEME.txt").write_text("se debe ignorar")
    return d


# Etiquetas del CSV "original" (como lo escribiría record_exp02): frame 2 corregido, frame 4 falta
ORIG = {
    0: dict(t="0.000", ts="1731000000.000", paso=1, paso_nombre="calibracion", t_paso="0.0",
            etiqueta_guion="l", etiqueta="l", corregida=0),
    1: dict(t="0.500", ts="1731000000.500", paso=1, paso_nombre="calibracion", t_paso="0.5",
            etiqueta_guion="l", etiqueta="l", corregida=0),
    2: dict(t="1.000", ts="1731000001.000", paso=3, paso_nombre="celular", t_paso="12.5",
            etiqueta_guion="l", etiqueta="c", corregida=1),
    3: dict(t="1.500", ts="1731000001.500", paso=3, paso_nombre="celular", t_paso="13.0",
            etiqueta_guion="c", etiqueta="x", corregida=1),
}


def _orig_csv(path: Path):
    rng = np.random.default_rng(2)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, restval="")
        w.writeheader()
        for i, r in ORIG.items():
            row = dict(r, frame=i, present=1, n_persons=1, det_score="0.9000",
                       book_conf="0.500", phone_conf="0.100", pose_ms="20.0", det_ms="30.0")
            for k in HEAD_FEATURES:
                row[k] = f"{rng.normal():.4f}"
            w.writerow(row)
    return path


@pytest.fixture(scope="module")
def corrida(tmp_path_factory):
    base = tmp_path_factory.mktemp("replay")
    src = _cuadros(base / "sesion_frames")
    orig = _orig_csv(base / "orig.csv")
    out = base / "out.csv"
    r = subprocess.run([sys.executable, str(SCRIPT), "--src", str(src), "--csv", str(orig), "--out", str(out),
                        "--backend", "tflite", "--det-backend", "onnx"],
                       capture_output=True, text=True, timeout=300)
    return r, src, orig, out


def _leer(path):
    with open(path) as f:
        rd = csv.reader(f)
        header = next(rd)
        return header, [dict(zip(header, row)) for row in rd]


def test_replay_termina_bien(corrida):
    r, _, _, out = corrida
    assert r.returncode == 0, r.stderr[-2000:]
    assert out.exists()
    assert "5 filas escritas" in r.stdout


def test_replay_columnas_iguales(corrida):
    _, _, _, out = corrida
    header, rows = _leer(corrida[3])
    assert header == COLUMNS
    assert len(rows) == 5
    assert [int(r["frame"]) for r in rows] == [0, 1, 2, 3, 4]
    with open(out) as f:
        assert all(len(row) == len(COLUMNS) for row in csv.reader(f))


def test_replay_copia_etiquetas(corrida):
    _, rows = _leer(corrida[3])
    for r in rows[:4]:
        o = ORIG[int(r["frame"])]
        for k in COPIAR:
            assert r[k] == str(o[k]), (r["frame"], k, r[k], o[k])


def test_replay_cuadro_sin_original(corrida):
    _, rows = _leer(corrida[3])
    r = rows[4]
    assert r["t"] == "2.000"                         # idx / 2 fps
    assert r["etiqueta"] == "" and r["paso"] == "" and r["t_paso"] == "" and r["corregida"] == "0"


def test_replay_valores_numericos(corrida):
    _, rows = _leer(corrida[3])
    for r in rows:
        assert r["present"] in ("0", "1")
        assert float(r["pose_ms"]) > 0 and float(r["det_ms"]) > 0
        assert not any(v.lower() == "nan" for v in r.values())
        for p in ("book", "phone"):
            for c in ("x1", "y1", "x2", "y2"):
                if r[f"{p}_{c}"]:
                    assert 0.0 <= float(r[f"{p}_{c}"]) <= 1.0


def _difs(texto):
    """Filas de la tabla de rasgos: {rasgo: (n, dif_media, dif_p95)}."""
    out = {}
    for ln in texto.splitlines():
        m = re.match(r"^\| (\w+) \| (\d+) \| (.+?) \| (.+?) \| (.+?) \| (.+?) \| (.+?) \|$", ln)
        if m and m.group(1) in HEAD_FEATURES:
            out[m.group(1)] = (int(m.group(2)), m.group(5), m.group(6))
    return out


def test_comparar_contra_si_mismo_cli(corrida):
    _, _, orig, _ = corrida
    r = subprocess.run([sys.executable, str(SCRIPT), "--comparar", str(orig), str(orig)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "comunes=4" in r.stdout
    assert "Presencia igual en 100.0%" in r.stdout
    d = _difs(r.stdout)
    assert set(d) == set(HEAD_FEATURES)
    for k, (n, media, p95) in d.items():
        assert n == 4 and media == "0.000" and p95 == "0.000", k
    assert "misma decisión (≥ 0.25) en 100.0%" in r.stdout


def test_comparar_replay_contra_si_mismo(corrida, capsys):
    out = corrida[3]
    RF.comparar(out, out)
    txt = capsys.readouterr().out
    assert "comunes=5" in txt and "Presencia igual en 100.0%" in txt
    for k, (n, media, p95) in _difs(txt).items():
        assert n < 3 or (media == "0.000" and p95 == "0.000"), k


def test_comparar_sin_cuadros_comunes(tmp_path, capsys):
    a = _orig_csv(tmp_path / "a.csv")
    b = tmp_path / "b.csv"
    with open(b, "w", newline="") as f:
        csv.writer(f).writerow(COLUMNS)
    RF.comparar(a, b)
    assert "comunes=0" in capsys.readouterr().out


def test_replay_sin_src_error():
    r = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "falta --src" in r.stderr
