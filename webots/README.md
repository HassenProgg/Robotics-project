# FireGuard — simulation 3D dans Webots (v2)

Simulation complète du projet FireGuard (groupe 4IA1) dans un salon réaliste : une **caméra murale (Raspberry Pi)** avec le modèle de vision, un **boîtier capteurs (Arduino Uno)** avec le modèle int8, une **buse d'eau sur moteur** qui se tourne vers le feu, une **sirène** et une **voix d'alerte**.

## 1. Lancer la simulation

1. Installer **Webots R2027a** (https://cyberbotics.com) et Python 3 avec `numpy` (`pip install numpy`).
2. Une seule fois : **Tools → Preferences → General → Python command** = le chemin de votre Python (par exemple `C:\Users\<vous>\anaconda3\python.exe`).
3. **File → Open World…** → `webots/worlds/fireguard.wbt` (dans ce dépôt)
   - Au tout premier lancement, Webots télécharge les meubles (canapé, porte, parquet…) depuis GitHub : il faut Internet, et cela peut prendre une minute.
4. Cliquer sur **▶ (Run)**. Le **scénario automatique** démarre (120 s), avec enregistrement de la vidéo.

## 2. Piloter le feu et les autres éléments soi-même

**Cliquer une fois dans la vue 3D**, puis appuyer sur une touche (le rappel des touches est affiché en bas de la vue) :

| Touche | Action |
|---|---|
| **F** | Allumer un feu dans la poubelle |
| **1** | Feu près de l'étagère |
| **2** | Feu devant le meuble TV |
| **3** | Feu au milieu du salon |
| **S** | Multiprise qui fume (sans flamme) : marche / arrêt |
| **L** | Lampadaire orange (leurre) : marche / arrêt |
| **X** | Arrêter la pompe (comme le bouton STOP de la Pi) — elle reste bloquée 30 s |
| **P** | **Cas limite** : panne de la Raspberry Pi (plus de caméra) / remise en marche |
| **W** | **Cas limite** : pompe sans eau (réservoir vide) / eau revenue |
| **R** | Tout remettre à zéro (plus de feu, plus de fumée, lampe éteinte) |
| **A** | Relancer le scénario automatique |

- Dès qu'une touche est utilisée, on passe en **mode manuel** : le scénario automatique s'arrête, ainsi que la vidéo.
- Le système réagit tout seul : la caméra détecte, l'Uno confirme, la buse se tourne vers le feu (où qu'il soit), la pompe arrose.
- À la fin du scénario automatique, le mode manuel reste actif : on peut continuer à tester.

## 3. Ce que l'on voit et entend

- **Tableau de bord** (en haut à droite) : décision de la caméra et de l'Uno avec leur probabilité, pompe, angle de la buse. Couleurs : vert = normal, orange = fumée, rouge = feu, bleu = pompe en marche.
- **Bandeau d'alerte** (en bas) : « ALERTE INCENDIE - EXTINCTION EN COURS », « INCENDIE MAITRISE », « ATTENTION : FUMEE DETECTEE ».
- **Zone rouge transparente** autour du feu : la zone repérée par la caméra.
- **Petite fenêtre en haut à gauche** : ce que voit la caméra de la Pi (pour la cacher : clic droit dessus → Hide overlay).
- **Son** : sirène + voix « Alerte incendie ! Extinction en cours. » pour un feu, bips + « Attention, fumée détectée. » pour la fumée, « Incendie maîtrisé. » à la fin.
  - Pas de son ? Vérifier le bouton du haut-parleur dans la barre d'outils de Webots, **Tools → Preferences → Sound** (volume), et le son de Windows.
  - La vidéo enregistrée par Webots n'a pas de son (limite de Webots).

## 4. Le scénario automatique

