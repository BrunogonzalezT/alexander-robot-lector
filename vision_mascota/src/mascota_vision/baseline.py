"""Línea base personal: media μ y covarianza Σ de los primeros 60–90 s de la sesión.

* Se estima con los vectores POR CUADRO (≈150 a 2 fps), suficientes para Σ de ~8 rasgos.
* Robusta: se descarta el 10 % de cuadros más lejanos y se reestima, para que una
  distracción corta durante la calibración no arruine la línea base.
* Contracción (shrinkage) hacia la diagonal y piso de varianza por rasgo: evita que
  un rasgo casi constante (p. ej. n_face_pts = 4 siempre) dispare la distancia.
* Umbral: percentil 99 de la distancia de las VENTANAS de la calibración, por un margen.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Desviación mínima por rasgo (en sus unidades): debajo de esto es ruido de la pose.
STD_FLOOR = {
    "head_pitch_deg": 4.0, "nose_drop": 0.05, "head_height": 0.05, "nose_ear_dx": 0.05,
    "eye_balance": 0.1, "n_face_pts": 0.5, "nose_conf": 0.1, "motion_head": 0.03,
}
MIN_COVERAGE = 0.6      # rasgo que se ve en <60 % de los cuadros de calibración: se descarta
SHRINK = 0.2            # Σ = (1-α)·Σ + α·diag(Σ)
TRIM = 0.10
THR_PERCENTILE = 99.0
THR_MARGIN = 1.3        # la calibración es corta; margen contra falsas alarmas
THR_MIN = 1.5


@dataclass
class Baseline:
    names: list[str]          # rasgos usados (subconjunto de los candidatos)
    idx: np.ndarray           # sus índices en el vector completo
    mu: np.ndarray
    cov: np.ndarray
    icov: np.ndarray
    std: np.ndarray
    thr: float                # umbral de distancia por ventana
    n_frames: int

    def _sub(self, x_full: np.ndarray) -> np.ndarray:
        x = np.asarray(x_full, float)[self.idx]
        return np.where(np.isnan(x), self.mu, x)   # rasgo faltante = no aporta distancia

    def distance(self, x_full: np.ndarray) -> float:
        d = self._sub(x_full) - self.mu
        return float(np.sqrt(max(d @ self.icov @ d, 0.0)))

    def zscores(self, x_full: np.ndarray) -> dict[str, float]:
        z = (self._sub(x_full) - self.mu) / self.std
        return dict(zip(self.names, z.round(2).tolist()))


def _cov(X: np.ndarray, floor: np.ndarray) -> np.ndarray:
    C = np.cov(X, rowvar=False) if len(X) > 1 else np.diag(floor ** 2)
    C = np.atleast_2d(C)
    C = (1 - SHRINK) * C + SHRINK * np.diag(np.diag(C))
    sd = np.sqrt(np.diag(C))
    with np.errstate(all="ignore"):
        R = np.where(np.outer(sd, sd) > 0, C / np.outer(sd, sd), 0.0)   # correlaciones
    np.fill_diagonal(R, 1.0)
    sd = np.maximum(sd, floor)            # piso de varianza, conserva correlaciones
    return R * np.outer(sd, sd)


def fit_baseline(frames: np.ndarray, windows: list[np.ndarray], names_all: list[str]) -> Baseline:
    """frames: (N, F) vectores por cuadro con persona presente; windows: medianas de ventana."""
    frames = np.asarray(frames, float)
    cover = (~np.isnan(frames)).mean(axis=0)
    keep = np.where(cover >= MIN_COVERAGE)[0]
    if len(keep) == 0:
        raise ValueError("Calibración sin rasgos válidos (¿no se vio a la persona?)")
    names = [names_all[i] for i in keep]
    X = frames[:, keep]
    med = np.nanmedian(X, axis=0)
    X = np.where(np.isnan(X), med, X)
    floor = np.array([STD_FLOOR.get(n, 1e-3) for n in names])

    mu, C = med, _cov(X, floor)
    for _ in range(2):                    # recorte robusto
        icov = np.linalg.pinv(C)
        D = X - mu
        d2 = np.einsum("ij,jk,ik->i", D, icov, D)
        ok = d2 <= np.quantile(d2, 1 - TRIM)
        mu, C = X[ok].mean(axis=0), _cov(X[ok], floor)
    icov = np.linalg.pinv(C)
    std = np.sqrt(np.diag(C))

    b = Baseline(names, keep, mu, C, icov, std, thr=THR_MIN, n_frames=len(frames))
    if windows:
        dw = np.array([b.distance(w) for w in windows])
        b.thr = max(THR_MIN, THR_MARGIN * float(np.percentile(dw, THR_PERCENTILE)))
    return b
