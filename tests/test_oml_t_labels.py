"""The tool that writes a free-form station's `t` from its neighbors (oml.md section 3.3;
oml_loft.md section 4.4; IP-OML-62)."""

import math
from dataclasses import replace

import numpy as np
import oml_export
import oml_t_labels
import pytest
from oml import definition as od
from oml import free_form as ff
from oml import loft, vsp_io
from oml import sections as sec
from oml import t_labels as tl
from test_oml_free_form import (
    BLANK,
    CIRCLE,
    HERMITE,
    NOSE,
    PENTAGON,
    SQUARE_POLYGON,
    TAIL,
    ZERO,
    _body,
    _farthest_mm,
    _hand_square,
    _points,
    _with_station,
)


def _rounded(width: float, height: float, radius: float) -> od.RoundedRectangle:
    corners = dict.fromkeys(od.Corner, radius)
    return od.RoundedRectangle(width, height, corners, 0.0, 0.0, 0.5, True)


def _rectangle(width: float, height: float) -> od.Polygon:
    return od.Polygon(width, height, SQUARE_POLYGON.points, SQUARE_POLYGON.t)


def _turned(quarter: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    return tuple(((y, z), (z, -y), (-y, -z), (-z, y))[q] for q in range(4) for y, z in quarter)


def _square_on_nose() -> od.Segment:
    """Today's nose with its first square written by hand, exactly its own mirror image."""
    return od.mirrored(_with_station(NOSE, 2, section=_hand_square()))


def _label(section, neighbor) -> tl.Labeled:
    return tl.write_labels(_body((section, ZERO), (neighbor, ZERO)), "s0")


def _points_kept(before: od.Segment, after: od.Segment, k: int) -> None:
    assert after.stations[k].section.points == before.stations[k].section.points
    assert after.stations[:k] + after.stations[k + 1 :] == (
        before.stations[:k] + before.stations[k + 1 :]
    )


NARROW = _rounded(0.03, 0.06, 0.01)
#: The 30 mm x 60 mm rectangle with each corner cut by a 10 mm chamfer.
CHAMFERED = od.Polygon(
    0.03,
    0.06,
    (
        *((0.5, 0.0), (0.5, -1 / 3), (1 / 6, -0.5), (0.0, -0.5), (-1 / 6, -0.5), (-0.5, -1 / 3)),
        *((-0.5, 0.0), (-0.5, 1 / 3), (-1 / 6, 0.5), (0.0, 0.5), (1 / 6, 0.5), (0.5, 1 / 3)),
    ),
    (0.0, 0.3, 0.8, 1.0, 1.2, 1.7, 2.0, 2.3, 2.8, 3.0, 3.2, 3.7),
)


def test_oml_t_tool_rule_g_joins_corner_to_corner():
    a, b = TAIL.stations
    wide = replace(_hand_square(), width_m=a.section.width_m, height_m=a.section.height_m)
    ends = [replace(a, controls=BLANK), replace(b, controls=BLANK)]
    exact = replace(TAIL, stations=tuple(ends))
    body = od.mirrored(_with_station(exact, 0, section=wide))
    done = tl.write_labels(body, a.name)
    assert done.notes == ()
    _points_kept(body, done.segment, 0)
    assert done.t[:4] == pytest.approx([0.0, 1 / 3, 5 / 6, 1.0], abs=1e-3)
    found = _points(loft.loft(done.segment), (0.15, 0.5, 0.85))
    assert _farthest_mm(found, loft.loft(exact)) < 0.08


@pytest.mark.parametrize("size", [(0.03, 0.06), (0.1, 0.1)], ids=["same", "square"])
def test_oml_t_tool_sharp_knot_takes_bisector(size):
    done = _label(_rectangle(*size), NARROW)
    assert done.notes == ()
    assert done.t == pytest.approx([0.5 * k for k in range(8)], abs=1e-9)


def test_oml_t_tool_knot_facing_stretch_takes_middle():
    done = _label(_rectangle(0.03, 0.06), CHAMFERED)
    assert done.notes == ()
    assert done.t == pytest.approx([0.0, 0.55, 1.0, 1.45, 2.0, 2.55, 3.0, 3.45], abs=1e-9)


def test_oml_t_tool_corner_facing_sharp_point_straddles_it():
    """A 100 mm square with 10 mm corners, each two cubics, against a 30 mm x 60 mm rectangle: each
    corner's middle goes to the vertex and its ends to either side of it."""
    h, r = 0.5, 0.1
    c, k = h - r, 4.0 / 3.0 * math.tan(math.pi / 16) * r
    m = r * math.sqrt(0.5)
    q = k * math.sqrt(0.5)
    quarter = [
        *((h, 0.0), (h, -c / 3), (h, -2 * c / 3), (h, -c), (h, -c - k)),
        *((c + m + q, -c - m + q), (c + m, -c - m), (c + m - q, -c - m - q)),
        *((c + k, -h), (c, -h), (2 * c / 3, -h), (c / 3, -h)),
    ]
    t = tuple(float(i + x) for i in range(4) for x in (0.0, 0.4, 0.5, 0.6))
    section = od.BezierSpline(0.1, 0.1, _turned(quarter), t, (True,) * 16)
    done = _label(section, _rectangle(0.03, 0.06))
    assert done.notes == ()
    assert np.all(np.diff(done.t) > 0.0)
    other = done.segment.stations[1]
    stretches = ff.stretches(other, sec.build(other))
    polar = []
    for v in done.t[1:4]:
        x = next(x for x in stretches if x.t0 <= v <= x.t1)
        y, z = x.segment.point((v - x.t0) / (x.t1 - x.t0))
        polar.append(math.degrees(math.atan2(-z, y)))
    assert polar == pytest.approx([59.1, math.degrees(math.atan(2.0)), 67.3], abs=0.1)


def test_oml_t_tool_falls_back_to_rule_l():
    body = _square_on_nose()
    name, before = body.stations[2].name, body.stations[1].name
    done = tl.write_labels(body, name, 0.0)
    assert len(done.notes) == 1
    assert name in done.notes[0] and before in done.notes[0] and "rule L" in done.notes[0]
    _points_kept(body, done.segment, 2)
    # Each half side is 40 mm of a quarter 80 mm and a quarter circle of 10 mm long.
    assert done.t[1] == pytest.approx(0.04 / (0.08 + math.pi / 2 * 0.01), abs=1e-5)
    ours = [p for p in loft.loft(done.segment) if p.span == 1]
    today = [p for p in loft.loft(NOSE) if p.span == 1]
    assert _farthest_mm(_points(ours, (0.15, 0.5, 0.85)), today) < 0.03


def test_oml_t_tool_weighs_two_neighbors():
    body = _square_on_nose()
    name = body.stations[2].name
    at = {w: np.array(tl.write_labels(body, name, w).t) for w in (0.0, 0.25, 0.5, 1.0)}
    # The nose mirrors in both diagonals too, which cut each corner at its middle.
    assert at[1.0][:5] == pytest.approx([0.0, 0.4, 0.5, 0.6, 1.0], abs=1e-9)
    for w in (0.25, 0.5):
        assert at[w] == pytest.approx(w * at[1.0] + (1 - w) * at[0.0], abs=1e-15)
        assert np.all(at[w][::4] == [0.0, 1.0, 2.0, 3.0])
    for bad in (None, 1.5, -0.1, math.nan):
        with pytest.raises(tl.LabelsRefused, match=name):
            tl.write_labels(body, name, bad)
    with pytest.raises(tl.LabelsRefused, match="'s0'.*no weight"):
        tl.write_labels(_body((SQUARE_POLYGON, ZERO), (CIRCLE, ZERO)), "s0", 0.5)


def test_oml_t_tool_converts_hermite_spline():
    h, c, m = 0.5, 0.4, 0.4 + 0.1 * math.sqrt(0.5)
    t = tuple(float(q + x) for q in range(4) for x in (0.0, 0.4, 0.5, 0.6))
    section = od.HermiteSpline(0.1, 0.1, _turned([(h, 0.0), (h, -c), (m, -m), (c, -h)]), t)
    body = _body((section, ZERO), (NARROW, ZERO))
    done = tl.write_labels(body, "s0")
    written = done.segment.stations[0].section
    assert isinstance(written, od.BezierSpline)
    assert all(written.smooth) and len(written.t) == 16
    assert "'s0'" in done.notes[0] and "bezier_spline" in done.notes[0]
    before = sec.build(body.stations[0]).segments
    after = sec.build(done.segment.stations[0]).segments
    for a, b in zip(before, after, strict=True):
        assert np.max(np.abs(a.poles - b.poles)) < 1e-16
    # Its handles reach outside the width and height, and the file holds it all the same.
    assert np.max(np.abs(written.points)) > 0.5
    whole = od.Definition("Body", (done.segment,), None)
    assert od.only_segment(od.parse(od.dumps(whole), "body.toml")).stations[0].section == written


def test_oml_t_tool_unmeasured_and_unlabeled_refused():
    with pytest.raises(tl.LabelsRefused, match="'s1'.*no t to write"):
        tl.write_labels(_body((PENTAGON, ZERO), (CIRCLE, ZERO)), "s1")
    with pytest.raises(tl.LabelsRefused, match="'s0'.*point"):
        _label(PENTAGON, od.Point())
    with pytest.raises(tl.LabelsRefused, match="'s0'.*t = 1.*OQ-DES-OML87"):
        _label(PENTAGON, CIRCLE)


def test_oml_t_tool_round_neighbor_by_normal():
    """Where nothing is straight, each knot of a smooth section goes to the circle's point with its
    normal, whatever it is labeled."""
    done = _label(HERMITE, CIRCLE)
    section = sec.build(done.segment.stations[0])
    for v, segment in list(zip(done.t, section.segments, strict=True))[1:]:
        y, z = segment.normal(0.0)
        assert v == pytest.approx((-math.atan2(z, y) / (math.pi / 2)) % 4.0, abs=1e-9)


def test_oml_t_tool_ellipse_neighbor_by_normal():
    """Each knot goes to the ellipse's point with its normal, whose t is even in the angle of the
    circle the ellipse is stretched from."""
    a, b = 0.05, 0.03
    done = _label(HERMITE, od.Ellipse(2 * a, 2 * b))
    assert not any("rule L" in note for note in done.notes)
    section = sec.build(done.segment.stations[0])
    for v, segment in list(zip(done.t, section.segments, strict=True))[1:]:
        y, z = segment.normal(0.0)
        assert v == pytest.approx((-math.atan2(b * z, a * y) / (math.pi / 2)) % 4.0, abs=1e-9)


def test_oml_t_tool_ellipse_neighbor_by_length():
    """A rectangle's straight sides face nothing straight on an ellipse, so each corner goes to the
    ellipse's point at the corner's fraction of the quarter's length."""
    a, b = 0.05, 0.03
    done = _label(_rectangle(2 * a, 2 * b), od.Ellipse(2 * a, 2 * b))
    assert len(done.notes) == 1 and "rule L" in done.notes[0]
    angle = np.linspace(0.0, math.pi / 2, 20001)
    steps = np.hypot(np.diff(a * np.cos(angle)), np.diff(b * np.sin(angle)))
    reached = np.concatenate([[0.0], np.cumsum(steps)])
    want = np.interp(b / (a + b) * reached[-1], reached, angle) / (math.pi / 2)
    assert done.t[1] == pytest.approx(want, abs=1e-6)


def test_oml_t_tool_command_writes_a_new_file(tmp_path, capsys):
    square = _square_on_nose()
    given, out = tmp_path / "in.toml", tmp_path / "out.toml"
    od.write(od.Definition("Body", (square,), None), given)
    name = square.stations[2].name
    oml_t_labels.main([str(given), str(out), name, "--weight", "1"])
    written = od.only_segment(od.read(out))
    assert written.stations[2].section.t[1] == pytest.approx(0.4, abs=1e-9)
    printed = capsys.readouterr().out
    # The section as the file holds it: the symmetry cell's points only.
    assert printed.startswith("type = ")
    assert printed.strip() in out.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        oml_t_labels.main([str(given), str(out), name, "--weight", "1"])


def test_oml_free_form_handle_outside_its_box_as_openvsp():
    """A spline's handles may lie outside the width and height, as OpenVSP's may, and the file's
    surface is OpenVSP's, within its re-approximation tolerance."""
    points = list(CURVE.points)
    points[1], points[-1] = (0.5, -0.65), (0.5, 0.65)
    body = _body((replace(CURVE, points=tuple(points)), ZERO), (CIRCLE, ZERO))
    text = od.dumps(od.Definition("Body", (body,), None))
    again = od.only_segment(od.parse(text, "body.toml"))
    assert again.stations[0].section.points == tuple(points)
    vsp, _ = oml_export.import_vsp()
    vsp.ClearVSPModel()
    try:
        geom = vsp_io.build(vsp, replace(again, location_m=(0.0, 0.0, 0.0)))
        for x in ff.stretches(again.stations[0], sec.build(again.stations[0])):
            p = vsp.CompPnt01(geom, 0, 0.0, (x.t0 + x.t1) / 8.0)
            assert x.segment.point(0.5) == pytest.approx([p.y(), p.z()], abs=1.2e-7)
    finally:
        vsp.ClearVSPModel()


#: Four cubics of no symmetry but at the quarter points.
CURVE = od.BezierSpline(
    0.1,
    0.06,
    _turned([(0.5, 0.0), (0.5, -0.3), (0.3, -0.5)]),
    (0.0, 1.0, 2.0, 3.0),
    (True,) * 4,
)