| Temps | Événement | Réaction attendue |
|---|---|---|
| 0 – 12 s | Pièce normale (l'Uno se calibre pendant 3 s) | Rien |
| 12 s | Départ de feu dans la poubelle | Caméra : FEU → l'Uno confirme → sirène, pompe, buse orientée → feu éteint |
| 70 – 95 s | Multiprise qui fume, sans flamme | Bips + alarme FUMÉE, **pas de pompe** |
| 100 – 115 s | Lampadaire orange (leurre) | **Pas de pompe** |

Résultats dans `webots/logs/` : `fireguard_demo.mp4` (vidéo), `resume.txt` (temps et vérifications), `pi_camera.csv` et `uno_board.csv` (chaque décision), `camera\` (images vues par la Pi).

## 5. Résultats mesurés (tests complets dans Webots)

**Scénario automatique :**

| Mesure | Valeur |
|---|---|
| Départ du feu → caméra FEU (vote sur 3 images) | 1,34 s |
| Départ du feu → Uno FEU | 2,30 s |
| Départ du feu → pompe allumée | 2,82 s (1,48 s après la détection caméra) |
| Feu éteint | 8,9 s après le départ |
| Fausses alertes FEU de la caméra (hors feu) | 0 |
| Pompe pendant la multiprise qui fume / le lampadaire | 0 / 0 |
| Temps d'analyse caméra (10 zones, numpy) | ≈ 40 ms par image |

**Mode manuel (touches) :**

| Feu | Pompe allumée après | Écart de visée de la buse |
|---|---|---|
| F (poubelle) | 1,5 s | < 1° |
| 1 (étagère) | 1,9 s | — |
| 2 (meuble TV) | 2,1 s | 3,4° |
| 3 (milieu du salon) | 6,3 s (plus loin du boîtier capteurs : l'Uno confirme plus tard) | 3,3° |

Limites observées : la caméra ne voit pas la fumée fine de la multiprise (c'est le capteur MQ-2 de l'Uno qui la détecte) ; un feu loin du boîtier capteurs est confirmé plus tard par l'Uno.


## 5 bis. Cas limites et sécurité

| Cas | Comment le lancer | Réaction attendue de FireGuard |
|---|---|---|
| **Panne de la Raspberry Pi** | touche **P**, puis **F** | L'Uno ne reçoit plus de message caméra depuis 2 s : il décide seul (FEU 3 fois de suite) et tourne la buse vers sa **position de repli** (la zone à risque, réglée à l'installation) |
| **Pompe sans eau** | touche **W**, puis **F** | La pompe tourne **30 s au maximum**, s'arrête 10 s, puis repart tant que le feu est là |
| **Arrêt manuel (STOP)** | **F**, puis **X** pendant l'extinction | Pompe coupée tout de suite et bloquée 30 s, puis l'Uno reprend la main |
| **Feu loin des capteurs** | touche **3** | La caméra le voit ; l'Uno le confirme plus tard (capteurs loin) |
| **Leurres pendant 10 min** | touches **S** et **L** répétées | Aucune pompe sans feu |

Chaque événement est écrit avec son heure dans `logs/journal.txt`.
Test automatique de tous les cas limites (sans écran) :
`FG_STOP_AT=290 FG_SCRIPT="12:F,40:P,45:F,75:P,80:W,82:F,135:W,165:F,170:X,235:R,240:3" FIREGUARD_MOVIE=0`
puis lancer `worlds/fireguard.wbt` ; le journal obtenu est dans `docs/journal_cas_limites.txt`.

**Résultats mesurés :** panne de la Pi → l'Uno la détecte en 2,5 s et lance la pompe 3,6 s après le départ du feu ; pompe sans eau → arrêt après 30,2 s, pause 10,2 s ; STOP → pompe coupée en 0,4 s et bloquée 29,7 s ; feu loin des capteurs → pompe à 5,7 s ; 10 min de leurres → **0 pompe, 0 fausse alerte FEU**.

## 6. Les modèles

**Caméra (Raspberry Pi)** — CNN 7 convolutions, entrée 96×96, 436 707 paramètres :
- entraîné sur FIRE-SMOKE-DATASET (vraies photos, 2 295 images) : **90,7 %** sur les 300 photos de test ;
- ajusté avec 1 148 images Webots (`training/finetune_vision.py`) : **90,0 %** sur les vraies photos, **91,9 %** sur les images Webots de test (FEU trouvé à 99,2 %) ;
- int8 (TFLite, pour la vraie Pi) : `models/fire_vision_int8.tflite`, mêmes réponses que la version float sur 100 % des vraies photos de test ;
- dans Webots, il tourne avec numpy seulement (`controllers/common/fire_vision_weights.npz`), écart avec TensorFlow < 0,000001 ;
- l'image 192×192 est analysée en entier et en 9 zones (fenêtre glissante) : un petit feu au loin est trouvé, et la zone donne la direction du feu pour orienter la buse.

**Capteurs (Arduino Uno)** — le même réseau int8 6-12-3 que `sketch.ino` (`controllers/common/model.h`), avec les mêmes calculs entiers : auto-test OK, sorties identiques sur 1 500 exemples sur 1 500.

## 7. Fichiers

| Dossier | Contenu |
|---|---|
| `worlds/fireguard.wbt` | Le salon 3D, le feu, la fumée, les cartes |
| `worlds/capture.wbt` | Mode capture d'images de simulation (pour réentraîner le modèle caméra) |
| `controllers/fire_scenario` | Superviseur : scénario, commandes clavier, capteurs virtuels, eau, tableau de bord, résumé, vidéo |
| `controllers/pi_camera` | Programme de la Raspberry Pi (vision) |
| `controllers/uno_board` | Programme de l'Uno (capteurs, modèle int8, pompe, buse, sirène, voix) |
| `controllers/sim_dataset` | Capture des images de simulation |
| `controllers/common` | Code partagé, poids des modèles, positions de la scène |
| `sounds` | Sirène et bips d'alarme |
| `textures` | Images des flammes et de la fumée |
| `make_world_v2.py` | Générateur du monde : `python make_world_v2.py worlds/fireguard.wbt` (depuis ce dossier) |

## 8. Liens avec le vrai matériel

- **Pi → Uno** : dans Webots, les messages passent par une radio simulée ; sur le vrai montage, par le câble USB série (mêmes messages : `CAM,FEU,proba,angle` et `STOP`).
- **Capteurs** : dans Webots, le superviseur calcule les valeurs (flamme en 1/d², fumée, température) ; sur le vrai montage, ce sont `analogRead()` et le DHT11 ou DHT22 (à confirmer).
- **Buse orientable** : servomoteur SG90 sur une broche PWM de l'Uno (par exemple D9) — à confirmer en S6 ; sans servomoteur, la buse reste fixe vers la zone à risque (comme la position de repli).
- **Sirène** : le buzzer du montage réel (D8) ; la voix d'alerte peut être jouée par la Pi.
