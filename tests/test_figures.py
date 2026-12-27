"""Tests for the figure library, `tools/figures`.

Every document figure is drawn through these functions, so a fault here is a fault in every
figure at once. The tests pin the behavior the figure scripts rely on: the page transform's
direction and inverse, the chart scales, where blocks of text and markers land, that text is
escaped, that the style sheet's sizes are per figure, that the committed-copy check sees a
missing or changed figure, and that the render boundary builds the command lines it should and
refuses a patch it cannot apply exactly once.
"""

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from figures import data, figure_set, geometry, labels, plan, render
from figures.chart import Axes, Scale, nice_step
from figures.frame import Frame, Isometric, Oblique
from figures.svg import Svg, style_sheet

SVG_NS = "{http://www.w3.org/2000/svg}"


# ---------------------------------------------------------------- svg
def test_style_sheet_sizes_are_per_figure_and_leave_the_default_alone():
    big = style_sheet(15, 16)
    assert "font-size:15px" in big and "font-size:16px" in big and "font-size:10px" not in big
    assert "font-size:10px" in style_sheet() and "font-size:11px" in style_sheet()
    assert "{label}" not in big and "{title}" not in big


def test_figures_with_different_sizes_do_not_change_each_other():
    """The sizes used to be set by rewriting a shared string on import."""
    a, b = Svg(10, 10, "a", label_px=15), Svg(10, 10, "b")
    assert "font-size:15px" in a.markup() and "font-size:15px" not in b.markup()


def test_text_and_title_are_escaped_and_the_markup_parses(tmp_path):
    svg = Svg(100, 50, "K < 0 & more")
    svg.text((1, 2), "a < b & c > d")
    root = ET.parse(svg.save(tmp_path, "t.svg")).getroot()
    assert root.find(SVG_NS + "title").text == "K < 0 & more"
    assert root.find(SVG_NS + "text").text == "a < b & c > d"


def test_saved_text_has_unix_line_endings(tmp_path):
    path = Svg(1, 1, "t").save(tmp_path, "t.svg")
    assert b"\r\n" not in path.read_bytes()


def test_notes_step_down_from_the_origin_and_return_the_next_line():
    svg = Svg(100, 100, "t")
    below = svg.notes((5, 20), ["one", "two", "three"], step=12)
    ys = [float(y) for y in re.findall(r'y="([\d.]+)"', "".join(svg.items))]
    assert ys == [20.0, 32.0, 44.0]
    assert below == 56.0


def test_notes_default_step_follows_the_label_size():
    svg = Svg(100, 100, "t", label_px=15)
    assert svg.notes((0, 0), ["a"]) == pytest.approx(21.0)


def test_runs_break_at_nan():
    svg = Svg(100, 100, "t")
    svg.runs([(0, 0), (1, 1), (math.nan, 0), (2, 2), (3, 3)], "ink")
    assert len(svg.items) == 2


def test_markers_of_every_shape_are_centered_and_an_unknown_shape_is_refused():
    svg = Svg(20, 20, "m")
    for shape in ("dot", "square", "triangle", "diamond"):
        svg.marker((10, 10), shape, "dotk")
    assert len(svg.items) == 4
    svg.marker((10, 10), "cross", "red", 3)  # two strokes through the center
    assert svg.items[4:] == [
        '<line class="red" x1="7.00" y1="7.00" x2="13.00" y2="13.00"/>',
        '<line class="red" x1="13.00" y1="7.00" x2="7.00" y2="13.00"/>',
    ]
    with pytest.raises(ValueError):
        svg.marker((10, 10), "star", "dotk")


def test_image_names_the_xlink_namespace_only_when_used_and_clips_to_its_box(tmp_path):
    plain = Svg(10, 10, "p")
    plain.paper()
    assert "xmlns:xlink" not in plain.markup()
    pic = Svg(10, 10, "i")
    pic.image("file:///a.png", (0, 0), 10, 10, clip=((1, 2), 3, 4))
    root = ET.fromstring(pic.markup())
    image = root.find(SVG_NS + "image")
    clip = root.find(SVG_NS + "clipPath")
    assert image is not None and clip is not None
    assert image.get("clip-path") == f"url(#{clip.get('id')})"
    assert image.get("{http://www.w3.org/1999/xlink}href") == "file:///a.png"


