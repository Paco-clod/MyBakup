"""Calcule les contrastes WCAG des couleurs principales de l'interface."""


def luminance(hex_color: str) -> float:
    channels = [int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def main() -> None:
    pairs = [
        ("text / surface", "#171618", "#FFFFFF"),
        ("secondary / surface", "#C43D13", "#FFFFFF"),
        ("accent / surface", "#8A5200", "#FFFFFF"),
        ("focus / surface", "#005FCC", "#FFFFFF"),
        ("emergency / emergency-light", "#B42318", "#FFF1F0"),
        ("emergency text / emergency-light", "#7A271A", "#FFF1F0"),
        ("high contrast text AAA", "#000000", "#FFFFFF"),
        ("high contrast accent AAA", "#7A2700", "#FFFFFF"),
        ("eco primary text", "#F8FAFC", "#1E293B"),
        ("eco secondary text", "#CBD5E1", "#0F172A"),
    ]
    failed = False
    for label, first, second in pairs:
        ratio = contrast(first, second)
        threshold = (
            7.0 if "AAA" in label else
            3.0 if label.startswith("accent") else
            4.5
        )
        passed = ratio >= threshold
        failed |= not passed
        print(f"{label}: {first} sur {second} = {ratio:.2f}:1 ({'OK' if passed else 'NON'})")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
