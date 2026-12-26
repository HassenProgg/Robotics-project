"""FireGuard - entrainement du modele TinyML et export int8 pour l'Arduino Uno.

Etapes :
  1. genere des donnees (synthetiques pour la simulation Wokwi ; a remplacer
     par journal.csv quand vous aurez de vraies mesures)
  2. entraine un petit reseau dense 6 -> 12 -> 3 (numpy, graine fixe)
  3. quantifie en int8 (poids et activations int8, accumulation int32)
  4. verifie que la version int8 donne les memes classes que la version float
  5. ecrit model.h (poids + fonction d'inference C) et test_vectors.csv

Lancer :  python3 train_model.py
"""
import numpy as np

SEED = 42
CLASSES = ["AUTRE", "FUMEE", "FEU"]
N_IN, N_HID, N_OUT = 6, 12, 3

# Les 6 caracteristiques (calculees de la meme facon dans sketch.ino) :
#   f0 = ecart moyen de la flamme / 1023      (ecart a la valeur de depart, en valeur absolue)
#   f1 = ecart max de la flamme / 1023
#   f2 = hausse moyenne de la fumee / 1023    (au-dessus de la valeur de depart)
#   f3 = pente de la fumee sur 2 s / 1023
#   f4 = hausse de temperature / 50           (en degres C, par rapport au depart)
#   f5 = variation de temperature sur 10 s / 10


def generate(n_per_class, rng, noise):
    U = rng.uniform
    X, y = [], []
    for _ in range(n_per_class):
        # AUTRE : scene normale, ou leurres (chaleur sans feu, lumiere sans feu)
        f0 = U(0, 0.04); f1 = f0 + U(0, 0.04); f2 = U(0, 0.06)
        f3 = rng.normal(0, 0.02); f4 = U(-0.04, 0.06); f5 = rng.normal(0, 0.03)
        r = U()
        if r < 0.2:            # leurre chaleur (soleil, radiateur) : 3 a 10 degres de plus
            f4 = U(0.06, 0.2); f5 = U(0, 0.2)
        elif r < 0.4:          # leurre lumiere (lampe, reflet)
            f1 = U(0.06, 0.16); f0 = f1 * U(0.3, 0.8)
        X.append([f0, f1, f2, f3, f4, f5]); y.append(0)

        # FUMEE : la fumee monte, pas de flamme visible
        f0 = U(0, 0.05); f1 = f0 + U(0, 0.06)
        X.append([f0, f1, U(0.12, 0.8), U(-0.05, 0.3), U(-0.02, 0.1), U(-0.05, 0.2)]); y.append(1)

        # FEU : flamme forte, avec ou sans fumee, chaleur variable
        f1 = U(0.22, 1.0); f0 = f1 * U(0.5, 0.95)
        X.append([f0, f1, U(0, 0.7), U(-0.05, 0.3), U(0, 0.6), U(0, 0.8)]); y.append(2)
    X = np.array(X) + rng.normal(0, noise, (len(X), N_IN))
    return np.clip(X, -1, 1).astype(np.float32), np.array(y)


def baseline(X):
    """Modele de reference (seuils), pour la ligne 'baseline' du cahier des charges."""
    out = np.zeros(len(X), dtype=int)
    out[X[:, 2] > 0.1] = 1
    out[X[:, 1] > 0.2] = 2
    return out


def train(X, y, Xv, yv, epochs=400, lr=0.01):
    rng = np.random.default_rng(SEED)
    W1 = rng.normal(0, np.sqrt(2 / N_IN), (N_HID, N_IN)); b1 = np.zeros(N_HID)
    W2 = rng.normal(0, np.sqrt(2 / N_HID), (N_OUT, N_HID)); b2 = np.zeros(N_OUT)
    params = [W1, b1, W2, b2]
    m = [np.zeros_like(p) for p in params]; v = [np.zeros_like(p) for p in params]
    Y = np.eye(N_OUT)[y]
    for t in range(1, epochs + 1):
        h_pre = X @ W1.T + b1; h = np.maximum(h_pre, 0)
        z = h @ W2.T + b2; z -= z.max(1, keepdims=True)
        p = np.exp(z); p /= p.sum(1, keepdims=True)
        dz = (p - Y) / len(X)
        gW2 = dz.T @ h; gb2 = dz.sum(0)
        dh = dz @ W2 * (h_pre > 0)
        gW1 = dh.T @ X; gb1 = dh.sum(0)
        for i, g in enumerate([gW1, gb1, gW2, gb2]):      # Adam
            m[i] = 0.9 * m[i] + 0.1 * g; v[i] = 0.999 * v[i] + 0.001 * g * g
            params[i] -= lr * (m[i] / (1 - 0.9 ** t)) / (np.sqrt(v[i] / (1 - 0.999 ** t)) + 1e-8)
        if t % 100 == 0:
            acc = (predict_float(params, Xv) == yv).mean()
            print(f"  epoque {t:4d}  justesse validation {acc * 100:.1f} %")
    return params


