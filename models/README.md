# Modèles entraînés

| Fichier | Contenu |
|---|---|
| `fire_vision_int8.tflite` | modèle caméra pour la Raspberry Pi : CNN 7 convolutions, entrée 96×96 RGB, int8, 459 Ko |
| `metrics_vision_v3.json` | résultats du modèle retenu (ajusté avec les images Webots) : justesse, précision, rappel, matrices de confusion, float32 et int8 |
| `metrics_vision_photos.json` | résultats du modèle entraîné sur les vraies photos seulement (référence) |

Le modèle de l'Uno est dans `wokwi/model.h` (123 paramètres, 168 octets en int8).

| Modèle | Justesse int8 |
|---|---|
| Caméra, 300 vraies photos de test | 90,0 % (rappel FEU 90 %) |
| Caméra, 360 images Webots de test | 91,4 % (rappel FEU 99,2 %) |
| Uno, 1 500 exemples synthétiques | 99,7 % |
