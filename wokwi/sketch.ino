// FireGuard - detection d'incendie TinyML sur Arduino Uno (simulation Wokwi)
// Capteurs : flamme (A0), fumee MQ-2 (A1), DHT22 (D4)
// Sorties  : relais -> pompe (D7), buzzer (D8), LED rouge (D12), ecran LCD I2C
// Modele   : reseau dense int8 6 -> 12 -> 3 (model.h, genere par train_model.py)

#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <DHT.h>
#include "model.h"

// ---------- Broches ----------
const uint8_t PIN_FLAME  = A0;
const uint8_t PIN_SMOKE  = A1;
const uint8_t PIN_DHT    = 4;
const uint8_t PIN_RELAY  = 7;
const uint8_t PIN_BUZZER = 8;
const uint8_t PIN_LED    = 12;

// Si la LED bleue "pompe" est allumee des le demarrage, mettre true.
const bool RELAY_ACTIVE_LOW = false;

#define DHT_TYPE DHT22          // DHT22 dans Wokwi ; DHT11 sur le vrai montage
DHT dht(PIN_DHT, DHT_TYPE);
LiquidCrystal_I2C lcd(0x27, 16, 2);

// ---------- Reglages de la decision ----------
const float   SEUIL_PROBA_FEU = 0.80;   // proba FEU minimale
const uint8_t FEU_DE_SUITE    = 3;      // 3 predictions x 0,5 s = 1,5 s
const unsigned long ARRET_SANS_FEU = 10000;   // pompe coupee apres 10 s sans feu
const unsigned long MARCHE_MAX     = 30000;   // 30 s maximum (reservoir)
const unsigned long PAUSE_APRES_MAX = 10000;  // puis 10 s de pause
const unsigned long PAUSE_STOP = 30000;       // commande STOP : pompe bloquee 30 s
const float   SEUIL_PROBA_ALARME = 0.60;   // en dessous : prediction ignoree

// ---------- Fenetre : 20 mesures x 100 ms = 2 s ----------
const uint8_t N = 20;
int flameBuf[N], smokeBuf[N];
uint8_t idx = 0;
bool full = false;

// Valeurs de depart (calibration au demarrage, sans feu)
float flameBase = 0, smokeBase = 0, tempBase = NAN;
bool calibrated = false;

// Temperature : 5 lectures x 2 s = 10 s d'historique
float tempHist[5];
uint8_t tIdx = 0, tCount = 0;
float tempNow = NAN;

enum { AUTRE = 0, FUMEE = 1, FEU = 2 };
const char* const NOMS[] = { "AUTRE", "FUMEE", "FEU" };

unsigned long tSample = 0, tDht = 0, tInfer = 0, tPumpOn = 0, tLastFire = 0, tStart = 0;
uint8_t fireCount = 0;
bool pumpOn = false, camFire = false;
unsigned long pauseUntil = 0;   // pompe interdite jusqu'a cet instant

// ------------------------------------------------------------
void setPump(bool on) {
  pumpOn = on;
  digitalWrite(PIN_RELAY, (on != RELAY_ACTIVE_LOW) ? HIGH : LOW);
  if (on) tPumpOn = millis();
}

float clip1(float v) { return v > 1 ? 1 : (v < -1 ? -1 : v); }

// Les 6 caracteristiques, comme dans train_model.py
void features(float f[FG_N_IN]) {
  float sumDevF = 0, maxDevF = 0, sumRiseS = 0;
  for (uint8_t i = 0; i < N; i++) {
    float d = fabs(flameBuf[i] - flameBase);
    sumDevF += d;
    if (d > maxDevF) maxDevF = d;
    float r = smokeBuf[i] - smokeBase;
    sumRiseS += (r > 0 ? r : 0);
  }
  int oldest = smokeBuf[idx];                 // idx = case la plus ancienne
  int newest = smokeBuf[(idx + N - 1) % N];
  float t0 = isnan(tempNow) ? 0 : tempNow - tempBase;
  float t10 = 0;
  if (tCount >= 5) t10 = tempNow - tempHist[tIdx];   // tIdx = lecture la plus ancienne
  f[0] = clip1(sumDevF / N / 1023.0);
  f[1] = clip1(maxDevF / 1023.0);
  f[2] = clip1(sumRiseS / N / 1023.0);
  f[3] = clip1((newest - oldest) / 1023.0);
  f[4] = clip1(t0 / 50.0);
  f[5] = clip1(t10 / 10.0);
}