def test_region_is_one_path_of_closed_outlines():
    svg = Svg(10, 10, "r")
    svg.region([[(0, 0), (1, 0), (1, 1)], [(2, 2), (3, 2), (3, 3)]], "fpurple")
    assert len(svg.items) == 1
    assert svg.items[0].count("M") == 2 and svg.items[0].count("Z") == 2
    svg.region([], "fpurple")  # nothing to fill: nothing drawn
    assert len(svg.items) == 1


def test_offset_dimension_stands_off_to_the_left_of_travel_with_extension_lines():
    svg = Svg(100, 100, "d")
    svg.offset_dimension((60, 50), (20, 50), "40", 20, "red thin", "gclbl")
    lines = [i for i in svg.items if i.startswith("<line")]
    # Two extension lines, the dimension line, and its two end ticks.
    assert len(lines) == 5
    # Travelling right to left, the left of travel is down the page: the line is at y = 70.
    assert 'x1="60.00" y1="70.00" x2="20.00" y2="70.00"' in svg.items[2]
    assert ">40</text>" in svg.items[-1]


def test_region_with_holes_fills_by_the_even_odd_rule():
    svg = Svg(10, 10, "r")
    svg.region([[(0, 0), (4, 0), (4, 4)], [(1, 1), (2, 1), (2, 2)]], "face1", holes=True)
    assert 'fill-rule="evenodd"' in svg.items[0]
    svg.region([[(0, 0), (4, 0), (4, 4)]], "face1")
    assert "evenodd" not in svg.items[1]


def test_filled_draws_the_fill_under_its_outline():
    svg = Svg(10, 10, "f")
    svg.filled([(0, 0), (1, 0), (1, 1)], "fpurple", "purple")
    assert 'class="fpurple"' in svg.items[0] and 'class="purple"' in svg.items[1]


def test_legend_puts_a_swatch_and_caption_per_row():
    svg = Svg(100, 100, "l")
    svg.legend((10, 10), [("fred", "red", "one"), ("fteal", "teal", "two")])
    assert sum(">one</text>" in i or ">two</text>" in i for i in svg.items) == 2
    assert sum('class="fred"' in i or 'class="fteal"' in i for i in svg.items) == 2


def test_clip_wraps_what_is_drawn_inside_it_and_nothing_after():
    svg = Svg(100, 100, "c")
    with svg.clip((10, 20), 30, 40):
        svg.line((0, 0), (100, 100), "ink")
    svg.text((5, 5), "outside")
    assert svg.items[0].startswith("<clipPath") and 'width="30.0"' in svg.items[0]
    assert svg.items[1].startswith("<g clip-path=") and svg.items[3] == "</g>"
    assert "outside" in svg.items[4]
    with svg.clip((0, 0), 1, 1):
        pass
    assert 'id="clip1"' in svg.items[5]


def test_callout_leads_from_the_target_to_short_of_the_text():
    svg = Svg(200, 100, "c")
    below = svg.callout((150, 50), (100, 20), ("first", "second"), "lbl", "end")
    line = svg.items[0]
    assert 'x1="150.00" y1="50.00"' in line
    # The leader stops short of the text's anchored end, on the near side.
    assert 'x2="104.00"' in line
    assert 'text-anchor="end"' in svg.items[1] and ">second</text>" in svg.items[2]
    assert below == pytest.approx(20 + 2 * 14)


