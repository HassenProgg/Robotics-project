"""FireGuard - ajustement du modele camera avec des images de simulation Webots.

Part du modele entraine sur les vraies photos (fire_vision.keras) et continue l'entrainement
sur : vraies photos + images Webots (sim_train.npz). Evalue separement :
  - les 300 vraies photos de test (jamais vues) ;
  - les images Webots de test (sim_test.npz, autre graine, jamais vues).
Usage : python3 finetune_vision.py fire_96.npz fire_vision.keras sim_train.npz sim_test.npz
"""
import json
import os
import sys
import time

import numpy as np
import tensorflow as tf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import train_vision as tv  # noqa: E402

real, base, sim_tr, sim_te = sys.argv[1:5]
tf.keras.utils.set_random_seed(tv.SEED)
d = np.load(real); s = np.load(sim_tr); st = np.load(sim_te)
# 15 % des images Webots d'entrainement servent a la validation ; le reste est melange aux vraies photos
rng = np.random.default_rng(tv.SEED)
perm = rng.permutation(len(s["y"])); n_val = int(0.15 * len(perm))
sx_val, sy_val = s["x"][perm[:n_val]], s["y"][perm[:n_val]]
sx_tr, sy_tr = s["x"][perm[n_val:]], s["y"][perm[n_val:]]
xtr = np.concatenate([d["x_train"], sx_tr]).astype("float32"); ytr = np.concatenate([d["y_train"], sy_tr])
xva = np.concatenate([d["x_val"], sx_val]).astype("float32"); yva = np.concatenate([d["y_val"], sy_val])
print(f"entrainement : {len(d['y_train'])} vraies photos + {len(sy_tr)} images Webots ; validation {len(yva)}")

# on repart du modele entraine sur les vraies photos, avec un taux d'apprentissage plus petit (ajustement)
model = tf.keras.models.load_model(base)
model.compile(optimizer=tf.keras.optimizers.Adam(3e-4), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
ds = (tf.data.Dataset.from_tensor_slices((xtr, ytr)).shuffle(len(xtr), seed=tv.SEED)
      .batch(32).map(lambda a, b: (tv.AUG(a, training=True), b)).prefetch(2))
t0 = time.time()
model.fit(ds, validation_data=(xva, yva), epochs=30, verbose=2,
          callbacks=[tf.keras.callbacks.EarlyStopping("val_accuracy", patience=8, restore_best_weights=True),
                     tf.keras.callbacks.ReduceLROnPlateau("val_loss", factor=0.5, patience=3, min_lr=1e-5)])
train_s = time.time() - t0
model.save("fire_vision_v3.keras")

res = {}
for name, x, y in [("vraies photos (300)", d["x_test"], d["y_test"]), ("images Webots (test)", st["x"], st["y"])]:
    res[name] = tv.report(f"Test float32 - {name}", y, model.predict(x.astype("float32"), verbose=0).argmax(1))

# TFLite int8 + evaluation sur les vraies photos
def rep():
    for i in range(0, len(xtr), max(1, len(xtr) // 150)):
        yield [xtr[i:i + 1]]
conv = tf.lite.TFLiteConverter.from_keras_model(model)
conv.optimizations = [tf.lite.Optimize.DEFAULT]; conv.representative_dataset = rep
conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
conv.inference_input_type = tf.uint8; conv.inference_output_type = tf.uint8
tfl = conv.convert(); open("fire_vision_int8.tflite", "wb").write(tfl)
it = tf.lite.Interpreter(model_content=tfl); it.allocate_tensors()
ii, oo = it.get_input_details()[0], it.get_output_details()[0]
int8 = {}
for name, x, y in [("vraies photos (300)", d["x_test"], d["y_test"]), ("images Webots (test)", st["x"], st["y"])]:
    pq, pf = [], model.predict(x.astype("float32"), verbose=0).argmax(1)
    for img in x:
        it.set_tensor(ii["index"], img[None].astype(np.uint8)); it.invoke()
        pq.append(it.get_tensor(oo["index"])[0].argmax())
    pq = np.array(pq)
    int8[name] = tv.report(f"Test TFLite int8 - {name}", y, pq)
    int8[name]["accord_float_int8"] = float((pq == pf).mean())
    print(f"   accord float/int8 : {int8[name]['accord_float_int8'] * 100:.1f} %")

W = {"arch": np.array(json.dumps(tv.ARCH))}
for i in range(len(tv.ARCH)):
    k = model.get_layer(f"conv{i}").get_weights()[0]
    bn = model.get_layer(f"bn{i}"); g, b, m, v = bn.get_weights(); sc = g / np.sqrt(v + bn.epsilon)
    W[f"w{i}"] = (k * sc).astype(np.float32); W[f"b{i}"] = (b - m * sc).astype(np.float32)
W["wd"], W["bd"] = [a.astype(np.float32) for a in model.get_layer("dense").get_weights()]
np.savez("fire_vision_weights.npz", **W)
json.dump(dict(params=int(model.count_params()), tflite_bytes=len(tfl), finetune_seconds=round(train_s),
               float=res, int8=int8, n_sim_train=int(len(sy_tr))), open("metrics_vision_v3.json", "w"), indent=1)
print("Ecrit : fire_vision_v3.keras, fire_vision_int8.tflite, fire_vision_weights.npz, metrics_vision_v3.json")
