# Genere fireguard_cablage.svg ; PNG : rsvg-convert -z 2 fireguard_cablage.svg -o fireguard_cablage.png
# Schema de cablage FireGuard (Arduino Uno) - d'apres diagram.json (Wokwi) et sketch.ino
W, H = 1800, 930
F = "Inter"
o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
     f'<rect width="{W}" height="{H}" fill="#ffffff"/>']


def box(x0, y0, x1, y1, fill, stroke, lines, size=22, bold_first=True):
    o.append(f'<rect x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="3.5"/>')
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    lh = size * 1.25
    y = cy - lh * (len(lines) - 1) / 2
    for i, t in enumerate(lines):
        sz = size if i == 0 else size - 4
        col = "#1f2937" if i == 0 else "#4b5563"
        o.append(f'<text x="{cx}" y="{y}" font-family="{F}" font-size="{sz}" fill="{col}" text-anchor="middle" dominant-baseline="central"{" font-weight=\"600\"" if (i == 0 and bold_first) else ""}>{t}</text>')
        y += lh


def wire(pts, col, w=5, dash=None):
    d = "M" + " L".join(f"{x} {y}" for x, y in pts)
    da = f' stroke-dasharray="{dash}"' if dash else ''
    o.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"{da}/>')
    for x, y in (pts[0], pts[-1]):
        o.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{col}"/>')


def text(x, y, t, col="#374151", size=20, anchor="middle", weight="400", italic=False):
    st = ' font-style="italic"' if italic else ''
    o.append(f'<text x="{x}" y="{y}" font-family="{F}" font-size="{size}" fill="{col}" text-anchor="{anchor}" font-weight="{weight}"{st}>{t}</text>')


SENS = ("#E8EDF3", "#2D5D8A"); ACT = ("#F9E5E5", "#D33030"); PI = ("#EEE8F6", "#7B3FB0"); UNO = ("#E3F0F4", "#127C91")
# Arduino Uno
o.append(f'<rect x="720" y="250" width="360" height="500" rx="14" fill="{UNO[0]}" stroke="{UNO[1]}" stroke-width="4"/>')
text(900, 420, "Arduino Uno R3", "#0f4c5c", 30, weight="600")
text(900, 458, "ATmega328P · 16 MHz", "#0f4c5c", 21)
text(900, 490, "32 Ko Flash · 2 Ko RAM", "#0f4c5c", 21)
text(900, 530, "modèle int8 6-12-3", "#0f4c5c", 21, italic=True)
pins_l = {"A0": 320, "A1": 420, "A4 (SDA)": 580, "A5 (SCL)": 650}
pins_r = {"D4": 320, "D7": 430, "D8": 540, "D12": 650}
for n, y in pins_l.items():
    text(738, y + 7, n, "#0f4c5c", 19, "start", "600")
for n, y in pins_r.items():
    text(1062, y + 7, n, "#0f4c5c", 19, "end", "600")
text(820, 735, "5V", "#B91C1C", 19, weight="600"); text(980, 735, "GND", "#111827", 19, weight="600")
text(900, 282, "USB", "#5B2C83", 19, weight="600")

# Raspberry Pi (USB)
box(740, 50, 1060, 150, PI[0], PI[1], ["Raspberry Pi 4", "caméra + modèle de vision"])
wire([(900, 150), (900, 250)], "#7B3FB0", 6)
text(915, 205, "câble USB · série 115 200 bauds (CAM:FEU, CAM:OK, STOP)", "#7B3FB0", 19, "start")

# capteurs (gauche)
box(150, 280, 520, 360, *SENS, ["Capteur de flamme KY-026", "AOUT → A0 · VCC → 5V · GND → GND"])
box(150, 380, 520, 460, *SENS, ["Capteur de fumée MQ-2", "AOUT → A1 · VCC → 5V · GND → GND"])
box(150, 560, 520, 670, *ACT, ["Écran LCD 16×2 I2C (0x27)", "SDA → A4 · SCL → A5", "VCC → 5V · GND → GND"])
wire([(520, 320), (720, 320)], "#F28C28")
wire([(520, 420), (720, 420)], "#7C7C7C")
wire([(520, 590), (720, 580)], "#2F6FD6")
wire([(520, 640), (720, 650)], "#9CA3AF")

# capteur temperature et actionneurs (droite)
box(1280, 280, 1580, 360, *SENS, ["DHT22 (Wokwi) / DHT11", "DATA → D4 · VCC → 5V · GND"])
box(1280, 390, 1500, 470, *ACT, ["Module relais", "IN → D7 · VCC → 5V"])
box(1580, 385, 1760, 475, *ACT, ["Pompe 5 V", "(LED bleue", "dans Wokwi)"], 21)
box(1280, 500, 1580, 580, *ACT, ["Buzzer", "+ → D8 · − → GND"])
box(1280, 610, 1580, 690, *ACT, ["LED rouge d'alarme", "D12 → 220 Ω → LED → GND"])
wire([(1080, 320), (1280, 320)], "#1E9E57")
wire([(1080, 430), (1280, 430)], "#8B3FD1")
wire([(1500, 430), (1580, 430)], "#2F6FD6")
wire([(1080, 540), (1280, 540)], "#D4A106")
wire([(1080, 650), (1280, 650)], "#D33030")
text(1540, 505 - 115, "NO", "#374151", 17)

# alimentation
wire([(820, 750), (820, 800)], "#D33030", 6)
wire([(980, 750), (980, 800)], "#111827", 6)
o.append('<rect x="300" y="800" width="590" height="40" rx="6" fill="#FDECEC" stroke="#D33030" stroke-width="2"/>')
text(595, 827, "rail 5 V : alimente tous les modules (VCC)", "#991B1B", 19)
o.append('<rect x="910" y="800" width="590" height="40" rx="6" fill="#F3F4F6" stroke="#111827" stroke-width="2"/>')
text(1205, 827, "rail GND : masse commune de tous les modules", "#111827", 19)
text(900, 900, "Vrai montage : la pompe a sa propre alimentation, commutée par le relais (COM / NO) ; "
     "elle ne passe jamais par l'Uno.", "#4b5563", 20, italic=True)
o.append("</svg>")
open("fireguard_cablage.svg", "w").write("\n".join(o))
