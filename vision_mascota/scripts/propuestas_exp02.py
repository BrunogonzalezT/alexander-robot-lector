#!/usr/bin/env python3
"""Compara las propuestas (propuestas.py) contra el sistema actual con las sesiones de AJUSTE.

    python scripts/propuestas_exp02.py                          # tabla en pantalla
    python scripts/propuestas_exp02.py --md data/exp02/reporte_propuestas.md
    python scripts/propuestas_exp02.py --agregar 20261126_P01_robot   # valida y la mete a 'ajuste'

Tres grupos, nunca mezclados:
  diseño  = P03 y P04 con la cámara del robot (con ellas se inventaron las variantes);
  nuevas  = las demás sesiones del robot (P01, P05): son las que confirman o tumban;
  webcam  = P01–P04 con webcam USB: solo para ver si una propuesta las empeora.
Latencias y falsas alarmas: latencia.py (definición del 25 nov 2026). No cambia umbrales.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mascota_vision import latencia as L  # noqa: E402
from mascota_vision import propuestas as P  # noqa: E402
from mascota_vision import split  # noqa: E402
from mascota_vision.evaluacion import replay  # noqa: E402
from mascota_vision.states import DETECCION  # noqa: E402

DISENO = ("20261123_P03_robot", "20261123_P04_robot")
EVENTOS = ("celular", "mirando_fuera", "ausente", "sin_libro")
COMBOS = P.COMBOS


def grupo(nombre: str) -> str:
    if nombre in DISENO:
        return "diseño"
    return "webcam" if nombre.split("_")[2] == "guion" else "nuevas"


def revisar(nombre: str) -> list[str]:
    """Problemas de una sesión recién copiada (vacío = se puede usar)."""
    base = split.SPLIT_PATH.parent / nombre
    c, j = base.with_suffix(".csv"), base.with_suffix(".json")
    if not c.exists() or not j.exists():
        return [f"falta {c.name} o {j.name}"]
    m, mal = json.loads(j.read_text()), []
    s = split.cargar()
    if m["participante"] not in s.get("ajuste_participantes", []) or m["participante"] in s["prueba"]["participantes"]:
        mal.append(f"{m['participante']} no es participante de ajuste")
    if nombre.split("_")[1] != m["participante"]:
        mal.append("el nombre no coincide con el participante del JSON")
    if m.get("modo") != "guion" or m.get("interrumpida") or m.get("fin_por") != "guion":
        mal.append(f"no terminó el guion completo (modo {m.get('modo')}, fin_por {m.get('fin_por')})")
    with open(c, newline="") as fh:
        filas = list(csv.reader(fh))
    if len({r[3] for r in filas[1:]}) != 10:
        mal.append("no tiene los 10 pasos")
    cortas = [i for i, r in enumerate(filas[1:]) if len(r) != len(filas[0])]
    if any(i != len(filas) - 2 for i in cortas):
        mal.append(f"renglones cortados a media sesión: {cortas[:5]}")
    if abs(len(filas) - 1 - (m.get("filas") or 0)) > 5:
        mal.append(f"el JSON dice {m.get('filas')} filas y el CSV tiene {len(filas) - 1}")
    return mal


def agregar(nombres: list[str]):
    s = json.loads(split.SPLIT_PATH.read_text())
    for n in nombres:
        mal = revisar(n)
        if mal:
            sys.exit(f"[split] {n} NO se agregó: " + "; ".join(mal))
        if n not in s["ajuste"]:
            s["ajuste"].append(n)
            print(f"[split] {n} -> ajuste")
    split.SPLIT_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n")
    split.cargar()


PARPADEO_S = 4.0          # episodio de DUDA/NO_LEYENDO más corto que esto = parpadeo
_memo: dict = {}


def parpadeo(filas) -> dict:
    """Episodios de alarma < 4 s y cambios de estado (estado+motivo) por minuto, en lectura y en total."""
    post = [f for f in filas if f["estado"] != "CALIBRANDO"]
    alarma = [f["estado"] in DETECCION for f in post]
    cortos, ini = 0, None
    for i, f in enumerate(post):
        if alarma[i] and ini is None:
            ini = f["t"]
        if ini is not None and (not alarma[i] or i == len(post) - 1):
            fin = f["t"] if not alarma[i] else f["t"] + 2.0
            cortos += (fin - ini) < PARPADEO_S
            ini = None
    cam_l = cam_t = 0
    for a, b in zip(post, post[1:]):
        if (a["estado"], a["motivo"]) != (b["estado"], b["motivo"]):
            cam_t += 1
            cam_l += b["etiqueta"] == "l"
    min_l = sum(f["etiqueta"] == "l" for f in post) * 2.0 / 60
    return dict(cortos=cortos, cam_l=cam_l, cam_t=cam_t, min_l=min_l, min_t=len(post) * 2.0 / 60)


def correr(v: P.Variante, rutas) -> dict:
    out = {}
    for p in rutas:
        if (v.nombre, p) in _memo:
            out[p.stem] = _memo[(v.nombre, p)]
            continue
        fabrica, hits = P.preparar(v)
        try:
            res = replay(p, fabrica=fabrica, hits=hits)
            m = L.medir(res, L.pasos_de(p))
            c = [f for f in res.filas if f["paso"] == "celular"]
            m["pct_cel"] = 100 * sum(f["motivo"] == "celular" for f in c) / len(c) if c else float("nan")
            m["pct_cel_alarma"] = 100 * sum(f["estado"] in DETECCION for f in c) / len(c) if c else float("nan")
            m["cambios"] = len(res.cambios()) - 1
            m.update(parpadeo(res.filas))
            out[p.stem] = _memo[(v.nombre, p)] = m
        except ValueError as e:
            print(f"[!] {v.nombre} / {p.stem}: {e}", file=sys.stderr)
    return out


# ---------------------------------------------------------------- regla de decisión (Bruno, 26 nov 2026)
DECIDIR = ("C2+C3", "A1(2.0)+C3", "A1(2.0)+C2+C3")
FA_ROBOT_MAX = 1.5       # (1) falsas observables del robot cada 10 min
CEL_MAX_BAJA = 10.0      # (4) puntos que puede bajar el % del paso celular en alarma, por sesión


def simpleza(v: P.Variante) -> int:
    """Número de piezas cambiadas (0 = actual). Desempate: menos es más simple."""
    return (len(v.sp) + len(v.wp) + bool(v.cabeza_arriba) + bool(v.tope_libro)
            + bool(v.libro_en_mano) + bool(v.salida_corta))


def agregado(ms: dict) -> dict:
    r = resumen(ms)
    for k in ("cortos", "cam_l", "cam_t", "min_l", "min_t"):
        r[k] = sum(m[k] for m in ms.values())
    r["cpm_l"] = r["cam_l"] / r["min_l"] if r["min_l"] else float("nan")
    r["cpm_t"] = r["cam_t"] / r["min_t"] if r["min_t"] else float("nan")
    return r


def decision(variantes, robot, webcam, out: list) -> list[str]:
    """Aplica la regla fija y devuelve los nombres que pasan, ordenados del ganador al último."""
    cel_ses = [p for p in robot] + [p for p in webcam if "_P01_" in p.stem]
    out.append("\n### Decisión (regla fija del 26 nov 2026)\n")
    out.append("Robot = " + ", ".join(p.stem for p in robot) + ". Webcam = " + ", ".join(p.stem for p in webcam) + ".\n")
    out.append("(1) FA observables robot ≤ 1.5 / 10 min · (2) webcam: FA_obs no sube y RNF-01 obs no baja · "
               "(3) parpadeo: episodios < 4 s y cambios en lectura no suben (robot ni webcam) · "
               "(4) % del paso celular en alarma no baja > 10 puntos en ninguna sesión (" + ", ".join(p.stem for p in cel_ses) + ").\n")
    out.append("| Variante | Robot RNF-01 obs (anuncio) | Robot FA/10 min obs (anuncio) [n] | Webcam RNF-01 obs (anuncio) "
               "| Webcam FA/10 min obs (anuncio) [n] | Parpadeo < 4 s robot / webcam | Cambios/min en lectura robot / webcam "
               "| Cambios/min total robot / webcam | % paso celular en alarma | (1) | (2) | (3) | (4) | Pasa |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    base, pasan = None, []
    for v in variantes:
        rr, rw = agregado(correr(v, robot)), agregado(correr(v, webcam))
        cel = {**correr(v, robot), **correr(v, webcam)}
        pc = [cel[p.stem]["pct_cel_alarma"] for p in cel_ses]
        if base is None:
            base = (rr, rw, pc)
        br, bw, bpc = base
        c1 = rr["fa_obs"] <= FA_ROBOT_MAX + 1e-9
        c2 = rw["fa_obs"] <= bw["fa_obs"] + 1e-9 and rw["ok_o"] >= bw["ok_o"]
        c3 = all(x[k] <= b[k] for x, b in ((rr, br), (rw, bw)) for k in ("cortos", "cam_l"))
        c4 = all(a >= b - CEL_MAX_BAJA for a, b in zip(pc, bpc))
        ok = c1 and c2 and c3 and c4
        si = lambda c: "✔" if c else "✗"                                              # noqa: E731
        out.append(f"| {v.nombre} | {rr['ok_o']}/{rr['n']} ({rr['ok_a']}/{rr['n']}) | {rr['fa_obs']:.1f} ({rr['fa_anuncio']:.1f}) [{rr['n_obs']}]"
                   f" | {rw['ok_o']}/{rw['n']} ({rw['ok_a']}/{rw['n']}) | {rw['fa_obs']:.1f} ({rw['fa_anuncio']:.1f}) [{rw['n_obs']}]"
                   f" | {rr['cortos']} / {rw['cortos']} | {rr['cpm_l']:.2f} / {rw['cpm_l']:.2f} | {rr['cpm_t']:.2f} / {rw['cpm_t']:.2f}"
                   f" | {'; '.join(f'{x:.0f}' for x in pc)} | {si(c1)} | {si(c2)} | {si(c3)} | {si(c4)} | **{'sí' if ok else 'no'}** |")
        if ok:
            pasan.append((-rr["ok_o"], simpleza(v), v.nombre))
    pasan.sort()
    gan = [n for *_, n in pasan]
    out.append("\n**Pasan:** " + (", ".join(gan) if gan else "ninguna")
               + (f". **Gana: {gan[0]}** (más RNF-01 observable del robot; empate → menos piezas cambiadas)." if gan else "."))
    return gan


def celda(x) -> str:
    return "no" if x is None else x if isinstance(x, str) else f"{x:.1f}"


def resumen(ms: dict) -> dict:
    ev = [e for m in ms.values() for e in m["eventos"].values()]
    r = {"cel": "; ".join(f"{m['pct_cel']:.0f}" for m in ms.values()),
         "cambios": "; ".join(str(m["cambios"]) for m in ms.values()), "n": len(ev), "ok_a": sum(e["ok_anuncio"] for e in ev), "ok_o": sum(e["ok_obs"] for e in ev)}
    for k in ("anuncio", "obs"):
        n, mi = sum(m[f"fa_{k}"] for m in ms.values()), sum(m[f"min_{k}"] for m in ms.values())
        r[f"n_{k}"], r[f"fa_{k}"] = n, n / (mi / 10) if mi else float("nan")
        r[f"pct_{k}"] = statistics.mean(m[f"pct_{k}"] for m in ms.values()) if ms else float("nan")
    return r


def seccion(titulo: str, variantes, rutas, base: dict, out: list):
    if not rutas:
        out.append(f"\n### {titulo}\n\n_Sin sesiones todavía._")
        return
    out.append(f"\n### {titulo}\n\nSesiones: " + ", ".join(p.stem for p in rutas) + "\n")
    out.append("Latencia por evento: **anuncio / observable** en s, por sesión separadas con `;`. «no» = no detectado, "
               "«ya» = venía en detección (no cuenta), `*` = motivo distinto del esperado.\n")
    out.append("| Variante | celular (<10) | mirando_fuera (<20) | ausente (<10) | sin_libro (<20) | RNF-01 anuncio "
               "| RNF-01 observable | FA/10 min anuncio (n) | FA/10 min observable (n) | % lectura en alarma | % del paso celular detectado | Cambios de estado |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for v in variantes:
        ms = correr(v, rutas)
        r = resumen(ms)
        cols = []
        for e in EVENTOS:
            xs = []
            for m in ms.values():
                d = m["eventos"].get(e)
                xs.append("—" if d is None else f"{celda(d['anuncio'])}/{celda(d['obs'])}"
                          + ("" if d["motivo_ok"] or d["anuncio"] in (None, "ya") else "*"))
            cols.append("; ".join(xs))
        b = base.setdefault(titulo, r)
        def dif(k, menos_es_mejor):
            x = r[k] - b[k]
            return "" if abs(x) < 0.05 else (" ✔" if (x < 0) == menos_es_mejor else " ✗")
        out.append(f"| {v.nombre} | " + " | ".join(cols)
                   + f" | {r['ok_a']}/{r['n']}{dif('ok_a', False)} | {r['ok_o']}/{r['n']}{dif('ok_o', False)}"
                   + f" | {r['fa_anuncio']:.1f} ({r['n_anuncio']}){dif('fa_anuncio', True)}"
                   + f" | {r['fa_obs']:.1f} ({r['n_obs']}){dif('fa_obs', True)} | {r['pct_anuncio']:.1f} | {r['cel']} | {r['cambios']} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agregar", nargs="+", default=[], metavar="SESION")
    ap.add_argument("--md", type=Path, help="guarda el reporte en este archivo")
    ap.add_argument("--solo", default="", help="solo variantes cuyo nombre contenga este texto")
    a = ap.parse_args()
    if a.agregar:
        agregar(a.agregar)
    rutas = split.sesiones_ajuste()
    split.exigir_ajuste(rutas)
    vs = [P.ACTUAL] + [v for v in P.A + P.B + P.C + COMBOS if a.solo in v.nombre]
    out = [f"## Propuestas sobre exp02 — {datetime.now():%d/%m/%Y %H:%M}",
           "\n✔/✗ = mejor/peor que «actual» en ese grupo. Nada de esto está activo en el sistema."]
    base: dict = {}
    seccion("Robot, diseño (P03 y P04): con estas se inventaron, NO confirman nada", vs,
            [p for p in rutas if grupo(p.stem) == "diseño"], base, out)
    seccion("Robot, nuevas (P01 y P05): las que deciden", vs, [p for p in rutas if grupo(p.stem) == "nuevas"], base, out)
    seccion("Webcam P01–P04: ¿empeora?", vs, [p for p in rutas if grupo(p.stem) == "webcam"], base, out)
    por_nombre = {v.nombre: v for v in vs}
    dec = [P.ACTUAL] + [por_nombre[n] for n in DECIDIR if n in por_nombre]
    robot = [p for p in rutas if grupo(p.stem) != "webcam"]
    webcam = [p for p in rutas if grupo(p.stem) == "webcam"]
    decision(dec, robot, webcam, out)
    out.append("\n<details><summary>La misma regla con todas las variantes</summary>\n")
    decision(vs, robot, webcam, out)
    out.append("\n</details>")
    out.append("\n### Retraso de la persona (s del anuncio al inicio observable)\n\n"
               "M = marca humana, ~ = estimado con señales crudas (optimista: usa los mismos sensores), = = sin dato, cuenta el anuncio.\n")
    out.append("| Sesión | " + " | ".join(EVENTOS) + " |\n|---|" + "---|" * len(EVENTOS))
    for p in rutas:
        ps = {x.nombre: x for x in L.pasos_de(p)}
        out.append(f"| {p.stem} | " + " | ".join(f"{ps[e].obs - ps[e].t0:.1f} {ps[e].fuente}" for e in EVENTOS) + " |")
    out.append("\n### Variantes\n\n" + "\n".join(f"- **{v.nombre}**: {v.desc or 'combinación'}" for v in vs))
    txt = "\n".join(out)
    print(txt)
    if a.md:
        a.md.write_text(txt + "\n", encoding="utf-8")
        print(f"\n[reporte] {a.md}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except split.CandadoError as e:
        sys.exit(f"[candado] {e}")
