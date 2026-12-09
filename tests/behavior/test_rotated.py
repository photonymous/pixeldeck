"""An object's walls are its own box's, rotated with it (editor/outline.py,
tools/grab.py; specification, section 5.4): its outline, its walls and its
rotation handle rotate with it, a wall resizes it along its own sides, a
wall dragged past the opposite one mirrors it, the rotation handle's tag
counts from unrotated, a polygon keeps an angle and its points are a
level in, and a line's outline runs along it."""

import math
from dataclasses import replace

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, Line, Polygon, Rect
from pixeldeck.doc.objects.group import Group
from pixeldeck.doc.style import Style
from pixeldeck.pixels.geom import in_proportion, with_sides_crossed
from pixeldeck.pixels.surface import Image

from devtools.driver import Driver

pytestmark = pytest.mark.commit

ST = Style(ink=(255, 255, 255), fill=(200, 60, 60), width=1)


def picture(angle=0):
    data = bytes(b for j in range(16) for i in range(24) for b in (i * 10, j * 15, 120, 255))
    return replace(Bitmap.from_image(Image(24, 16, data), 200, 50, 2), w=48, h=32, angle=angle)


def opened(*objs):
    d = Driver()
    d.open(Deck((Slide(objs),)))
    return d


def outline(d):
    ed = d.app.editor
    return ed.tool.selected_outline(ed)


def wall_middle(o, a, b):
    """The pixel of the outline on the wall from corner `a` to corner `b`
    nearest its middle."""
    (x0, y0), (x1, y1) = o.corners[a], o.corners[b]
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    wall = (set(a) & set(b)).pop()
    mine = [q for q, p in o.slide_of.items() if o.walls_of(p) == wall]
    return min(mine, key=lambda q: (q[0] - mx) ** 2 + (q[1] - my) ** 2)


def near(p, q, by=1):
    return abs(p[0] - q[0]) <= by and abs(p[1] - q[1]) <= by


def test_a_rotated_objects_outline_and_walls_rotate_with_it_and_resize_it_along_its_own_sides():
    d = opened(Rect(60, 50, 70, 40, ST, 1, angle=30))
    d.click(95, 70)
    o = outline(d)
    ed = d.app.editor
    assert o.angle == 30 and o.corners["nw"] == (74, 35)          # its own corner, rotated
    e = wall_middle(o, "ne", "se")
    assert ed.pointer(*e) == "wall_e" and ed.pointer(*wall_middle(o, "nw", "ne")) == "wall_n"
    se = min(o.slide_of, key=lambda q: (q[0] - o.corners["se"][0]) ** 2 + (q[1] - o.corners["se"][1]) ** 2)
    assert ed.pointer(*se) == "corner_se"                          # the outline pixel nearest its corner
    hx, hy = o.handle_at()
    assert ed.pointer(hx, hy) == "rotate" and hy < o.corners["nw"][1] + 12      # off its own top wall
    west = o.corners["nw"], o.corners["sw"]
    d.drag(e, (e[0] + 17, e[1] + 10))                              # 20 along its own across, nothing down
    r = d.session.selected()[0]
    assert (r.w, r.h, r.angle) == (90, 40, 30)
    after = outline(d)
    assert near(after.corners["nw"], west[0]) and near(after.corners["sw"], west[1])   # the wall opposite stays
    d.key("Ctrl+z")
    assert d.session.selected()[0].w == 70


def test_a_rotated_object_is_grabbed_inside_its_own_walls_and_not_in_the_corners_round_them():
    d = opened(Rect(60, 50, 70, 40, ST, 1, angle=30))
    d.click(95, 70)
    x, y, w, h = d.session.selected()[0].box()
    assert d.app.editor.hit(x + 1, y + 1) is None                  # in the box round it, outside its walls
    assert d.app.editor.hit(95, 70) is not None


def test_a_wall_dragged_past_the_opposite_one_carries_on_and_mirrors_the_object():
    d = opened(replace(picture(), w=48, h=32))
    d.click(220, 60)
    d.drag((247, 66), (179, 66))                                   # the right wall, past the left one at 200
    pic = d.session.selected()[0]
    assert pic.flip and pic.angle == 0 and pic.box() == (176, 50, 24, 32)   # 1x, against the line it was on
    x, y, w, h = pic.box()
    d.drag((x + 10, y + h - 1), (x + 10, 19))                      # the bottom wall, past the top one
    pic = d.session.selected()[0]
    assert (pic.flip, pic.angle) == (False, 180) and pic.box() == (176, 18, 24, 32)


