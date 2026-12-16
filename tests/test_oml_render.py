"""The render workflow (oml.md section 7; IP-OML-17): today's nose drawn by `freecadcmd` into every
view of section 7.1, each labeled with its file, `U` and comb scale.
"""

from pathlib import Path

import oml_export
import oml_render
import pytest
from conftest import requires_freecad  # noqa: E402
from oml import definition as od

pytestmark = requires_freecad

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
SHADED = ("front", "side", "top", "isometric")


def test_oml_render_writes_every_view(tmp_path: Path):
    path = oml_export.OML_DIR / "nose.toml"
    nose = od.read(path)
    manifest = oml_render.render(path, tmp_path, 1.0)
    views = {v["file"]: v for v in manifest["views"]}

    names = [st.name for st in od.only_segment(nose).stations]
    expected = {f"nose_shaded_{v}.png" for v in SHADED}
    expected |= {f"nose_section_{n}.png" for n in names}
    expected |= {
        f"nose_section_between_{a}_{b}.png" for a, b in zip(names, names[1:], strict=False)
    }
    assert set(views) == expected
    assert manifest["comb_scale_mm2"] > 0
    for name, view in views.items():
        data = (tmp_path / name).read_bytes()
        assert data.startswith(PNG_MAGIC) and len(data) > 10_000
        caption = view["caption"]
        assert "nose.toml" in caption and "U = 1" in caption and "comb" in caption


def test_oml_render_refuses_nonpositive_u(tmp_path: Path):
    with pytest.raises(ValueError, match="unit size"):
        oml_render.render(oml_export.OML_DIR / "nose.toml", tmp_path, 0.0)
