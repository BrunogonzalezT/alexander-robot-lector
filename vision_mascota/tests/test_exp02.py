"""Pruebas de exp02.py: Etiquetador, Procesador.fila, GUION y git_info (sin cámara, datos sintéticos)."""
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mascota_vision.detector import COCO_BOOK, COCO_PHONE, Detection  # noqa: E402
from mascota_vision.exp02 import (COLUMNS, ETIQUETAS, GUION, HEAD_FEATURES, KP_COLS,  # noqa: E402
                                  Etiquetador, Paso, Procesador, git_info)
from mascota_vision.pose.base import PersonPose  # noqa: E402

CONTEXTO = ROOT.parent / "contexto_2" / "contexto_robot_mascota.md"


# ---------------------------------------------------------------- Etiquetador
def _et(guion):
    et = Etiquetador(guion)
    et.avanzar(0.0)
    return et


CORTO = [Paso(10, "l", "a", "A"), Paso(5, "c", "b", "B"), Paso(5, "l", "c", "C")]


def test_guion_completo_etiqueta_por_paso():
    et = _et(GUION)
    t0 = 0.0
    for i, p in enumerate(GUION):
        et.avanzar(t0 + p.dur_s / 2)
        idx, paso, tp = et.paso()
        assert (idx, paso) == (i, p)
        assert tp == pytest.approx(p.dur_s / 2)
        assert et.etiqueta() == (p.etiqueta, p.etiqueta, False)
        assert not et.terminado
        t0 += p.dur_s
    et.avanzar(t0 + 0.01)
    assert et.terminado
    assert et.paso()[0] == len(GUION)
    assert et.etiqueta() == ("x", "x", False)


def test_guion_corto_limites_de_paso():
    et = _et(CORTO)
    et.avanzar(9.99)
    assert et.paso()[0] == 0
    et.avanzar(10.0)                      # el límite pertenece al paso siguiente
    assert et.paso()[0] == 1 and et.etiqueta_guion() == "c"
    et.avanzar(19.99)
    assert et.paso()[0] == 2 and not et.terminado
    et.avanzar(20.0)
    assert et.terminado


def test_correccion_dura_hasta_el_siguiente_paso():
    et = _et(CORTO)
    et.avanzar(2.0)
    et.tecla("m")
    assert et.etiqueta() == ("l", "m", True)
    et.avanzar(9.9)
    assert et.etiqueta() == ("l", "m", True)
    et.avanzar(10.1)                      # empieza el paso 'c'
    assert et.etiqueta() == ("c", "c", False)
    assert et.override is None
    et.avanzar(11.0)
    et.tecla("l")
    assert et.etiqueta() == ("c", "l", True)
    et.avanzar(15.5)
    assert et.etiqueta() == ("l", "l", False)


def test_correccion_expira_aunque_no_se_consulte_en_el_paso():
    et = _et(CORTO)
    et.avanzar(1.0)
    et.tecla("a")
    et.avanzar(12.0)                      # salta al paso 2 sin llamar etiqueta()
    assert et.etiqueta() == ("c", "c", False)


def test_tecla_g_regresa_al_guion():
    et = _et(CORTO)
    et.avanzar(3.0)
    et.tecla("s")
    assert et.etiqueta()[1] == "s"
    et.tecla("g")
    assert et.etiqueta() == ("l", "l", False)


def test_correccion_igual_al_guion_no_cuenta_como_corregida():
    et = _et(CORTO)
    et.avanzar(3.0)
    et.tecla("l")
    assert et.etiqueta() == ("l", "l", False)


def test_tecla_desconocida_se_ignora():
    et = _et(CORTO)
    et.avanzar(3.0)
    et.tecla("z")
    assert et.etiqueta() == ("l", "l", False)


def test_pausa_detiene_reloj_y_todo_es_x():
    et = _et(CORTO)
    et.avanzar(3.0)
    et.tecla(" ")
    assert et.pausado
    for t in (4.0, 50.0, 500.0):
        et.avanzar(t)
        assert et.t_activo == pytest.approx(3.0)
        assert et.paso()[0] == 0
        assert et.etiqueta()[1] == "x"
    et.tecla(" ")
    et.avanzar(501.0)
    assert et.t_activo == pytest.approx(4.0)
    assert et.etiqueta() == ("l", "l", False)


