"""Definición de latencia (25 nov 2026) y variantes de replay."""
import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from mascota_vision import latencia as L  # noqa: E402
from mascota_vision import propuestas as P  # noqa: E402
from mascota_vision import split  # noqa: E402
from mascota_vision.evaluacion import Resultado, replay  # noqa: E402

COLS = ["t", "paso_nombre", "etiqueta_guion", "etiqueta", "present", "n_face_pts", "nose_drop", "head_height",
        "nose_ear_dx", "eye_balance", "book_conf", "phone_conf"]


def sesion(tmp_path, marcas=None):
    p = tmp_path / "20260101_P99_robot.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        for k in range(600):
            t = k / 2
            n, e = ("calibracion", "l") if t < 200 else ("ausente", "a") if t < 240 else ("lectura_3", "l")
            cara = not (206 <= t < 245)
            w.writerow(dict(t=t, paso_nombre=n, etiqueta_guion=e, etiqueta=e, present=int(cara),
                            n_face_pts=4 if cara else 0, book_conf=0, phone_conf=0))
    if marcas is not None:
        p.with_suffix(".json").write_text(json.dumps(
            {"marcas": [{"t": t, "texto": ""} if not isinstance(t, tuple) else {"t": t[0], "texto": t[1]}
                        for t in marcas]}))
    return p


def res(estados):
    r = Resultado("x", 3.0, [], 92.0)
    r.filas = [dict(t=float(t), paso="", etiqueta="a" if 200 <= t < 240 else "l", estado=e, motivo=m)
               for t, e, m in estados]
    return r


def serie(ini, fin, motivo="ausente"):
    return [(t, *(("NO_LEYENDO", motivo) if ini <= t < fin else ("LEYENDO", None))) for t in range(92, 300, 2)]


def paso(ps, n):
    return next(x for x in ps if x.nombre == n)


def test_estimado_marca_y_sin_dato(tmp_path):
    p = paso(L.pasos_de(sesion(tmp_path)), "ausente")
    assert (p.obs, p.fuente) == (206.0, "~")
    p = paso(L.pasos_de(sesion(tmp_path, [203.0, 204.0])), "ausente")
    assert (p.obs, p.fuente) == (203.0, "M")                   # manda la primera marca humana
    p = paso(L.pasos_de(sesion(tmp_path, [100.0, 230.0])), "ausente")
    assert (p.obs, p.fuente) == (200.0, "=")                   # marca > 20 s: cuenta el anuncio
    p = paso(L.pasos_de(sesion(tmp_path, [])), "ausente")
    assert (p.obs, p.fuente) == (200.0, "=")                   # herramienta con marcas y nadie marcó: no se estima


def test_x_anula_las_marcas_previas_del_paso(tmp_path):
    p = paso(L.pasos_de(sesion(tmp_path, [201.0, (202.0, "x"), 207.0, 209.0])), "ausente")
    assert (p.obs, p.fuente) == (207.0, "M")                   # se adelantó, escribió x y volvió a marcar
    p = paso(L.pasos_de(sesion(tmp_path, [201.0, (202.0, " X ")])), "ausente")
    assert (p.obs, p.fuente) == (200.0, "=")                   # anuló y no volvió a marcar: cuenta el anuncio
    p = paso(L.pasos_de(sesion(tmp_path, [(201.0, "# no se ha parado"), 205.0])), "ausente")
    assert p.obs == 205.0                                      # una nota no es marca
    p = paso(L.pasos_de(sesion(tmp_path, [(150.0, "x"), 205.0])), "ausente")
    assert p.obs == 205.0                                      # una x de otro paso no toca este
    p = paso(L.pasos_de(sesion(tmp_path, [205.0, (243.0, "x"), 247.0])), "ausente")
    assert p.obs == 205.0 and paso(L.pasos_de(sesion(tmp_path, [205.0, (243.0, "x"), 247.0])),
                                   "lectura_3").obs == 247.0  # la x de lectura_3 no borra la marca de ausente


def test_latencias_y_tolerancia_de_la_marca(tmp_path):
    ps = L.pasos_de(sesion(tmp_path, [206.0, 246.0]))
    e = L.medir(res(serie(212, 250)), ps)["eventos"]["ausente"]
    assert (e["anuncio"], e["obs"], e["ok_anuncio"], e["ok_obs"]) == (12.0, 6.0, False, True)
    e = L.medir(res(serie(204, 250)), ps)["eventos"]["ausente"]
    assert e["obs"] == 0.0 and e["ok_obs"]                     # 2 s antes de la marca: error del observador
    e = L.medir(res(serie(202, 250)), ps)["eventos"]["ausente"]
    assert e["obs"] == "ya" and not e["ok_obs"]                # antes de eso: falsa alarma previa, sin crédito
    e = L.medir(res(serie(190, 250)), ps)["eventos"]["ausente"]
    assert e["anuncio"] == "ya" and not e["ok_anuncio"]
    e = L.medir(res(serie(400, 401)), ps)["eventos"]["ausente"]
    assert e["anuncio"] is None and not e["ok_obs"]


