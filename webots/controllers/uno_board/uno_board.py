"""FireGuard - Arduino Uno (niveau Edge) dans Webots.

Meme logique que sketch.ino :
  - capteurs lus toutes les 100 ms (flamme A0, fumee A1), temperature toutes les 2 s ;
  - calibration 3 s, fenetre de 2 s, 6 caracteristiques, quantification int8 ;
  - reseau int8 6-12-3 (model.h, identique au bit pres a la carte) toutes les 0,5 s ;
  - pompe : FEU >= 0,8 trois fois de suite, ou une fois si la camera a confirme ;
    arret apres 10 s sans feu, 30 s maximum puis 10 s de pause.
En plus dans la simulation : la buse tourne vers le relevement envoye par la Pi.
Securite (cas limites) :
  - Pi en panne : si aucun message CAM depuis 2 s, l'Uno decide seul (FEU 3 fois de suite)
    et tourne la buse vers sa position de repli (zone a risque reglee a l'installation) ;
  - STOP de la Pi : pompe bloquee 30 s ;
  - pompe en marche 30 s au maximum, puis 10 s de pause (evite de vider le reservoir).
Les valeurs des capteurs viennent du superviseur (capteurs virtuels).
"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from controller import Robot  # noqa: E402
from fg_common import CLASSES, PROJECT, SCENE, UnoModel, log_path  # noqa: E402
from controller import Speaker  # noqa: E402

N = 20
SEUIL_PROBA_FEU, FEU_DE_SUITE, SEUIL_PROBA_ALARME = 0.80, 3, 0.60
ARRET_SANS_FEU, MARCHE_MAX, PAUSE_APRES_MAX = 10.0, 30.0, 10.0
CAM_VALIDE = 1.5      # s : un CAM,FEU reste valable 1,5 s
PI_TIMEOUT = 2.0      # s sans message CAM -> la Pi est consideree en panne
# position de repli de la buse (sans la Pi) : vers la zone a risque (la poubelle), reglee a l'installation
REPLI = math.atan2(SCENE["fire"][1] - SCENE["nozzle"][1], SCENE["fire"][0] - SCENE["nozzle"][0])

robot = Robot()
ts = int(robot.getBasicTimeStep())
rec = robot.getDevice("receiver"); rec.enable(ts)
em = robot.getDevice("emitter")
motor = robot.getDevice("nozzle_motor"); motor.setVelocity(1.2); motor.setPosition(0.0)
pos = robot.getDevice("nozzle_sensor"); pos.enable(ts)
led = robot.getDevice("alarm_led")
spk = robot.getDevice("alarm_speaker")
SIREN = os.path.join(PROJECT, "sounds", "siren.wav")
BEEP = os.path.join(PROJECT, "sounds", "beep.wav")
try:                                  # voix francaise (contourne setLanguage() de Webots qui appelle la mauvaise fonction)
    from controller.wb import wb
    wb.wb_speaker_set_language(spk._tag, b"fr-FR")
except Exception as e:
    print("[Uno] voix francaise indisponible :", e)
sound_now = None                      # "FEU", "FUMEE" ou None


def set_sound(kind, t):
    """Sirene pour FEU, bips pour FUMEE, annonce vocale a chaque changement."""
    global sound_now
    if kind == sound_now:
        return
    try:
        spk.stop()
        if kind == "FEU":
            Speaker.playSound(spk, spk, SIREN, 0.55, 1.0, 0.0, True)
            spk.speak("Alerte incendie ! Extinction en cours.", 1.0)
        elif kind == "FUMEE":
            Speaker.playSound(spk, spk, BEEP, 0.6, 1.0, 0.0, True)
            spk.speak("Attention, fumée détectée.", 1.0)
        elif sound_now == "FEU":
            spk.speak("Incendie maîtrisé.", 1.0)
    except Exception as e:
        print("[Uno] son indisponible :", e)
    print(f"[Uno] t={t:.1f} s alarme sonore : {kind or 'arret'}")
    sound_now = kind
model = UnoModel()
ok = model.self_test()
print("[Uno] FireGuard v1 - modele int8 6-12-3 :", "AUTO-TEST OK (C = Python)" if ok else "AUTO-TEST ECHEC")

log = open(log_path("uno_board.csv"), "w")
log.write("t,flamme_dev,fumee_hausse,temp,classe,proba,pompe,camera,buse_rad,inference_us,pi_ok\n")

flame_buf, smoke_buf = [0] * N, [0] * N
idx, full = 0, False
flame_base = smoke_base = temp_base = None
temp_hist, temp_now = [], None
raw = {"flame": 512, "smoke": 200, "temp": 24.0}
cam = {"cls": "AUTRE", "t": -99.0, "bearing": 0.0}
t_sample = t_dht = t_infer = 0.0
fire_count, pump_on, t_pump_on, t_last_fire, pause_until = 0, False, 0.0, -99.0, 0.0
target = 0.0
t_cam_msg, pi_ok = 0.0, True              # dernier message recu de la Pi


def set_pump(on, t):
    global pump_on, t_pump_on
    if on and not pump_on:
        t_pump_on = t
    pump_on = on


def clip1(v):
    return max(-1.0, min(1.0, v))


def features():
    dev = [abs(f - flame_base) for f in flame_buf]
    rise = [max(0.0, s - smoke_base) for s in smoke_buf]
    oldest, newest = smoke_buf[idx], smoke_buf[(idx + N - 1) % N]
    t0 = 0.0 if temp_now is None else temp_now - temp_base
    t10 = temp_now - temp_hist[0] if len(temp_hist) >= 5 else 0.0
    return [clip1(sum(dev) / N / 1023.0), clip1(max(dev) / 1023.0), clip1(sum(rise) / N / 1023.0),
            clip1((newest - oldest) / 1023.0), clip1(t0 / 50.0), clip1(t10 / 10.0)]


while robot.step(ts) != -1:
    t = robot.getTime()
    while rec.getQueueLength() > 0:
        msg = rec.getString().split(","); rec.nextPacket()
        if msg[0] == "SENS":
            raw = {"flame": int(msg[1]), "smoke": int(msg[2]), "temp": float(msg[3])}
        elif msg[0] == "CAM":
            t_cam_msg = t
            if msg[1] == "FEU":
                cam = {"cls": "FEU", "t": t, "bearing": float(msg[3])}
            elif t - cam["t"] > CAM_VALIDE:
                cam["cls"] = msg[1]
        elif msg[0] == "STOP":
            set_pump(False, t); pause_until = t + 30.0
        elif msg[0] == "RESET":                          # remise a zero (touche R du superviseur)
            set_pump(False, t); pause_until, fire_count, t_last_fire = 0.0, 0, -99.0
            cam = {"cls": "AUTRE", "t": -99.0, "bearing": 0.0}; target = 0.0

    if t - t_sample >= 0.1:                              # analogRead() toutes les 100 ms
        t_sample = t
        flame_buf[idx], smoke_buf[idx] = raw["flame"], raw["smoke"]
        idx = (idx + 1) % N
        full = full or idx == 0
    if t - t_dht >= 2.0:                                 # DHT toutes les 2 s
        t_dht = t
        temp_now = raw["temp"]
        temp_base = temp_now if temp_base is None else temp_base
        temp_hist = (temp_hist + [temp_now])[-5:]
    if flame_base is None and full and t >= 3.0:        # calibration
        flame_base, smoke_base = sum(flame_buf) / N, sum(smoke_buf) / N
        print(f"[Uno] depart : flamme={flame_base:.0f} fumee={smoke_base:.0f}")

    if flame_base is not None and t - t_infer >= 0.5:   # prediction toutes les 0,5 s
        t_infer = t
        pi_now = t - t_cam_msg < PI_TIMEOUT             # chien de garde : la Pi repond-elle ?
        if pi_now != pi_ok:
            print(f"[Uno] t={t:.1f} s Pi {'revenue' if pi_now else 'en panne : decision par les capteurs seuls'}")
            pi_ok = pi_now
        f = features()
        t0 = time.perf_counter()
        c, out = model.predict_q(UnoModel.quantize(f))
        us = (time.perf_counter() - t0) * 1e6
        p = model.proba(out)
        feu_sur = c == 2 and p[2] >= SEUIL_PROBA_FEU
        fire_count = fire_count + 1 if feu_sur else 0
        cam_feu = cam["cls"] == "FEU" and t - cam["t"] <= CAM_VALIDE
        if feu_sur or (pump_on and cam_feu):             # on continue d'arroser tant que la camera voit le feu
            t_last_fire = t
        if not pump_on and t >= pause_until and (fire_count >= FEU_DE_SUITE or (feu_sur and cam_feu)):
            set_pump(True, t); print(f"[Uno] t={t:.1f} s POMPE ON")
        if pump_on and t - t_pump_on > MARCHE_MAX:
            set_pump(False, t); pause_until = t + PAUSE_APRES_MAX
        elif pump_on and t - t_last_fire > ARRET_SANS_FEU:
            set_pump(False, t); print(f"[Uno] t={t:.1f} s POMPE OFF (plus de feu)")
        cr = c if p[c] >= SEUIL_PROBA_ALARME else 0
        led.set(1 if (cr != 0 or pump_on) else 0)
        set_sound("FEU" if (pump_on or cr == 2) else "FUMEE" if cr == 1 else None, t)
        if cam_feu:
            target = max(-1.1, min(1.1, cam["bearing"]))
        elif pump_on and not pi_ok:                      # pas de camera : position de repli
            target = REPLI
        elif not pump_on and t - cam["t"] > 8.0:
            target = 0.0
        motor.setPosition(target)
        angle = pos.getValue()
        if math.isnan(angle):
            angle = 0.0
        em.send(f"UNO,{CLASSES[c]},{p[c]:.3f},{int(pump_on)},{angle:.4f},{us:.0f},{CLASSES[cr]},{int(pi_ok)}")
        log.write(f"{t:.2f},{f[1]:.3f},{f[2]:.3f},{temp_now:.1f},{CLASSES[c]},{p[c]:.3f},{int(pump_on)},"
                  f"{cam['cls'] if cam_feu else '-'},{angle:.3f},{us:.0f},{int(pi_ok)}\n")
        log.flush()
