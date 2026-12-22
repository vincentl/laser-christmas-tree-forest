#!/usr/bin/env python3
"""
Slotted plywood Christmas tree generator -> laser-ready SVGs for LightBurn.

Each tree is two identical outlines that cross-slot together:
  piece A: slot cut from the tip down (top half)
  piece B: slot cut from the base up  (bottom half)

Tree sizes come from two numbers: --large-height and --size-ratio (8:10:12,
like the product). Left at 0, --large-height is the tallest tree the layout
takes: sheet - 2 x margin (290 mm) upright, or 12 in for the diagonal layout.

Layouts on 300 x 300 mm sheets (--layout):
  upright (default): every sheet is a single paint color.
      --per-sheet tree (default), 5 sheets per set: one tree per sheet, its
          two pieces side by side, so grain runs the same way on every piece.
      --per-sheet max, for making several sets: as many pieces of one size as
          fit (2 large, 3 medium, 4 small at the default size). These files
          carry no color; the cut list says how many of each to cut in which
          color. An odd count comes in two versions (..._ABA and ..._BAB,
          A = tip slot, B = base slot) so the pieces still pair up. A row that
          only fits tilted is tilted (small x4: 1.5 degrees off the sheet edge).
  diagonal, 4 sheets per set: fits a full 12 in (304.8 mm) large tree, one
      piece per sheet on the diagonal with a small tree in the two corners,
      plus one sheet per medium tree. Grain runs at different angles on the
      diagonal sheets, which shows under a translucent stain but not under
      opaque paint. Only with --per-sheet tree.
        python3 tree_gen.py --layout diagonal

--sets N sizes the cut list, which is printed and written to cut_list.txt.
Each run first deletes the sheet*.svg files of the previous run from the
output folder, so the folder only ever holds one layout.

Also writes slot_test.svg: a strip of slots labeled with their drawn width.
Cut it, find the slot that fits your plywood (test with scrap finished the
same way as the real parts, since paint adds thickness), and pass that number
as --slot-width. The drawn width already absorbs plywood thickness and laser
kerf, so do NOT also use LightBurn's kerf offset.

All dimensions in mm. Every parameter below can be set three ways
(later wins): the defaults here, a JSON file via --config, or a CLI flag.
  python3 tree_gen.py --slot-width 3.2
  python3 tree_gen.py --per-sheet max --sets 3
  python3 tree_gen.py --mode outlines     (upright silhouettes for photo overlays)
  python3 tree_gen.py --mode test --slot-width 3.2
      (files for one test sheet, in svg/test: laser settings squares, slot
      gauge, and two small trial trees at that slot width. See write_test)
  python3 tree_gen.py --config my_settings.json
  python3 tree_gen.py --help

LightBurn layers (by SVG color):
  cut   (black #000000, layer 00): your cut settings
  mark  (magenta #FF00FF): light surface marking, two uses.
                                   Guide: a line --magnet-gap outside every cut,
                                   in the waste only. Run magenta alone first,
                                   set clips and magnets outside the lines, then
                                   turn magenta's Output off and cut.
                                   Labels: the slot widths on the gauge, and a
                                   paint guide on sheets with more than one
                                   paint color (diagonal layout)
  frame (red   #FF0000): 300 mm sheet outline. It sets the job origin, so keep
                                   it in the job at a setting that leaves no
                                   mark (6000 mm/min, 1%, 1 pass). At cutting
                                   power it burns the edge clips
"""
import argparse
import json
import math
import os
import sys
from dataclasses import dataclass, fields

IN = 25.4


@dataclass
class Params:
    # --- tree shape -------------------------------------------------------
    # The three heights follow from the large tree's height and the size ratio
    # (see tree_heights). The product is 8 / 10 / 12 in.
    large_height: float = 0.0       # mm; 0 = automatic: sheet - 2 x margin (290) for the upright layout,
                                    # 12 in (304.8) for the diagonal layout
    size_ratio: tuple = (8.0, 10.0, 12.0)   # small : medium : large
    base_width_ratio: float = 0.5   # base width = ratio x height (product spec: 4x8, 5x10, 6x12)
    # Tier model (see tier_profile). Fractions of H for heights, fractions of
    # the BASE half-width for widths. Defaults fitted to the face-on green and
    # red panels in IMG_5519 (cross-checked against the mantel photo). The
    # number of notches is the length of notch_heights (5 notches = 6 tiers).
    notch_heights: tuple = (0.383, 0.508, 0.644, 0.768, 0.890)  # each notch, measured down from the tip
    tooth_tip_top: float = 0.565    # half-width of the first tooth tip
    tooth_tip_bottom: float = 0.927 # half-width of the last tooth tip (tips lie on a straight line)
    notch_depths: tuple = (0.113, 0.113, 0.113, 0.15, 0.15)  # inward step at each notch, top to bottom
    notch_angle_deg: float = 0.0    # 0 = flat horizontal step; positive tilts the step upward
    tooth_radius: float = 0.7       # rounding at each tooth tip; 0 = sharp. 0.4 chipped with upright grain
    base_radius: float = 0.7        # rounding at the two base corners; 0 = sharp
    notch_radius: float = 0.4       # rounding where the notch turns into the next tooth; 0 = sharp
    tip_flat: float = 1.0           # flat at the tree tip of piece B (mm); 0 = sharp
    min_prong: float = 0.5          # piece A's slot splits its tip; prongs are trimmed below this width.
                                    # The product's prongs run nearly to a point; raise this if they break
    # --- slot joint -------------------------------------------------------
    slot_width: float = 3.18        # drawn slot width; read it off the slot test gauge
    slot_extra: float = 0.5         # each slot runs this far past half height so pieces seat fully
    slot_chamfer: float = 0.5       # 45-degree lead-in at the base slot mouth; 0 = none
    gauge_widths: tuple = (2.8, 2.9, 3.0, 3.1, 3.2, 3.3, 3.4)  # slots on the test gauge
    # --- sheet & layout ---------------------------------------------------
    layout: str = "upright"         # "upright" = one color per sheet; "diagonal" = 4 sheets, 12 in large
    per_sheet: str = "tree"         # "tree" = one tree (2 pieces) per sheet; "max" = as many pieces of
                                    # one size as fit (upright layout only), for making several sets
    sets: int = 1                   # how many 5-tree sets the cut list is for
    sheet: float = 300.0
    margin: float = 5.0             # keep-out from the sheet edge
    part_gap: float = 3.0           # minimum gap between pieces of the same color
    tree_gap: float = 15.0          # minimum gap between different paint colors (masking room)
    magnet_gap: float = 1.0         # magnet guide line this far outside each cut, on the waste side; 0 = none
    magnet_size: float = 32.0       # magnet diameter; the test sheet keeps all four corners free for one
    # --- output -----------------------------------------------------------
    mode: str = "sheets"            # "sheets" = cut layouts; "outlines" = upright silhouettes for checking;
                                    # "test" = files for the test sheet
    cut_color: str = "#000000"
    score_color: str = "#FF00FF"    # same marking layer as the guide lines
    frame_color: str = "#FF0000"
    magnet_color: str = "#FF00FF"
    score: bool = True              # paint-guide score layer, only on sheets with more than one color
    frame: bool = True              # include the sheet outline (sets the origin; run at 6000 mm/min, 1%)
    stroke_width: float = 0.1
    out_dir: str = "svg"


