"""The corner/bulkhead joint document and the measured quantities its tables quote."""

import draw_corner_joint as dcj
import pytest

CASES = dcj.load_cases()


def test_the_committed_document_is_the_one_the_script_writes():
    """The tables, captions and table of contents are generated: an edit made by hand to the
    document is lost the next time the joint is redrawn, so it is made here instead."""
    assert dcj.DOC_PATH.read_text(encoding="utf-8") == dcj.document()


def test_the_table_of_contents_links_each_case_heading():
    text = dcj.document()
    for _, tag, title, *_ in CASES:
        heading = f"Case {tag} — {title}"
        assert f"\n## {heading}\n" in text
        assert f"(#{dcj.slug(heading)})" in text


def test_the_panel_finishes_flush_with_the_mold_line():
    for D, *_ in CASES:
        pn = dcj.panel(D)
        if pn["outer"] > pn["inner"]:
            assert pn["outer"] == pytest.approx(D["params"]["corner_radius"], abs=1e-9)


def test_the_corner_edge_never_passes_the_mask_and_names_what_binds():
    for D, *_ in CASES:
        edge = dcj.corner_edge(D)
        assert edge >= D["flat_x"]
        assert dcj.binds(D) in ("mask, at flat_x", "rectangular extension", "circle")


def test_the_mold_line_crossing_lies_on_the_circle():
    for D, *_ in CASES:
        x = dcj.crossing(D)
        cr, r = D["params"]["corner_radius"], D["flange_r"]
        assert x * x + r * r == pytest.approx(cr * cr)


def test_a_case_with_no_test_tolerance_draws_a_note_and_no_view():
    D = dict(CASES[0][0], test_tol=0.0)
    svg = dcj.tol_zoom(D, "t")
    assert any("no gap" in item for item in svg.items)
