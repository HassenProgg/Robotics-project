"""FireGuard - modele camera (FEU / FUMEE / AUTRE) sur FIRE-SMOKE-DATASET.

Petit CNN 96x96 entraine de zero, puis :
  - export TFLite int8 (pour la Raspberry Pi)
  - export des poids (BatchNorm repliee) en .npz pour un executeur numpy
    (utilise dans la simulation Webots, sans TensorFlow)

Usage : python3 train_vision.py fire_96.npz
"""
import json
import sys
import time

import numpy as np
import tensorflow as tf

SEED = 42
CLASSES = ["AUTRE", "FUMEE", "FEU"]
tf.keras.utils.set_random_seed(SEED)
L = tf.keras.layers


# (filtres, stride, maxpool apres) : 7 convolutions, entree 96x96
ARCH = [(32, 2, False), (32, 1, True), (64, 1, False), (64, 1, True),
        (128, 1, False), (128, 1, True), (128, 1, False)]


def build():
    """Construit le CNN : 7 blocs convolution 3x3 + BatchNorm + ReLU, moyenne globale, 3 sorties (softmax)."""
    inp = tf.keras.Input((96, 96, 3), name="image")          # pixels 0..255
    x = L.Rescaling(1 / 255.0)(inp)
    for i, (f, st, pool) in enumerate(ARCH):
        x = L.Conv2D(f, 3, strides=st, padding="same", use_bias=False, name=f"conv{i}")(x)
        x = L.BatchNormalization(name=f"bn{i}")(x)
        x = L.ReLU()(x)
        if pool:
            x = L.MaxPooling2D(2)(x)
    x = L.GlobalAveragePooling2D()(x)
    x = L.Dropout(0.4)(x)
    out = L.Dense(3, activation="softmax", name="dense")(x)
    return tf.keras.Model(inp, out)


# augmentations appliquees seulement pendant l'entrainement : le modele voit des images un peu differentes a chaque epoque
AUG = tf.keras.Sequential([
    L.RandomFlip("horizontal"), L.RandomRotation(0.08), L.RandomZoom(0.2), L.RandomTranslation(0.1, 0.1),
    L.RandomContrast(0.2), L.RandomBrightness(0.2, value_range=(0, 255)),
])


def report(name, y, p):
    """Affiche et renvoie la justesse, la matrice de confusion, la precision et le rappel par classe."""
    acc = float((p == y).mean())
    cm = [[int(((y == i) & (p == j)).sum()) for j in range(3)] for i in range(3)]
    prec = [cm[k][k] / max(1, sum(cm[i][k] for i in range(3))) for k in range(3)]
    rec = [cm[k][k] / max(1, sum(cm[k])) for k in range(3)]
    print(f"{name}: justesse {acc * 100:.1f} %")
    for k, c in enumerate(CLASSES):
        print(f"   {c:>5} precision {prec[k] * 100:5.1f} %  rappel {rec[k] * 100:5.1f} %  ligne {cm[k]}")
    return dict(accuracy=acc, confusion=cm, precision=prec, recall=rec)


def main(path):
    """Entraine le CNN, l'evalue en float32 puis en int8, et ecrit le .tflite, les poids numpy et les metriques."""
    d = np.load(path)
    xtr, ytr = d["x_train"].astype("float32"), d["y_train"]
    xva, yva = d["x_val"].astype("float32"), d["y_val"]
    xte, yte = d["x_test"].astype("float32"), d["y_test"]

    ds = (tf.data.Dataset.from_tensor_slices((xtr, ytr)).shuffle(len(xtr), seed=SEED)
          .batch(32).map(lambda a, b: (AUG(a, training=True), b)).prefetch(2))
    model = build()
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    print("parametres :", model.count_params())
    t0 = time.time()
    # arret anticipe : on garde les poids de la meilleure epoque sur la validation
    model.fit(ds, validation_data=(xva, yva), epochs=90, verbose=2,
              callbacks=[tf.keras.callbacks.EarlyStopping("val_accuracy", patience=22, restore_best_weights=True),
                         tf.keras.callbacks.ReduceLROnPlateau("val_loss", factor=0.5, patience=7, min_lr=1e-5)])
    train_s = time.time() - t0
    model.save("fire_vision.keras")

    pf = model.predict(xte, verbose=0)
    rf = report("Test float32", yte, pf.argmax(1))

    # ---- TFLite int8 (Raspberry Pi) ----
    def rep():                      # images de calibration : servent a choisir les echelles int8
        for i in range(0, 300, 3):
            yield [xtr[i:i + 1]]
    conv = tf.lite.TFLiteConverter.from_keras_model(model)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = rep
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.uint8
    conv.inference_output_type = tf.uint8
    tfl = conv.convert()
    open("fire_vision_int8.tflite", "wb").write(tfl)
    it = tf.lite.Interpreter(model_content=tfl); it.allocate_tensors()
    ii, oo = it.get_input_details()[0], it.get_output_details()[0]
    s_in, z_in = ii["quantization"]; s_out, z_out = oo["quantization"]
    pq, times = [], []
    for x in xte:
        q = np.clip(np.round(x / s_in + z_in), 0, 255).astype(np.uint8)[None]
        it.set_tensor(ii["index"], q); t = time.perf_counter(); it.invoke(); times.append(time.perf_counter() - t)
        pq.append((it.get_tensor(oo["index"])[0].astype(np.float32) - z_out) * s_out)
    pq = np.array(pq)
    rq = report("Test TFLite int8", yte, pq.argmax(1))
    agree = float((pq.argmax(1) == pf.argmax(1)).mean())
    print(f"accord float/int8 : {agree * 100:.1f} %  ;  inference int8 (ce PC) : {np.median(times) * 1000:.2f} ms")

    # ---- poids pour l'executeur numpy (BatchNorm repliee dans la convolution) ----
    W = {"arch": np.array(json.dumps(ARCH))}
    for i in range(len(ARCH)):
        k = model.get_layer(f"conv{i}").get_weights()[0]
        bn = model.get_layer(f"bn{i}")
        g, b, m, v = bn.get_weights()
        s = g / np.sqrt(v + bn.epsilon)
        W[f"w{i}"] = (k * s).astype(np.float32); W[f"b{i}"] = (b - m * s).astype(np.float32)
    W["wd"], W["bd"] = [a.astype(np.float32) for a in model.get_layer("dense").get_weights()]
    np.savez("fire_vision_weights.npz", **W)

    # nombre de multiplications (MAC) pour une image 96x96
    macs, hw, cin = 0, 96, 3
    for f, st, pool in ARCH:
        hw //= st; macs += hw * hw * 9 * cin * f; cin = f
        if pool: hw //= 2
    macs += cin * 3
    json.dump(dict(params=int(model.count_params()), macs=macs, tflite_bytes=len(tfl),
                   train_seconds=round(train_s), float=rf, int8=rq, agreement=agree,
                   int8_ms_this_pc=float(np.median(times) * 1000), classes=CLASSES),
              open("metrics_vision.json", "w"), indent=1)
    print("Ecrit : fire_vision.keras, fire_vision_int8.tflite, fire_vision_weights.npz, metrics_vision.json")


if __name__ == "__main__":
    main(sys.argv[1])
