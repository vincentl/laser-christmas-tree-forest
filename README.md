# Slotted plywood Christmas trees

Laser-cut sets of five two-piece trees that slot together crosswise: one large,
two medium and two small, at an 8 : 10 : 12 height ratio. The shape copies a
store-bought set, including its slightly irregular tiers, measured from photos.

![The finished set](photos/finished_set.jpg)

Three sets were cut in December 2026 from 3 mm plywood squares stained with
Unicorn SPiT and clear-coated before cutting.

## What's here

| Path | What it is |
|---|---|
| `tree_gen.py` | Generator: tree shape, sheet layouts, clearance checks, test sheet. Python 3, standard library only |
| `svg/sheet_*.svg` | Cut files for LightBurn, one 300 x 300 mm board each |
| `svg/cut_list.txt` | How many boards of each file, in which color |
| `svg/test/` | Test board: magnet guide, laser settings squares, slot gauge, two trial trees |
| `svg/slot_test.svg` | The slot gauge on its own |
| `svg/outlines/` | Upright silhouettes for laying over photos |
| `honeycomb-standoff/` | OpenSCAD edge clip, support pin and peg fit test for the laser bed (tried, then not needed) |

## Making the files

```bash
python3 tree_gen.py --per-sheet max --sets 3
python3 tree_gen.py --mode test
python3 tree_gen.py --help
```

The defaults are the values that worked: 3.18 mm drawn slot, 0.7 mm rounding
on tooth tips and base corners, 1 mm magnet guide line. For new plywood, cut
the gauge first and pass the slot that fits as `--slot-width`.

## Colors in the SVGs

| Color | Use | Setting used |
|---|---|---|
| Black | Cut | 450 mm/min, 85%, 2 passes |
| Magenta | Marking: magnet guide line, gauge numbers | 4000 mm/min, 80%, 1 pass |
| Red | 300 mm board outline. Sets the job origin, so leave it in the job | 6000 mm/min, 1% (or Output off) |

Laser: Creality Falcon2 12 W diode. Leave LightBurn's kerf offset at 0: the
drawn slot width already allows for kerf.

## How the boards were made

1. **Stain:** Unicorn SPiT, 9 g with 24 g water covers two boards, both faces, one coat.
2. **Clear coat:** Watco Clear Satin Lacquer spray, 2 very light coats. One can did about 11 boards, both faces.
3. **Test board:** guide line, settings squares, slot gauge, then a trial tree to check the fit over a full-length slot.
4. **Each board:**
   1. Put blue painter's tape on the back.
   2. Lay the board flat on the steel bed, edges curling up, with the **face grain running side to side** on the trees.
   3. Run magenta alone with two magnets in safe corners, then add magnets outside the magenta lines.
   4. Turn magenta off and cut black. Check the parts are free before moving a magnet.

## What we learned

- **Slot fit:** 3.1 was too tight and 3.2 a bit loose on an 18 mm gauge. A full-length tree slot is stiffer than the gauge, and 3.18 fit well.
- **Grain:** with grain running up and down the tree, the tooth tips chipped. Turning the board so the grain runs side to side, plus 0.7 mm tip rounding, fixed it.
- **Hold-down:** lifting the board on edge clips left the middle uncut and burned the back. Lying flat with magnets and tape on the back worked.
- **Cut order:** each piece's path starts with its slot, so the slot is done before the piece can come loose.
- **Red outline:** at cutting power it burned the edge clips. Keep it in the job, at 1% or with Output off.
- **Magnets:** the large trees come within 5 mm of the board edge. Measure each board, and use Frame to check the outline before cutting.
