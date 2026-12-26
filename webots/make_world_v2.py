"""Genere le monde Webots FireGuard v2 (salon realiste, objets Webots officiels).

Usage : python3 make_world_v2.py project/worlds/fireguard.wbt [capture]
Les objets (murs, fenetre, porte, canape...) sont des PROTO officiels de Webots R2027a :
Webots les telecharge depuis GitHub au premier lancement (connexion Internet necessaire une fois).
"""
import json
import math
import os
import sys

import numpy as np

OUT = sys.argv[1] if len(sys.argv) > 1 else "worlds/fireguard.wbt"
CAPTURE = len(sys.argv) > 2 and sys.argv[2] == "capture"
R = "https://raw.githubusercontent.com/cyberbotics/webots/R2027a/projects"

FIRE_POS = (1.6, 0.9, 0.4)        # dessus de la poubelle metallique
CAM_POS = (-2.93, 0.0, 2.30)      # camera murale (Raspberry Pi)
NOZZLE_POS = (-2.93, 0.0, 1.95)   # buse d'eau (pilotee par l'Uno)
SENSOR_POS = (1.0, 2.37, 0.97)    # boitier capteurs (Uno) sur l'etagere
SMOLDER_POS = (0.65, 2.3, 0.03)   # multiprise sous l'etagere (scenario fumee)
LAMP_POS = (2.75, 1.6, 0.0)       # lampadaire pres de la plante (leurre orange)
VIEW_POS = (-2.55, -2.35, 2.35)
VIEW_TARGET = (0.9, 0.9, 0.55)
H = 2.8                            # hauteur sous plafond
WATER_LEN = math.sqrt((FIRE_POS[0] - NOZZLE_POS[0]) ** 2 + (FIRE_POS[1] - NOZZLE_POS[1]) ** 2
                      + (NOZZLE_POS[2] + 0.05 - FIRE_POS[2] - 0.35) ** 2) - 0.16
WATER_PITCH = math.atan2(NOZZLE_POS[2] + 0.05 - (FIRE_POS[2] + 0.35),
                         math.hypot(FIRE_POS[0] - NOZZLE_POS[0], FIRE_POS[1] - NOZZLE_POS[1]))

PROTOS = ["objects/backgrounds/protos/TexturedBackground", "objects/backgrounds/protos/TexturedBackgroundLight",
          "objects/floors/protos/Floor", "objects/apartment_structure/protos/Wall",
          "objects/apartment_structure/protos/Window", "objects/apartment_structure/protos/Door",
          "objects/apartment_structure/protos/Ceiling", "objects/apartment_structure/protos/Radiator",
          "objects/lights/protos/CeilingLight", "objects/lights/protos/FloorLight",
          "objects/living_room_furniture/protos/Sofa", "objects/living_room_furniture/protos/Armchair",
          "objects/living_room_furniture/protos/Carpet", "objects/tables/protos/Table",
          "objects/chairs/protos/WoodenChair", "objects/plants/protos/PottedTree",
          "objects/paintings/protos/LandscapePainting", "objects/paintings/protos/PortraitPainting",
          "objects/television/protos/Television", "objects/school_furniture/protos/Book",
          "appearances/protos/Parquetry", "appearances/protos/Roughcast", "appearances/protos/BrushedAluminium",
          "appearances/protos/PaintedWood"]


def axis_angle(yaw, pitch):
    cz, sz, cy, sy = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    Rm = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    ang = math.acos(max(-1.0, min(1.0, (np.trace(Rm) - 1) / 2)))
    if ang < 1e-9:
        return "0 0 1 0"
    ax = np.array([Rm[2, 1] - Rm[1, 2], Rm[0, 2] - Rm[2, 0], Rm[1, 0] - Rm[0, 1]]) / (2 * math.sin(ang))
    return f"{ax[0]:.6f} {ax[1]:.6f} {ax[2]:.6f} {ang:.6f}"


def look_at(src, dst):
    d = np.array(dst) - np.array(src)
    return axis_angle(math.atan2(d[1], d[0]), math.atan2(-d[2], math.hypot(d[0], d[1])))


def v(p):
    return " ".join(f"{c:g}" for c in p)


def yaw(a):
    return f"0 0 1 {a:.6f}"


def solid(name, pos, geom, app, rot="0 0 1 0"):
    return f"""Solid {{
  translation {v(pos)}
  rotation {rot}
  children [ Shape {{ appearance {app} geometry {geom} }} ]
  name "{name}"
}}
"""


def pbr(col, rough=0.8, metal=0.0, extra=""):
    return f"PBRAppearance {{ baseColor {v(col)} roughness {rough} metalness {metal} {extra}}}"