def test_a_rotated_object_dragged_past_its_own_wall_is_mirrored_in_that_wall():
    d = opened(picture(angle=30))
    d.click(220, 60)
    o = outline(d)
    west = o.corners["nw"], o.corners["sw"]
    e = wall_middle(o, "ne", "se")
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    d.drag(e, (round(e[0] - 70 * c), round(e[1] - 70 * s)))        # 70 back along its own across: past the west wall
    pic = d.session.selected()[0]
    assert pic.flip and pic.angle == 30 and (pic.w, pic.h) == (24, 32)     # a side: 1x across, as tall
    after = outline(d)
    assert near(after.corners["ne"], west[0], 2) and near(after.corners["se"], west[1], 2)   # on the far side of it


def test_with_shift_a_corner_keeps_its_proportions_past_the_opposite_corner_too():
    assert with_sides_crossed((10, 10, 5, 5), "e", -7, 0) == ((7, 10, 3, 5), True, False)
    assert with_sides_crossed((10, 10, 5, 5), "e", -4, 0) == ((10, 10, 1, 5), False, False)
    assert with_sides_crossed((10, 10, 5, 5), "nw", 9, 9) == ((15, 15, 5, 5), True, True)
    box, across, down = with_sides_crossed((10, 10, 4, 2), "se", *in_proportion((10, 10, 4, 2), "se", -20, -20))
    assert across and down and box[2] == 2 * box[3] and (box[0] + box[2], box[1] + box[3]) == (10, 10)


def test_the_rotation_tag_counts_from_unrotated_and_shift_steps_that_angle():
    d = opened(Rect(60, 50, 70, 40, ST, 1, angle=37))
    d.click(95, 70)
    ed = d.app.editor
    hx, hy = outline(d).handle_at()
    cx, cy = d.session.selected()[0].pivot()
    a = math.atan2(hy + 0.5 - cy, hx + 0.5 - cx)
    r = math.hypot(hx + 0.5 - cx, hy + 0.5 - cy)
    to = math.radians(-35)                                         # back 35 degrees: 2 from upright
    px, py = round(cx + r * math.cos(a + to) - 0.5), round(cy + r * math.sin(a + to) - 0.5)
    d.down(hx, hy).move(px, py)
    assert (ed.tool.drag.base + ed.tool.angle) % 360 in (1, 2, 3)          # 37 rotated back by about 35
    d.move(px, py, shift=True)
    assert (ed.tool.drag.base + ed.tool.angle) % 360 == 0          # Shift: the nearest 15 of its own angle
    d.up(px, py)
    assert d.session.selected()[0].angle == 0


def test_a_lines_angle_is_the_way_it_points():
    assert Line(0, 0, 10, 0).angle_shown() == 0 and Line(0, 0, 0, 10).angle_shown() == 90
    assert Line(10, 10, 0, 0).angle_shown() == 225


def test_flip_and_rotate_by_quarters_keep_an_object_at_any_angle_where_its_bounding_box_was():
    img = Image(12, 8, bytes([200, 30, 30, 255] * 96))
    rect = Rect(100, 50, 50, 30, Style(fill=(0, 0, 200, 255)), 2)
    objs = (Polygon(((100, 50), (160, 70), (120, 110)), Style(fill=(0, 200, 0, 255)), True, 1), rect,
            Bitmap.from_image(img, 100, 50, 3),
            Group((replace(rect, id=5), Polygon(((160, 60), (190, 70), (170, 95)), Style(), True, 6)), 4))
    for obj in (o.rotated(41, *o.pivot()) for o in objs):
        for action in ("rotate.across", "rotate.down", "rotate.half", "rotate.right"):
            d = Driver().open(Deck((Slide((obj,)),)))
            d.session.select({obj.id})
            d.app.editor.run(action)
            x, y, w, h = obj.box()
            nx, ny, nw, nh = d.session.slide.find(obj.id).box()
            if action == "rotate.right":                       # the middle stays, within half a pixel
                assert abs(nx + nw / 2 - x - w / 2) <= 0.5 and abs(ny + nh / 2 - y - h / 2) <= 0.5, (obj.KIND, action)
            else:
                assert (nx, ny, nw, nh) == (x, y, w, h), (obj.KIND, action)
    d = Driver()                                               # a polygon rotated by hand, flipped from the menu
    d.key("g").click(100, 50).click(160, 70).click(120, 110).key("Enter")
    poly = d.session.selected()[0]
    d.session.commit_slide(d.session.slide.replace_obj(poly.rotated(17, *poly.pivot())), {poly.id})
    before = d.session.selected()[0]
    d.key("Alt+o", "r", "h")
    after = d.session.selected()[0]
    assert after != before and after.box() == before.box()


