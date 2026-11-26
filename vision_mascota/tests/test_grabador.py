"""Grabación de exp02 desde mascota_vivo: filas, marcas, cierre y relectura idéntica."""
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mascota_vision.detector import COCO_BOOK, COCO_PHONE, Detection  # noqa: E402
from mascota_vision.exp02 import COLUMNS, GUION, hits_from_row  # noqa: E402
from mascota_vision.grabador import EXTRA, GrabadorExp02, Marcas, pasos_exp02  # noqa: E402
from mascota_vision.window import hits_from_dets  # noqa: E402

FEATS = dict(present=1, n_persons=1, det_score=0.9, head_pitch_deg=10.0, nose_drop=0.2, head_height=0.7,
             nose_ear_dx=0.5, eye_balance=0.1, n_face_pts=4, nose_conf=0.9, motion_head=0.05)
SHAPE = (480, 640, 3)


def det(cls, score, box, vista="completo"):
    return Detection(box=np.array(box, float), score=score, cls=cls, vista=vista)


def nuevo(tmp_path, marcas=None, sesion="robot2fps"):
    pasos, et = pasos_exp02()
    return GrabadorExp02(tmp_path, ROOT, {"modo": "guion", "fps_objetivo": 2.0}, "P01", sesion, pasos, et, marcas)


def fila(g, t, dets=(), ph=False, bk=False, pausa=False):
    return g.fila(1000.0 + t, 1000.0, SHAPE, FEATS, None, list(dets), ph, bk, 30.0, 300.0, 0.4, None, pausa)


def test_guion_es_el_de_exp02():
    pasos, et = pasos_exp02()
    assert [(p.corto, p.segundos) for p in pasos] == [(p.nombre, p.dur_s) for p in GUION]
    assert et == [p.etiqueta for p in GUION] and sum(p.segundos for p in pasos) == 700


def test_filas_pasos_y_cierre(tmp_path):
    g = nuevo(tmp_path)
    for k in range(0, 1400):
        assert fila(g, k * 0.5)
    assert not fila(g, 700.2)                      # ya terminó el guion
    g.cerrar("guion")
    rows = list(csv.DictReader(open(g.csv_path)))
    assert len(rows) == 1400 and list(rows[0]) == COLUMNS + EXTRA
    assert {r["paso_nombre"] for r in rows} == {p.nombre for p in GUION}
    r = rows[int(275 / 0.5)]
    assert (r["paso"], r["paso_nombre"], r["etiqueta"], r["t_paso"]) == ("3", "celular", "c", "5.0")
    m = json.loads(g.json_path.read_text())
    assert m["filas"] == 1400 and m["fps_real"] == 2.0 and not m["interrumpida"] and "grabador.py" in m["codigo_md5"]


def test_hits_identicos_a_los_de_en_vivo(tmp_path):
    casos = [[det(COCO_PHONE, .9, (0, 0, 400, 400)), det(COCO_PHONE, .3, (0, 0, 100, 100))],   # la mejor no cuenta, la otra sí
             [det(COCO_BOOK, .12, (0, 0, 50, 50))], [det(COCO_BOOK, .06, (0, 0, 50, 50))],
             [det(COCO_PHONE, .5, (0, 0, 30, 30), "zona")], []]
    g = nuevo(tmp_path)
    for k, ds in enumerate(casos):
        ph, bk = hits_from_dets(ds, SHAPE)
        fila(g, k * 0.5, ds, ph, bk)
    g.cerrar("ctrl_c")
    for r, ds in zip(csv.DictReader(open(g.csv_path)), casos):
        assert hits_from_row(r) == hits_from_dets(ds, SHAPE) == (r["ph_hit"] == "1", r["bk_hit"] == "1")


def test_pausa_es_x_y_marca_con_hora(tmp_path):
    m = Marcas(io.StringIO("\nya volvio\n"), reloj=lambda: 1274.2)
    m.run()
    g = nuevo(tmp_path, m)
    fila(g, 274.5)
    fila(g, 275.0, pausa=True)
    g.cerrar("ctrl_c")
    rows = list(csv.DictReader(open(g.csv_path)))
    assert [r["marca"] for r in rows] == ["1", "0"] and [r["etiqueta"] for r in rows] == ["c", "x"]
    meta = json.loads(g.json_path.read_text())
    assert meta["marcas"][0] == {"t": 274.2, "paso": 3, "t_paso": 4.2, "texto": ""}
    assert meta["marcas"][1]["texto"] == "ya volvio" and meta["interrumpida"]


def test_no_pisa_una_sesion_y_rechaza_nombres(tmp_path):
    a, b = nuevo(tmp_path), nuevo(tmp_path)
    assert a.csv_path != b.csv_path
    with pytest.raises(ValueError):
        nuevo(tmp_path, sesion="con-guion")


# ---------------------------------------------------------------- --calib contra el guion elegido
def _parse(monkeypatch, *args):
    import importlib.util
    spec = importlib.util.spec_from_file_location("mascota_vivo_t", ROOT / "scripts" / "mascota_vivo.py")
    mv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mv)
    monkeypatch.setattr(sys, "argv", ["mascota_vivo.py", *args])
    return mv.parse_args()


EXP02 = ("--guion", "exp02", "--participante", "P01", "--altura-persona", "150", "--cam-altura", "15",
         "--cam-dist", "50")


def test_calib_se_compara_con_el_paso_de_exp02(monkeypatch):
    # el paso de calibración de exp02 dura 90 s (el del guion vivo, 100 s): 95 debe fallar
    with pytest.raises(SystemExit):
        _parse(monkeypatch, *EXP02, "--calib", "95")
    assert _parse(monkeypatch, *EXP02, "--calib", "90").pasos[0].segundos == 90
    with pytest.raises(SystemExit):                      # escalado a 3 min: calibración ~23 s
        _parse(monkeypatch, *EXP02, "--prueba-min", "3", "--calib", "30")
    assert _parse(monkeypatch, *EXP02, "--prueba-min", "3", "--calib", "20").calib == 20


def test_calib_guion_vivo_sigue_igual(monkeypatch):
    assert _parse(monkeypatch, "--guion", "--calib", "100").pasos[0].segundos == 100
    with pytest.raises(SystemExit):
        _parse(monkeypatch, "--guion", "--calib", "101")


def test_sesion_repetida_no_queda_fuera_del_split(tmp_path):
    from mascota_vision import split as S
    from mascota_vision.grabador import nombre_base
    b1 = nombre_base(tmp_path, "P05", "robot2fps")
    b1.with_suffix(".csv").write_text("x")
    b2 = nombre_base(tmp_path, "P05", "robot2fps")
    assert b2.name == b1.name + "b"
    s = {"ajuste": [b2.name], "prueba": {"participantes": ["P06"], "sesiones": []}}
    assert S.conjunto(S.SPLIT_PATH.parent / f"{b2.name}.csv", s) == S.AJUSTE
