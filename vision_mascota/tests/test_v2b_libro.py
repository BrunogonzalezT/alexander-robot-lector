"""V2b: ventanas por caso y separación de book_frac (sin cámara)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import v2b_libro_ventanas as V  # noqa: E402


def _filas(book_por_caso, phone_grande=()):
    """2 fps; book_por_caso[caso] = fracción de cuadros con book 0.30 (el resto 0.07 o 0)."""
    filas, t0 = [], 0.0
    for p in V.CASOS:
        frac = book_por_caso.get(p.corto, 0.0)
        n = int(p.segundos * 2)
        for k in range(n):
            t = t0 + k * 0.5 + 0.25
            conf = 0.30 if (k % 20) < frac * 20 else (0.07 if p.corto == "sin_libro_mirando_mesa" else 0.0)
            filas.append({"t": f"{t:.2f}", "caso": p.corto, "presente": "1", "book_conf": f"{conf:.3f}",
                          "book_area": "0.05" if conf else "nan", "book_vista": "zona",
                          "phone_conf": "0", "phone_area": "nan", "phone_hit": "0",
                          "libro_como_celular": "1" if p.corto in phone_grande else "0"})
        t0 += p.segundos
    return filas


def test_ventanas_dentro_del_caso_sin_los_primeros_10_s():
    filas = _filas({"libro_mesa_leyendo": 1.0})
    ws = V.ventanas(filas, "libro_mesa_leyendo", 0, 60)
    assert ws[0]["t"] == 20 and ws[-1]["t"] == 60 and len(ws) == 21
    assert all(w["n"] == 20 and w["book_frac_0.10"] == 1.0 and w["presencia"] == 1.0 for w in ws)
    assert V.ventanas(filas, "libro_sostenido", 60, 120)[0]["t"] == 80     # no mezcla casos


def test_separa_y_umbral():
    filas = _filas({"libro_mesa_leyendo": 0.8, "libro_sostenido": 0.6, "sin_libro_mirando_mesa": 0.0})
    _, por_caso = V.tabla_casos(filas)
    s = V.separacion(por_caso, 0.10)
    assert s["separa"] and s["fa"] == 0 and s["miss"] == 0 and 0.0 < s["tau"] <= 0.6
    s05 = V.separacion(por_caso, 0.05)            # con 0.05 las cajas débiles de "mirando mesa" cuentan
    assert s05["sin_max"] == 1.0 and not s05["separa"]
    assert "SEPARA" in V.texto_separacion(s) and "traslapan" in V.texto_separacion(s05)


def test_libro_como_celular_cuenta_como_libro():
    filas = _filas({}, phone_grande=("libro_sostenido",))
    _, por_caso = V.tabla_casos(filas)
    assert all(w["book_frac_0.10"] == 1.0 for w in por_caso["libro_sostenido"])


def test_reporte_no_falla_sin_cajas():
    txt = V.reporte(_filas({}))
    assert "sin cajas" in txt and "se traslapan" in txt
