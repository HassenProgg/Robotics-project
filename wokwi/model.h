// model.h - genere par train_model.py : ne pas modifier a la main.
// Reseau dense 6 -> 12 -> 3, poids int8, activations int8, accumulation int32.
#pragma once
#include <stdint.h>
#ifdef ARDUINO
#include <avr/pgmspace.h>
#else
#define PROGMEM
#define pgm_read_byte(p) (*(const uint8_t*)(p))
#define pgm_read_dword(p) (*(const uint32_t*)(p))
#endif

#define FG_N_IN 6
#define FG_N_HID 12
#define FG_N_OUT 3
const float FG_M1 = 0.00541529991f;   // re-quantification couche cachee
const float FG_S2 = 0.000673602917f;   // acc2 -> logits
const int8_t FG_W1[72] PROGMEM = {-60, -88, 85, 57, -73, -33, -4, -15, -8, -27, 13, 11, 45, 70, 48, 53, 49, 22, 13, -9, -12, -24, 20, -11, -64, -58, 72, 47, -21, -1, 86, 26, 34, 29, 45, 61, -70, -89, -127, -57, -16, -59, 16, 38, 104, 66, 48, 40, 10, -5, 1, 9, -40, -13, -91, -92, 59, 75, -54, 10, -47, -15, -3, 7, 9, 11, -16, -19, 12, -12, -38, -34};
const int32_t FG_B1[12] PROGMEM = {2923, -1030, -2476, -1216, 1125, -1055, 7993, -512, -1055, 2694, -850, -1044};
const int8_t FG_W2[36] PROGMEM = {-110, 3, -43, 5, -92, -43, 127, -86, 2, -93, -15, -18, 43, 2, -76, -9, 76, -29, -102, 63, -2, 79, -29, -21, -89, -13, 65, -10, -53, 70, -107, 80, -12, -87, -27, -17};
const int32_t FG_B2[3] PROGMEM = {1590, -1463, -1561};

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

// Auto-test au demarrage : memes resultats qu'en Python, au bit pres.
#define FG_N_SELFTEST 3
const int8_t FG_ST_X[18] PROGMEM = {0, 2, 5, 4, 17, 19, -1, 12, 48, 38, 10, 17, 23, 33, 75, 18, 18, 22};
const int32_t FG_ST_OUT[9] PROGMEM = {1598, -2269, -5642, -14407, 6405, -3495, -12609, 2151, 4441};
const uint8_t FG_ST_CLASS[3] PROGMEM = {0, 1, 2};
