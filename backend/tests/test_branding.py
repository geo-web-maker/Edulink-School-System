import pytest

from backend.services.branding import (
    contrast_ratio,
    foreground_for_brand,
    normalize_hex_color,
    readable_text_on_light_surface,
)


@pytest.mark.parametrize("colour", ["#ffffff", "#000000", "#ffff00", "#ff0000", "#00ff00", "#0000ff", "#777777", "#f0e68c"])
def test_brand_foreground_always_meets_wcag_aa(colour):
    foreground = foreground_for_brand(colour)
    assert contrast_ratio(colour, foreground) >= 4.5


def test_invalid_brand_colour_is_rejected():
    with pytest.raises(ValueError, match="hexadecimal"):
        normalize_hex_color("rgb(12, 12, 12)")


def test_light_pdf_text_falls_back_when_brand_is_too_light():
    assert readable_text_on_light_surface("#ffff00") == "#1e293b"
    assert readable_text_on_light_surface("#0b3d91") == "#0b3d91"