def test_column_stacks_labels_in_the_order_of_their_targets_without_overlap():
    svg = Svg(300, 300, "c")
    svg.column(200, [((50, 100), ("low",), "lbl"), ((50, 98), ("high",), "lbl")])
    texts = [i for i in svg.items if i.startswith("<text")]
    assert ">high</text>" in texts[0] and ">low</text>" in texts[1]
    ys = [float(re.search(r' y="([\d.]+)"', t).group(1)) for t in texts]
    assert ys[0] == pytest.approx(101.5)
    assert ys[1] - ys[0] >= 14


def _page(body: str, w: float = 100, h: float = 100) -> str:
    return f'<svg viewBox="0 0 {w} {h}">{style_sheet()}{body}</svg>'


def test_labels_estimate_a_monospace_box_from_the_anchor():
    found = labels.labels(_page('<text class="lbl" x="50" y="20" text-anchor="end">abcd</text>'))
    assert len(found) == 1
    x0, y0, x1, y1 = found[0].box
    assert (x0, x1) == pytest.approx((50 - 4 * 6.0, 50))
    assert (y0, y1) == pytest.approx((12.0, 22.5))


def test_overlapping_labels_are_reported_and_translated_panels_are_not():
    clash = '<text x="10" y="20">aaaa</text><text x="14" y="22">bbbb</text>'
    assert labels.overlaps(_page(clash)) == [("aaaa", "bbbb")]
    apart = (
        '<g transform="translate(0 0)"><text x="10" y="20">aaaa</text></g>'
        '<g transform="translate(0 50)"><text x="10" y="20">aaaa</text></g>'
    )
    assert labels.overlaps(_page(apart)) == []


def test_labels_cut_by_the_page_or_by_their_clip_are_reported():
    assert labels.off_frame(_page('<text x="80" y="20">too long a label</text>')) == [
        "too long a label"
    ]
    clipped = (
        '<clipPath id="k"><rect x="0" y="0" width="30" height="30"/></clipPath>'
        '<g clip-path="url(#k)"><text x="5" y="20">cut by the clip</text></g>'
        '<text x="5" y="60">free</text>'
    )
    assert labels.off_frame(_page(clipped)) == ["cut by the clip"]


def test_frame_fitted_shows_its_window_at_the_width_asked():
    window = (-2.0, 1.0, 2.0, 3.0)
    to = Frame.fitted(window, 200, left=10, top=20)
    assert to(-2.0, 3.0) == pytest.approx((10, 20))
    assert to(2.0, 1.0) == pytest.approx((210, 120))
    assert to.height(window) == pytest.approx(100)


def test_plan_sheet_sizes_the_page_round_its_view():
    svg, to = plan.sheet((0, 0, 10, 5), 200, "t", ("head", "second"), ("foot",), (30, 40))
    assert svg.w == pytest.approx(270)
    assert to(0, 5) == pytest.approx((30, plan.HEAD_TOP + 2 * plan.LINE_STEP))
    assert svg.h == pytest.approx(to.oy + 100 + plan.FOOT_GAP + plan.LINE_STEP)
    assert any(">foot</text>" in i for i in svg.items)


def test_plan_outlines_and_bbox():
    to = Frame(0, 0, 1, 0, 0)
    assert plan.bbox([(1, 5), (-2, 3), (4, -1)]) == (-2, -1, 4, 5)
    pts = plan.circle(to, (0, 0), 2.0, n=8)
    assert len(pts) == 8
    assert all(math.hypot(*p) == pytest.approx(2.0) for p in pts)
    assert plan.rect(to, 0, 0, 1, 2) == [(0, 0), (1, 0), (1, -2), (0, -2)]


def test_plan_sheet_legend_sits_under_the_view_and_grows_the_page():
    rows = [("fred", "red", "one"), ("fteal", "teal", "two")]
    plain, _ = plan.sheet((0, 0, 10, 5), 200, "t", (), ("foot",))
    keyed, to = plan.sheet((0, 0, 10, 5), 200, "t", (), ("foot",), legend=rows)
    assert keyed.h == pytest.approx(plain.h + 2 * plan.LEGEND_STEP)
    caption = next(i for i in keyed.items if ">one</text>" in i)
    assert float(re.search(r' y="([\d.]+)"', caption).group(1)) > to.oy + 100


