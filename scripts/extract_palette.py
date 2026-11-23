"""Extrait les couleurs dominantes du logo MyBakup avec Pillow."""

from collections import Counter
from pathlib import Path

from PIL import Image


def main() -> None:
    logo = Path("public/assets/mybakup_logo.png")
    if not logo.is_file():
        raise FileNotFoundError("public/assets/mybakup_logo.png est introuvable")

    image = Image.open(logo).convert("RGB")
    quantized = image.quantize(colors=16)
    palette = quantized.getpalette()
    counts = Counter(quantized.getdata())
    for index, count in counts.most_common(12):
        red, green, blue = palette[index * 3:index * 3 + 3]
        print(f"#{red:02X}{green:02X}{blue:02X} {count}")


if __name__ == "__main__":
    main()