# ---------------------------------------------------------------------------
# Tree geometry. Local coordinates: tip at (0, 0), trunk axis along +y (down),
# base at y = H, x centered. Points are (x, y, r): r = corner radius (0 = sharp).
# ---------------------------------------------------------------------------
def half_width(H, P):
    return H * P.base_width_ratio / 2


def tree_heights(P):
    """(small, medium, large) tree heights in mm."""
    r = sorted(P.size_ratio)
    if len(r) != 3 or r[0] <= 0:
        sys.exit("size_ratio must be three positive values: small, medium, large")
    large = P.large_height or (12 * IN if P.layout == "diagonal" else P.sheet - 2 * P.margin)
    return tuple(large * v / r[-1] for v in r)


def tier_profile(P):
    """The tier model, normalized: one (y, tooth_tip, notch_depth) per notch,
    y as a fraction of H, widths as fractions of the base half-width.

    What the photos show:
      - the top tier is a plain triangle from the tip down to the first notch;
      - the tiers below are NOT evenly spaced: the second-from-top middle
        tier is ~8% taller and the lower ones slightly shorter (same ratios
        on every tree measured), and the base cuts the bottom tier short;
      - tooth tips lie on a straight line (NOT on the line from the tip to
        the base corner; the top tier is much fatter than that);
      - the notch steps come in two sizes: the upper three are equal and the
        lower two are about a third deeper.
    The bottom tier's edge runs from the last notch straight to the base corner.
    """
    ys = P.notch_heights
    n = len(ys)
    if n < 1 or len(P.notch_depths) != n:
        sys.exit(f"notch_depths needs one value per notch: notch_heights has {n}, "
                 f"notch_depths has {len(P.notch_depths)}")
    if any(b <= a for a, b in zip(ys, ys[1:])) or ys[-1] >= 1:
        sys.exit("notch_heights must increase and stay below 1.0")
    out = []
    for y, depth in zip(ys, P.notch_depths):
        f = (y - ys[0]) / (ys[-1] - ys[0]) if n > 1 else 0.0   # tips on a straight line in y
        out.append((y, P.tooth_tip_top + (P.tooth_tip_bottom - P.tooth_tip_top) * f, depth))
    return out


def top_slope(H, P):
    """dx/dy of the top tier's edge (tip to first tooth)."""
    return P.tooth_tip_top * half_width(H, P) / (P.notch_heights[0] * H)


def right_side(H, P):
    """Points down the right side from the first tooth tip to the base corner."""
    hw = half_width(H, P)
    pts = []
    for v, tip, depth in tier_profile(P):
        xo, y = tip * hw, v * H
        xi = (tip - depth) * hw
        yi = y - (xo - xi) * math.tan(math.radians(P.notch_angle_deg))
        pts += [(xo, y, P.tooth_radius), (xi, yi, P.notch_radius)]
    pts.append((hw, H, P.base_radius))
    return pts


def mirror_reversed(pts):
    return [(-x, y, r) for x, y, r in reversed(pts)]


def piece_b(H, P):
    """Slot from the base up; tip intact. The path starts with the slot, so it
    is cut before the piece can drop."""
    hw = half_width(H, P)
    s, c = P.slot_width / 2, P.slot_chamfer
    L = H / 2 + P.slot_extra
    if P.tip_flat > 0:
        f = P.tip_flat / 2
        tip_r, tip_l = [(f, f / top_slope(H, P), 0.0)], [(-f, f / top_slope(H, P), 0.0)]
    else:
        tip_r, tip_l = [(0.0, 0.0, 0.0)], []
    slot = [(s + c, H, 0.0), (s, H - c, 0.0)] if c > 0 else [(s, H, 0.0)]
    slot += [(s, H - L, 0.0), (-s, H - L, 0.0)]
    slot += [(-s, H - c, 0.0), (-s - c, H, 0.0)] if c > 0 else [(-s, H, 0.0)]
    side = right_side(H, P)
    return slot + mirror_reversed(side) + tip_l + tip_r + side