void quantizeInput(const float f[FG_N_IN], int8_t xq[FG_N_IN]) {
  for (uint8_t i = 0; i < FG_N_IN; i++) {
    float v = floor(f[i] * 127.0 + 0.5);
    if (v > 127) v = 127;
    if (v < -127) v = -127;
    xq[i] = (int8_t)v;
  }
}

// Probabilite de chaque classe (softmax des scores)
void softmax(const int32_t out[FG_N_OUT], float p[FG_N_OUT]) {
  float m = out[0];
  for (uint8_t k = 1; k < FG_N_OUT; k++) if (out[k] > m) m = out[k];
  float s = 0;
  for (uint8_t k = 0; k < FG_N_OUT; k++) { p[k] = exp((out[k] - m) * FG_S2); s += p[k]; }
  for (uint8_t k = 0; k < FG_N_OUT; k++) p[k] /= s;
}

// Auto-test : le modele doit redonner exactement les sorties de Python
bool selfTest() {
  for (uint8_t s = 0; s < FG_N_SELFTEST; s++) {
    int8_t xq[FG_N_IN];
    for (uint8_t i = 0; i < FG_N_IN; i++) xq[i] = (int8_t)pgm_read_byte(&FG_ST_X[s * FG_N_IN + i]);
    int32_t out[FG_N_OUT];
    uint8_t c = fg_predict(xq, out);
    if (c != pgm_read_byte(&FG_ST_CLASS[s])) return false;
    for (uint8_t k = 0; k < FG_N_OUT; k++)
      if (out[k] != (int32_t)pgm_read_dword(&FG_ST_OUT[s * FG_N_OUT + k])) return false;
  }
  return true;
}

// Commandes recues de la Raspberry Pi (ou tapees dans le moniteur serie)
void readCommand() {
  static char buf[16];
  static uint8_t n = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      buf[n] = 0;
      if (strcmp(buf, "CAM:FEU") == 0)      { camFire = true;  Serial.println(F("# camera : feu")); }
      else if (strcmp(buf, "CAM:OK") == 0)  { camFire = false; Serial.println(F("# camera : rien")); }
      else if (strcmp(buf, "STOP") == 0)    { setPump(false); pauseUntil = millis() + PAUSE_STOP; Serial.println(F("# STOP : pompe bloquee 30 s")); }
      n = 0;
    } else if (n < sizeof(buf) - 1) {
      buf[n++] = c;
    }
  }
}

void showLcd(uint8_t c, float pc, const float f[FG_N_IN]) {
  lcd.setCursor(0, 0);
  lcd.print(NOMS[c]);
  lcd.print(F("     "));
  lcd.setCursor(6, 0);
  int pct = (int)(pc * 100 + 0.5);
  if (pct < 100) lcd.print(' ');
  if (pct < 10) lcd.print(' ');
  lcd.print(pct);
  lcd.print(F("% P:"));
  lcd.print(pumpOn ? F("ON ") : F("OFF"));
  lcd.setCursor(0, 1);
  lcd.print(F("F"));   lcd.print((int)(f[1] * 99 + 0.5));
  lcd.print(F(" G"));  lcd.print((int)(f[2] * 99 + 0.5));
  lcd.print(F(" T"));  lcd.print(isnan(tempNow) ? 0.0 : tempNow, 1);
  lcd.print(F("    "));
}

// ------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_RELAY, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED, OUTPUT);
  setPump(false);
  dht.begin();
  lcd.init();
  lcd.backlight();

  Serial.println(F("# FireGuard v1 - modele int8 6-12-3"));
  bool ok = selfTest();
  Serial.println(ok ? F("# AUTO-TEST OK (C = Python)") : F("# AUTO-TEST ECHEC"));
  lcd.print(ok ? F("Auto-test OK") : F("Auto-test ECHEC"));
  lcd.setCursor(0, 1);
  lcd.print(F("Calibration..."));
  Serial.println(F("# calibration 3 s : ne pas toucher aux capteurs"));
  Serial.println(F("# D,flamme_dev,fumee_hausse,temp,classe,proba,pompe,inference_us"));
  tStart = millis();
}

