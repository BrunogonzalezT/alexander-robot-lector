"""Guion de la prueba en vivo: pasos, anuncios y tabla por paso."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision import guion as G  # noqa: E402


def test_pasos_y_tiempos():
    assert [p.segundos for p in G.PASOS] == [100, 60, 50, 40, 30, 30, 30, 40]
    assert G.total() == 380
    assert G.paso_en(-1) is None and G.paso_en(0) == 0 and G.paso_en(99.9) == 0
    assert G.paso_en(100) == 1 and G.paso_en(160) == 2 and G.paso_en(379.9) == 7
    assert G.paso_en(380) is None


def test_anunciador_una_vez_por_paso_con_aviso():
    out = []
    a = G.Anunciador(aviso_s=5, imprimir=out.append)
    for t in range(0, 385):
        a(t * 1.0)
        a(t + 0.5)                       # llamadas repetidas no repiten anuncios
    pasos = [s for s in out if "===== PASO" in s]
    avisos = [s for s in out if s.strip().startswith("(en")]
    assert len(pasos) == 8 and len(avisos) == 7
    assert sum("FIN DEL GUION" in s for s in out) == 1
    assert "PASO 3/8" in pasos[2] and "MIRA A UN LADO" in pasos[2]


def test_resumen_por_paso():
    reg = [(t, "CALIBRANDO", None) for t in range(10, 92, 2)]
    reg += [(t, "LEYENDO", None) for t in range(92, 172, 2)]          # 12 s tarde en mirar_lado
    reg += [(t, "DUDA", "mirando_fuera") for t in range(172, 192, 2)]
    reg += [(t, "NO_LEYENDO", "mirando_fuera") for t in range(192, 214, 2)]
    reg += [(t, "LEYENDO", None) for t in range(214, 380, 2)]         # celular y salir: nunca reacciona
    f = G.resumen(reg)
    assert f[0]["primera_transicion"] == 92 and f[0]["llega_esperado"] == 92  # sale de CALIBRANDO a los 92 s
    assert f[0]["publicado"].startswith("CALIBRANDO×") and f[0]["ok"]
    assert f[1]["primera_transicion"] is None and f[1]["llega_esperado"] == 0
    assert f[2]["primera_transicion"] == 12 and f[2]["llega_esperado"] == 12
    assert f[2]["publicado"] == "LEYENDO×6 → DUDA/mirando_fuera×10 → NO_LEYENDO/mirando_fuera×9"
    assert f[3]["primera_transicion"] == 4 and f[3]["llega_esperado"] == 4
    assert not f[4]["ok"] and not f[6]["ok"]
    assert "NO" in G.tabla(f)


def test_resumen_sin_mensajes():
    f = G.resumen([])
    assert all(x["publicado"] == "(nada)" and not x["ok"] for x in f)