def quad(w, h, angle, app):
    return f"""      Transform {{
        rotation 0 0 1 {angle:.4f}
        children [
          Shape {{
            appearance {app}
            geometry IndexedFaceSet {{
              coord Coordinate {{ point [ {-w/2:g} 0 0, {w/2:g} 0 0, {w/2:g} 0 {h:g}, {-w/2:g} 0 {h:g} ] }}
              texCoord TextureCoordinate {{ point [ 0 0, 1 0, 1 1, 0 1 ] }}
              coordIndex [ 0 1 2 3 -1 3 2 1 0 -1 ]
              texCoordIndex [ 0 1 2 3 -1 3 2 1 0 -1 ]
            }}
          }}
        ]
      }}
"""


def fire_app(i):
    url = f'"../textures/fire_{i}.png"'
    return (f"PBRAppearance {{ baseColor 1 1 1 baseColorMap ImageTexture {{ url [ {url} ] }} "
            f"emissiveColorMap ImageTexture {{ url [ {url} ] }} emissiveIntensity 2.2 roughness 1 metalness 0 }}")


W = []
W.append("#VRML_SIM R2027a utf8\n\n" + "".join(f'EXTERNPROTO "{R}/{p}.proto"\n' for p in PROTOS))
W.append(f"""
WorldInfo {{
  info [ "FireGuard - detection d'incendie TinyML (camera + capteurs) et extinction automatique" ]
  title "FireGuard"
  basicTimeStep 32
}}
Viewpoint {{
  orientation {look_at(VIEW_POS, VIEW_TARGET)}
  position {v(VIEW_POS)}
  fieldOfView 0.95
}}
TexturedBackground {{
  texture "noon_park_empty"
  skybox FALSE
}}
TexturedBackgroundLight {{
  texture "noon_park_empty"
  luminosity 0.6
  castShadows FALSE
}}
PointLight {{
  location 0 0 2.6
  intensity 1.2
  attenuation 0 0 0.15
  castShadows TRUE
}}
DEF FIRE_LIGHT PointLight {{
  location {v((FIRE_POS[0], FIRE_POS[1], FIRE_POS[2] + 0.6))}
  color 1 0.55 0.15
  intensity 0
  attenuation 0 0 1
  radius 8
  castShadows FALSE
}}
Floor {{
  size 6 5
  tileSize 1.2 1.2
  appearance Parquetry {{ type "light strip" }}
}}
Ceiling {{
  translation 0 0 {H}
  size 6 5
  castShadows FALSE
}}
CeilingLight {{
  translation 0 0 {H}
  pointLightIntensity 0.8
  pointLightRadius 12
}}
""")

# ---------- murs (fond avec fenetre, gauche, droite avec porte ; l'avant est ouvert) ----------
wall_app = 'Roughcast { colorOverride 0.93 0.91 0.86 textureTransform TextureTransform { scale 3 1.5 } }'
side_app = 'Roughcast { colorOverride 0.84 0.88 0.92 textureTransform TextureTransform { scale 3 1.5 } }'
W.append(f"""Wall {{ translation -2.6 2.55 0 rotation {yaw(math.pi / 2)} name "mur fond 1" size 0.1 0.8 {H} appearance {wall_app} }}
Window {{ translation -1.5 2.55 0 rotation {yaw(math.pi / 2)} name "fenetre" size 0.1 1.4 {H} bottomWallHeight 0.9 windowHeight 1.3 wallAppearance {wall_app} }}
Wall {{ translation 1.1 2.55 0 rotation {yaw(math.pi / 2)} name "mur fond 2" size 0.1 3.8 {H} appearance {wall_app} }}
Wall {{ translation -3.05 0 0 name "mur gauche" size 0.1 5.2 {H} appearance {side_app} }}
Wall {{ translation 3.05 -1.5 0 name "mur droit 1" size 0.1 2.2 {H} appearance {side_app} }}
Door {{ translation 3.05 0.05 0 name "porte" size 0.1 0.9 {H} wallAppearance {side_app} }}
Wall {{ translation 3.05 1.525 0 name "mur droit 2" size 0.1 2.05 {H} appearance {side_app} }}
Radiator {{ translation -1.5 2.42 0.25 rotation {yaw(-math.pi / 2)} name "radiateur" numberOfFins 8 }}
""")
W.append(solid("plinthe fond", (0, 2.49, 0.04), "Box { size 6 0.02 0.08 }", pbr((0.95, 0.95, 0.95), 0.5)))

