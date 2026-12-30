"""Colour validation and accessible foreground selection for school branding."""
import re

_HEX = re.compile(r"^#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def normalize_hex_color(value: str) -> str:
    if not isinstance(value, str) or not _HEX.fullmatch(value.strip()):
        raise ValueError("Colour must be a 3- or 6-digit hexadecimal value")
    raw = value.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(channel * 2 for channel in raw)
    return f"#{raw.lower()}"


def _luminance(color: str) -> float:
    value = normalize_hex_color(color)[1:]
    channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: str, second: str) -> float:
    values = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (values[0] + 0.05) / (values[1] + 0.05)


def foreground_for_brand(background: str) -> str:
    """Return black or white with the strongest WCAG AA contrast."""
    safe_background = normalize_hex_color(background)
    black = contrast_ratio(safe_background, "#000000")
    white = contrast_ratio(safe_background, "#ffffff")
    foreground = "#000000" if black >= white else "#ffffff"
    if contrast_ratio(safe_background, foreground) < 4.5:
        raise ValueError("Brand colour cannot meet WCAG AA contrast")
    return foreground


def readable_text_on_light_surface(color: str) -> str:
    """Use the brand colour on white only when it has 4.5:1 contrast."""
    safe_color = normalize_hex_color(color)
    return safe_color if contrast_ratio(safe_color, "#ffffff") >= 4.5 else "#1e293b"