def predict_float(params, X):
    W1, b1, W2, b2 = params
    return (np.maximum(X @ W1.T + b1, 0) @ W2.T + b2).argmax(1)


# ---------------- Quantification int8 ----------------
SX = np.float32(1 / 127)                       # entrees dans [-1, 1] -> int8


def quantize(params, Xcal):
    W1, b1, W2, b2 = params
    sw1 = np.float32(np.abs(W1).max() / 127); sw2 = np.float32(np.abs(W2).max() / 127)
    W1q = np.round(W1 / sw1).astype(np.int8); W2q = np.round(W2 / sw2).astype(np.int8)
    b1q = np.round(b1 / (sw1 * SX)).astype(np.int32)
    h = np.maximum(Xcal @ W1.T + b1, 0)
    sh = np.float32(h.max() / 127)             # echelle des activations cachees (calibration)
    b2q = np.round(b2 / (sw2 * sh)).astype(np.int32)
    M1 = np.float32(sw1 * SX / sh)             # multiplicateur de re-quantification
    S2 = np.float32(sw2 * sh)                  # pour revenir aux logits en float
    return dict(W1q=W1q, b1q=b1q, W2q=W2q, b2q=b2q, M1=M1, S2=S2)


def quant_input(X):
    return np.clip(np.floor(X / SX + np.float32(0.5)), -127, 127).astype(np.int8)


def predict_int8(q, Xq):
    """Exactement les memes operations que fg_predict() en C."""
    acc1 = Xq.astype(np.int32) @ q["W1q"].astype(np.int32).T + q["b1q"]
    acc1 = np.maximum(acc1, 0)
    hq = np.minimum(np.floor(acc1.astype(np.float32) * q["M1"] + np.float32(0.5)), 127).astype(np.int32)
    acc2 = hq @ q["W2q"].astype(np.int32).T + q["b2q"]
    return acc2


def c_array(name, ctype, values):
    vals = ", ".join(str(int(v)) for v in np.ravel(values))
    return f"const {ctype} {name}[{np.size(values)}] PROGMEM = {{{vals}}};\n"


