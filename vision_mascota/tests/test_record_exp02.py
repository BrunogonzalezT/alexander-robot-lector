"""Pruebas de scripts/record_exp02.py sin cámara: guion_escalado, nombre_base y --participante."""
import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "record_exp02.py"
sys.path.insert(0, str(ROOT / "src"))
from mascota_vision.exp02 import GUION, PARTICIPANTE_RE  # noqa: E402


def _cargar():
    spec = importlib.util.spec_from_file_location("record_exp02_script", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REC = _cargar()


# ---------------------------------------------------------------- guion_escalado
def test_guion_escalado_2_min():
    g = REC.guion_escalado(2)
    total = sum(p.dur_s for p in g)
    assert 110 <= total <= 130, total                # ≈ 2 min (el mínimo de 6 s agrega un poco)
    assert all(p.dur_s >= 6.0 for p in g)
    assert [(p.etiqueta, p.nombre, p.instruccion) for p in g] == \
           [(p.etiqueta, p.nombre, p.instruccion) for p in GUION]
    # proporcional en los pasos largos
    assert g[1].dur_s / g[0].dur_s == pytest.approx(GUION[1].dur_s / GUION[0].dur_s)


def test_guion_escalado_cero_es_el_original():
    g = REC.guion_escalado(0)
    assert g == list(GUION) and g is not GUION


# ---------------------------------------------------------------- nombre_base
def test_nombre_base_no_sobreescribe(tmp_path):
    fecha = datetime.now().strftime("%Y%m%d")
    b1 = REC.nombre_base(tmp_path, "P01", "guion")
    assert b1 == tmp_path / f"{fecha}_P01_guion"
    b1.with_suffix(".csv").write_text("x")
    b2 = REC.nombre_base(tmp_path, "P01", "guion")
    assert b2 == tmp_path / f"{fecha}_P01_guion_2"
    b2.with_suffix(".json").write_text("{}")         # basta con que exista el .json
    b3 = REC.nombre_base(tmp_path, "P01", "guion")
    assert b3 == tmp_path / f"{fecha}_P01_guion_3"
    assert REC.nombre_base(tmp_path, "P02", "guion") == tmp_path / f"{fecha}_P02_guion"


def test_nombre_base_solo_json(tmp_path):
    fecha = datetime.now().strftime("%Y%m%d")
    (tmp_path / f"{fecha}_P01_libre1.json").write_text("{}")
    assert REC.nombre_base(tmp_path, "P01", "libre1").name == f"{fecha}_P01_libre1_2"


# ---------------------------------------------------------------- --participante
class _Llego(Exception):
    """La validación pasó y main() iba a abrir la cámara."""


def _argv(participante, *extra):
    return ["record_exp02.py", "--participante", participante, "--sesion", "guion",
            "--altura-persona", "170", "--cam-altura", "12", "--cam-dist", "50", *extra]


@pytest.fixture
def sin_camara(monkeypatch):
    def alto(*a, **k):
        raise _Llego()
    monkeypatch.setattr(REC, "resolve_source", alto)
    monkeypatch.setattr(REC, "list_cameras", alto)
    monkeypatch.setattr(REC, "LatestFrameCamera", alto)
    monkeypatch.setattr(REC, "create_backend", alto)


@pytest.mark.parametrize("p", ["Bruno", "P1", "p01", "P001", "P01x", "", "P 1"])
def test_participante_rechaza(monkeypatch, sin_camara, p):
    monkeypatch.setattr(sys, "argv", _argv(p, "--headless", "--libre"))
    with pytest.raises(SystemExit) as e:
        REC.main()
    assert "--participante" in str(e.value.code)


def test_participante_rechaza_salto_de_linea():
    assert not PARTICIPANTE_RE.match("P01\n")


@pytest.mark.parametrize("p", ["P01", "P12", "P99"])
def test_participante_acepta(monkeypatch, sin_camara, p):
    monkeypatch.setattr(sys, "argv", _argv(p, "--headless", "--libre"))
    with pytest.raises(_Llego):                      # pasó la validación y llegó a la cámara
        REC.main()


@pytest.mark.parametrize("s", ["../x", "a b", "", "guion;rm"])
def test_sesion_rechaza(monkeypatch, sin_camara, s):
    argv = _argv("P01", "--headless", "--libre")
    argv[argv.index("guion")] = s
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as e:
        REC.main()
    assert "--sesion" in str(e.value.code)


def test_headless_requiere_libre(monkeypatch, sin_camara):
    monkeypatch.setattr(sys, "argv", _argv("P01", "--headless"))
    with pytest.raises(SystemExit) as e:
        REC.main()
    assert "--libre" in str(e.value.code)


def test_participante_obligatorio(monkeypatch, sin_camara):
    monkeypatch.setattr(sys, "argv", ["record_exp02.py", "--sesion", "guion"])
    with pytest.raises(SystemExit) as e:
        REC.main()
    assert e.value.code == 2
