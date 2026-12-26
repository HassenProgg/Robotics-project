"""FireGuard - Raspberry Pi + camera (niveau Fog) dans Webots.

Toutes les 0,5 s :
  1. image camera 192x192 -> image entiere reduite a 96x96 + 9 zones de 96x96
     (fenetre glissante : un petit feu au loin occupe peu de place dans l'image entiere) ;
  2. le CNN (FEU / FUMEE / AUTRE) classe chaque zone ; on garde la zone la plus "FEU" ;
  3. vote : FEU sur 3 images de suite -> "CAM,FEU,proba,relevement" envoye a l'Uno ;
  4. le relevement (angle gauche/droite du feu) sert a orienter la buse d'eau.
Equivalent reel : meme code sur la Pi, l'envoi passe par le port serie USB.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import numpy as np  # noqa: E402
from controller import Robot  # noqa: E402
from fg_common import CLASSES, Timer, VisionModel, fire_pixels, log_path  # noqa: E402

PERIOD = 0.5          # s entre deux analyses
SEUIL_FEU = 0.60      # proba FEU minimale d'une zone
SEUIL_FUMEE = 0.60
VOTE = 3              # images FEU de suite avant d'alerter
SAVE_EVERY = 4.0      # s entre deux images sauvegardees (logs/camera)
PITCH = 0.33          # inclinaison de la camera vers le bas (rad), mesuree a l'installation

robot = Robot()
ts = int(robot.getBasicTimeStep())
cam = robot.getDevice("camera")
cam.enable(ts * 16)
em = robot.getDevice("emitter")
rec = robot.getDevice("receiver")
rec.enable(ts)
W, H = cam.getWidth(), cam.getHeight()
HFOV = cam.getFov()
model = VisionModel()
os.makedirs(log_path("camera"), exist_ok=True)
log = open(log_path("pi_camera.csv"), "w")
log.write("t,classe,proba,p_autre,p_fumee,p_feu,zone,relevement_rad,feu_confirme,inference_ms\n")
print(f"[Pi] camera {W}x{H}, champ {HFOV:.2f} rad, modele {len(model.arch)} convolutions")

feu_suite, t_next, t_save = 0, 1.0, 0.0
while robot.step(ts) != -1:
    while rec.getQueueLength() > 0:
        rec.nextPacket()           # la Pi n'a besoin d'aucun message ici
    t = robot.getTime()
    if t < t_next:
        continue
    t_next = t + PERIOD
    img = np.frombuffer(cam.getImage(), np.uint8).reshape(H, W, 4)[..., [2, 1, 0]]   # BGRA -> RGB

    tm = Timer()
    full = img.reshape(96, H // 96, 96, W // 96, 3).mean(axis=(1, 3)).astype(np.uint8)
    windows = [("image", full, (0, 0, W, H))]
    for r in range(3):
        for c in range(3):
            y0, x0 = r * 48, c * 48
            windows.append((f"z{r}{c}", img[y0:y0 + 96, x0:x0 + 96], (x0, y0, 96, 96)))
    probs = [model.predict(wimg) for _, wimg, _ in windows]
    ms = tm.ms()

    i_feu = int(np.argmax([p[2] for p in probs]))
    i_fum = int(np.argmax([p[1] for p in probs]))
    p_full = probs[0]
    if probs[i_feu][2] >= SEUIL_FEU and fire_pixels(windows[i_feu][1]).mean() > 0.01:
        cls, p, zone = "FEU", probs[i_feu][2], windows[i_feu][0]
    elif probs[i_fum][1] >= SEUIL_FUMEE:
        cls, p, zone = "FUMEE", probs[i_fum][1], windows[i_fum][0]
    else:
        cls, p, zone = "AUTRE", p_full[0], "image"

    # relevement : centre des pixels couleur flamme (sinon centre de la zone)
    bearing = 0.0
    if cls == "FEU":
        x0, y0, w, h = windows[i_feu][2]
        m = fire_pixels(img[y0:y0 + h, x0:x0 + w])
        ys, xs = np.nonzero(m)
        cx = x0 + (xs.mean() if m.any() else w / 2)
        cy = y0 + (ys.mean() if m.any() else h / 2)
        # rayon du pixel dans le repere camera (x devant, y a gauche, z en haut), puis inclinaison de la camera
        u = (W / 2 - cx) / (W / 2) * math.tan(HFOV / 2)
        vv = (H / 2 - cy) / (H / 2) * math.tan(HFOV / 2) * H / W
        bearing = math.atan2(u, math.cos(PITCH) + math.sin(PITCH) * vv)

    feu_suite = feu_suite + 1 if cls == "FEU" else 0
    confirme = feu_suite >= VOTE
    em.send(f"CAM,{'FEU' if confirme else ('FEU?' if cls == 'FEU' else cls)},{p:.3f},{bearing:.4f}")
    log.write(f"{t:.2f},{cls},{p:.3f},{p_full[0]:.3f},{p_full[1]:.3f},{p_full[2]:.3f},{zone},{bearing:.4f},{int(confirme)},{ms:.1f}\n")
    log.flush()
    if t - t_save >= SAVE_EVERY:
        t_save = t
        cam.saveImage(os.path.join(log_path("camera"), f"cam_{t:06.1f}.png"), 100)