def write_header(q, selftest):
    h = []
    h.append("// model.h - genere par train_model.py : ne pas modifier a la main.\n")
    h.append("// Reseau dense 6 -> 12 -> 3, poids int8, activations int8, accumulation int32.\n")
    h.append("#pragma once\n#include <stdint.h>\n")
    h.append("#ifdef ARDUINO\n#include <avr/pgmspace.h>\n#else\n#define PROGMEM\n"
             "#define pgm_read_byte(p) (*(const uint8_t*)(p))\n"
             "#define pgm_read_dword(p) (*(const uint32_t*)(p))\n#endif\n\n")
    h.append(f"#define FG_N_IN {N_IN}\n#define FG_N_HID {N_HID}\n#define FG_N_OUT {N_OUT}\n")
    h.append(f"const float FG_M1 = {float(q['M1']):.9g}f;   // re-quantification couche cachee\n")
    h.append(f"const float FG_S2 = {float(q['S2']):.9g}f;   // acc2 -> logits\n")
    h.append(c_array("FG_W1", "int8_t", q["W1q"]))
    h.append(c_array("FG_B1", "int32_t", q["b1q"]))
    h.append(c_array("FG_W2", "int8_t", q["W2q"]))
    h.append(c_array("FG_B2", "int32_t", q["b2q"]))
    h.append("""
// Entree : 6 caracteristiques deja quantifiees en int8 (x / (1/127)).
// Sortie : out[3] = scores int32 ; la classe = l'indice du plus grand.
static inline uint8_t fg_predict(const int8_t xq[FG_N_IN], int32_t out[FG_N_OUT]) {
  uint8_t hq[FG_N_HID];
  for (uint8_t j = 0; j < FG_N_HID; j++) {
    int32_t acc = (int32_t)pgm_read_dword(&FG_B1[j]);
    for (uint8_t i = 0; i < FG_N_IN; i++)
      acc += (int32_t)(int8_t)pgm_read_byte(&FG_W1[j * FG_N_IN + i]) * xq[i];
    if (acc < 0) acc = 0;                                  // ReLU
    float v = (float)acc * FG_M1 + 0.5f;
    int32_t r = (int32_t)v;                                // v >= 0 : troncature = arrondi
    hq[j] = (uint8_t)(r > 127 ? 127 : r);
  }
  uint8_t best = 0;
  for (uint8_t k = 0; k < FG_N_OUT; k++) {
    int32_t acc = (int32_t)pgm_read_dword(&FG_B2[k]);
    for (uint8_t j = 0; j < FG_N_HID; j++)
      acc += (int32_t)(int8_t)pgm_read_byte(&FG_W2[k * FG_N_HID + j]) * (int32_t)hq[j];
    out[k] = acc;
    if (acc > out[best]) best = k;
  }
  return best;
}
""")
    # auto-test au demarrage : 3 exemples avec la sortie exacte attendue
    xs, ys, outs = selftest
    h.append("\n// Auto-test au demarrage : memes resultats qu'en Python, au bit pres.\n")
    h.append("#define FG_N_SELFTEST 3\n")
    h.append(c_array("FG_ST_X", "int8_t", xs))
    h.append(c_array("FG_ST_OUT", "int32_t", outs))
    h.append(c_array("FG_ST_CLASS", "uint8_t", ys))
    open("model.h", "w").write("".join(h))


def main():
    rng = np.random.default_rng(SEED)
    X, y = generate(1500, rng, 0.01)
    Xv, yv = generate(300, np.random.default_rng(SEED + 1), 0.01)
    Xt, yt = generate(500, np.random.default_rng(SEED + 2), 0.02)   # jamais vu, plus de bruit

    print("Entrainement (graine", SEED, ")")
    params = train(X, y, Xv, yv)
    q = quantize(params, X)

    Xtq = quant_input(Xt)
    acc2 = predict_int8(q, Xtq)
    pf, pq, pb = predict_float(params, Xt), acc2.argmax(1), baseline(Xt)
    print(f"\nJeu de test ({len(yt)} exemples jamais vus) :")
    print(f"  baseline (seuils) : {(pb == yt).mean() * 100:.1f} %")
    print(f"  reseau float32    : {(pf == yt).mean() * 100:.1f} %")
    print(f"  reseau int8       : {(pq == yt).mean() * 100:.1f} %")
    print(f"  float et int8 en accord sur {(pf == pq).mean() * 100:.1f} % des exemples")
    print("\nMatrice de confusion int8 (lignes = vrai, colonnes = predit) :")
    print("        " + " ".join(f"{c:>6}" for c in CLASSES))
    for i, c in enumerate(CLASSES):
        print(f"  {c:>5} " + " ".join(f"{int(((yt == i) & (pq == j)).sum()):6d}" for j in range(3)))
    n_par = N_IN * N_HID + N_HID + N_HID * N_OUT + N_OUT
    print(f"\nParametres : {n_par} ; MAC par inference : {N_IN * N_HID + N_HID * N_OUT}")
    print(f"Taille int8 : {N_IN * N_HID + N_HID * N_OUT} o de poids + {(N_HID + N_OUT) * 4} o de biais int32")

    idx = [int(np.where((yt == k) & (pq == k))[0][0]) for k in range(3)]
    write_header(q, (Xtq[idx], yt[idx], acc2[idx]))
    np.savetxt("test_vectors.csv", np.hstack([Xtq.astype(int), acc2, yt[:, None]]),
               fmt="%d", delimiter=",")
    print("\nEcrit : model.h, test_vectors.csv")


if __name__ == "__main__":
    main()
