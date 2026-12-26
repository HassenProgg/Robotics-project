"""Prepare le jeu FIRE-SMOKE-DATASET (DeepQuestAI) en tableaux numpy 96x96.

Classes : Fire -> FEU, Smoke -> FUMEE, Neutral -> AUTRE.
Le dossier Test officiel (100 images par classe) sert de jeu de test jamais vu ;
15 % du dossier Train servent a la validation (graine 42).

Usage : python3 prepare_data.py FIRE-SMOKE-DATASET.zip
"""
import io
import sys
import zipfile

import numpy as np
from PIL import Image

SIZE = 96
CLASSES = ["AUTRE", "FUMEE", "FEU"]
FOLDER = {"Neutral": 0, "Smoke": 1, "Fire": 2}


def load(zf, split):
    """Lit toutes les images d'un dossier (Train ou Test) du zip, les met en 96x96 RGB et renvoie (images, etiquettes)."""
    X, y = [], []
    for name in sorted(zf.namelist()):
        parts = name.split("/")
        if len(parts) < 4 or parts[1] != split or parts[2] not in FOLDER or name.endswith("/"):
            continue
        try:
            img = Image.open(io.BytesIO(zf.read(name))).convert("RGB")
        except Exception:
            print("  image ignoree :", name)
            continue
        X.append(np.asarray(img.resize((SIZE, SIZE), Image.BILINEAR), dtype=np.uint8))
        y.append(FOLDER[parts[2]])
    return np.stack(X), np.array(y, dtype=np.int64)


def main(path):
    """Cree fire_96.npz : entrainement, validation (15 % de Train, par classe) et test (dossier Test)."""
    zf = zipfile.ZipFile(path)
    Xtr, ytr = load(zf, "Train")
    Xte, yte = load(zf, "Test")
    # validation : 15 % de chaque classe du dossier Train, tires au hasard (graine fixe = resultat reproductible)
    rng = np.random.default_rng(42)
    val_idx = np.concatenate([rng.permutation(np.where(ytr == k)[0])[: int(0.15 * (ytr == k).sum())]
                              for k in range(3)])
    mask = np.zeros(len(ytr), bool); mask[val_idx] = True
    np.savez_compressed("fire_96.npz", x_train=Xtr[~mask], y_train=ytr[~mask],
                        x_val=Xtr[mask], y_val=ytr[mask], x_test=Xte, y_test=yte)
    for n, yy in [("train", ytr[~mask]), ("val", ytr[mask]), ("test", yte)]:
        print(n, len(yy), "images :", {CLASSES[k]: int((yy == k).sum()) for k in range(3)})


if __name__ == "__main__":
    main(sys.argv[1])
