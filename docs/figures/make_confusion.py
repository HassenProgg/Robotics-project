# Genere fireguard_confusion.png a partir de models/metrics_vision_v3.json (lancer depuis docs/figures/)
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
plt.rcParams["font.family"] = "Inter"
d = json.load(open("../../models/metrics_vision_v3.json"))["int8"]
cls = ["AUTRE", "FUMÉE", "FEU"]
fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), dpi=200)
for ax, (key, title) in zip(axes, [("vraies photos (300)", "Vraies photos (300 images de test)"),
                                   ("images Webots (test)", "Images Webots (360 images de test)")]):
    m = d[key]["confusion"]
    ax.imshow(m, cmap="Blues", vmin=0, vmax=max(map(max, m)))
    for i in range(3):
        for j in range(3):
            v = m[i][j]
            ax.text(j, i, str(v), ha="center", va="center", fontsize=15,
                    color="white" if v > 60 else "#1f2937", fontweight="bold" if i == j else "normal")
    ax.set_xticks(range(3), cls); ax.set_yticks(range(3), cls)
    ax.set_xlabel("classe prédite", fontsize=11); ax.set_ylabel("vraie classe", fontsize=11)
    ax.set_title(f"{title}\njustesse int8 : {d[key]['accuracy'] * 100:.1f} %", fontsize=12)
    for s in ax.spines.values():
        s.set_visible(False)
fig.tight_layout()
fig.savefig("fireguard_confusion.png", facecolor="white")