# ---------- salon ----------
W.append(f"""Carpet {{ translation 0.2 -0.75 0.002 rotation {yaw(math.pi / 2)} name "tapis" color 0.75 0.45 0.35 }}
Sofa {{ translation 0.2 -1.95 0 rotation {yaw(math.pi / 2)} name "canape" color 0.25 0.35 0.55 }}
Armchair {{ translation -1.45 -0.7 0 rotation {yaw(0)} name "fauteuil" color 0.55 0.35 0.25 }}
Table {{ translation 0.2 -0.7 0 name "table basse" size 0.6 1.1 0.42 }}
Table {{ translation -0.4 2.25 0 name "meuble tv" size 1.6 0.42 0.5 }}
Television {{ translation -0.4 2.25 0.82 rotation {yaw(-math.pi / 2)} name "television" controller "<none>" }}
PottedTree {{ translation 2.55 2.1 0 name "plante" }}
LandscapePainting {{ translation -2.99 1.6 1.55 rotation {yaw(0)} name "tableau paysage" }}
PortraitPainting {{ translation 2.99 -1.6 1.6 rotation {yaw(math.pi)} name "tableau portrait" }}
DEF LAMP FloorLight {{ translation {v(LAMP_POS)} name "lampadaire" pointLightIntensity 0 bulbColor 0.9 0.88 0.8 pointLightColor 1 0.55 0.2 pointLightRadius 6 }}
Table {{ translation 2.1 -0.2 0 name "table" size 0.8 0.8 0.74 }}
WoodenChair {{ translation 2.1 -0.75 0 rotation {yaw(math.pi / 2)} name "chaise 1" }}
WoodenChair {{ translation 2.1 0.35 0 rotation {yaw(-math.pi / 2)} name "chaise 2" }}
Book {{ translation 0.15 -0.75 0.43 rotation {yaw(0.4)} name "livre" }}
""")
# poubelle metallique (depart de feu) + cartons
W.append(solid("poubelle", (FIRE_POS[0], FIRE_POS[1], 0.2), "Cylinder { radius 0.17 height 0.4 }",
               "BrushedAluminium { colorOverride 0.55 0.55 0.58 }"))
W.append(solid("cartons", (FIRE_POS[0] + 0.45, FIRE_POS[1] + 0.4, 0.2), "Box { size 0.5 0.4 0.4 }",
               pbr((0.66, 0.5, 0.3), 0.95)))
W.append(solid("carton 2", (FIRE_POS[0] + 0.5, FIRE_POS[1] + 0.42, 0.52), "Box { size 0.35 0.3 0.24 }",
               pbr((0.72, 0.56, 0.35), 0.95), yaw(0.3)))
# etagere + boitier capteurs
W.append(solid("etagere", (SENSOR_POS[0], 2.37, 0.9), "Box { size 0.7 0.26 0.03 }", "PaintedWood { colorOverride 0.55 0.38 0.22 }"))
W.append(f"""Solid {{
  translation {v(SENSOR_POS)}
  children [
    Shape {{ appearance {pbr((0.05, 0.35, 0.65), 0.5)} geometry Box {{ size 0.2 0.12 0.08 }} }}
    Transform {{ translation 0.06 -0.065 0.02 children [ Shape {{ appearance {pbr((0.1, 0.1, 0.1), 0.6)} geometry Cylinder {{ radius 0.012 height 0.02 }} }} ] }}
  ]
  name "boitier capteurs (flamme, MQ-2, DHT22)"
}}
""")
W.append(solid("multiprise", SMOLDER_POS, "Box { size 0.35 0.08 0.05 }", pbr((0.95, 0.95, 0.93), 0.5)))

# ---------- feu, zone detectee, fumee ----------
fire_children = "".join(quad(0.75, 1.1, a, fire_app(i)) for i, a in enumerate([math.pi / 2, math.pi / 6, 5 * math.pi / 6]))
W.append(f"""DEF FIRE Transform {{
  translation {v(FIRE_POS)}
  scale 0.001 0.001 0.001
  children [
{fire_children}  ]
}}
DEF DETECT_T Transform {{
  translation {v((FIRE_POS[0], FIRE_POS[1], FIRE_POS[2] + 0.6))}
  children [
    Shape {{
      appearance DEF DETECT_APP PBRAppearance {{ baseColor 1 0.1 0.05 emissiveColor 1 0.1 0.05 emissiveIntensity 0.6 transparency 1 roughness 1 metalness 0 }}
      geometry Box {{ size 1.0 1.0 1.6 }}
    }}
  ]
}}
""")
for k in range(10):
    app = (f'DEF SMOKE_APP_{k} PBRAppearance {{ baseColor 1 1 1 baseColorMap ImageTexture {{ url [ "../textures/smoke.png" ] }} '
           f'transparency 1 roughness 1 metalness 0 }}')
    W.append(f"""DEF SMOKE_{k} Transform {{
  translation 0 0 -5
  scale 0.001 0.001 0.001
  children [
{quad(1.0, 1.0, math.pi / 2, app)}{quad(1.0, 1.0, 0.0, f'USE SMOKE_APP_{k}')}  ]
}}
""")

