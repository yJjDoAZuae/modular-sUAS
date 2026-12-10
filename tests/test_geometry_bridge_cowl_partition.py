"""oml.md IP-OML-27: `shell_solid`'s partition check reads tessellated volumes, not `Shape.Volume`.

The check asks whether the wall and the material cut from it add up to the cell's buttress-cut
body. `Shape.Volume` misread a correct tail wall on the exact blank at `U` = 1.5 as 188,645 mm3
against 27,119 mm3 by its triangles, and the check refused the shell. The measure is now
`oml_blank.volume_m3`, through `cowl_interior.partition_volumes_m3`.

No shape cheap enough for a test is known on which `Shape.Volume` misreads: the misread needs an
end-plane edge whose parameter speed varies 12,700-fold, which the shell build makes and which
nothing simpler has reproduced. So this pins the measure directly. On a curved partition the
readings must equal `oml_blank.volume_m3`'s to the last bit, which `Shape.Volume`'s do not (they
differ in the fifth or sixth figure), and the partition must close within `PARTITION_TOL`. The
tail shell at `U` = 1.5, the case that found it, is a whole-part build and is recorded in
oml.md IP-OML-27.
"""

import pytest
from conftest import requires_freecad

pytestmark = requires_freecad


@pytest.fixture
def partition(App, Part):
    """A 20 mm cube with a 6 mm ball cut from one corner region: `(wall, kept, notched)`.

    Curved, so a tessellated volume and `Shape.Volume` differ, and an exact partition, so the
    slip is the measure's error alone.
    """
    notched = Part.makeBox(20.0, 20.0, 20.0, App.Vector(-10.0, -10.0, -10.0))
    ball = Part.makeSphere(6.0, App.Vector(2.0, 3.0, 1.0))
    return notched.cut(ball), notched.common(ball), notched


def test_cowl_partition_check_by_tessellated_volume(ci, partition):
    wall, kept, notched = partition
    got = ci.partition_volumes_m3(wall, kept, notched)
    want = tuple(ci.oml_blank.volume_m3(s) for s in (wall, kept, notched))
    assert tuple(got) == want
    # The pin above would not catch a revert unless the two measures differ on these shapes.
    assert ci.si.volume_m3(kept) != want[1]
    slip = abs(got[0] + got[1] - got[2]) / got[2]
    assert slip < ci.PARTITION_TOL
