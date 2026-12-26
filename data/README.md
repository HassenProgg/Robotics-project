# Données de FireGuard

Les images ne sont pas dans le dépôt (trop lourdes, et elles ont leur propre licence) : on garde seulement
les liens et les scripts qui les préparent.

## 1. Modèle caméra : vraies photos

| | |
|---|---|
| Jeu | **FIRE-SMOKE-DATASET** (DeepQuestAI), 3 000 images |
| Lien | https://github.com/DeepQuestAI/Fire-Smoke-Dataset/releases (fichier `FIRE-SMOKE-DATASET.zip`) |
| Classes | `Fire` → **FEU**, `Smoke` → **FUMÉE**, `Neutral` → **AUTRE** |
| Découpage | dossier `Train` : 900 images par classe (85 % entraînement, 15 % validation) ; dossier `Test` : 100 images par classe, **jamais vues** pendant l'entraînement |
| Préparation | `python training/prepare_data.py FIRE-SMOKE-DATASET.zip` → `fire_96.npz` (images 96×96 RGB) |

## 2. Modèle caméra : images de la simulation Webots

Les vraies photos ne ressemblent pas à la pièce 3D : sans ces images, la caméra prenait les murs gris pour de la fumée.

| | |
|---|---|
| Outil | monde `webots/worlds/capture.wbt` + contrôleur `sim_dataset` |
| Principe | une caméra 96×96 est placée au hasard et visée sur un feu, une fumée ou un point quelconque de la pièce (lampe orange allumée dans 30 % des cas) ; l'étiquette est exacte par construction |
| Entraînement | `FG_N=450 FG_SEED=1 FG_OUT=sim_train.npz` → 1 350 images (450 par classe) |
| Test | `FG_N=120 FG_SEED=2 FG_OUT=sim_test.npz` → 360 images (120 par classe), autre graine, jamais vues |

Les fichiers sont écrits dans `webots/logs/`.

## 3. Modèle de l'Uno : capteurs

Données **synthétiques**, générées par `training/train_model.py` (aucun fichier à télécharger) :
fenêtres de 2 s de capteurs de flamme, fumée et température pour les 3 classes, avec du bruit et des leurres
(soleil, lampe, chaleur sans feu). Test : 1 500 exemples (autre graine, deux fois plus de bruit).

## 4. Données réelles (prévu en S6)

Enregistrement par la Raspberry Pi (`journal.csv`) pendant des sessions contrôlées (bougie, encens,
situation normale), **uniquement sous la surveillance de l'encadrant**.
