"""
Geometry / loading definitions for the B2, B1 and GF post-tensioned slabs of
Tashkeel Business Park - Al Askar (Dana Tower), taken from the consultant structural set
S-500 (Framing Layout B1), S-501 (Framing Layout GF), S-502 (Framing Layout 1ST) and
column xrefs X-COL-B2 / X-COL-B1 / X-COL-GF.  All coordinates in mm (drawing WCS).

Slab naming follows the PT specialist's quantity table (slab named after the storey it covers):
    B2 = slab over Basement-2  (consultant S-500, TOC EL -3.60)
    B1 = slab over Basement-1  (consultant S-501, TOC EL +/-0.00 ... +0.60)
    GF = slab over Ground      (consultant S-502, TOC EL +7.40)
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = json.load(open(os.path.join(HERE, 'columns.json')))

EJ = 34350.0   # 40 mm expansion joint between West and East blocks

# ---------------------------------------------------------------- walls (centre-lines)
CORE_WALLS = [
    # West core (stair-1 / lifts)
    (-10225, 3375, -10225, 8600), (-10225, 3375, -3600, 3375), (-3825, 3375, -3825, 8600),
    (-6975, 125, -6975, 3375), (-6975, 125, -3625, 125), (-3625, 125, -3625, 3375),
    # C-shaped shear wall
    (125, 8475, 2625, 8475), (2625, 125, 2625, 8475), (125, 125, 2625, 125),
    # East core (shaft, lifts, stair-2)
    (92925, -14925, 92925, -12300), (84575, -14925, 92925, -14925), (84575, -14925, 84575, -12300),
    (84575, -22025, 84575, -18675), (84575, -18675, 87825, -18675), (84575, -22025, 87825, -22025),
    (87825, -25825, 87825, -18675), (87825, -18875, 93050, -18875), (87825, -25825, 93050, -25825),
]
B2_ROOM_WALLS = [   # RC walls of the south-east rooms / tanks in Basement-2 (X-COL-B2)
    (79900, -32450, 99850, -32450), (79900, -36250, 79900, -32450), (79900, -36250, 88900, -36250),
    (88900, -47400, 88900, -32450), (79900, -41000, 88900, -41000), (79900, -47400, 79900, -41000),
    (94500, -47400, 94500, -32450),
]

# ---------------------------------------------------------------- openings
CORE_OPEN = [
    (-10100, 3500, -3950, 8600), (-8850, 250, -3750, 3250),
    (250, 250, 2500, 8350), (2750, 200, 3750, 4000),
    (84700, -14800, 92800, -12550), (84700, -21900, 87700, -18800), (87950, -25700, 93050, -19000),
]
STAIR3 = [(-1000, -33900, 1650, -29100)]
B2_OPEN = CORE_OPEN + STAIR3 + [
    (-31885, -47099, -30135, -44599), (8673, -32069, 10423, -29569), (32182, -32069, 33932, -29569),
]
B2_RAMPS = [(-21690, -28432, 1710, -24786), (40570, -28432, 63970, -24785), (71900, -35100, 78489, -27700)]
SHAFTS = [
    (-11650, 6700, -10350, 8450), (22050, 6700, 23250, 8450), (34800, -11250, 35870, -9500),
    (47150, 6700, 48150, 8450), (59550, -11250, 60550, -9500), (71950, 6700, 72950, 8450),
    (76656, -6752, 77650, -4402), (84650, -27499, 85750, -25950), (88500, -27501, 92900, -25950),
    (91150, -36900, 92900, -35599),
]
B1_OPEN = CORE_OPEN + STAIR3 + SHAFTS + [
    (-31885, -47098, -30135, -44598), (8673, -32069, 10423, -29569), (32182, -32069, 33932, -29569),
]
B1_RAMPS = [(80950, -35100, 93050, -27700)]
GF_OPEN = CORE_OPEN + SHAFTS + [(6500, 4200, 8450, 5900), (91150, -2801, 92900, -1500)]

TOWER = [(-26750, -11400, 93050, 8600), (71650, -45000, 93050, -11400)]      # tower footprint rectangles
TOWER_PERIM = [(-26750, 8600), (93050, 8600), (93050, -45000), (71650, -45000), (71650, -11400),
               (-26750, -11400), (-26750, 8600)]

TOWER_X = [-26500, -16200, -10100, -4000, 2500, 8700, 15700, 21800, 27980]
TOWER_XE = [34570, 40700, 46900, 53100, 59300, 65500]
PARK_XW = [-29400, -18670, -9870, -1070, 7730, 16530, 25330, 34130]
PARK_XE = [34570, 43370, 52170, 60970]
ROWS_A = [8000, -3400, -10950, -21023, -31650, -42050]
ROWS_B = [8000, -3400, -11650, -19550, -27450, -35350, -44750]


def basement(level):
    yb, yt = -47400, 12600
    common = dict(
        hbelow=3.6, habove=3.6 if level == 'B2' else 7.4,
        openings=(B2_OPEN if level == 'B2' else B1_OPEN),
        ramps=(B2_RAMPS if level == 'B2' else B1_RAMPS),
        walls=CORE_WALLS + (B2_ROOM_WALLS if level == 'B2' else []),
        cols=[c for c in COLS[level]['cols']],
        ej_beam=True, edge_beam=None, trimmers=STAIR3, ej_depth=(0.5 if level == 'B2' else 0.7),
    )
    W = dict(common, name=f'{level}-W', outline=[(-34650, yb, EJ, yt)],
             perim_walls=[(-34650, yb, -34650, yt), (-34650, yt, EJ, yt), (-34650, yb, EJ, yb)],
             zones=[
                 dict(dir='X', xr=(-34650, EJ), yr=(yb, yt), lines=ROWS_A),
                 dict(dir='Y', xr=(-34650, EJ), yr=(-15986, yt), lines=TOWER_X + [34130]),
                 dict(dir='Y', xr=(-34650, EJ), yr=(yb, -15986), lines=PARK_XW),
             ])
    E = dict(common, name=f'{level}-E', outline=[(EJ, yb, 99850, yt)],
             perim_walls=[(99850, yb, 99850, yt), (EJ, yt, 99850, yt), (EJ, yb, 99850, yb)],
             zones=[
                 dict(dir='X', xr=(EJ, 66500), yr=(yb, yt), lines=ROWS_A),
                 dict(dir='X', xr=(66500, 99850), yr=(yb, yt), lines=ROWS_B),
                 dict(dir='Y', xr=(EJ, 68600), yr=(-15986, yt), lines=TOWER_XE),
                 dict(dir='Y', xr=(68600, 99850), yr=(-11400, yt), lines=[71700, 77800, 83900, 92800]),
                 dict(dir='Y', xr=(EJ, 68600), yr=(yb, -15986), lines=PARK_XE),
                 dict(dir='Y', xr=(68600, 99850), yr=(yb, -11400), lines=[72250, 80350, 92450]),
             ])
    if level == 'B2':
        for m in (W, E):
            m.update(hs_in=0.25, hs_out=0.25, sdl=2.0, ll=5.0, ll_corr=None, edge_load=0.0, point_loads=[])
    else:
        pcs = [(x, y, 75.0, 25.0) for (x, y) in COLS['B1']['pc']]
        for m in (W, E):
            m.update(hs_in=0.25, hs_out=0.30, sdl=5.5, ll=5.0, ll_corr=None, edge_load=11.0, point_loads=pcs)
    return [W, E]


def ground():
    common = dict(hbelow=7.4, habove=4.0, openings=GF_OPEN, ramps=[], walls=CORE_WALLS,
                  cols=[c for c in COLS['GF']['cols'] if c[0] < 93100 and not (c[1] < -20000 and c[0] < 60000)],
                  ej_beam=False, edge_beam=(0.5, 0.7), perim_walls=[],
                  hs_in=0.25, hs_out=0.25, sdl=5.5, ll=2.5,
                  ll_corr=(5.0, [(-26750, -3400, 93050, -400), (80400, -45000, 83100, -3400)]),
                  edge_load=11.0, point_loads=[])
    W = dict(common, name='GF-W', outline=[(-26650, -11400, EJ, 8600)],
             zones=[
                 dict(dir='X', xr=(-26650, EJ), yr=(-11400, 8600), lines=ROWS_A[:3]),
                 dict(dir='Y', xr=(-26650, EJ), yr=(-11400, 8600), lines=TOWER_X + [34130]),
             ])
    E = dict(common, name='GF-E', outline=[(EJ, -11400, 93350, 8600), (71350, -44900, 93350, -11400)],
             zones=[
                 dict(dir='X', xr=(EJ, 71350), yr=(-11400, 8600), lines=ROWS_A[:3]),
                 dict(dir='X', xr=(71350, 93350), yr=(-44900, 8600), lines=ROWS_B),
                 dict(dir='Y', xr=(EJ, 68600), yr=(-11400, 8600), lines=TOWER_XE),
                 dict(dir='Y', xr=(68600, 93350), yr=(-11400, 8600), lines=[71700, 77800, 83900, 92800]),
                 dict(dir='Y', xr=(71350, 93350), yr=(-44900, -11400), lines=[72250, 80350, 92450]),
             ])
    return [W, E]


LEVELS = {
    'B2': dict(title='B2 SLAB (over Basement-2)  -  TOC EL -3.60', ref='S-500', models=lambda: basement('B2')),
    'B1': dict(title='B1 SLAB (over Basement-1 / Ground level)  -  TOC EL 0.00', ref='S-501', models=lambda: basement('B1')),
    'GF': dict(title='GF SLAB (over Ground / First floor)  -  TOC EL +7.40', ref='S-502', models=ground),
}
