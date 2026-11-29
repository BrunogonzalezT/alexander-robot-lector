#!/usr/bin/env python3
"""En la mp1: ¿el .nb carga en la NPU? Motor, entradas/salidas y ms por inferencia.

    python3 scripts/probar_nb.py models/yolo26_320_qdq_int8_od_coco_80.nb
Debe decir STAI_MPU_OVX_NPU_ENGINE y una salida [1, 84, N] (o [1, N, 84]).
"""
import sys
import time

import numpy as np
from stai_mpu import stai_mpu_network

for path in sys.argv[1:]:
    t = time.time()
    n = stai_mpu_network(model_path=path, use_hw_acceleration=True)
    print(f"\n== {path}\n  carga {time.time() - t:.1f} s | motor {n.get_backend_engine()}")
    ii, oo = n.get_input_infos(), n.get_output_infos()
    for nom, xs in (("entrada", ii), ("salida", oo)):
        for x in xs:
            q = ""
            try:
                q = f" escala {x.get_scale()} zp {x.get_zero_point()}"
            except Exception:
                pass
            print(f"  {nom} {list(x.get_shape())} {np.dtype(x.get_dtype())}{q}")
    s, dt = list(ii[0].get_shape()), np.dtype(ii[0].get_dtype())
    x = np.random.randint(0, 255, s).astype(dt) if dt.kind in "iu" else np.random.rand(*s).astype(np.float32)
    ms = []
    for _ in range(22):
        n.set_input(0, x)
        t = time.perf_counter()
        n.run()
        ms.append((time.perf_counter() - t) * 1000)
    ms = ms[2:]
    print(f"  inferencia p50 {np.median(ms):.1f} ms, p95 {np.percentile(ms, 95):.1f} ms (20 corridas)")
