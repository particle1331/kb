from wilkinson_shift_study import pipeline


def test_svg_template_defined() -> None:
    assert "<svg" in pipeline._SVG