void loop() {
  unsigned long now = millis();

  // 1. Mesure toutes les 100 ms
  if (now - tSample >= 100) {
    tSample = now;
    flameBuf[idx] = analogRead(PIN_FLAME);
    smokeBuf[idx] = analogRead(PIN_SMOKE);
    idx = (idx + 1) % N;
    if (idx == 0) full = true;
  }

  // 2. Temperature toutes les 2 s
  if (now - tDht >= 2000) {
    tDht = now;
    float t = dht.readTemperature();
    if (!isnan(t)) {
      if (isnan(tempBase)) tempBase = t;
      tempHist[tIdx] = t;
      tIdx = (tIdx + 1) % 5;
      if (tCount < 5) tCount++;
      tempNow = t;
    }
  }

  // 3. Calibration : valeurs de depart apres 3 s
  if (!calibrated && full && now - tStart >= 3000) {
    long sF = 0, sS = 0;
    for (uint8_t i = 0; i < N; i++) { sF += flameBuf[i]; sS += smokeBuf[i]; }
    flameBase = sF / (float)N;
    smokeBase = sS / (float)N;
    calibrated = true;
    lcd.clear();
    Serial.print(F("# depart : flamme=")); Serial.print(flameBase, 0);
    Serial.print(F(" fumee="));            Serial.println(smokeBase, 0);
  }

  // 4. Prediction toutes les 0,5 s
  if (calibrated && now - tInfer >= 500) {
    tInfer = now;
    float f[FG_N_IN];
    features(f);
    int8_t xq[FG_N_IN];
    quantizeInput(f, xq);

    unsigned long t0 = micros();
    int32_t out[FG_N_OUT];
    uint8_t c = fg_predict(xq, out);
    unsigned long dt = micros() - t0;            // temps d'inference
    float p[FG_N_OUT];
    softmax(out, p);

    bool feuSur = (c == FEU && p[FEU] >= SEUIL_PROBA_FEU);
    fireCount = feuSur ? fireCount + 1 : 0;
    if (feuSur) tLastFire = now;

    // Decision : FEU 3 fois de suite, ou 1 fois si la camera de la Pi a vu du feu
    bool pause = (long)(pauseUntil - now) > 0;
    if (!pumpOn && !pause && (fireCount >= FEU_DE_SUITE || (feuSur && camFire))) {
      setPump(true);
      Serial.println(F("# POMPE ON"));
    }
    if (pumpOn && now - tPumpOn > MARCHE_MAX) {
      setPump(false);
      pauseUntil = now + PAUSE_APRES_MAX;
      Serial.println(F("# pompe : 30 s atteintes, pause"));
    } else if (pumpOn && now - tLastFire > ARRET_SANS_FEU) {
      setPump(false);
      Serial.println(F("# POMPE OFF : plus de feu"));
    }

    // Classe retenue pour les alarmes : une prediction peu sure compte comme AUTRE
    uint8_t cr = (p[c] >= SEUIL_PROBA_ALARME) ? c : (uint8_t)AUTRE;
    // Alarmes : son aigu pour FEU, son grave pour FUMEE
    bool alarme = (cr != AUTRE) || pumpOn;
    digitalWrite(PIN_LED, alarme ? HIGH : LOW);
    if (cr == FEU || pumpOn) tone(PIN_BUZZER, 2000);
    else if (cr == FUMEE)    tone(PIN_BUZZER, 800);
    else                    noTone(PIN_BUZZER);

    showLcd(c, p[c], f);

    Serial.print(F("D,"));
    Serial.print(f[1], 3);   Serial.print(',');
    Serial.print(f[2], 3);   Serial.print(',');
    Serial.print(isnan(tempNow) ? 0.0 : tempNow, 1); Serial.print(',');
    Serial.print(NOMS[c]);   Serial.print(',');
    Serial.print(p[c], 2);   Serial.print(',');
    Serial.print(pumpOn ? 1 : 0); Serial.print(',');
    Serial.println(dt);
  }

  readCommand();
}
