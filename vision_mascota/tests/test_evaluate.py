"""V9 (scripts/evaluate.py): ensayo con ajuste y candado de --abrir-prueba."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import evaluate as V  # noqa: E402

ROBOT = ROOT / "data" / "exp02" / "20261123_P03_robot.csv"


def test_ensayo_con_ajuste_da_las_tres_tablas():
    txt = V.evaluar([ROBOT], abrir=False)
    for s in ("### RNF-01", "**RNF-01:", "### RNF-02", "**RNF-02:", "### Sistema", "| celular | < 10 s |"):
        assert s in txt
    assert "record_exp02" in txt and "1.352" in txt
    assert "| 50 / 15 / 45 |" in txt and "~1.35 fps" in txt and "2 fps" in txt


def test_sesion_de_prueba_se_evalua_igual(tmp_path):
    # copia de una sesión de ajuste con nombre de prueba: el contenido manda, no el nombre
    for e in ("csv", "json"):
        shutil.copy(ROBOT.with_suffix(f".{e}"), tmp_path / f"20261130_P06_robot.{e}")
    a = V.evaluar([ROBOT], abrir=False).split("### RNF-02")[1].split("### Sistema")[0]
    b = V.evaluar([tmp_path / "20261130_P06_robot.csv"], abrir=True).split("### RNF-02")[1].split("### Sistema")[0]
    assert a.replace("20261123_P03_robot", "X") == b.replace("20261130_P06_robot", "X")


def test_abrir_prueba_rechaza_sesiones_de_ajuste():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "evaluate.py"), "--abrir-prueba", str(ROBOT)],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "[candado]" in r.stderr


def test_abrir_prueba_sin_sesiones_explicitas_falla():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "evaluate.py"), "--abrir-prueba"],
                       capture_output=True, text=True)
    assert r.returncode != 0


def test_v9_replica_la_calibracion_de_mascota_vivo(tmp_path):
    import json
    js = tmp_path / "20261130_P06_robot2fps.json"
    js.write_text(json.dumps({"marcas": [], "fps_objetivo": 2.0, "umbrales": {"calib_s": 90.0}}))
    assert V.calibracion_en_vivo(js.with_suffix(".csv")) == {"calib_s": 90.0, "min_calib_frames": 90}
    js.write_text(json.dumps({"fps_objetivo": 2.0}))           # record_exp02: sin marcas, sin tubería en vivo
    assert V.calibracion_en_vivo(js.with_suffix(".csv")) == {}


def _con_estados_publicados(tmp_path, cambiar=None):
    """Copia de P03 con las columnas estado/motivo/d/thr de mascota_vivo (= su replay); `cambiar`: t de una
    ventana que se publica como NO_LEYENDO/celular, para que lo publicado difiera del replay."""
    import csv
    from mascota_vision.evaluacion import replay
    wins = {round(f["t"], 3): f for f in replay(ROBOT).filas}
    dst = tmp_path / ROBOT.name
    shutil.copy(ROBOT.with_suffix(".json"), dst.with_suffix(".json"))
    with open(ROBOT) as fi, open(dst, "w", newline="") as fo:
        rd = csv.DictReader(fi)
        w = csv.DictWriter(fo, rd.fieldnames + ["estado", "motivo", "d", "thr"])
        w.writeheader()
        for r in rd:
            f = wins.get(round(float(r["t"]), 3))
            if f is not None:
                est, mot = ("NO_LEYENDO", "celular") if f["t"] == cambiar else (f["estado"], f["motivo"] or "")
                r.update(estado=est, motivo=mot, d=f["d"], thr=f["thr"])
            w.writerow(r)
    return dst, wins


def test_v9_mide_lo_publicado_en_vivo_y_el_replay_solo_comprueba(tmp_path):
    from mascota_vision import latencia as L
    from mascota_vision.evaluacion import replay
    dst, wins = _con_estados_publicados(tmp_path)
    res, fuente, coinc = V.estados(dst, abrir=True)
    assert fuente == "vivo" and coinc == (len(wins), len(wins))
    # una ventana de lectura publicada como alarma: el V9 la cuenta (lo publicado manda) y el replay no
    base = L.medir(replay(ROBOT), L.pasos_de(ROBOT))["fa_obs"]
    for t, f in wins.items():
        if f["etiqueta"] != "l" or f["estado"] != "LEYENDO":
            continue
        dst, _ = _con_estados_publicados(tmp_path, cambiar=f["t"])
        res, fuente, coinc = V.estados(dst, abrir=True)
        if L.medir(res, L.pasos_de(dst))["fa_obs"] > base:
            break
    else:
        raise AssertionError("no hubo ventana de lectura que sumara una falsa alarma")
    assert coinc == (len(wins) - 1, len(wins))
    txt = V.evaluar([dst], abrir=True)
    assert "| vivo |" in txt and f"{len(wins) - 1}/{len(wins)}" in txt


def test_record_exp02_se_mide_con_replay():
    _, fuente, coinc = V.estados(ROBOT, abrir=False)
    assert fuente == "replay" and coinc is None
    assert "| replay | — |" in V.evaluar([ROBOT], abrir=False)