def test_falsas_con_regreso_observable(tmp_path):
    ps = L.pasos_de(sesion(tmp_path, [206.0, 246.0]))           # vuelve a leer 6 s después del anuncio
    m = L.medir(res(serie(212, 256)), ps)
    assert (m["fa_anuncio"], m["fa_obs"]) == (1, 0)             # 256 > 239.5 + 12, pero < 246 + 12
    assert L.medir(res(serie(212, 264)), ps)["fa_obs"] == 1     # arrastrada también contra el regreso real


@pytest.mark.parametrize("v", [P.ACTUAL] + P.A + P.B + P.C + P.COMBOS, ids=lambda v: v.nombre)
def test_variantes_corren_y_actual_es_identica(v, tmp_path):
    rutas = [p for p in split.sesiones_ajuste() if p.exists()][-1:]
    if not rutas:
        pytest.skip("sin datos de ajuste")
    f, h = P.preparar(v)
    r = replay(rutas[0], fabrica=f, hits=h)
    if v is P.ACTUAL:
        assert [(x["t"], x["estado"], x["motivo"]) for x in r.filas] == \
               [(x["t"], x["estado"], x["motivo"]) for x in replay(rutas[0]).filas]


def test_agregar_rechaza_sesiones_malas(tmp_path, monkeypatch):
    import propuestas_exp02 as X
    sp = tmp_path / "split.json"
    sp.write_text(json.dumps({"ajuste": [], "ajuste_participantes": ["P01"],
                              "prueba": {"participantes": ["P06"], "sesiones": []}}))
    monkeypatch.setattr(split, "SPLIT_PATH", sp)

    def crea(part, filas=20, **meta):
        n = f"20261126_{part}_robot"
        (tmp_path / f"{n}.json").write_text(json.dumps(dict(dict(participante=part, modo="guion", fin_por="guion",
                                                                 interrumpida=False, filas=filas), **meta)))
        with open(tmp_path / f"{n}.csv", "w") as fh:
            fh.write("a,b,c,paso\n" + "".join(f"1,2,3,{k % 10 + 1}\n" for k in range(filas)))
        return n
    assert X.revisar("20261126_P05_robot") != []                 # no existe
    assert any("ajuste" in x for x in X.revisar(crea("P06")))
    assert any("guion" in x for x in X.revisar(crea("P01", fin_por="ctrl_c", interrumpida=True)))
    bueno = crea("P01")
    assert X.revisar(bueno) == []
    X.agregar([bueno])
    assert json.loads(sp.read_text())["ajuste"] == [bueno]
    with pytest.raises(SystemExit):
        X.agregar([crea("P06")])


# ---------------------------------------------------------------- parpadeo y regla de decisión (26 nov)
def test_parpadeo_cuenta_episodios_cortos_y_cambios():
    import propuestas_exp02 as X
    def f(t, e, m=None, et="l"):
        return dict(t=t, estado=e, motivo=m, etiqueta=et)
    filas = [f(90, "CALIBRANDO"), f(92, "LEYENDO"), f(94, "DUDA", "mirando_fuera"), f(96, "LEYENDO"),
             f(98, "NO_LEYENDO", "celular", "c"), f(100, "NO_LEYENDO", "celular", "c"), f(102, "LEYENDO")]
    p = X.parpadeo(filas)
    assert p["cortos"] == 1                          # 94→96 = 2 s; 98→102 = 4 s no es parpadeo
    assert p["cam_t"] == 4 and p["cam_l"] == 3       # 3 de los 4 cambios caen en filas de lectura
    assert p["min_t"] == pytest.approx(6 * 2 / 60)


def test_decision_actual_siempre_es_referencia():
    import propuestas_exp02 as X
    rutas = split.sesiones_ajuste()
    robot = [p for p in rutas if X.grupo(p.stem) != "webcam"]
    web = [p for p in rutas if X.grupo(p.stem) == "webcam"]
    out = []
    gan = X.decision([P.ACTUAL], robot, web, out)
    fila = next(x for x in out if x.startswith("| actual"))
    assert fila.count("✔") + fila.count("✗") == 4
    assert X.simpleza(P.ACTUAL) == 0 and all(X.simpleza(v) > 0 for v in P.COMBOS)
    assert gan in ([], ["actual"])
