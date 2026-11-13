"""V7: contrato MQTT (§7.6), comandos de control y publicador con un cliente falso."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from mascota_vision import mqtt as M  # noqa: E402
from mascota_vision.pipeline import AttentionPipeline  # noqa: E402
from mascota_vision.states import CALIBRANDO, Estado  # noqa: E402

LEE = {"present": 1, "n_face_pts": 4, "head_pitch_deg": 20.0, "nose_drop": 0.3, "head_height": 0.6,
       "nose_ear_dx": 0.8, "eye_balance": 0.2, "nose_conf": 0.9, "motion_head": 0.05}


def test_mensaje_tiene_exactamente_el_contrato():
    e = Estado(12.0, "NO_LEYENDO", "celular", 1.234, 3.4, 0.95, 0.8, 0.25, 42.7)
    m = M.mensaje(e, "20261101_2130", 1793577600.0)
    assert tuple(m) == M.CAMPOS
    assert m == {"ts": 1793577600.0, "sesion": "20261101_2130", "estado": "NO_LEYENDO", "motivo": "celular",
                 "d": 1.23, "umbral": 3.4, "presencia": 0.95, "libro": 0.8, "celular": 0.25,
                 "segundos_en_estado": 42}
    m = M.mensaje(Estado(0, "LEYENDO", None, float("nan"), float("inf"), segundos_en_estado=-3), "s", 1.0)
    assert m["motivo"] is None and m["d"] == 0.0 and m["umbral"] == 0.0 and m["segundos_en_estado"] == 0
    json.dumps(m, allow_nan=False)                                # nunca NaN/Infinity en el JSON
    assert json.loads(json.dumps(m))["motivo"] is None            # null en JSON, no "None"


def test_parse_control_ignora_basura():
    assert [M.parse_control(json.dumps({"cmd": c}).encode()) for c in M.COMANDOS] == list(M.COMANDOS)
    for malo in (b"", b"hola", b"[]", b'{"cmd": "apagar"}', b'{"x": 1}', b"\xff\xfe", b'"pausa"', None):
        assert M.parse_control(malo) is None


def _sesion(activa=True):
    reloj = {"t": 1000.0}
    s = M.Sesion(lambda: AttentionPipeline(calib_s=20, min_calib_frames=10), activa=activa,
                 settle_s=1.0, reloj=lambda: reloj["t"])
    return s, reloj


def test_sesion_inicio_fin_pausa_reanuda():
    s, reloj = _sesion(activa=False)
    assert not s.activa and s.push(0.0, LEE) is None and not s.comando("pausa")
    assert s.comando("inicio") and s.activa and len(s.sesion) == 15
    est = [s.push(t * 0.5, LEE) for t in range(10)]
    assert any(e is not None and e.estado == CALIBRANDO for e in est)
    pipe1 = s.pipe
    assert not s.comando("inicio") and s.pipe is pipe1                  # inicio repetido: se ignora
    assert s.comando("pausa", 5.0) and pipe1.en_pausa
    assert s.push(6.0, LEE) is None
    assert s.comando("reanuda", 7.0) and s.push(7.5, LEE) is None       # aún dentro del 1 s de espera
    s.push(8.5, LEE)
    assert not pipe1.en_pausa
    assert s.comando("fin") and not s.activa and s.push(9.0, LEE) is None
    id1 = s.sesion
    reloj["t"] += 5                                                     # mismo minuto
    assert s.comando("inicio") and s.pipe is not pipe1 and s.pipe.baseline is None   # calibración nueva
    assert s.sesion != id1 and s.t0 == reloj["t"]
    assert not s.comando("otro")


class _Falso:
    def __init__(self):
        self.pubs, self.subs = [], []

    def publish(self, topic, payload, qos=0):
        self.pubs.append((topic, json.loads(payload), qos))

    def subscribe(self, topic, qos=0):
        self.subs.append(topic)


class _Msg:
    def __init__(self, payload):
        self.payload = payload


def test_publicador_publica_y_recibe_control():
    c = _Falso()
    p = M.Publicador(client=c)
    e = Estado(4.0, "DUDA", "mirando_fuera", 5.0, 3.0, 1.0, 0.0, 0.0, 2.0)
    p.publicar(e, "s1", 10.0)
    assert c.pubs == []                                    # sin conexión no se publica
    p._on_connect(c, None, None, 0)
    assert c.subs == [M.TOPICO_CONTROL] and p.conectado
    m = p.publicar(e, "s1", 10.0)
    assert c.pubs == [(M.TOPICO_ESTADO, m, 0)] and m["estado"] == "DUDA"
    for raw in (b'{"cmd": "pausa"}', b"basura", b'{"cmd": "reanuda"}'):
        p._on_message(c, None, _Msg(raw))
    viejo = _Msg(b'{"cmd": "fin"}')
    viejo.retain = True
    p._on_message(c, None, viejo)                          # retenido = viejo: se ignora
    assert p.comandos() == ["pausa", "reanuda"] and p.comandos() == []
    p._on_disconnect(c, None)
    assert not p.conectado