def test_annotate_puts_each_label_on_its_targets_side():
    svg, to = plan.sheet((0, 0, 10, 10), 100, "t", (), margin=(80, 80))
    plan.annotate(
        svg, to, (0, 0, 10, 10), [(to(1, 5), ("west",), "lbl"), (to(9, 5), ("east",), "lbl")]
    )
    west = next(i for i in svg.items if ">west</text>" in i)
    east = next(i for i in svg.items if ">east</text>" in i)
    assert 'text-anchor="end"' in west and f'x="{80 - plan.LABEL_GAP:.1f}"' in west
    assert 'text-anchor="start"' in east and f'x="{180 + plan.LABEL_GAP:.1f}"' in east


def test_dimension_without_a_label_draws_no_text():
    svg = Svg(100, 100, "d")
    svg.dimension((10, 50), (60, 50), "", "red thin")
    assert not any(i.startswith("<text") for i in svg.items)


def test_octant_copy_swaps_before_it_mirrors():
    assert plan.octant_copy([(1.0, 2.0)], 10.0, True, -1.0, 1.0) == [(12.0, -11.0)]
    assert plan.octant_copy([(1.0, 2.0)], 10.0, False, 1.0, -1.0) == [(-11.0, 12.0)]


def test_square_marker_is_centered():
    svg = Svg(100, 100, "t")
    svg.square((10, 20), "dotk", half=4)
    assert 'x="6.0" y="16.0" width="8.0" height="8.0"' in svg.items[0]


def test_zero_length_arrow_draws_nothing():
    svg = Svg(100, 100, "t")
    svg.arrow((5, 5), (5, 5), "red")
    assert svg.items == []


def test_dimension_draws_its_line_two_ticks_and_label():
    svg = Svg(100, 100, "t")
    svg.dimension((0, 50), (80, 50), "80 mm")
    assert sum(item.startswith("<line") for item in svg.items) == 3
    assert "80 mm" in svg.items[-1] and 'text-anchor="middle"' in svg.items[-1]


# ---------------------------------------------------------------- frame
def test_frame_puts_its_model_point_at_its_origin_and_y_up():
    to = Frame(100, 200, 10.0, x0=1.0, y0=2.0)
    assert to(1.0, 2.0) == (100, 200)
    assert to((2.0, 3.0)) == (110.0, 190.0)
    assert to.length(0.5) == 5.0
    assert to.model(*to(4.0, -1.0)) == pytest.approx((4.0, -1.0))
    assert to.all([(1.0, 2.0)]) == [(100, 200)]


def test_oblique_recedes_up_and_right_by_its_depth():
    to = Oblique(0, 0, 1.0, depth=0.5, angle_rad=math.radians(45))
    x, y = to(0, 1, 0)
    assert x == pytest.approx(-0.5 * math.cos(math.radians(45)))
    assert y == pytest.approx(0.5 * math.sin(math.radians(45)))


def test_isometric_axes_are_at_thirty_degrees():
    to = Isometric(0, 0, 1.0)
    x, y = to(1, 0, 0)
    assert math.degrees(math.atan2(y, x)) == pytest.approx(30.0)
    assert to(0, 0, 1) == pytest.approx((0.0, -1.0))


def test_point_in_polygon_by_the_even_odd_rule():
    square = [(0, 0), (2, 0), (2, 2), (0, 2)]
    assert geometry.point_in_polygon(1, 1, square)
    assert not geometry.point_in_polygon(3, 1, square)
    assert not geometry.point_in_polygon(1, -0.5, square)


def test_raster_runs_cover_a_disc_by_its_area():
    runs = geometry.raster_runs(lambda x, y: x * x + y * y <= 1, (-1, 1), (-1, 1), 200, 200)
    area = sum((x1 - x0) * (y1 - y0) for x0, x1, y0, y1 in runs)
    assert area == pytest.approx(math.pi, rel=0.01)
    assert len(runs) == 200  # one run per row: a disc has no gaps across a row
    assert all(-1 <= x0 < x1 <= 1 for x0, x1, _, _ in runs)


