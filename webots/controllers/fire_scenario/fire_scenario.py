"""FireGuard - superviseur : monde physique, capteurs virtuels, tableau de bord, commandes clavier.

MODE AUTOMATIQUE (au lancement) - scenario de 120 s, enregistre en video :
   0 -  12 s  piece normale (calibration de l'Uno pendant 3 s)
  12 s        depart de feu dans la poubelle
  70 -  95 s  multiprise qui fume, sans flamme  -> attendu : alarme FUMEE, pas de pompe
 100 - 115 s  lampadaire orange (leurre)        -> attendu : pas de pompe
 120 s        resume dans logs/resume.txt, video arretee, simulation en pause

MODE MANUEL - cliquer dans la vue 3D puis appuyer sur une touche :
  F : feu dans la poubelle       1 / 2 / 3 : feu pres de l'etagere / devant le meuble TV / au milieu du salon
  S : multiprise qui fume (marche / arret)    L : lampadaire orange (marche / arret)
  X : arreter la pompe (commande STOP de la Pi)  R : tout remettre a zero   A : relancer le scenario automatique
  P : Raspberry Pi en panne / remise en marche (cas limite : l'Uno doit decider seul)
  W : pompe sans eau / eau revenue (cas limite : la pompe s'arrete apres 30 s, pause 10 s)
Des qu'une touche est utilisee, le scenario automatique s'arrete (et la video aussi).
Chaque evenement important est ecrit dans logs/journal.txt (heure, evenement).

Capteurs virtuels envoyes a l'Uno toutes les 32 ms ("SENS,flamme,fumee,temperature") :
  flamme : 600 au repos, baisse quand la flamme rayonne vers le boitier (1/d^2)
  fumee  : 180 au repos, monte avec la fumee dans la piece
  temperature : 24 degres, monte avec la chaleur du feu (retard de 10 s)
Variables d'environnement (tests) : FIREGUARD_MOVIE=0, FG_FRAMES=1, FG_T_END, FG_SCRIPT="15:F,30:S",
  FG_STOP_AT=270 (arrete la simulation et ecrit logs/journal.txt a cette heure).
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from controller import Keyboard, Supervisor  # noqa: E402
from fg_common import SCENE, log_path  # noqa: E402

T_FIRE, T_SMOLDER, T_SMOLDER_END, T_LAMP, T_LAMP_END = 12.0, 70.0, 95.0, 100.0, 115.0
T_END = float(os.environ.get("FG_T_END", "120"))
RECORD_MOVIE = os.environ.get("FIREGUARD_MOVIE", "1") == "1"
SAVE_FRAMES = os.environ.get("FG_FRAMES", "0") == "1"
STOP_AT = float(os.environ.get("FG_STOP_AT", "0"))
SCRIPT = sorted((float(a), b) for a, b in (x.split(":") for x in os.environ.get("FG_SCRIPT", "").split(",") if x))
FIRE_SPOTS = {"F": tuple(SCENE["fire"]), "1": (1.75, 1.85, 0.0), "2": (0.3, 1.3, 0.0), "3": (-0.5, 1.0, 0.0)}
GREEN, ORANGE, RED, BLUE, GREY, INK = 0x2E7D32, 0xE65100, 0xC62828, 0x1565C0, 0x546E7A, 0x1B2631
random.seed(7)

sup = Supervisor()
ts = int(sup.getBasicTimeStep())
dt = ts / 1000.0
em = sup.getDevice("emitter")
rec = sup.getDevice("receiver"); rec.enable(ts)
kb = sup.getKeyboard(); kb.enable(ts)
overview = sup.getDevice("overview")
if SAVE_FRAMES:
    overview.enable(ts * 62)
    os.makedirs(log_path("frames"), exist_ok=True)

fire = sup.getFromDef("FIRE")
fire_tr, fire_scale, fire_rot = fire.getField("translation"), fire.getField("scale"), fire.getField("rotation")
fire_light = sup.getFromDef("FIRE_LIGHT")
fl_loc, fl_int = fire_light.getField("location"), fire_light.getField("intensity")
lamp_node = sup.getFromDef("LAMP")
lamp_int, lamp_bulb = lamp_node.getField("pointLightIntensity"), lamp_node.getField("bulbColor")
detect_tr = sup.getFromDef("DETECT_T").getField("translation")
detect = sup.getFromDef("DETECT_APP").getField("transparency")
water = sup.getFromDef("WATER_APP").getField("transparency")
water_pitch = sup.getFromDef("WATER_PITCH").getField("rotation")
water_pos = sup.getFromDef("WATER_POS").getField("translation")
water_len = sup.getFromDef("WATER_CYL").getField("height")
pi_ctrl = sup.getFromDef("PI").getField("controller")     # pour simuler une panne de la Pi
smoke = [(sup.getFromDef(f"SMOKE_{k}").getField("translation"), sup.getFromDef(f"SMOKE_{k}").getField("scale"),
          sup.getFromDef(f"SMOKE_APP_{k}").getField("transparency")) for k in range(10)]
NX, NY, NZ = SCENE["nozzle"]
SX, SY, SZ = SCENE["sensor"]
MX, MY, MZ = SCENE["smolder"]

# ---------- etat du monde ----------
mode = "auto"
t_auto0 = 0.0
fire_pos = FIRE_SPOTS["F"]
I, S, heat, fire_out = 0.0, 0.0, 0.0, False
smolder_manual, lamp_manual = False, False
pump, nozzle, uno_alarm, cam_cls = 0, 0.0, "AUTRE", "AUTRE"
uno_p, cam_p, t_out_msg = 0.0, 0.0, -99.0
ev, pump_on_windows = {}, []
smoke_age = [k / 10.0 for k in range(10)]
t_frame, movie_on, keys_prev = 0.0, False, set()
pi_running, water_ok, uno_pi_ok = True, True, True
journal, fire_t0, fire_seen = [], None, set()


def note(t, text):
    """Ajoute une ligne au journal des evenements (preuve des cas limites)."""
    journal.append(f"{t:7.2f} s  {text}")
    print(f"[Journal] {t:.2f} s {text}")


def write_journal():
    open(log_path("journal.txt"), "w").write("FireGuard - journal des evenements\n\n" + "\n".join(journal) + "\n")


def place_fire(p):
    """Deplace le feu et recalcule ce qui en depend (capteur, visee, jet d'eau)."""
    global fire_pos, d2_sensor, true_bearing
    fire_pos = p
    fx, fy, fz = p
    fire_tr.setSFVec3f([fx, fy, fz]); fl_loc.setSFVec3f([fx, fy, fz + 0.6])
    detect_tr.setSFVec3f([fx, fy, fz + 0.6])
    d2_sensor = (fx - SX) ** 2 + (fy - SY) ** 2 + (fz + 0.4 - SZ) ** 2
    true_bearing = math.atan2(fy - NY, fx - NX)
    horiz = math.hypot(fx - NX, fy - NY)
    drop = NZ + 0.05 - (fz + 0.35)
    length = math.hypot(horiz, drop) - 0.16
    water_pitch.setSFRotation([0, 1, 0, math.atan2(drop, horiz)])
    water_pos.setSFVec3f([length / 2, 0, 0]); water_len.setSFFloat(length)


def reset_world():
    global I, S, heat, fire_out, smolder_manual, lamp_manual
    I, S, heat, fire_out, smolder_manual, lamp_manual = 0.0, 0.0, 0.0, False, False, False


def start_fire(spot, t):
    global I, fire_out, fire_t0, fire_seen
    place_fire(FIRE_SPOTS[spot])
    I, fire_out = 0.30, False
    first("feu_depart", t)
    fire_t0, fire_seen = sup.getTime(), set()
    note(fire_t0, f"depart de feu ({'poubelle' if spot == 'F' else 'endroit ' + spot})")


def first(name, t):
    ev.setdefault(name, round(t, 2))


def label(i, text, y, col=INK, size=0.07, x=0.56):
    sup.setLabel(i, text, x, y, size, col, 0.0, "Arial")


def stop_movie():
    global movie_on
    if movie_on:
        movie_on = False
        try:
            sup.movieStopRecording()
        except Exception as e:
            print("[Scenario] video :", e)


def handle_key(k, t):
    """Commandes clavier : passe en mode manuel (sauf A)."""
    global mode, t_auto0, smolder_manual, lamp_manual, ev, pump_on_windows, pi_running, water_ok
    if k == "A":
        reset_world(); em.send("RESET"); mode, t_auto0 = "auto", t
        place_fire(FIRE_SPOTS["F"]); ev, pump_on_windows = {}, []
        print(f"[Scenario] t={t:.1f} s : scenario automatique relance"); return
    if k not in "F123SLXRPW":
        return
    if mode == "auto":
        mode = "manuel"; stop_movie()
        reset_world(); em.send("RESET")
        print(f"[Scenario] t={t:.1f} s : mode manuel")
    if k in FIRE_SPOTS:
        start_fire(k, t); print(f"[Scenario] t={t:.1f} s : feu ({k})")
    elif k == "S":
        smolder_manual = not smolder_manual; print(f"[Scenario] multiprise qui fume : {smolder_manual}")
    elif k == "L":
        lamp_manual = not lamp_manual; print(f"[Scenario] lampadaire : {lamp_manual}")
    elif k == "X":
        em.send("STOP"); print("[Scenario] STOP envoye a l'Uno")
    elif k == "R":
        reset_world(); place_fire(FIRE_SPOTS["F"]); em.send("RESET"); note(t, "remise a zero")
    elif k == "P":
        pi_running = not pi_running
        pi_ctrl.setSFString("pi_camera" if pi_running else "<none>")
        note(t, "Raspberry Pi remise en marche" if pi_running else "PANNE de la Raspberry Pi (plus de camera)")
    elif k == "W":
        water_ok = not water_ok
        note(t, "eau revenue" if water_ok else "PANNE : pompe sans eau (reservoir vide)")
    if k == "X":
        note(t, "commande STOP envoyee a l'Uno (pompe bloquee 30 s)")
    elif k == "S":
        note(t, f"multiprise qui fume : {'debut' if smolder_manual else 'fin'}")
    elif k == "L":
        note(t, f"lampadaire orange : {'allume' if lamp_manual else 'eteint'}")


place_fire(fire_pos)
label(9, "Clavier (cliquer dans la vue 3D) :  F feu   1/2/3 autres feux   S fumee   L lampe   "
         "X stop pompe   P panne Pi   W pompe sans eau   R remise a zero   A auto", 0.965, GREY, 0.05, 0.01)

while sup.step(ts) != -1:
    t = sup.getTime()
    ta = t - t_auto0                                   # temps du scenario automatique
    if RECORD_MOVIE and mode == "auto" and not movie_on and t_auto0 == 0.0 and 0.2 < t < 1.0:
        try:
            sup.movieStartRecording(log_path("fireguard_demo.mp4"), 1280, 720, 0, 90, 1, False)
            movie_on = True
        except Exception as e:
            print("[Scenario] video non enregistree :", e)

    # ---------- clavier (et script de test) ----------
    keys_now, k = set(), kb.getKey()
    while k != -1:
        keys_now.add(k); k = kb.getKey()
    for k in keys_now - keys_prev:                    # seulement les touches qui viennent d'etre enfoncees
        if (k & 0xFF) < 128:
            handle_key(chr(k & 0xFF).upper(), t)
    keys_prev = keys_now
    while SCRIPT and SCRIPT[0][0] <= t:
        handle_key(SCRIPT.pop(0)[1], t)

    # ---------- messages des cartes ----------
    while rec.getQueueLength() > 0:
        m = rec.getString().split(","); rec.nextPacket()
        if m[0] == "UNO":
            new_pump, nozzle, uno_alarm, uno_p = int(m[3]), float(m[4]), m[6], float(m[2])
            if len(m) > 7 and bool(int(m[7])) != uno_pi_ok:
                uno_pi_ok = bool(int(m[7]))
                note(t, "Uno : Pi detectee" if uno_pi_ok else "Uno : Pi absente, decision par les capteurs seuls")
            if new_pump != pump:
                note(t, ("POMPE EN MARCHE" + (f" ({t - fire_t0:.2f} s apres le depart du feu)" if I > 0 and fire_t0 else ""))
                     if new_pump else "pompe arretee")
            if uno_alarm == "FEU" and I > 0 and "uno" not in fire_seen:
                fire_seen.add("uno"); note(t, f"Uno : FEU ({t - fire_t0:.2f} s apres le depart)")
            if new_pump and not pump:
                pump_on_windows.append([ta, None])
            if pump and not new_pump and pump_on_windows:
                pump_on_windows[-1][1] = ta
            pump = new_pump
            if uno_alarm == "FEU" and I > 0:
                first("uno_feu", ta)
            if uno_alarm == "FUMEE" and T_SMOLDER <= ta < T_SMOLDER_END + 5:
                first("uno_fumee_multiprise", ta)
            if pump:
                first("pompe_on", ta)
        elif m[0] == "CAM":
            cam_cls, cam_p = m[1], float(m[2])
            if cam_cls == "FEU" and I > 0:
                first("camera_feu", ta)
                if "cam" not in fire_seen:
                    fire_seen.add("cam"); note(t, f"camera : FEU confirme ({t - fire_t0:.2f} s apres le depart)")
            if cam_cls == "FEU" and I == 0 and "cam_fausse" not in fire_seen:
                fire_seen.add("cam_fausse"); note(t, "camera : FEU alors qu'il n'y a pas de feu (fausse alerte)")
            if cam_cls == "FEU" and T_LAMP <= ta < T_LAMP_END:
                first("camera_feu_sur_lampe", ta)

    # ---------- evenements du scenario automatique ----------
    if mode == "auto":
        if ta >= T_FIRE and I == 0.0 and not fire_out:
            start_fire("F", ta)
        smolder = T_SMOLDER <= ta < T_SMOLDER_END
        lamp = T_LAMP <= ta < T_LAMP_END
    else:
        smolder, lamp = smolder_manual, lamp_manual

    # ---------- feu ----------
    aimed = abs(nozzle - true_bearing) < math.radians(5)
    if I > 0 and not fire_out:
        if pump and aimed and water_ok:
            I -= 0.06 * dt; first("eau_sur_feu", ta)
        else:
            I = min(1.0, I + 0.035 * dt)
        if I <= 0.03:
            I, fire_out, t_out_msg = 0.0, True, t; first("feu_eteint", ta)
            note(t, f"feu eteint ({t - fire_t0:.2f} s apres le depart)")
    flick = 1.0 + 0.08 * math.sin(t * 23.0) + 0.05 * random.uniform(-1, 1)
    if I > 0:
        s = 0.35 + 0.9 * I
        fire_scale.setSFVec3f([s, s, s * flick]); fire_rot.setSFRotation([0, 0, 1, 0.08 * math.sin(t * 3.1)])
        fl_int.setSFFloat(2.5 * I * flick)
    else:
        fire_scale.setSFVec3f([0.001] * 3); fl_int.setSFFloat(0.0)

    # ---------- fumee, chaleur, eau, lampe, zone detectee ----------
    S += (0.045 * I + (0.05 if smolder else 0.0) - 0.025 * S) * dt
    S = max(0.0, min(1.0, S))
    heat += ((16.0 * I) - heat) / 10.0 * dt
    src = (fire_pos[0], fire_pos[1], fire_pos[2] + 0.9) if (I > 0 or not smolder) else (MX, MY, MZ + 0.15)
    for kk, (tr, sc, tp) in enumerate(smoke):
        smoke_age[kk] = (smoke_age[kk] + dt / 6.0) % 1.0
        a = smoke_age[kk]
        if S > 0.02:
            tr.setSFVec3f([src[0] + 0.5 * a * math.sin(kk), src[1] - 0.3 * a, src[2] + 1.6 * a])
            sc.setSFVec3f([0.5 + 1.6 * a] * 3)
            tp.setSFFloat(1.0 - min(0.9, 2.4 * S) * (1.0 - 0.8 * a) * min(1.0, a * 5))
        else:
            sc.setSFVec3f([0.001] * 3); tp.setSFFloat(1.0)
    water.setSFFloat(0.3 if (pump and water_ok) else 1.0)
    lamp_int.setSFFloat(2.0 if lamp else 0.0)
    lamp_bulb.setSFColor([1.0, 0.55, 0.2] if lamp else [0.9, 0.88, 0.8])
    detect.setSFFloat(0.82 if (cam_cls == "FEU" and I > 0) else 1.0)

    # ---------- capteurs virtuels -> Uno ----------
    flame_dev = min(0.9, 2.2 * I / d2_sensor) * 1023 + (0.04 * 1023 if lamp else 0)
    flame = int(max(0, 600 - flame_dev + random.gauss(0, 4)))
    smoke_adc = int(min(1023, 180 + 620 * S + random.gauss(0, 3)))
    temp = round(24.0 + heat + random.gauss(0, 0.05), 1)
    em.send(f"SENS,{flame},{smoke_adc},{temp}")

    # ---------- tableau de bord ----------
    def col(c):
        return RED if c.startswith("FEU") else ORANGE if c == "FUMEE" else GREEN
    cam_txt = "FEU" if cam_cls == "FEU" else "FEU ?" if cam_cls == "FEU?" else cam_cls
    label(0, "FIREGUARD  -  surveillance incendie", 0.015, INK, 0.075)
    label(1, f"mode {'automatique' if mode == 'auto' else 'manuel'}   t = {t:5.1f} s", 0.055, GREY, 0.06)
    if not pi_running:
        label(2, "●  Camera (Raspberry Pi) :  HORS LIGNE (panne)", 0.10, GREY)
    else:
        label(2, f"●  Camera (Raspberry Pi) :  {cam_txt}  {cam_p * 100:3.0f} %", 0.10, col(cam_cls))
    label(3, f"●  Capteurs (Arduino Uno) :  {uno_alarm}  {uno_p * 100:3.0f} %", 0.14, col(uno_alarm))
    label(4, f"●  Pompe :  {'EN MARCHE' if pump else 'arret'}{'  (PAS D EAU !)' if not water_ok else ''}", 0.18,
          ORANGE if not water_ok else BLUE if pump else GREY)
    label(5, f"●  Buse :  {math.degrees(nozzle):+.0f} deg", 0.22, BLUE if pump else GREY)
    phase = ("Feu en cours" if I > 0 else "Multiprise qui fume (sans flamme)" if smolder else
             "Lampadaire orange (leurre)" if lamp else "Piece normale")
    label(6, f"Situation : {phase}", 0.265, INK, 0.06)
    if pump or (I > 0 and cam_cls == "FEU"):
        alert, acol = "ALERTE INCENDIE  -  EXTINCTION EN COURS", RED
    elif t - t_out_msg < 5.0:
        alert, acol = "INCENDIE MAITRISE", GREEN
    elif uno_alarm == "FUMEE":
        alert, acol = "ATTENTION : FUMEE DETECTEE", ORANGE
    else:
        alert, acol = " ", INK
    label(7, alert, 0.88, acol, 0.11, 0.28)

    if STOP_AT and t >= STOP_AT:                      # fin d'un test automatique
        note(t, "fin du test"); write_journal()
        sup.simulationSetMode(Supervisor.SIMULATION_MODE_PAUSE)
        STOP_AT = 0.0
    if SAVE_FRAMES and t - t_frame >= 2.0:
        t_frame = t
        overview.saveImage(os.path.join(log_path("frames"), f"vue_{t:06.1f}.jpg"), 85)

    # ---------- fin du scenario automatique ----------
    if mode == "auto" and ta >= T_END:
        def pump_in(a, b):
            return sum(1 for s0, e in pump_on_windows if s0 < b and (e is None or e > a))
        lines = ["FireGuard - resume de la simulation Webots", ""]
        for name, val in sorted(ev.items(), key=lambda kv: kv[1]):
            lines.append(f"{name:26s} {val:7.2f} s")
        if "feu_depart" in ev and "pompe_on" in ev:
            lines.append(f"\nLatence depart du feu -> pompe : {ev['pompe_on'] - ev['feu_depart']:.2f} s")
        if "camera_feu" in ev and "feu_depart" in ev:
            lines.append(f"Latence depart du feu -> camera FEU : {ev['camera_feu'] - ev['feu_depart']:.2f} s")
        lines.append(f"Marches de pompe pendant la multiprise qui fume : {pump_in(T_SMOLDER, T_SMOLDER_END + 5)} (attendu 0)")
        lines.append(f"Marches de pompe pendant le lampadaire orange : {pump_in(T_LAMP, T_LAMP_END + 3)} (attendu 0)")
        lines.append(f"Feu eteint : {'oui' if 'feu_eteint' in ev else 'non'}")
        open(log_path("resume.txt"), "w").write("\n".join(lines) + "\n")
        write_journal()
        print("\n".join(lines))
        if movie_on:
            stop_movie()
            while not sup.movieIsReady() and sup.step(ts) != -1:
                pass
            print("[Scenario] video :", log_path("fireguard_demo.mp4"), "echec" if sup.movieFailed() else "ok")
        mode = "manuel"
        label(1, "scenario termine - mode manuel (touches ci-dessous)", 0.055, GREY, 0.06)
        print("[Scenario] scenario termine : le mode manuel reste actif (touches F, 1, 2, 3, S, L, X, R, A)")
