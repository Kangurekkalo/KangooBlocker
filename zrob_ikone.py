import os
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("BRAK: Pillow. Wpisz: python -m pip install pillow")
    sys.exit()

# Użycie: python zrob_ikone.py plik.png [kolor_tla]
# kolor_tla: biale, pomaranczowe, brak (domyślnie: brak)
zrodlo = sys.argv[1] if len(sys.argv) > 1 else "logo.png"
tlo_nazwa = sys.argv[2] if len(sys.argv) > 2 else "brak"
KOLORY = {
    "biale": (255, 255, 255, 255),
    "pomaranczowe": (217, 128, 31, 255),
    "brak": None,
}

if not os.path.exists(zrodlo):
    print("BRAK pliku:", zrodlo)
    print("Pliki tutaj:", os.listdir("."))
    sys.exit()
if tlo_nazwa not in KOLORY:
    print("Kolor tła do wyboru: biale, pomaranczowe, brak")
    sys.exit()

obraz = Image.open(zrodlo).convert("RGBA")
rozmiar = 256
plotno = Image.new("RGBA", (rozmiar, rozmiar), (0, 0, 0, 0))
kolor = KOLORY[tlo_nazwa]
if kolor:
    ImageDraw.Draw(plotno).rounded_rectangle(
        (0, 0, rozmiar - 1, rozmiar - 1), radius=48, fill=kolor)
obraz.thumbnail((int(rozmiar * 0.85), int(rozmiar * 0.85)))
plotno.paste(obraz, ((rozmiar - obraz.width) // 2, (rozmiar - obraz.height) // 2), obraz)
plotno.save("kangur.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("Gotowe: kangur.ico")