def test_pausa_con_correccion_activa_sale_x():
    et = _et(CORTO)
    et.avanzar(3.0)
    et.tecla("c")
    et.tecla(" ")
    et.avanzar(8.0)
    assert et.etiqueta()[1] == "x"
    et.tecla(" ")
    et.avanzar(9.0)
    assert et.etiqueta() == ("l", "c", True)   # la corrección sigue en el mismo paso


def test_pausa_no_impide_terminar_al_reanudar():
    et = _et(CORTO)
    et.tecla(" ")
    et.avanzar(1000.0)
    assert not et.terminado
    et.tecla(" ")
    et.avanzar(1020.0)
    assert et.terminado


def test_modo_libre_todo_l_y_correcciones_persisten():
    et = _et(None)
    for t in (0.5, 100.0, 5000.0):
        et.avanzar(t)
        assert et.etiqueta() == ("l", "l", False)
        assert not et.terminado
    et.tecla("c")
    for t in (5001.0, 9000.0, 50000.0):
        et.avanzar(t)
        assert et.etiqueta() == ("l", "c", True)
    et.tecla("m")
    assert et.etiqueta() == ("l", "m", True)
    et.tecla("l")                         # `l` regresa
    assert et.etiqueta() == ("l", "l", False)
    et.tecla("a")
    et.tecla("g")                         # `g` regresa
    assert et.etiqueta() == ("l", "l", False)
    assert et.paso()[1] is None
    et.tecla(" ")
    assert et.etiqueta()[1] == "x"


# ---------------------------------------------------------------- Procesador.fila
W, H = 640, 480


def _persona(dx=0.0):
    kp = np.zeros((17, 3), np.float32)
    pts = {0: (330, 110), 1: (320, 100), 2: (340, 100), 3: (300, 105), 4: (360, 105),
           5: (260, 200), 6: (400, 200), 9: (300, 330), 10: (380, 330)}
    for i, (x, y) in pts.items():
        kp[i] = (x + dx, y, 0.9)
    return PersonPose(np.array([240 + dx, 60, 420 + dx, 470], np.float32), 0.87, kp)


class FakePose:
    def __init__(self, people):
        self.people = people

    def infer(self, frame):
        return list(self.people)


class FakeDet:
    def __init__(self, dets):
        self.dets = dets

    def detect(self, img, vista="completo", offset=(0, 0)):
        if vista != "completo":
            return []
        return [Detection(np.array(d.box, float), d.score, d.cls, vista) for d in self.dets]


def _fila(proc, frame=None, t_paso=3.25):
    frame = np.zeros((H, W, 3), np.uint8) if frame is None else frame
    r = proc(frame)
    row = Procesador.fila(r, 1.5, 1731000000.25, 7, 2, "lectura_1", t_paso, "l", "c", True)
    return r, row, dict(zip(COLUMNS, row))


def test_columns_unicas():
    assert len(COLUMNS) == len(set(COLUMNS))
    assert len(KP_COLS) == 17 * 3


def test_fila_sin_persona_sin_detector():
    _, row, d = _fila(Procesador(FakePose([]), None))
    assert len(row) == len(COLUMNS)
    assert str(d["present"]) == "0" and str(d["n_persons"]) == "0"
    assert d["det_score"] == ""
    for k in HEAD_FEATURES:
        assert d[k] == "", k
    assert d["book_conf"] == "0.000" and d["phone_conf"] == "0.000"
    for c in ("x1", "y1", "x2", "y2", "vista"):
        assert d[f"book_{c}"] == "" and d[f"phone_{c}"] == ""
    assert d["det_ms"] == "0.0"
    assert all(d[k] == "" for k in KP_COLS)


def test_fila_sin_persona_con_detector_sin_detecciones():
    _, row, d = _fila(Procesador(FakePose([]), FakeDet([])))
    assert len(row) == len(COLUMNS)
    assert d["book_conf"] == "0.000" and d["phone_vista"] == ""


