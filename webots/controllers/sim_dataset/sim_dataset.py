"""FireGuard - capture d'images de simulation pour completer l'entrainement du modele camera.

Une camera 96x96 (champ 0,5 rad = une zone de la camera de la Pi) est placee au hasard
dans la piece et visee :
  - FEU   : sur un feu place au hasard (taille et position variables) ;
  - FUMEE : sur une colonne de fumee sans flamme ;
  - AUTRE : sur un point quelconque de la piece (lampe orange allumee dans 30 % des cas).
Les etiquettes sont exactes par construction. Sortie : logs/sim_dataset.npz (+ apercus PNG).
Variables : FG_N (images par classe, 450), FG_SEED (graine, 1).
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import numpy as np  # noqa: E402
from controller import Supervisor  # noqa: E402
from fg_common import SCENE, log_path  # noqa: E402

N_PER = int(os.environ.get("FG_N", "450"))
rng = random.Random(int(os.environ.get("FG_SEED", "1")))
OUT = os.environ.get("FG_OUT", "sim_dataset.npz")

sup = Supervisor()
ts = int(sup.getBasicTimeStep())
cam = sup.getDevice("capture"); cam.enable(ts)
capcam = sup.getFromDef("CAPCAM")
c_tr, c_rot = capcam.getField("translation"), capcam.getField("rotation")
fire = sup.getFromDef("FIRE")
f_tr, f_sc, f_rot = fire.getField("translation"), fire.getField("scale"), fire.getField("rotation")
fl = sup.getFromDef("FIRE_LIGHT")
fl_loc, fl_int = fl.getField("location"), fl.getField("intensity")
lamp_node = sup.getFromDef("LAMP")
lamp_int, lamp_bulb = lamp_node.getField("pointLightIntensity"), lamp_node.getField("bulbColor")
smoke = [(sup.getFromDef(f"SMOKE_{k}").getField("translation"), sup.getFromDef(f"SMOKE_{k}").getField("scale"),
          sup.getFromDef(f"SMOKE_APP_{k}").getField("transparency")) for k in range(10)]
LX, LY, LZ = SCENE["lamp"]
LZ += 1.5                              # ampoule du lampadaire


def look_at(src, dst):
    d = np.array(dst) - np.array(src)
    yaw, pitch = math.atan2(d[1], d[0]), math.atan2(-d[2], math.hypot(d[0], d[1]))
    cz, sz, cy, sy = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    R = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    ang = math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2)))
    if ang < 1e-9:
        return [0, 0, 1, 0]
    ax = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(ang))
    return [float(ax[0]), float(ax[1]), float(ax[2]), ang]


def hide_all():
    f_sc.setSFVec3f([0.001] * 3); fl_int.setSFFloat(0.0)
    for tr, sc, tp in smoke:
        sc.setSFVec3f([0.001] * 3); tp.setSFFloat(1.0)


def smoke_column(base, opacity, n=10):
    for k, (tr, sc, tp) in enumerate(smoke[:n]):
        a = k / max(1, n - 1)
        tr.setSFVec3f([base[0] + rng.uniform(-0.25, 0.25), base[1] + rng.uniform(-0.25, 0.25), base[2] + 0.2 + 1.8 * a])
        sc.setSFVec3f([0.4 + 1.2 * a] * 3)
        tp.setSFFloat(1.0 - opacity * (1.0 - 0.6 * a))


FREE_ZONES = [((0.9, 2.2), (0.5, 1.6)),      # coin poubelle / cartons
              ((-2.5, -1.9), (0.3, 2.0)),    # le long du mur gauche
              ((-1.3, 0.6), (1.2, 1.8)),     # devant le meuble TV
              ((0.9, 2.5), (-1.6, -1.0))]    # entre le canape et la porte
X, Y = [], []
os.makedirs(log_path("simdata"), exist_ok=True)
sup.step(ts)
for i in range(3 * N_PER):
    mode = i % 3                      # 0 AUTRE, 1 FUMEE, 2 FEU
    hide_all()
    lamp = rng.random() < 0.3
    lamp_int.setSFFloat(2.0 if lamp else 0.0)
    lamp_bulb.setSFColor([1.0, 0.55, 0.2] if lamp else [0.9, 0.88, 0.8])
    cpos = [rng.uniform(-2.9, -0.3), rng.uniform(-2.2, 2.2), rng.uniform(1.3, 2.7)]
    if mode == 2:
        zx, zy = rng.choice(FREE_ZONES)
        fp = [rng.uniform(*zx), rng.uniform(*zy), rng.uniform(0.0, 0.45)]
        I = rng.uniform(0.25, 1.0)
        s = 0.35 + 0.9 * I
        f_tr.setSFVec3f(fp); f_sc.setSFVec3f([s, s, s * rng.uniform(0.9, 1.1)])
        f_rot.setSFRotation([0, 0, 1, rng.uniform(-0.6, 0.6)])
        fl_loc.setSFVec3f([fp[0], fp[1], fp[2] + 0.6]); fl_int.setSFFloat(2.5 * I)
        if rng.random() < 0.5:
            smoke_column([fp[0], fp[1], fp[2] + 0.8 * s], rng.uniform(0.2, 0.6))
        target = [fp[0], fp[1], fp[2] + rng.uniform(0.2, 0.7) * s * 1.1]
    elif mode == 1:
        zx, zy = rng.choice(FREE_ZONES)
        sp = [rng.uniform(*zx), rng.uniform(*zy), rng.uniform(0.0, 0.5)]
        smoke_column(sp, rng.uniform(0.45, 0.9))
        target = [sp[0], sp[1], sp[2] + rng.uniform(0.6, 1.6)]
    else:
        if lamp and rng.random() < 0.5:
            target = [LX, LY, LZ]
        else:
            target = [rng.uniform(-2.5, 3.0), rng.uniform(-2.5, 2.5), rng.uniform(0.0, 2.5)]
    target = [c + rng.uniform(-0.15, 0.15) for c in target]
    if math.dist(cpos, target) < 1.2:                   # trop pres : on recule la camera
        d = np.array(cpos) - np.array(target)
        cpos = list(np.array(target) + d / (np.linalg.norm(d) + 1e-6) * 1.6)
        cpos[2] = min(2.8, max(0.3, cpos[2]))
    c_tr.setSFVec3f([float(c) for c in cpos]); c_rot.setSFRotation(look_at(cpos, target))
    sup.step(ts); sup.step(ts)
    img = np.frombuffer(cam.getImage(), np.uint8).reshape(96, 96, 4)[..., [2, 1, 0]].copy()
    X.append(img); Y.append(mode)
    if i < 30:
        cam.saveImage(log_path(f"simdata/{['AUTRE', 'FUMEE', 'FEU'][mode]}_{i:03d}.png"), 100)
    if i % 150 == 0:
        print(f"[capture] {i}/{3 * N_PER}")

np.savez_compressed(log_path(OUT), x=np.stack(X), y=np.array(Y))
print("[capture] termine :", log_path(OUT), len(X), "images")
sup.simulationQuit(0)
