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
    assert len(s["ajuste"]) == 4 and s["prueba"]["participantes"] == ["P05", "P06"]
    malo = dict(s, prueba={"participantes": ["P01"], "sesiones": []})
    p = tmp_path / "split.json"
    p.write_text(json.dumps(malo))
    with pytest.raises(S.CandadoError):
        S.cargar(p)
    with pytest.raises(S.CandadoError):
        S.cargar(tmp_path / "no_existe.json")