# ---------- superviseur ----------
capcam = 'DEF CAPCAM Camera { name "capture" fieldOfView 0.5 width 96 height 96 }' if CAPTURE else ''
W.append(f"""DEF SCENARIO Robot {{
  name "scenario"
  controller "{'sim_dataset' if CAPTURE else 'fire_scenario'}"
  supervisor TRUE
  children [
    Emitter {{ name "emitter" channel -1 range -1 }}
    Receiver {{ name "receiver" channel -1 }}
    {capcam}
    Camera {{
      translation {v(VIEW_POS)}
      rotation {look_at(VIEW_POS, VIEW_TARGET)}
      name "overview"
      fieldOfView 0.95
      width 640
      height 360
    }}
  ]
}}
""")

# ---------- Raspberry Pi + camera ----------
W.append(f"""DEF PI Robot {{
  translation {v(CAM_POS)}
  rotation {axis_angle(0.0, 0.33)}
  name "pi_camera"
  controller "{'<none>' if CAPTURE else 'pi_camera'}"
  children [
    Shape {{ appearance {pbr((0.12, 0.12, 0.12), 0.4, 0.2)} geometry Box {{ size 0.08 0.12 0.08 }} }}
    Transform {{
      translation 0.045 0 0
      rotation 0 1 0 1.5708
      children [ Shape {{ appearance {pbr((0.05, 0.05, 0.08), 0.1, 0.5)} geometry Cylinder {{ radius 0.025 height 0.02 }} }} ]
    }}
    Camera {{ translation 0.06 0 0 name "camera" fieldOfView 1.0 width 192 height 192 }}
    Emitter {{ name "emitter" channel -1 range -1 }}
    Receiver {{ name "receiver" channel -1 }}
  ]
}}
""")

# ---------- Arduino Uno : buse, LED, haut-parleur ----------
W.append(f"""DEF UNO Robot {{
  translation {v(NOZZLE_POS)}
  name "uno_board"
  controller "{'<none>' if CAPTURE else 'uno_board'}"
  children [
    Shape {{ appearance {pbr((0.6, 0.6, 0.62), 0.4, 0.7)} geometry Cylinder {{ radius 0.05 height 0.05 }} }}
    HingeJoint {{
      jointParameters HingeJointParameters {{ axis 0 0 1 }}
      device [
        RotationalMotor {{ name "nozzle_motor" maxVelocity 1.5 minPosition -1.2 maxPosition 1.2 }}
        PositionSensor {{ name "nozzle_sensor" }}
      ]
      endPoint Solid {{
        translation 0 0 0.05
        children [
          Transform {{
            translation 0.08 0 0
            rotation 0 1 0 1.5708
            children [ Shape {{ appearance {pbr((0.8, 0.15, 0.1), 0.4, 0.3)} geometry Cylinder {{ radius 0.02 height 0.16 }} }} ]
          }}
          DEF WATER_PITCH Transform {{
            translation 0.16 0 0
            rotation 0 1 0 {WATER_PITCH:.4f}
            children [
              DEF WATER_POS Transform {{
                translation {WATER_LEN / 2:.4f} 0 0
                rotation 0 1 0 1.5708
                children [
                  Shape {{
                    appearance DEF WATER_APP PBRAppearance {{ baseColor 0.55 0.8 1 transparency 1 roughness 0.2 metalness 0 emissiveColor 0.1 0.25 0.45 }}
                    geometry DEF WATER_CYL Cylinder {{ radius 0.035 height {WATER_LEN:.4f} }}
                  }}
                ]
              }}
            ]
          }}
        ]
        name "buse"
      }}
    }}
    Transform {{
      translation 0 0 -0.08
      children [ Shape {{ appearance {pbr((0.05, 0.35, 0.65), 0.5)} geometry Box {{ size 0.06 0.16 0.08 }} }} ]
    }}
    LED {{
      translation 0.035 0.05 -0.06
      children [ Shape {{ appearance {pbr((0.3, 0, 0), 0.3)} geometry Sphere {{ radius 0.012 }} }} ]
      name "alarm_led"
      color [ 1 0 0 ]
    }}
    Speaker {{ name "alarm_speaker" }}
    Emitter {{ name "emitter" channel -1 range -1 }}
    Receiver {{ name "receiver" channel -1 }}
  ]
}}
""")

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w").write("".join(W))
if not CAPTURE:
    common = os.path.join(os.path.dirname(OUT), "..", "controllers", "common")
    os.makedirs(common, exist_ok=True)
    json.dump(dict(fire=FIRE_POS, cam=CAM_POS, nozzle=NOZZLE_POS, sensor=SENSOR_POS, smolder=SMOLDER_POS,
                   lamp=LAMP_POS), open(os.path.join(common, "scene.json"), "w"), indent=1)
print("ecrit", OUT)
