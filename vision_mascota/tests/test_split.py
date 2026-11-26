"""Candado del split ajuste/prueba (contexto 7.8)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision import split as S  # noqa: E402

SPLIT = {"ajuste": ["20261109_P01_guion", "20261111_P03_guion"],
         "prueba": {"participantes": ["P05", "P06"], "sesiones": []}}


def test_conjunto_por_nombre():
    assert S.conjunto("data/exp02/20261109_P01_guion.csv", SPLIT) == S.AJUSTE
    assert S.conjunto("20261109_P01_guion_frames_replay_stai.csv", SPLIT) == S.AJUSTE   # derivado
    assert S.conjunto("20261120_P05_guion.csv", SPLIT) == S.PRUEBA                       # aún sin grabar
    assert S.conjunto("20261120_P05_libre1.csv", SPLIT) == S.PRUEBA                      # la persona manda
    assert S.conjunto("20261108_P01_guion.csv", SPLIT) == S.FUERA                        # intento cortado
    assert S.conjunto("20261108_P01_prueba_2.csv", SPLIT) == S.FUERA
    assert S.conjunto("vivo_x.csv", SPLIT) == S.FUERA
    assert S.conjunto("20261109_P01_guion_b.csv", SPLIT) == S.FUERA                      # no es un derivado
    assert S.conjunto("copia_20261120_P05_guion.csv", SPLIT) == S.FUERA


def test_exigir_ajuste_rechaza_prueba_y_fuera():
    S.exigir_ajuste(["20261109_P01_guion.csv"], SPLIT)
    for malo in ("20261120_P06_guion.csv", "20261108_P01_guion.csv"):
        with pytest.raises(S.CandadoError):
            S.exigir_ajuste(["20261109_P01_guion.csv", malo], SPLIT)


def test_abrir_prueba_exige_commit_y_registra(tmp_path):
    r = ["20261120_P05_guion.csv"]
    with pytest.raises(S.CandadoError):
        S.abrir_prueba(r, "t", {"hash": "abc", "dirty": True}, SPLIT, tmp_path)
    with pytest.raises(S.CandadoError):
        S.abrir_prueba(r, "t", {"hash": None, "dirty": None}, SPLIT, tmp_path)
    with pytest.raises(S.CandadoError):                                   # no mezclar con ajuste
        S.abrir_prueba(r + ["20261109_P01_guion.csv"], "t", {"hash": "abc", "dirty": False}, SPLIT, tmp_path)
    with pytest.raises(S.CandadoError):                                   # umbrales cambiados a mano
        S.abrir_prueba(r, "t", {"hash": "abc", "dirty": False}, SPLIT, tmp_path, por_defecto=False)
    assert not (tmp_path / S.LOG_NAME).exists()
    S.abrir_prueba(r, "evaluar", {"hash": "abc", "dirty": False}, SPLIT, tmp_path)
    linea = (tmp_path / S.LOG_NAME).read_text().strip().split("\t")
    assert linea[1:] == ["evaluar", "abc", "20261120_P05_guion.csv"]


def test_split_real_es_coherente(tmp_path):
    s = S.cargar()
    assert len(s["ajuste"]) >= 6 and s["prueba"]["participantes"] == ["P06", "P07"]
    malo = dict(s, prueba={"participantes": ["P01"], "sesiones": []})
    p = tmp_path / "split.json"
    p.write_text(json.dumps(malo))
    with pytest.raises(S.CandadoError):
        S.cargar(p)
    with pytest.raises(S.CandadoError):
        S.cargar(tmp_path / "no_existe.json")


def test_candado_no_se_salta_con_copias_ni_enlaces(tmp_path):
    real = S.SPLIT_PATH.parent / "20261109_P01_guion.csv"
    copia = tmp_path / "20261109_P01_guion.csv"            # mismo nombre, otra carpeta
    copia.write_text("t\n")
    assert S.conjunto(copia) == S.FUERA
    p05 = tmp_path / "20261120_P05_guion.csv"
    p05.write_text("t\n")
    enlace = tmp_path / "sub" / "20261109_P02_guion.csv"   # enlace con nombre de ajuste -> P05
    enlace.parent.mkdir()
    enlace.symlink_to(p05)
    assert S.conjunto(enlace) != S.AJUSTE
    with pytest.raises(S.CandadoError):
        S.exigir_ajuste([copia])
    if real.exists():
        assert S.conjunto(real) == S.AJUSTE


def test_los_scripts_llevan_el_candado(tmp_path):
    import subprocess
    raiz = Path(__file__).resolve().parents[1]
    p05 = tmp_path / "20261120_P05_guion.csv"
    p05.write_text("t\n")
    for script, extra in (("eval_v5.py", []), ("replay_exp02.py", []), ("replay_mqtt.py", ["--port", "1"])):
        r = subprocess.run([sys.executable, str(raiz / "scripts" / script), str(p05), *extra],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode != 0 and "[candado]" in r.stderr and "Traceback" not in r.stderr, script


@pytest.mark.parametrize("fecha", ["20261126", "20261127"])
def test_robot2fps_de_p01_p05_entra_a_ajuste_y_p06_p07_siguen_cerrados(fecha):
    s = json.loads(S.SPLIT_PATH.read_text())
    d = S.SPLIT_PATH.parent
    nuevas = [f"{fecha}_P01_robot2fps", f"{fecha}_P05_robot2fps"]
    # antes de --agregar no cuentan (no se ajusta con algo que nadie revisó)
    assert all(S.conjunto(d / f"{n}.csv", s) == S.FUERA for n in nuevas)
    s["ajuste"] += nuevas                       # lo que hace propuestas_exp02.py --agregar
    tmp = d / "_split_tmp_test.json"
    try:
        tmp.write_text(json.dumps(s))
        s = S.cargar(tmp)                       # sigue siendo un split válido
    finally:
        tmp.unlink(missing_ok=True)
    for n in nuevas:
        assert S.conjunto(d / f"{n}.csv", s) == S.AJUSTE
    S.exigir_ajuste([d / f"{n}.csv" for n in nuevas], s)
    for p in ("P06", "P07"):
        for ses in ("robot2fps", "robot", "guion"):
            assert S.conjunto(d / f"{fecha}_{p}_{ses}.csv", s) == S.PRUEBA
        with pytest.raises(S.CandadoError):
            S.exigir_ajuste([d / f"{fecha}_{p}_robot2fps.csv"], s)
    # meter a P06 en ajuste rompe el split
    s["ajuste"].append(f"{fecha}_P06_robot2fps")
    with pytest.raises(S.CandadoError):
        tmp.write_text(json.dumps(s))
        try:
            S.cargar(tmp)
        finally:
            tmp.unlink(missing_ok=True)