def piece_a(H, P):
    """Slot from the tip down; the split tip becomes two prongs, trimmed flat.
    The path starts with the slot, so it is cut before the piece can drop."""
    s = P.slot_width / 2
    L = H / 2 + P.slot_extra
    y_clip = (s + P.min_prong) / top_slope(H, P)
    if y_clip >= P.notch_heights[0] * H:
        sys.exit("min_prong/slot too large for the top tier")
    x_clip = y_clip * top_slope(H, P)
    side = right_side(H, P)
    return ([(-s, y_clip, 0.0), (-s, L, 0.0), (s, L, 0.0), (s, y_clip, 0.0), (x_clip, y_clip, 0.0)]
            + side + mirror_reversed(side) + [(-x_clip, y_clip, 0.0)])


def silhouette(H, P):
    """Tree outline with no slot: what you see looking straight at one panel."""
    side = right_side(H, P)
    if P.tip_flat > 0:
        f = P.tip_flat / 2
        y = f / top_slope(H, P)
        tip_r, tip_l = [(f, y, 0.0)], [(-f, y, 0.0)]
    else:
        tip_r, tip_l = [(0.0, 0.0, 0.0)], []
    return tip_r + side + mirror_reversed(side) + tip_l


def hull(poly):
    """Convex hull (monotone chain) of a piece, as (x, y, 0) points. Used as a
    fast, conservative stand-in for the piece while searching layouts."""
    pts = sorted({(x, y) for x, y, _ in poly})

    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and _cross(h[-2], h[-1], p) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return [(x, y, 0.0) for x, y in half(pts) + half(pts[::-1])]


# ---------------------------------------------------------------------------
# Corner rounding. Works on final sheet coordinates, so arc direction is
# derived from the geometry and survives rotation and mirroring.
# ---------------------------------------------------------------------------
def _fillet(prev, v, nxt, r):
    """Tangent points, center and turn sign for a radius-r fillet at v, or None."""
    ax, ay = prev[0] - v[0], prev[1] - v[1]
    bx, by = nxt[0] - v[0], nxt[1] - v[1]
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    ax, ay, bx, by = ax / la, ay / la, bx / lb, by / lb
    theta = math.acos(max(-1.0, min(1.0, ax * bx + ay * by)))  # angle between the two edges
    if r <= 0 or theta < 1e-6 or abs(math.pi - theta) < 1e-6:
        return None
    t = r / math.tan(theta / 2)
    t_max = 0.45 * min(la, lb)
    if t > t_max:                       # shrink radius to fit short edges
        t = t_max
        r = t * math.tan(theta / 2)
    p1 = (v[0] + ax * t, v[1] + ay * t)
    p2 = (v[0] + bx * t, v[1] + by * t)
    mx, my = ax + bx, ay + by
    m = math.hypot(mx, my)
    dc = r / math.sin(theta / 2)
    center = (v[0] + mx / m * dc, v[1] + my / m * dc)
    turn = (v[0] - prev[0]) * (nxt[1] - v[1]) - (v[1] - prev[1]) * (nxt[0] - v[0])
    return p1, p2, center, r, turn


def _walk(poly):
    n = len(poly)
    for i in range(n):
        yield poly[i - 1], poly[i], poly[(i + 1) % n]


def rounded_svg_path(poly):
    parts = []
    for prev, v, nxt in _walk(poly):
        f = _fillet(prev, v, nxt, v[2])
        if f is None:
            parts.append(("L", v[0], v[1]))
        else:
            p1, p2, _, r, turn = f
            parts.append(("L", *p1))
            parts.append(("A", r, 1 if turn > 0 else 0, *p2))
    out = [f"M {parts[0][1]:.3f},{parts[0][2]:.3f}"]
    for p in parts[1:]:
        if p[0] == "L":
            out.append(f"L {p[1]:.3f},{p[2]:.3f}")
        else:
            out.append(f"A {p[1]:.3f},{p[1]:.3f} 0 0 {p[2]} {p[3]:.3f},{p[4]:.3f}")
    return " ".join(out) + " Z"


def densify(poly, seg=6):
    """Plain (x, y) polygon with fillets approximated, for clearance checks."""
    out = []
    for prev, v, nxt in _walk(poly):
        f = _fillet(prev, v, nxt, v[2])
        if f is None:
            out.append((v[0], v[1]))
            continue
        p1, p2, c, r, _ = f
        a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
        a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        out += [(c[0] + r * math.cos(a1 + da * i / seg), c[1] + r * math.sin(a1 + da * i / seg))
                for i in range(seg + 1)]
    return out


# ---------------------------------------------------------------------------
# 2D helpers
# ---------------------------------------------------------------------------
def place(poly, ang, tx, ty):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(x * ca - y * sa + tx, x * sa + y * ca + ty, r) for x, y, r in poly]


def swap_xy(poly):
    return [(y, x, r) for x, y, r in poly]