def test_a_polygon_keeps_an_angle_turns_about_a_point_that_stays_and_is_saved():
    p = Polygon(((10, 10), (40, 12), (30, 40)), ST, True, 3)
    t = p.rotated(30, *p.pivot())
    assert (t.angle, t.about, t.points) == (30, (25.5, 25.5), p.points)
    assert t.straight() == p and t.rotated(-30, *t.pivot()) == p and t.rotated(60, *t.pivot()).angle == 0
    moved = list(t.vertices()[0])
    moved[1] = (moved[1][0] + 3, moved[1][1] + 2)
    e = t.with_vertices(moved)
    assert e.vertices()[0] == moved and e.about == t.about         # one corner moved, the rest exactly where they were
    back = pdeck.loads(pdeck.dumps(Deck((Slide((e,)),)), "/tmp"), "/tmp").slides[0].objects[0]
    assert back == e


def test_a_rotated_polygons_walls_resize_it_and_its_points_stay_a_level_in():
    poly = Polygon(((200, 120), (260, 125), (250, 170), (210, 165)), ST, True, 4).rotated(25, 230, 145)
    d = opened(poly)
    d.click(230, 145)
    o = outline(d)
    ed = d.app.editor
    assert o.angle == 25 and ed.pointer(*poly.vertices()[0][0]) != "point"
    e = wall_middle(o, "ne", "se")
    d.drag(e, (e[0] + 9, e[1] + 4))
    grown = d.session.selected()[0]
    assert grown.angle == 25 and grown.about == poly.about and grown.straight().box()[2] > poly.straight().box()[2]
    d.key("Enter")
    v = grown.vertices()[0]
    assert ed.pointer(*v[1]) == "point"
    d.drag(v[1], (v[1][0] + 4, v[1][1] - 3))
    after = d.session.selected()[0].vertices()[0]
    assert [p for i, p in enumerate(after) if i != 1] == [p for i, p in enumerate(v) if i != 1]
    assert near(after[1], (v[1][0] + 4, v[1][1] - 3))


def test_the_strobe_on_a_rotated_object_strobes_its_entire_outline_at_once():
    d = opened(Rect(60, 50, 70, 40, Style(ink=None, fill=(40, 80, 160)), 1, angle=30))
    d.at(1200).move(95, 70)                                        # step 24: white
    ed = d.app.editor
    assert ed.hovered() is not None and not d.session.selected()
    from pixeldeck.editor.outline import outline_of
    edge = list(outline_of(ed.hovered(), ed.view).slide_of)
    px, py = d.app.pointer_pos
    edge = [q for q in edge if abs(q[0] - px) > 8 or abs(q[1] - py) > 8]
    white = d.app.frame()
    assert len({white.get(*q) for q in edge}) == 1 and white.get(*edge[0]) != (40, 80, 160)
    clear = d.at(1250).app.frame()                                 # step 25: left as it is
    assert all(clear.get(*q) != white.get(*q) for q in edge)


def test_untransform_reverts_every_kind_to_its_original_size_and_rotation():
    d = Driver()
    d.key("t").click(60, 60).type("Hi").key("Esc")
    t = d.session.selected()[0]
    big = replace(t, sx=3, sy=2)
    rotated_text = big.rotated(30, *big.pivot())
    rect = Rect(150, 40, 50, 30, ST, 2, angle=30)
    poly = Polygon(((200, 120), (260, 125), (250, 170)), ST, True, 3).rotated(25, 230, 145)
    line = Line(20, 150, 80, 170, ST, 4)
    d.session.commit_slide(d.session.current.replace_obj(rotated_text).add(rect).add(poly).add(line))
    d.session.select({t.id, 2, 3, 4})
    d.key("Alt+o", "u")
    text, r, p, ln = (d.session.slide.find(i) for i in (t.id, 2, 3, 4))
    assert (text.sx, text.sy, text.angle, text.flip) == (1, 1, 0, False)
    assert all(abs(a - b) <= 0.5 for a, b in zip(text.middle(), rotated_text.middle()))   # about its middle
    assert (r.angle, r.w, r.h, r.middle()) == (0, 50, 30, rect.middle())                  # upright, its size kept
    assert p.angle == 0 and p.points == poly.points                                       # its own points
    assert ln == line                                                                     # a line keeps no rotation
    from pixeldeck.editor.actions import ACTIONS
    d.session.select({4})
    assert not ACTIONS["obj.untransform"].applies(d.app.editor)                         # gray: nothing would change
    d.session.select({3})
    assert not ACTIONS["obj.untransform"].applies(d.app.editor)


def test_plus_on_a_side_of_a_polygon_gone_into_adds_a_point_there():
    d = Driver().open_sample(4).click_on("star")
    d.key("Enter")
    ed = d.app.editor
    star = d.obj("star")
    d.move(299, 52)
    assert ed.tool.hint(ed)[1] == ("+", "add point")
    d.type("+")
    added = d.obj("star")
    assert len(added.points) == len(star.points) + 1 and (299, 52) in added.points
    assert added.raster().pixels() == star.raster().pixels()                 # it looks just as it did
    assert ed.pointer(299, 52) == "point"                                     # the pointer on the new point
    d.key("Del")
    assert d.obj("star").points == star.points
