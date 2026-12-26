# FireGuard — détection et extinction d'incendie par TinyML

Projet de groupe ESPRIT, classe **4IA1**, module *Introduction à la robotique* (Edge IA / TinyMLOps), 2026-2027.
Encadrant : **M. Ahmed Ammar**.

**Objectif :** détecter un départ de feu en moins de 2 secondes grâce à une caméra et à des capteurs, et l'éteindre
automatiquement avec une pompe, sans dépendre d'Internet.

![Architecture de FireGuard](docs/figures/fireguard_architecture.png)

- **Raspberry Pi 4 + caméra** : un CNN int8 classe chaque image en FEU / FUMÉE / AUTRE et calcule la direction du feu.
- **Arduino Uno + capteurs** (flamme, fumée, température) : un petit réseau int8 (6-12-3) confirme le feu, puis l'Uno
  commande la pompe, la buse, le buzzer, la LED et l'écran. Si la Pi tombe en panne, l'Uno décide seul.

## Structure du dépôt

```
FireGuard/
├── README.md            ce fichier
├── requirements.txt     dépendances Python
├── docs/                cahier des charges, rapport, schémas, mesures, journaux de test
├── data/                où trouver les données et comment les préparer (pas d'images dans le dépôt)
├── training/            scripts d'entraînement des deux modèles
├── models/              modèle caméra int8 (.tflite) et ses résultats
├── wokwi/               simulation de la carte Uno : sketch Arduino, modèle int8, câblage
└── webots/              simulation 3D du système complet (salon, caméra, Uno, pompe)
```

## Démarrage rapide

### 1. Simulation 3D du système complet (Webots)
1. Installer **Webots R2027a** et Python 3 avec `numpy`.
2. Dans Webots : *Tools → Preferences → Python command* = votre Python.
3. Ouvrir `webots/worlds/fireguard.wbt` et cliquer sur **Run** : un scénario de 120 s démarre
   (feu, multiprise qui fume, lampe orange).
4. Cliquer dans la vue 3D et utiliser le clavier : `F` `1` `2` `3` feux, `S` fumée, `L` lampe, `X` STOP,
   `P` panne de la Pi, `W` pompe sans eau, `R` remise à zéro.

Détails : [webots/README.md](webots/README.md).

### 2. Simulation de la carte Uno (Wokwi)
Créer un projet Arduino Uno sur https://wokwi.com, y copier les fichiers de `wokwi/`, lancer la simulation.
Dans le moniteur série : `CAM:FEU`, `CAM:OK`, `STOP`. Détails : [wokwi/README.md](wokwi/README.md).

### 3. Réentraîner les modèles
```bash
pip install -r requirements.txt
```
Voir [training/README.md](training/README.md) et [data/README.md](data/README.md).

## Résultats principaux

| Critère | Cible | Mesuré |
|---|---|---|
| Justesse du modèle caméra (300 photos jamais vues, int8) | ≥ 90 % | **90,0 %** (91,4 % sur les images Webots) |
| Délai départ du feu → pompe (Webots) | ≤ 2 s | 1,5 à 2,8 s ; 5,7 s pour un feu loin des capteurs |
| Flash utilisée sur l'Uno | ≤ 80 % | **44,9 %** (14 484 o) |
| RAM utilisée sur l'Uno | ≤ 75 % | **≈ 44 %** (692 o de globales + pile) |
| Temps d'inférence sur l'Uno | ≤ 10 ms | **0,74 ms** |
| Pompe sans feu, 10 min avec leurres (Webots) | 0 | **0** |

Cas limites testés dans Webots : panne de la Pi, pompe sans eau, commande STOP, feu loin des capteurs
(journaux dans `docs/`). Mesure Flash / RAM : `docs/mesure_flash_ram.txt`.

## Matériel

Arduino Uno R3, Raspberry Pi 4 + caméra, capteur de flamme KY-026 (A0), capteur de fumée MQ-2 (A1),
capteur de température DHT11 ou DHT22 (D4, à confirmer), relais + mini pompe 5 V (D7), buzzer (D8),
LED rouge (D12), écran LCD I2C (A4/A5), servomoteur SG90 pour la buse (à confirmer).
Schéma de câblage : `docs/figures/fireguard_cablage.png`.

## Équipe

Ghorbel Sirine (cheffe de projet), Elmanaa Maram (données), Touil Houssine (modèle), Bennour Ilef (embarqué),
Mokhtar Mohamed Aziz (MLOps), Troudi Zayneb (simulation et tests).
