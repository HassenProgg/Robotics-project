"""FireGuard - code partage par les controleurs Webots.

- UnoModel     : le reseau int8 6-12-3 de l'Arduino (lu dans model.h), memes calculs
                 entiers que fg_predict() en C -> memes sorties au bit pres.
- VisionModel  : le CNN camera (FEU / FUMEE / AUTRE) execute avec numpy seulement
                 (poids fire_vision_weights.npz, BatchNorm deja repliee).
"""
import json
import math
import os
import re
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.normpath(os.path.join(HERE, "..", ".."))
LOG_DIR = os.path.join(PROJECT, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
CLASSES = ["AUTRE", "FUMEE", "FEU"]
SCENE = json.load(open(os.path.join(HERE, "scene.json")))


def log_path(name):
    """Chemin d'un fichier de resultats dans le dossier logs/ du projet."""
    return os.path.join(LOG_DIR, name)


# ---------------------------------------------------------------- Uno (capteurs)
class UnoModel:
    """Reseau int8 de l'Uno, lu directement dans model.h (le meme fichier que le sketch Arduino)."""

    def __init__(self, path=os.path.join(HERE, "model.h")):
        txt = open(path, encoding="utf-8").read()
        arr = {n: np.array([int(x) for x in body.split(",")], dtype=np.int64)
               for n, body in re.findall(r"const \w+ (FG_\w+)\[\d+\] PROGMEM = \{([^}]*)\};", txt)}
        flt = {n: np.float32(float(x)) for n, x in re.findall(r"const float (FG_\w+) = ([-+0-9.eE]+)f;", txt)}
        self.W1, self.B1 = arr["FG_W1"].reshape(12, 6), arr["FG_B1"]
        self.W2, self.B2 = arr["FG_W2"].reshape(3, 12), arr["FG_B2"]
        self.M1, self.S2 = flt["FG_M1"], flt["FG_S2"]
        self.st_x = arr["FG_ST_X"].reshape(-1, 6)
        self.st_out = arr["FG_ST_OUT"].reshape(-1, 3)
        self.st_cls = arr["FG_ST_CLASS"]

    def predict_q(self, xq):
        """Inference en entiers (comme fg_predict en C) : entree int8 -> (classe, scores int32)."""
        xq = np.asarray(xq, dtype=np.int64)
        acc1 = np.maximum(self.W1 @ xq + self.B1, 0)                       # ReLU
        hq = np.minimum((acc1.astype(np.float32) * self.M1 + np.float32(0.5)).astype(np.int64), 127)
        out = self.W2 @ hq + self.B2
        return int(np.argmax(out)), out

    def proba(self, out):
        """Transforme les scores int32 en probabilites (softmax)."""
        z = (out - out.max()).astype(np.float32) * self.S2
        e = np.exp(z.astype(np.float64))
        return e / e.sum()

    def self_test(self):
        """Auto-test : rejoue les exemples ecrits dans model.h et verifie les memes sorties au bit pres."""
        for x, o, c in zip(self.st_x, self.st_out, self.st_cls):
            k, out = self.predict_q(x)
            if k != c or not np.array_equal(out, o):
                return False
        return True

    @staticmethod
    def quantize(f):
        """Caracteristiques entre -1 et 1 -> entiers int8 (-127..127), comme dans le sketch."""
        return [int(max(-127, min(127, math.floor(v * 127.0 + 0.5)))) for v in f]


# ---------------------------------------------------------------- camera (vision)
class VisionModel:
    """CNN de la camera execute avec numpy (pas besoin de TensorFlow dans Webots)."""

    def __init__(self, path=os.path.join(HERE, "fire_vision_weights.npz")):
        d = np.load(path, allow_pickle=False)
        self.arch = json.loads(str(d["arch"]))
        self.layers = [(d[f"w{i}"], d[f"b{i}"]) for i in range(len(self.arch))]
        self.wd, self.bd = d["wd"], d["bd"]

    @staticmethod
    def _conv(x, w, b, stride):
        """Convolution 'same' comme TensorFlow (bourrage asymetrique), via im2col."""
        H, W, C = x.shape
        k = w.shape[0]
        oh, ow = -(-H // stride), -(-W // stride)
        ph, pw = max((oh - 1) * stride + k - H, 0), max((ow - 1) * stride + k - W, 0)
        x = np.pad(x, ((ph // 2, ph - ph // 2), (pw // 2, pw - pw // 2), (0, 0)))
        s0, s1, s2 = x.strides
        cols = np.lib.stride_tricks.as_strided(x, (oh, ow, k, k, C), (s0 * stride, s1 * stride, s0, s1, s2))
        return (cols.reshape(oh * ow, k * k * C) @ w.reshape(k * k * C, -1) + b).reshape(oh, ow, -1)

    def predict(self, rgb96):
        """rgb96 : image 96x96x3 uint8 (RGB). Renvoie les probabilites [AUTRE, FUMEE, FEU]."""
        x = rgb96.astype(np.float32) * np.float32(1 / 255.0)
        for (f, st, pool), (w, b) in zip(self.arch, self.layers):
            x = np.maximum(self._conv(x, w, b, st), 0)
            if pool:
                H, W, C = x.shape
                x = x[: H // 2 * 2, : W // 2 * 2].reshape(H // 2, 2, W // 2, 2, C).max(axis=(1, 3))
        z = x.mean(axis=(0, 1)) @ self.wd + self.bd
        e = np.exp(z - z.max())
        return e / e.sum()


def fire_pixels(rgb):
    """Masque des pixels couleur flamme (pour viser : centre du feu dans l'image)."""
    r, g, b = (rgb[..., i].astype(np.int32) for i in range(3))
    return (r > 190) & (g > 70) & (r > g + 25) & (g > b + 30)


class Timer:
    """Petit chronometre en millisecondes (temps d'inference)."""

    def __init__(self):
        self.t = time.perf_counter()

    def ms(self):
        return (time.perf_counter() - self.t) * 1000.0
