# FireGuard — projet Wokwi (Arduino Uno)

Fichiers à mettre dans un projet Wokwi Arduino Uno :

| Fichier | Rôle |
| --- | --- |
| `sketch.ino` | Programme de l'Uno : capteurs, modèle int8, décision, pompe, alarmes, écran |
| `model.h` | Poids int8 du réseau + fonction d'inférence (généré par `train_model.py`) |
| `diagram.json` | Câblage complet (toutes les pièces et tous les fils) |
| `libraries.txt` | Bibliothèques : DHT, Adafruit Unified Sensor, LiquidCrystal I2C |

`train_model.py` (à lancer sur PC : `python3 train_model.py`, il faut numpy) entraîne le modèle,
le quantifie en int8 et réécrit `model.h` et `test_vectors.csv`.

Pendant la simulation : cliquez sur un capteur pour changer sa valeur.
Moniteur série : tapez `CAM:FEU`, `CAM:OK` ou `STOP`.

Mesure de la mémoire (sketch compilé avec avr-gcc 7.3 et les options de l'Arduino IDE) :
**Flash 14 484 o (44,9 %)**, **RAM 692 o de variables globales (33,8 %)**, environ 900 o avec la pile.
Dans l'Arduino IDE (carte « Arduino Uno »), le message de compilation doit afficher des valeurs proches.

Le capteur de température est un **DHT22** dans Wokwi. Si le vrai montage utilise un **DHT11**, changer seulement
la ligne `#define DHT_TYPE DHT22` en `#define DHT_TYPE DHT11`.
