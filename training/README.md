# Entraînement des modèles

Installer les dépendances : `pip install -r requirements.txt` (à la racine du dépôt).

## Modèle de l'Uno (réseau dense 6-12-3 int8)

```bash
cd wokwi
python ../training/train_model.py      # moins de 5 s
```
Écrit `model.h` (poids int8 + fonction d'inférence en C) et `test_vectors.csv` dans `wokwi/`.
Copier ensuite `model.h` dans `webots/controllers/common/` pour que la simulation utilise le même modèle.

## Modèle caméra (CNN 7 convolutions, 96×96, int8)

```bash
python training/prepare_data.py FIRE-SMOKE-DATASET.zip     # -> fire_96.npz
python training/train_vision.py fire_96.npz                # -> fire_vision.keras (~27 min sur CPU)
# images Webots : voir data/README.md (sim_train.npz et sim_test.npz)
python training/finetune_vision.py fire_96.npz fire_vision.keras sim_train.npz sim_test.npz   # ~6,5 min
```
`finetune_vision.py` écrit :
- `fire_vision_int8.tflite` → à copier dans `models/` (modèle pour la vraie Raspberry Pi) ;
- `fire_vision_weights.npz` → à copier dans `webots/controllers/common/` (même réseau, exécuté avec numpy dans Webots) ;
- `metrics_vision_v3.json` → à copier dans `models/` (justesse, matrices de confusion, écart float32 / int8).

| Script | Rôle |
|---|---|
| `prepare_data.py` | décompresse FIRE-SMOKE-DATASET, redimensionne en 96×96, découpe entraînement / validation / test |
| `train_vision.py` | définit et entraîne le CNN, exporte en TFLite int8 et en poids numpy |
| `finetune_vision.py` | ajuste le CNN avec les images Webots, évalue sur les vraies photos et sur Webots |
| `train_model.py` | génère les données capteurs, entraîne le réseau de l'Uno, le quantifie en int8, écrit `model.h` |