# ---------------------------------------------------------------- chart
def test_scale_is_linear_or_logarithmic():
    assert Scale(0, 10, 100, 200)(5) == 150
    assert Scale(1, 100, 0, 100, log=True)(10) == pytest.approx(50)


def test_split_scale_is_logarithmic_to_the_split_then_linear():
    scale = Scale(0.001, 100, 0, 1000, split=1.0, split_share=0.4)
    assert scale(0.001) == pytest.approx(0)
    assert scale(0.01) == pytest.approx(400 / 3)
    assert scale(1.0) == pytest.approx(400)
    assert scale(50.5) == pytest.approx(700)
    assert scale(100) == pytest.approx(1000)
    assert scale(0.0) == pytest.approx(0)  # no place on a log axis: drawn at its low end
    chart = Axes(Svg(10, 10, "t"), (0, 0, 1000, 10), (0.001, 100), (0, 1), x_split=(1.0, 0.4))
    assert chart.x(1.0) == pytest.approx(400)


def test_data_rows_skip_the_comment_lines(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("# measured today\n# by hand\na,b\n1,x\n2,y\n", encoding="utf-8")
    assert data.rows(f) == [{"a": "1", "b": "x"}, {"a": "2", "b": "y"}]


def test_axes_put_y_up_and_the_box_where_asked():
    chart = Axes(Svg(300, 200, "t"), (50, 20, 200, 100), (0, 1), (0, 10))
    assert chart.at(0, 0) == (50, 120)
    assert chart.at(1, 10) == (250, 20)
    assert (chart.bottom, chart.right) == (120, 250)


def test_grid_ticks_draw_rules_across_the_plot():
    svg = Svg(300, 200, "t")
    chart = Axes(svg, (50, 20, 200, 100), (0, 1), (0.01, 1), y_log=True)
    chart.y_ticks((0.01, 0.1, 1), grid=True)
    rules = [i for i in svg.items if 'class="rule"' in i]
    assert len(rules) == 3 and all('x1="50.00"' in r and 'x2="250.00"' in r for r in rules)


def test_unlabeled_x_ticks_draw_only_marks():
    svg = Svg(300, 200, "t")
    Axes(svg, (0, 0, 100, 100), (0, 1), (0, 1)).x_ticks((0, 0.5, 1), labeled=False)
    assert all(i.startswith("<line") for i in svg.items) and len(svg.items) == 3


@pytest.mark.parametrize(("limit", "step"), [(0.215, 0.2), (2.562, 2.0), (4.0, 2.0), (9.0, 5.0)])
def test_nice_step_rounds_to_one_two_two_and_a_half_or_five(limit, step):
    assert nice_step(limit) == pytest.approx(step)


# ---------------------------------------------------------------- geometry
def test_bezier_points_start_and_end_on_the_end_poles():
    poles = np.array([[0.0, 0.0], [1.0, 2.0], [3.0, 2.0], [4.0, 0.0]])
    pts = geometry.bezier_points(poles, np.array([0.0, 0.5, 1.0]))
    assert pts[0] == pytest.approx(poles[0]) and pts[-1] == pytest.approx(poles[-1])
    assert pts[1] == pytest.approx([2.0, 1.5])


def test_closed_cubic_chain_passes_through_every_third_pole_and_closes():
    poles = np.array(
        [[1, 0], [1, 0.5], [0.5, 1], [0, 1], [-0.5, 1], [-1, 0.5]], dtype=float
    )  # two spans, the second back to pole 0
    pts = geometry.cubic_chain_points(poles, per=5)
    assert len(pts) == 10
    assert pts[0] == pytest.approx(poles[0]) and pts[4] == pytest.approx(poles[3])
    assert pts[-1] == pytest.approx(poles[0])


def test_section_points_sample_each_segment_and_skip_shared_ends():
    seg = SimpleNamespace(point=lambda f: (f, 0.0))
    section = SimpleNamespace(segments=[seg, seg])
    assert len(geometry.section_points(section, per=4)) == 8
    assert len(geometry.section_points(section, per=4, endpoint=True)) == 8
    assert geometry.section_joints(section).tolist() == [[0.0, 0.0], [0.0, 0.0]]
    point = SimpleNamespace(segments=[], is_point=True)
    assert geometry.section_points(point).shape == (1, 2)


def test_rounded_rectangle_reaches_its_half_sizes():
    pts = np.array(geometry.rounded_rectangle(0.05, 0.03, 0.01, n=8))
    assert pts[:, 0].max() == pytest.approx(0.05) and pts[:, 1].max() == pytest.approx(0.03)
    assert len(pts) == 4 * 9


def test_arc_points_lie_on_the_circle():
    pts = geometry.arc_points((1.0, 2.0), 0.5, 0.0, math.pi, n=10)
    assert np.linalg.norm(pts - [1.0, 2.0], axis=1) == pytest.approx(0.5)


def test_offset_of_a_counterclockwise_circle_moves_it_inward():
    a = np.linspace(0, 2 * math.pi, 200, endpoint=False)
    circle = np.column_stack([np.cos(a), np.sin(a)])
    inner = geometry.offset(circle, 0.1, closed=True)
    assert np.linalg.norm(inner, axis=1) == pytest.approx(0.9, abs=1e-3)


# ---------------------------------------------------------------- figure_set
def test_draw_flattens_figures_that_write_several_files(tmp_path):
    one = lambda out: out / "a.svg"  # noqa: E731
    two = lambda out: [out / "b.png", out / "c.png"]  # noqa: E731
    assert [p.name for p in figure_set.draw((one, two), tmp_path)] == ["a.svg", "b.png", "c.png"]


def test_stale_reports_a_changed_and_a_missing_figure(tmp_path):
    committed, scratch = tmp_path / "committed", tmp_path / "scratch"
    committed.mkdir()
    (committed / "same.svg").write_text("x", encoding="utf-8")
    (committed / "changed.svg").write_text("old", encoding="utf-8")

    def draw_all(out):
        out.mkdir(parents=True, exist_ok=True)
        for name, text in (("same.svg", "x"), ("changed.svg", "new"), ("new.svg", "y")):
            (out / name).write_text(text, encoding="utf-8")
        return [out / n for n in ("same.svg", "changed.svg", "new.svg")]

    assert figure_set.stale(draw_all, committed, scratch) == ["changed.svg", "new.svg"]


def test_main_writes_into_out_and_prints_each_path(tmp_path, capsys):
    def draw_all(out):
        return [out / "a.svg"]

    assert figure_set.main(draw_all, tmp_path / "default", "doc", ["--out", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip() == str(tmp_path / "a.svg")


def test_main_runs_rendered_figures_unless_told_not_to(tmp_path, capsys):
    calls = []

    def rendered(out, work):
        calls.append(work)
        return [out / "r.png"]

    args = ["--out", str(tmp_path), "--work", str(tmp_path / "w")]
    figure_set.main(lambda out: [], tmp_path, "doc", args, rendered=rendered)
    assert calls == [tmp_path / "w"] and capsys.readouterr().out.strip() == str(tmp_path / "r.png")
    figure_set.main(lambda out: [], tmp_path, "doc", ["--no-renders"], rendered=rendered)
    assert len(calls) == 1


# ---------------------------------------------------------------- render
def test_openscad_command_carries_the_view_and_each_define():
    camera = render.Camera((30, 30, 2), (50, 0, 210), 95)
    cmd = render.openscad_command(
        Path("os"), Path("a.scad"), Path("a.png"), camera, (900, 800), {"on": True, "t": 0.5}
    )
    assert cmd[0] == "os" and cmd[-1] == "a.scad" and cmd[1:3] == ["-o", "a.png"]
    assert "--camera=30,30,2,50,0,210,95" in cmd and "--imgsize=900,800" in cmd
    assert cmd[cmd.index("-D") + 1] == "on=true" and "t=0.5" in cmd


@pytest.mark.parametrize(
    ("value", "text"), [(False, "false"), (3, "3"), (0.8, "0.8"), ('a"b', '"a\\"b"')]
)
def test_scad_value_writes_openscad_literals(value, text):
    assert render.scad_value(value) == text


def test_patch_text_refuses_missing_or_repeated_text():
    assert render.patch_text("a b c", "b", "x") == "a x c"
    for text in ("a c", "b b"):
        with pytest.raises(ValueError):
            render.patch_text(text, "b", "x")


def test_patched_copy_leaves_the_source_alone(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.scad").write_text("flag = true;", encoding="utf-8")
    (src / "b.scad").write_text("include <a.scad>", encoding="utf-8")
    out = render.patched_copy(src, tmp_path / "dst", "a.scad", "true", "false")
    assert out.read_text(encoding="utf-8") == "flag = false;"
    assert (src / "a.scad").read_text(encoding="utf-8") == "flag = true;"
    assert (tmp_path / "dst" / "b.scad").exists()


def test_scad_constants_evaluate_arithmetic_and_skip_the_rest():
    text = (
        "use <x.scad>\nw = 0.4;\nlayer=0.2;\nt = 4*layer; // a comment\non = true;\n"
        "//old = 9;\n  nested = 3;\nf = foo(2);\nneg = -w + 1;\n"
    )
    c = render.scad_constants(text)
    assert c == {"w": 0.4, "layer": 0.2, "t": pytest.approx(0.8), "on": True, "neg": 0.6}


def test_bezier_split_pieces_trace_the_curve():
    poles = np.array([(0.0, 0.0), (1.0, 2.0), (3.0, 2.0), (4.0, 0.0)])
    first, second = geometry.bezier_split(poles, 0.3)
    t = np.linspace(0, 1, 11)
    assert geometry.bezier_points(first, t) == pytest.approx(geometry.bezier_points(poles, 0.3 * t))
    assert geometry.bezier_points(second, t) == pytest.approx(
        geometry.bezier_points(poles, 0.3 + 0.7 * t)
    )


def test_bezier_length_and_tangent():
    line = np.array([(0.0, 0.0), (1.0, 1.0), (2.0, 2.0), (3.0, 3.0)])
    assert geometry.bezier_length(line) == pytest.approx(3 * math.sqrt(2))
    assert geometry.bezier_length(line, 0.0, 0.5) == pytest.approx(1.5 * math.sqrt(2))
    assert geometry.bezier_tangent(line, 0.7) == pytest.approx((1 / math.sqrt(2),) * 2)
    # A quarter circle by the usual cubic: its length is within 0.03 % of pi/2.
    k = 4 * (math.sqrt(2) - 1) / 3
    quarter = np.array([(1.0, 0.0), (1.0, k), (k, 1.0), (0.0, 1.0)])
    assert geometry.bezier_length(quarter) == pytest.approx(math.pi / 2, rel=3e-4)


def test_bezier_curvature_sign_and_size():
    k = 4 * (math.sqrt(2) - 1) / 3
    quarter = np.array([(1.0, 0.0), (1.0, k), (k, 1.0), (0.0, 1.0)])
    t = np.linspace(0, 1, 21)
    # Counterclockwise turns left: positive, within 2.2 % of 1 / radius (0.979 at the ends).
    assert geometry.bezier_curvature(quarter, t) == pytest.approx(np.ones_like(t), abs=0.025)
    assert geometry.bezier_curvature(quarter[::-1], t) == pytest.approx(-np.ones_like(t), abs=0.025)
    line = np.array([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)])
    assert geometry.bezier_curvature(line, t) == pytest.approx(np.zeros_like(t))