def test_fila_con_persona_y_cajas_normalizadas():
    dets = [Detection(np.array([-20, 100, 700, 520]), 0.71, COCO_BOOK),       # se sale del cuadro
            Detection(np.array([100, 50, 200, 150]), 0.6, COCO_PHONE),
            Detection(np.array([0, 0, 10, 10]), 0.3, COCO_PHONE)]             # menor: no se usa
    _, row, d = _fila(Procesador(FakePose([_persona()]), FakeDet(dets)))
    assert len(row) == len(COLUMNS)
    assert d["frame"] == 7 and d["paso"] == 2 and d["paso_nombre"] == "lectura_1"
    assert d["t"] == "1.500" and d["ts"] == "1731000000.250"
    assert d["t_paso"] == f"{3.25:.1f}"
    assert (d["etiqueta_guion"], d["etiqueta"], d["corregida"]) == ("l", "c", 1)
    for p in ("book", "phone"):
        for c in ("x1", "y1", "x2", "y2"):
            v = float(d[f"{p}_{c}"])
            assert 0.0 <= v <= 1.0, (p, c, v)
    assert float(d["book_x1"]) == 0.0 and float(d["book_x2"]) == 1.0 and float(d["book_y2"]) == 1.0
    assert float(d["book_y1"]) == pytest.approx(100 / H, abs=1e-4)
    assert d["book_conf"] == "0.710" and d["phone_conf"] == "0.600"
    assert float(d["phone_x1"]) == pytest.approx(100 / W, abs=1e-4)
    assert d["book_vista"] == "completo"
    assert float(d["nariz_x"]) == pytest.approx(330 / W, abs=1e-4)
    assert float(d["nariz_y"]) == pytest.approx(110 / H, abs=1e-4)
    for k in KP_COLS:
        assert d[k] != ""
        if not k.endswith("_c"):
            assert 0.0 <= float(d[k]) <= 1.0


def test_fila_nan_como_cadena_vacia():
    _, row, d = _fila(Procesador(FakePose([_persona()]), None), t_paso=None)
    assert d["head_pitch_deg"] == ""      # de frente: NaN
    assert d["motion_head"] == ""         # primer cuadro: NaN
    assert d["t_paso"] == ""
    assert not any(str(v).lower() == "nan" for v in row)


def test_fila_segundo_cuadro_calcula_motion_head():
    proc = Procesador(FakePose([_persona()]), None)
    _fila(proc)
    proc.pose.people = [_persona(dx=8.0)]
    _, _, d = _fila(proc)
    assert float(d["motion_head"]) > 0


def test_fila_rasgos_con_4_decimales():
    _, _, d = _fila(Procesador(FakePose([_persona()]), None))
    num = re.compile(r"^-?\d+(\.\d{1,4})?$")
    for k in HEAD_FEATURES:
        v = str(d[k])
        assert v == "" or num.match(v), f"{k} = {v!r}"


# ---------------------------------------------------------------- GUION
def test_guion_dura_unos_11_min():
    total = sum(p.dur_s for p in GUION)
    assert 10.5 * 60 <= total <= 12 * 60, total
    assert GUION[0].nombre == "calibracion" and GUION[0].etiqueta == "l"
    assert all(p.etiqueta in ETIQUETAS for p in GUION)
    assert len({p.nombre for p in GUION}) == len(GUION)


def _guion_contexto():
    txt = CONTEXTO.read_text(encoding="utf-8")
    sec = txt.split("### 7.7", 1)[1].split("\n### ", 1)[0]
    pasos = []
    for m in re.finditer(r"^\s*\d+\.\s+(\d+)\s*(s|min)\s+(.+?)[;.]?\s*$", sec, re.M):
        dur = int(m.group(1)) * (60 if m.group(2) == "min" else 1)
        d = m.group(3).lower()
        et = ("c" if "celular" in d else "m" if "mirando" in d else "a" if "ausente" in d
              else "s" if "sin libro" in d else "l" if "leyendo" in d else "?")
        pasos.append((dur, et, d))
    return pasos


@pytest.mark.skipif(not CONTEXTO.exists(), reason="no está contexto_2/contexto_robot_mascota.md")
def test_guion_coincide_con_contexto_7_7():
    ctx = _guion_contexto()
    assert len(ctx) == 10
    assert [(p.dur_s, p.etiqueta) for p in GUION] == [(d, e) for d, e, _ in ctx]
    assert "sostenido" in ctx[5][2] and "manos" in GUION[5].instruccion


# ---------------------------------------------------------------- git_info
def test_git_info_regresa_hash():
    g = git_info(ROOT)
    assert g["hash"] and re.fullmatch(r"[0-9a-f]{7,40}", g["hash"])
    assert isinstance(g["dirty"], bool)


def test_git_info_fuera_de_repo(tmp_path):
    assert git_info(tmp_path) == {"hash": None, "dirty": None}


def test_git_info_ruta_inexistente():
    assert git_info(Path("/no/existe/esta/ruta"))["hash"] is None