def _pt_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1e-12)
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _seg_seg(a, b, c, d):
    d1, d2, d3, d4 = _cross(c, d, a), _cross(c, d, b), _cross(a, b, c), _cross(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(_pt_seg(a, c, d), _pt_seg(b, c, d), _pt_seg(c, a, b), _pt_seg(d, a, b))


def _inside(p, poly):
    x, y, hit = p[0], p[1], False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def _edges(poly):
    return list(zip(poly, poly[1:] + poly[:1]))


def gap(P1, P2):
    """Minimum distance between two (x, y) polygons (0 if they touch/overlap)."""
    if _inside(P1[0], P2) or _inside(P2[0], P1):
        return 0.0
    return min(_seg_seg(a, b, c, d) for a, b in _edges(P1) for c, d in _edges(P2))


def edge_clearance(xy, P):
    S, m = P.sheet, P.margin
    return min(min(x, y, S - x, S - y) for x, y in xy) - m


def xy(poly):
    return [(x, y) for x, y, _ in poly]


def offset_out(poly, d):
    """(x, y) polygon pushed outward by d with square (mitred) corners. Mitres
    longer than 2d are cut off. Meant for small d on simple outlines: it does
    not resolve self-intersections, so check_sheet verifies the result."""
    pts = [p for i, p in enumerate(poly) if math.dist(p, poly[i - 1]) > 1e-6]
    n = len(pts)
    s = 1 if sum(a[0] * b[1] - b[0] * a[1] for a, b in _edges(pts)) > 0 else -1

    def normal(a, b):
        k = s * d / math.dist(a, b)
        return (b[1] - a[1]) * k, (a[0] - b[0]) * k

    out = []
    for i in range(n):
        v = pts[i]
        (ax, ay), (bx, by) = normal(pts[i - 1], v), normal(v, pts[(i + 1) % n])
        c = 1 + (ax * bx + ay * by) / (d * d)
        mx, my = ((ax + bx) / c, (ay + by) / c) if c > 1e-9 else (math.inf, 0.0)
        if math.hypot(mx, my) <= 2 * d:
            out.append((v[0] + mx, v[1] + my))
        else:
            out += [(v[0] + ax, v[1] + ay), (v[0] + bx, v[1] + by)]
    return out


def line_gap(P1, P2):
    """Minimum distance between two closed lines, also when one is inside the other."""
    return min(_seg_seg(a, b, c, d) for a, b in _edges(P1) for c, d in _edges(P2))


def magnet_lines(outlines, P):
    """Magnet guide lines around placed silhouettes. Silhouettes have no slot,
    so nothing is drawn in the slots, which are too narrow for a magnet."""
    return [offset_out(xy(o), P.magnet_gap) for o in outlines] if P.magnet_gap > 0 else []


# ---------------------------------------------------------------------------
# Layouts. Each sheet is a list of (label, paint_color, polygon).
# ---------------------------------------------------------------------------
def _bbox(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def diag_layout(H_big, H_corner, P):
    """Big piece on the top-left -> bottom-right diagonal, one corner piece
    against the top edge and its mirror image against the left edge. Searches
    the big piece's position and the corner piece's angle and position to
    maximize the paint gap. Returns placement functions for real pieces."""
    d = 1 / math.sqrt(2)
    big_h, c_h = hull(piece_b(H_big, P)), hull(piece_b(H_corner, P))
    base_ang = -math.atan2(H_corner, half_width(H_corner, P))

    def big_at(s, poly):
        return place(poly, -math.pi / 4, s * d, s * d)

    def corner_at(ang, xt, poly):
        """Rotate by ang, then push the hull against the top margin with its left end at xt."""
        r = place(c_h, ang, 0, 0)
        x0, y0, _, _ = _bbox(r)
        return place(poly, ang, xt - x0, P.margin - y0)

    best = None
    for s in [i * 1.0 for i in range(0, 120)]:
        L = xy(big_at(s, big_h))
        if edge_clearance(L, P) < 0:
            continue
        for a10 in range(-200, 201, 10):
            ang = base_ang + math.radians(a10 / 10)
            for xt in range(int(P.margin), int(P.sheet), 2):
                M = xy(corner_at(ang, xt, c_h))
                if edge_clearance(M, P) < -1e-9:
                    break
                g = gap(M, L)  # the big piece is symmetric about the diagonal, so the mirror matches
                if best is None or g > best[0]:
                    best = (g, s, ang, xt)
    if best is None or best[0] < P.tree_gap:
        sys.exit(f"diagonal layout does not fit (best color gap {best and round(best[0], 1)} mm "
                 f"< tree_gap {P.tree_gap})")
    _, s, ang, xt = best
    return (lambda poly: big_at(s, poly)), (lambda poly: corner_at(ang, xt, poly))


def row_offsets(n, H, P):
    """x positions of n pieces of height H standing side by side, alternately
    tip-up and tip-down, each as close to the one before as part_gap allows."""
    stand = hull(piece_b(H, P))

    def slot(i, x):
        return xy(place(stand if i % 2 == 0 else place(stand, math.pi, 0, H), 0, x, 0))

    xs = [0.0]
    for i in range(1, n):
        prev = slot(i - 1, xs[-1])
        lo, hi = xs[-1], xs[-1] + 2 * half_width(H, P) + P.part_gap + 1
        for _ in range(40):                           # bisect the closest legal position
            mid = (lo + hi) / 2
            if gap(prev, slot(i, mid)) >= P.part_gap + 0.05:
                hi = mid
            else:
                lo = mid
        xs.append(hi)
    return xs


def row_layout(pieces, H, P, tilt=False):
    """A row of same-color pieces of height H (see row_offsets), centered on
    the sheet. With tilt=True a row that does not fit square to the sheet is
    turned by the smallest angle that makes it fit (an even row is a
    parallelogram, so it fits better leaning toward the sheet's diagonal).
    pieces: list of (label, color, poly). Returns (placed parts, tilt in
    degrees), or None if the row does not fit."""
    xs = row_offsets(len(pieces), H, P)

    def local(i, poly):
        return place(poly if i % 2 == 0 else place(poly, math.pi, 0, H), 0, xs[i], 0)

    stand = hull(piece_b(H, P))
    outline = [pt for i in range(len(pieces)) for pt in local(i, stand)]
    avail = P.sheet - 2 * P.margin
    # Tilts beyond 45 degrees are the same layouts with the sheet turned 90.
    tilts = [0.0] + ([s * d / 2 for d in range(1, 91) for s in (1, -1)] if tilt else [])
    for deg in tilts:
        a = math.radians(deg)
        x0, y0, x1, y1 = _bbox(place(outline, a, 0, 0))
        if x1 - x0 <= avail + 1e-6 and y1 - y0 <= avail + 1e-6:
            dx = P.margin + (avail - (x1 - x0)) / 2 - x0
            dy = P.margin + (avail - (y1 - y0)) / 2 - y0
            return [(lab, col, place(local(i, poly), a, dx, dy))
                    for i, (lab, col, poly) in enumerate(pieces)], deg
    return None


def row_outlines(n, H, P, tilt=False):
    """Silhouettes at the positions row_layout gives n pieces of height H."""
    return [o for _, _, o in row_layout([("", "", silhouette(H, P))] * n, H, P, tilt)[0]]


def most_per_sheet(H, P, limit=12):
    """How many pieces of height H fit on one sheet in a single row."""
    n = 0
    while n < limit and row_layout([("", "", piece_b(H, P))] * (n + 1), H, P, tilt=True):
        n += 1
    return n


# The set: (size, paint colors of the trees of that size).
SET = (("large", ("green",)), ("medium", ("red", "blue")), ("small", ("yellow", "orange")))


def tree_sheet(name, size, color, H, P):
    """One tree (piece A + piece B) on a sheet."""
    got = row_layout([(f"{size} A", color, piece_a(H, P)), (f"{size} B", color, piece_b(H, P))], H, P)
    if got is None:
        sys.exit(f"the two pieces of the {H:.1f} mm {size} tree do not fit side by side on one sheet")
    return {"name": name, "parts": got[0], "paint": f"all {color}", "size": size, "order": "AB",
            "outlines": row_outlines(2, H, P)}


def build_sheets(P):
    small, medium, large = tree_heights(P)
    height = {"small": small, "medium": medium, "large": large}
    avail = P.sheet - 2 * P.margin
    sheets = []

    if P.layout == "upright":
        if large > avail + 1e-6:
            sys.exit(f"upright layout: the {large:.1f} mm tree is taller than the {avail:.1f} mm usable "
                     f"sheet height. Use --large-height of at most {avail:.0f}, or --layout diagonal.")
        if P.per_sheet == "tree":
            trees = [(size, color) for size, colors in SET for color in colors]
            return [tree_sheet(f"sheet{i}_{size}-{color}", size, color, height[size], P)
                    for i, (size, color) in enumerate(trees, start=1)]
        for size, _ in SET:                      # as many pieces of one size as fit; no color in the file
            H = height[size]
            n = most_per_sheet(H, P)
            if n == 0:
                sys.exit(f"a {H:.1f} mm {size} piece does not fit on the sheet")
            # An odd count needs two versions so that tip-slot (A) and base-slot (B) pieces pair up.
            orders = ["AB" * (n // 2)] if n % 2 == 0 else [("AB" * n)[:n], ("BA" * n)[:n]]
            for order in orders:
                pieces = [(f"{size} {k}", "", piece_a(H, P) if k == "A" else piece_b(H, P)) for k in order]
                parts, deg = row_layout(pieces, H, P, tilt=True)
                sheets.append({"name": f"sheet_{size}_x{n}" + (f"_{order}" if len(orders) > 1 else ""),
                               "parts": parts, "paint": "one color per sheet, see the cut list",
                               "size": size, "order": order, "tilt": deg,
                               "outlines": row_outlines(n, H, P, tilt=True)})
        return sheets

    big_at, corner_at = diag_layout(large, small, P)
    for i, (big_piece, tree) in enumerate((("A", "yellow"), ("B", "orange")), start=1):
        big = piece_a(large, P) if big_piece == "A" else piece_b(large, P)
        sheets.append({
            "name": f"sheet{i}_large-{big_piece}_small-{tree}",
            "parts": [
                (f"large {big_piece}", "green", big_at(big)),
                ("small A", tree, corner_at(piece_a(small, P))),
                ("small B", tree, swap_xy(corner_at(piece_b(small, P)))),
            ],
            "paint": f"green band along the diagonal; {tree} in the two corners",
            "outlines": [big_at(silhouette(large, P)), corner_at(silhouette(small, P)),
                         swap_xy(corner_at(silhouette(small, P)))],
        })

    for i, tree in enumerate(("red", "blue"), start=3):
        sheets.append(tree_sheet(f"sheet{i}_medium-{tree}", "medium", tree, medium, P))
    return sheets


def cut_list(sheets, P):
    """Lines saying how many of each sheet file to cut, in which color, for P.sets sets."""
    k = P.sets
    lines = [f"Cut list for {k} set{'s' if k != 1 else ''} "
             f"(each set: 1 large green, 2 medium red + blue, 2 small yellow + orange)"]
    if P.per_sheet == "tree":
        lines += [f"  {k} x {s['name']}.svg   paint: {s['paint']}" for s in sheets]
        lines.append(f"  total: {k * len(sheets)} sheets")
        return lines
    total = 0
    for size, colors in SET:
        mine = [s for s in sheets if s["size"] == size]
        n = len(mine[0]["order"])
        need = math.ceil(2 * k / n)                       # sheets per color
        counts = [need] if len(mine) == 1 else [math.ceil(need / 2), need // 2]
        a = sum(c * s["order"].count("A") for c, s in zip(counts, mine))
        b = sum(c * s["order"].count("B") for c, s in zip(counts, mine))
        made = min(a, b)
        extra = []
        if made > k:
            extra.append(f"{made - k} spare tree{'s' if made - k != 1 else ''}")
        if a != b:
            extra.append(f"1 unpaired {'A' if a > b else 'B'} piece")
        files = " + ".join(f"{c} x {s['name']}.svg" for c, s in zip(counts, mine) if c)
        for color in colors:
            lines.append(f"  {color + ':':8s}{files}  -> {made} {size} tree{'s' if made != 1 else ''}"
                         + (f" ({', '.join(extra)})" if extra else ""))
            total += need
    lines.append(f"  total: {total} sheets")
    return lines


def check_sheet(sheet, P):
    parts = [(lab, col, densify(poly)) for lab, col, poly in sheet["parts"]]
    report, ok = [], True
    for lab, col, pts in parts:
        e = edge_clearance(pts, P)
        ok &= e >= -1e-6
        report.append(f"    {lab + ' ' + col:16s} edge clearance beyond margin {max(e, 0):6.1f} mm")
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            (la, ca, pa), (lb, cb, pb) = parts[i], parts[j]
            need = P.part_gap if ca == cb else P.tree_gap
            g = gap(pa, pb)
            ok &= g >= need - 0.05
            report.append(f"    {la + ' ' + ca:16s} <-> {lb + ' ' + cb:16s} gap {g:6.1f} mm (need {need})")
    lines_ok, line = check_magnet_lines(magnet_lines(sheet["outlines"], P), [pts for _, _, pts in parts], P)
    return ok and lines_ok, report + line


def check_magnet_lines(lines, cuts, P):
    """Guide line i belongs to cut i. Every line must stay magnet_gap away from
    every cut, must not touch another line, and must stay on the sheet."""
    if not lines:
        return True, []
    to_cut = min(line_gap(m, c) for m in lines for c in cuts)
    apart = min([line_gap(a, b) for i, a in enumerate(lines) for b in lines[:i]] or [math.inf])
    edge = min(min(x, y, P.sheet - x, P.sheet - y) for m in lines for x, y in m)
    ok = to_cut >= P.magnet_gap - 0.02 and apart > 0.3 and edge > 0.5
    return ok, [f"    magnet lines: {to_cut:.2f} mm from the nearest cut, {apart:.1f} mm from each other, "
                f"{edge:.1f} mm from the sheet edge" + ("" if ok else "  <- use a smaller --magnet-gap")]


# ---------------------------------------------------------------------------
# SVG output
# ---------------------------------------------------------------------------
def svg_doc(w, h, body, title):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}mm" height="{h:g}mm" '
            f'viewBox="0 0 {w:g} {h:g}">\n<title>{title}</title>\n' + body + "</svg>\n")


def svg_path(d, color, P, title=None):
    t = f"<title>{title}</title>" if title else ""
    return f'  <path d="{d}" fill="none" stroke="{color}" stroke-width="{P.stroke_width}">{t}</path>\n'


def poly_path(pts):
    return "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in pts) + " Z"


def magnet_body(lines, P):
    return ('<g id="magnet-guide">\n' + "".join(svg_path(poly_path(m), P.magnet_color, P) for m in lines)
            + "</g>\n") if lines else ""


def write_sheet(sheet, P):
    out = []
    if P.frame:
        S = P.sheet
        out.append(f'<g id="frame"><rect x="0" y="0" width="{S:g}" height="{S:g}" '
                   f'fill="none" stroke="{P.frame_color}" stroke-width="{P.stroke_width}"/></g>\n')
    out.append(magnet_body(magnet_lines(sheet["outlines"], P), P))
    if P.score and len({col for _, col, _ in sheet["parts"]}) > 1:   # only where colors meet
        out.append('<g id="score-paint-guide">\n')
        out += [svg_path(rounded_svg_path(poly), P.score_color, P, f"{lab} ({col})")
                for lab, col, poly in sheet["parts"]]
        out.append("</g>\n")
    out.append('<g id="cut">\n')
    out += [svg_path(rounded_svg_path(poly), P.cut_color, P, f"{lab} ({col})")
            for lab, col, poly in sheet["parts"]]
    out.append("</g>\n")
    path = os.path.join(P.out_dir, sheet["name"] + ".svg")
    with open(path, "w") as f:
        f.write(svg_doc(P.sheet, P.sheet, "".join(out), sheet["name"]))
    return path


# Single-stroke 7-segment digits for scoring labels (no fonts needed).
_SEG = {"a": ((0, 0), (1, 0)), "b": ((1, 0), (1, 1)), "c": ((1, 1), (1, 2)), "d": ((0, 2), (1, 2)),
        "e": ((0, 1), (0, 2)), "f": ((0, 0), (0, 1)), "g": ((0, 1), (1, 1))}
_DIGITS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
           "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def label_paths(text, cx, top, h=4.0):
    """7-segment text centered at cx; returns SVG path data strings."""
    w, gap_ = h / 2 * 0.6, h * 0.22
    widths = [h * 0.1 if ch == "." else w for ch in text]
    x = cx - (sum(widths) + gap_ * (len(text) - 1)) / 2
    ds = []
    for ch, cw in zip(text, widths):
        if ch == ".":
            ds.append(f"M {x:.3f},{top + h - 0.2:.3f} L {x + cw:.3f},{top + h - 0.2:.3f} "
                      f"L {x + cw:.3f},{top + h:.3f} L {x:.3f},{top + h:.3f} Z")
        else:
            for seg in _DIGITS[ch]:
                (x1, y1), (x2, y2) = _SEG[seg]
                ds.append(f"M {x + x1 * cw:.3f},{top + y1 * h / 2:.3f} "
                          f"L {x + x2 * cw:.3f},{top + y2 * h / 2:.3f}")
        x += cw + gap_
    return ds


def gauge_parts(P, ox, oy):
    """Slot gauge with its top-left corner at (ox, oy): (outline points, label
    path strings, width, height)."""
    pitch, depth, h = 12.0, 18.0, 32.0
    w = pitch * (len(P.gauge_widths) + 1)
    pts, labels = [(0.0, 0.0)], []
    for i, sw in enumerate(P.gauge_widths):
        cx = pitch * (i + 1)
        pts += [(cx - sw / 2, 0.0), (cx - sw / 2, depth), (cx + sw / 2, depth), (cx + sw / 2, 0.0)]
        labels += label_paths(f"{sw:.1f}" if round(sw, 1) == sw else f"{sw:.2f}", cx + ox, depth + 4 + oy)
    pts += [(w, 0.0), (w, h), (0.0, h)]
    return [(x + ox, y + oy) for x, y in pts], labels, w, h


def gauge_body(pts, labels, P):
    outline = "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in pts) + " Z"
    return ('<g id="score-labels">\n' + "".join(svg_path(d, P.score_color, P) for d in labels) + "</g>\n"
            + '<g id="cut">\n' + svg_path(outline, P.cut_color, P) + "</g>\n")


def write_gauge(P):
    """Strip of slots, each labeled (score layer) with its drawn width."""
    m = 5.0
    pts, labels, w, h = gauge_parts(P, m, m)
    path = os.path.join(P.out_dir, "slot_test.svg")
    with open(path, "w") as f:
        f.write(svg_doc(w + 2 * m, h + 2 * m, gauge_body(pts, labels, P), "slot test gauge"))
    return path


# One LightBurn layer per settings square, left to right (red is kept for the frame).
TEST_COLORS = ("#000000", "#0000FF", "#00E000", "#D0D000", "#FF8000", "#00E0E0")


def write_test(P):
    """Files for one test sheet, all in the same sheet coordinates so they can
    be cut one after another without overlapping. The top-left 50 mm corner is
    left free for a handwritten label, and a strip along the bottom edge for
    magnets, so a magnet fits in every corner.
      0_magnet-lines: the magnet guide line around everything below, so the
                  magnets are set once for the whole sheet
      1_settings: six 20 mm squares, each on its own layer, to try laser settings
      2_gauge:    the slot gauge
      3_trial-tree, 4_second-try: a small tree each, at the current slot width
    Returns (paths, ok)."""
    label, need = 50.0, P.part_gap
    H = tree_heights(P)[0]
    pieces = [(k, "", piece_a(H, P) if k == "A" else piece_b(H, P)) for k in "ABAB"]
    got = row_layout(pieces, H, P, tilt=True)
    if got is None:
        sys.exit("two small trees do not fit side by side on the test sheet")
    row = [poly for _, _, poly in got[0]]
    # Lower the row until only the magnet strip is left below it.
    strip = max(P.margin, P.magnet_size + P.magnet_gap + 1) if P.magnet_gap > 0 else P.margin
    drop = P.sheet - strip - _bbox([pt for p in row for pt in p])[3]
    row = [place(p, 0, 0, drop) for p in row]
    outlines = [place(o, 0, 0, drop) for o in row_outlines(4, H, P, tilt=True)]

    x0 = label + 10
    squares = [[(x, 5.0), (x + 20, 5.0), (x + 20, 25.0), (x, 25.0)]
               for x in (x0 + 28 * i for i in range(len(TEST_COLORS)))]
    gauge, labels, _, _ = gauge_parts(P, x0, 29.0)

    shapes = squares + [gauge] + [densify(p) for p in row]
    corner = [(0.0, 0.0), (label, 0.0), (label, label), (0.0, label)]
    ok = all(edge_clearance(s, P) >= -1e-6 for s in shapes) and all(
        gap(a, b) >= need - 0.05 for i, a in enumerate([corner] + shapes) for b in ([corner] + shapes)[i + 1:])

    # Around the gauge the line follows its outer rectangle, not its slots.
    gx0, gy0, gx1, gy1 = _bbox(gauge)
    box = [(gx0, gy0), (gx1, gy0), (gx1, gy1), (gx0, gy1)]
    lines = magnet_lines([[(x, y, 0.0) for x, y in s] for s in squares + [box]] + outlines, P)
    lines_ok, report = check_magnet_lines(lines, shapes, P)
    print("\n".join(report))
    ok = ok and lines_ok

    S = P.sheet
    frame = (f'<g id="frame"><rect x="0" y="0" width="{S:g}" height="{S:g}" fill="none" '
             f'stroke="{P.frame_color}" stroke-width="{P.stroke_width}"/></g>\n') if P.frame else ""

    def tree(a, b):
        return '<g id="cut">\n' + "".join(svg_path(rounded_svg_path(p), P.cut_color, P, f"small {k}")
                                          for k, p in (("A", a), ("B", b))) + "</g>\n"

    bodies = {
        "1_settings": "".join(svg_path("M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in sq) + " Z", c, P)
                              for sq, c in zip(squares, TEST_COLORS)),
        "2_gauge": gauge_body(gauge, labels, P),
        "3_trial-tree": tree(row[0], row[1]),
        "4_second-try": tree(row[2], row[3]),
    }
    if lines:
        bodies = {"0_magnet-lines": magnet_body(lines, P), **bodies}
    out_dir = os.path.join(P.out_dir, "test")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for name, body in bodies.items():
        path = os.path.join(out_dir, name + ".svg")
        with open(path, "w") as f:
            f.write(svg_doc(S, S, frame + body, "test sheet " + name))
        paths.append(path)
    return paths, ok


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_params():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="JSON file with any of the parameters below")
    defaults = Params()
    for f in fields(Params):
        dv = getattr(defaults, f.name)
        flag = "--" + f.name.replace("_", "-")
        if isinstance(dv, bool):
            ap.add_argument(flag, dest=f.name, action=argparse.BooleanOptionalAction, default=None)
        elif isinstance(dv, tuple):
            ap.add_argument(flag, dest=f.name, default=None, metavar="A,B,...",
                            type=lambda s: tuple(float(v) for v in s.split(",")),
                            help=f"default {','.join(f'{v:g}' for v in dv)}")
        else:
            ap.add_argument(flag, dest=f.name, type=type(dv), default=None, help=f"default {dv}")
    args = ap.parse_args()
    values = {}
    if args.config:
        with open(args.config) as fh:
            cfg = json.load(fh)
        bad = set(cfg) - {f.name for f in fields(Params)}
        if bad:
            sys.exit(f"unknown config keys: {sorted(bad)}")
        values.update({k: tuple(v) if isinstance(v, list) else v for k, v in cfg.items()})
    values.update({f.name: getattr(args, f.name) for f in fields(Params) if getattr(args, f.name) is not None})
    return Params(**values)


def write_outlines(P):
    """Upright silhouettes (tip up, base horizontal at the bottom) at true mm
    scale, for overlaying on photos. One file per size with a tight frame,
    plus all sizes standing on one baseline. The magenta line is the center axis."""
    m = 2.0
    out_dir = os.path.join(P.out_dir, "outlines")
    os.makedirs(out_dir, exist_ok=True)
    names = ("small", "medium", "large")
    sizes = tree_heights(P)
    paths = []

    def draw(H, dx, dy):
        poly = place(silhouette(H, P), 0, dx, dy)
        return (svg_path(rounded_svg_path(poly), P.cut_color, P, f"{H:.1f} mm tree")
                + svg_path(f"M {dx:.3f},{dy:.3f} L {dx:.3f},{dy + H:.3f}", P.score_color, P, "center axis"))

    for name, H in zip(names, sizes):
        hw = half_width(H, P)
        path = os.path.join(out_dir, f"outline_{name}.svg")
        with open(path, "w") as f:
            f.write(svg_doc(2 * hw + 2 * m, H + 2 * m, draw(H, hw + m, m), f"{name} tree outline"))
        paths.append(path)

    Hmax, gap_ = max(sizes), 10.0
    x, body = m, ""
    for H in sizes:
        hw = half_width(H, P)
        body += draw(H, x + hw, m + Hmax - H)   # common baseline at the bottom
        x += 2 * hw + gap_
    path = os.path.join(out_dir, "outlines_all.svg")
    with open(path, "w") as f:
        f.write(svg_doc(x - gap_ + m, Hmax + 2 * m, body, "all tree outlines"))
    paths.append(path)
    return paths


def main():
    P = parse_params()
    if P.mode not in ("sheets", "outlines", "test"):
        sys.exit("mode must be 'sheets', 'outlines' or 'test'")
    if P.layout not in ("upright", "diagonal"):
        sys.exit("layout must be 'upright' or 'diagonal'")
    if P.per_sheet not in ("tree", "max"):
        sys.exit("per_sheet must be 'tree' or 'max'")
    if P.per_sheet == "max" and P.layout != "upright":
        sys.exit("--per-sheet max only works with the upright layout")
    if P.sets < 1:
        sys.exit("sets must be at least 1")
    heights = tree_heights(P)
    os.makedirs(P.out_dir, exist_ok=True)
    if P.mode != "outlines":
        print(f"slot width drawn: {P.slot_width:.2f} mm")
    for name, H in zip(("small", "medium", "large"), heights):
        print(f"{name:6s} tree {H:6.1f} mm tall ({H / IN:.2f} in), base {2 * half_width(H, P):5.1f} mm")
    if P.mode == "outlines":
        for p in write_outlines(P):
            print(p)
        return
    if P.mode == "test":
        paths, ok = write_test(P)
        print("\n".join(paths) + f"\ntest sheet clearances [{'OK' if ok else 'PROBLEM'}]")
        if not ok:
            sys.exit(1)
        return
    sheets = build_sheets(P)
    old = [f for f in os.listdir(P.out_dir) if f.startswith("sheet") and f.endswith(".svg")]
    for f in old:                                     # sheets of the previous run
        os.remove(os.path.join(P.out_dir, f))
    all_ok = True
    for sheet in sheets:
        ok, report = check_sheet(sheet, P)
        all_ok &= ok
        path = write_sheet(sheet, P)
        print(f"\n{path}  [{'OK' if ok else 'PROBLEM'}]\n  paint: {sheet['paint']}")
        if sheet.get("tilt"):
            print(f"  row tilted {abs(sheet['tilt']):g} degrees to fit")
        print("\n".join(report))
    print(f"\n{write_gauge(P)}  (slots {', '.join(f'{v:g}' for v in P.gauge_widths)} mm, labels on score layer)")
    lines = cut_list(sheets, P)
    path = os.path.join(P.out_dir, "cut_list.txt")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines) + f"\n({path})")
    if not all_ok:
        sys.exit("\nlayout check failed - see PROBLEM sheets above")


if __name__ == "__main__":
    main()
