"""Model builder + PT design loop + code checks (ACI 318-19 / SBC 304)."""
import numpy as np
from ptfe import *
import ptfe

H = 0.5            # mesh size (m)
BAL = 0.60         # target balanced fraction of slab self-weight
PA_MIN = 1.00      # MPa target minimum average precompression on slab section (code min 0.9)
PA_MAX = 3.50      # MPa practical upper bound (local)
PA_INIT_MAX = 2.20
MESH_AS = 393.0    # mm2/m  T10@200 bottom mesh each way (detailing practice)


def mm(v): return v / 1000.0


class Model:
    def __init__(self, spec):
        self.s = spec; self.name = spec['name']
        xs = [r[0] for r in spec['outline']] + [r[2] for r in spec['outline']]
        ys = [r[1] for r in spec['outline']] + [r[3] for r in spec['outline']]
        x0, x1, y0, y1 = mm(min(xs)), mm(max(xs)), mm(min(ys)), mm(max(ys))
        nx = int(round((x1 - x0) / H)); ny = int(round((y1 - y0) / H))
        pl = self.pl = Plate(x0, y0, nx, ny, H)
        for r in spec['outline']:
            pl.active |= pl.rect_mask(*[mm(v) for v in r])
        self.open_rects = [tuple(mm(v) for v in r) for r in spec['openings'] + spec['ramps']]
        for r in self.open_rects:
            pl.active &= ~pl.rect_mask(*r)
        # ---- thickness
        intower = np.zeros_like(pl.active)
        import models
        for r in models.TOWER:
            intower |= pl.rect_mask(*[mm(v) for v in r])
        pl.hs[:] = np.where(intower, spec['hs_in'], spec['hs_out'])
        pl.t[:] = pl.hs
        # ---- supports : walls
        self.wall_segs = [tuple(mm(v) for v in w) for w in spec['walls'] + spec['perim_walls']]
        self.wallnode = np.zeros((ny + 1, nx + 1), bool)
        for (xa, ya, xb, yb) in self.wall_segs:
            ja, jb = sorted((pl.jn(xa), pl.jn(xb))); ia, ib = sorted((pl.in_(ya), pl.in_(yb)))
            ja, jb, ia, ib = max(ja, 0), min(jb, nx), max(ia, 0), min(ib, ny)
            if jb < 0 or ja > nx or ib < 0 or ia > ny: continue
            self.wallnode[ia:ib + 1, ja:jb + 1] = True
        pl.fixw |= self.wallnode
        # ---- columns
        self.cols = []
        for (cx, cy, bx, by) in spec['cols']:
            x, y = mm(cx), mm(cy)
            j, i = pl.jn(x), pl.in_(y)
            if not (0 <= j <= nx and 0 <= i <= ny): continue
            if not (x0 - 0.3 <= x <= x1 + 0.3): continue
            # node must touch an active cell
            nb = pl.active[max(i - 1, 0):i + 1, max(j - 1, 0):j + 1]
            if not nb.any(): continue
            self.cols.append(dict(x=x, y=y, bx=mm(bx), by=mm(by), i=i, j=j))
        E_ = ptfe.EC
        self.colnode = -np.ones((ny + 1, nx + 1), int)
        for k, c in enumerate(self.cols):
            nodes = []
            for di in range(-2, 3):
                for dj in range(-2, 3):
                    i, j = c['i'] + di, c['j'] + dj
                    if not (0 <= i <= ny and 0 <= j <= nx): continue
                    if abs(pl.xn[j] - pl.xn[c['j']]) <= c['bx'] / 2 + 0.06 and abs(pl.yn[i] - pl.yn[c['i']]) <= c['by'] / 2 + 0.06:
                        nb = pl.active[max(i - 1, 0):i + 1, max(j - 1, 0):j + 1]
                        if nb.size and nb.any(): nodes.append((i, j))
            if (c['i'], c['j']) not in nodes: nodes.append((c['i'], c['j']))
            c['nodes'] = nodes
            for (i, j) in nodes:
                pl.fixw[i, j] = True; self.colnode[i, j] = k
            f = 0.7 * 4 * E_ * (1 / spec['hbelow'] + 1 / spec['habove'])
            if len({j for _, j in nodes}) == 1:      # no rigid extent in x -> rotational spring for bending in x
                pl.krx[c['i'], c['j']] += f * c['by'] * c['bx'] ** 3 / 12
            if len({i for i, _ in nodes}) == 1:
                pl.kry[c['i'], c['j']] += f * c['bx'] * c['by'] ** 3 / 12
        self._drops()
        self._beams()
        self._strips()
        self._loads()
        pl.assemble()

    # ------------------------------------------------------------------ geometry helpers
    def _march(self, i, j, di, dj):
        """distance (m) from node (i,j) to next support or slab edge; returns (d, kind)"""
        pl = self.pl; ny, nx = pl.active.shape
        k = 0
        while True:
            k += 1
            ii, jj = i + di * k, j + dj * k
            # cell being crossed
            ci = ii - 1 if di > 0 else (ii if di < 0 else i)
            cj = jj - 1 if dj > 0 else (jj if dj < 0 else j)
            ok = False
            if dj != 0:
                for r in (i - 1, i):
                    if 0 <= r < ny and 0 <= cj < nx and pl.active[r, cj]: ok = True
            else:
                for c in (j - 1, j):
                    if 0 <= ci < ny and 0 <= c < nx and pl.active[ci, c]: ok = True
            if not ok:
                return (k - 1) * H, 'edge'
            if k * H >= 1.5:
                if dj != 0:
                    sl = pl.fixw[max(i - 3, 0):i + 4, jj]
                else:
                    sl = pl.fixw[ii, max(j - 3, 0):j + 4]
                if sl.any():
                    return k * H, 'sup'
            if k > 400: return k * H, 'edge'

    def _drops(self):
        pl = self.pl; self.drops = []
        for c in self.cols:
            d = {}
            for nm, (di, dj) in dict(E=(0, 1), W=(0, -1), N=(1, 0), S=(-1, 0)).items():
                d[nm] = self._march(c['i'], c['j'], di, dj)
            c['spans'] = d
            interior = all(not (k == 'edge' and dist < 2.0) for dist, k in d.values())
            c['interior'] = interior
            c['drop'] = None
            if not interior: continue
            def ext(dist):
                if dist >= 11.0: return 2.5
                return float(np.clip(round(dist / 3 / 0.5) * 0.5, 1.0, 2.0))
            e = {k: min(ext(v[0]), v[0] if v[1] == 'edge' else 9) for k, v in d.items()}
            r = (c['x'] - e['W'], c['y'] - e['S'], c['x'] + e['E'], c['y'] + e['N'])
            m = pl.rect_mask(*r) & pl.active
            pl.t[m] = np.maximum(pl.t[m], 0.5)
            c['drop'] = r
            self.drops.append(r)

    def _beams(self):
        pl = self.pl; s = self.s; ny, nx = pl.active.shape
        self.beam_mask = np.zeros_like(pl.active)      # all beams / bands (for drawing, quantities)
        self.rc_beam = np.zeros_like(pl.active)        # non-prestressed RC downstand edge beams
        act = pl.active
        if s['edge_beam']:
            bw, bd = s['edge_beam']
            pad = np.pad(act, 1, constant_values=False)
            edge = act & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
            # only true external perimeter (ignore small shafts): cells on outline boundary
            ext = np.zeros_like(act)
            for r in s['outline']:
                x1, y1, x2, y2 = [mm(v) for v in r]
                band = pl.rect_mask(x1, y1, x2, y2) & ~pl.rect_mask(x1 + bw, y1 + bw, x2 - bw, y2 - bw)
                ext |= band
            # remove internal joints between outline rectangles
            ext &= edge | self._near_outside(ext)
            self.beam_mask = ext & act & self._boundary_band(bw)
            self.rc_beam = self.beam_mask.copy()
            pl.t[self.beam_mask] = np.maximum(pl.t[self.beam_mask], bd)
        if s['ej_beam']:
            import models
            xe = mm(models.EJ)
            m = (pl.rect_mask(xe - 1.0, -1e9, xe + 1.0, 1e9)) & act
            self.beam_mask |= m
            self.rc_beam |= m                       # E.J. edge beam designed as RC member
            pl.t[m] = np.maximum(pl.t[m], s.get('ej_depth', 0.5))
            # trimmer beams 500x500 around ramp / stair openings
            for r in [tuple(mm(v) for v in q) for q in s['ramps'] + s.get('trimmers', [])]:
                m = pl.rect_mask(r[0] - 0.5, r[1] - 0.5, r[2] + 0.5, r[3] + 0.5) & act
                self.beam_mask |= m
                pl.t[m] = np.maximum(pl.t[m], 0.5)

    def _boundary_band(self, bw):
        """cells within bw of a non-active (outside-outline) region, excluding openings"""
        pl = self.pl
        inside = np.zeros_like(pl.active)
        for r in self.s['outline']:
            inside |= pl.rect_mask(*[mm(v) for v in r])
        n = int(round(bw / H))
        pad = np.pad(inside, n, constant_values=False)
        out = np.zeros_like(inside)
        ny, nx = inside.shape
        for di in range(-n, n + 1):
            for dj in range(-n, n + 1):
                out |= ~pad[n + di:n + di + ny, n + dj:n + dj + nx]
        return out & inside

    def _near_outside(self, m): return np.ones_like(m)

    # ------------------------------------------------------------------ strips
    def _strips(self):
        pl = self.pl; ny, nx = pl.active.shape
        self.strips = []
        self.sid = {'X': -np.ones((ny, nx), int), 'Y': -np.ones((ny, nx), int)}
        self.st = {'X': np.zeros((ny, nx + 1), bool), 'Y': np.zeros((ny + 1, nx), bool)}
        for z in self.s['zones']:
            xr = [mm(v) for v in z['xr']]; yr = [mm(v) for v in z['yr']]
            lines = sorted(mm(v) for v in z['lines'])
            lo_lim, hi_lim = (yr if z['dir'] == 'X' else xr)
            lines = [l for l in lines if lo_lim - 0.6 <= l <= hi_lim + 0.6]
            bnd = [lo_lim] + [(a + b) / 2 for a, b in zip(lines[:-1], lines[1:])] + [hi_lim]
            for k, ln in enumerate(lines):
                lo, hi = bnd[k], bnd[k + 1]
                if z['dir'] == 'X':
                    rect = (xr[0], lo, xr[1], hi); a0, a1 = xr
                else:
                    rect = (lo, yr[0], hi, yr[1]); a0, a1 = yr
                m = pl.rect_mask(*rect) & pl.active
                if not m.any(): continue
                idx = len(self.strips)
                self.sid[z['dir']][m] = idx
                # stations from columns inside the band
                stn = []
                for c in self.cols:
                    perp, along = (c['y'], c['x']) if z['dir'] == 'X' else (c['x'], c['y'])
                    if lo - 0.01 <= perp < hi + 0.01 and a0 - 0.6 <= along <= a1 + 0.6:
                        stn.append(c['j'] if z['dir'] == 'X' else c['i'])
                stn = sorted(set(stn)); cl = []
                for v in stn:
                    if cl and v - cl[-1][-1] <= 2: cl[-1].append(v)
                    else: cl.append([v])
                stn = [int(round(np.mean(c))) for c in cl]
                if z['dir'] == 'X':
                    rows = np.nonzero(m.any(axis=1))[0]
                    for j in stn:
                        self.st['X'][rows, j] = True
                else:
                    colsj = np.nonzero(m.any(axis=0))[0]
                    for i in stn:
                        self.st['Y'][i, colsj] = True
                hw = {}
                for c in self.cols:
                    perp, along = (c['y'], c['x']) if z['dir'] == 'X' else (c['x'], c['y'])
                    if lo - 0.01 <= perp < hi + 0.01 and a0 - 0.6 <= along <= a1 + 0.6:
                        v = c['j'] if z['dir'] == 'X' else c['i']
                        s_ = min(stn, key=lambda q: abs(q - v))
                        hw[s_] = max(hw.get(s_, 0), (c['bx'] if z['dir'] == 'X' else c['by']) / 2)
                a0n = (pl.jn(a0) if z['dir'] == 'X' else pl.in_(a0)); a1n = (pl.jn(a1) if z['dir'] == 'X' else pl.in_(a1))
                S = [a0n] + [v for v in stn if a0n < v < a1n] + [a1n]
                self.strips.append(dict(id=idx, dir=z['dir'], line=ln, lo=lo, hi=hi, a0=a0, a1=a1, rect=rect,
                                        stations=stn, hw=hw, mask=m, S=S, pspan=np.zeros(len(S) - 1)))
        # wall crossings = high points for tendons crossing them
        for (xa, ya, xb, yb) in self.wall_segs:
            if abs(xa - xb) < 1e-6 and abs(yb - ya) >= 2.0:       # wall along y -> station for X tendons
                j = pl.jn(xa); ia, ib = sorted((pl.in_(ya), pl.in_(yb)))
                if 0 < j < nx and ib > 0 and ia < ny: self.st['X'][max(ia, 0):min(ib, ny), j] = True
            if abs(ya - yb) < 1e-6 and abs(xb - xa) >= 2.0:
                i = pl.in_(ya); ja, jb = sorted((pl.jn(xa), pl.jn(xb)))
                if 0 < i < ny and jb > 0 and ja < nx: self.st['Y'][i, max(ja, 0):min(jb, nx)] = True
        un = pl.active & ((self.sid['X'] < 0) | (self.sid['Y'] < 0))
        assert not un.any(), f'{self.name}: {un.sum()} cells without strip'

    # ------------------------------------------------------------------ loads
    def _loads(self):
        pl = self.pl; s = self.s; ny, nx = pl.active.shape
        act = pl.active
        self.q = {'SW': np.where(act, GAMMA_C * pl.t, 0.0), 'DL': np.where(act, s['sdl'], 0.0),
                  'LL': np.where(act, s['ll'], 0.0)}
        if s['ll_corr']:
            v, rects = s['ll_corr']
            for r in rects:
                m = pl.rect_mask(*[mm(x) for x in r]) & act
                self.q['LL'][m] = v
        self.Fn = {'DL': np.zeros((ny + 1, nx + 1)), 'LL': np.zeros((ny + 1, nx + 1))}
        self.edge_pts = []
        nodeact = np.zeros((ny + 1, nx + 1), bool)
        nodeact[:-1, :-1] |= act; nodeact[1:, :-1] |= act; nodeact[:-1, 1:] |= act; nodeact[1:, 1:] |= act
        if s['edge_load']:
            import models
            P = [(mm(x), mm(y)) for x, y in models.TOWER_PERIM]
            for (xa, ya), (xb, yb) in zip(P[:-1], P[1:]):
                L = np.hypot(xb - xa, yb - ya); n = int(round(L / H))
                for k in range(n):
                    x = xa + (xb - xa) * (k + 0.5) / n; y = ya + (yb - ya) * (k + 0.5) / n
                    j, i = pl.jn(x), pl.in_(y)
                    if 0 <= j <= nx and 0 <= i <= ny and nodeact[i, j] and pl.x0 - 0.01 <= x <= pl.xn[-1] + 0.01:
                        self.Fn['DL'][i, j] += s['edge_load'] * L / n
                        self.edge_pts.append((x, y))
        self.pt_loads = []
        for (x, y, d, l) in s['point_loads']:
            x, y = mm(x), mm(y); j, i = pl.jn(x), pl.in_(y)
            if 0 <= j <= nx and 0 <= i <= ny and nodeact[i, j] and pl.x0 <= x <= pl.xn[-1]:
                self.Fn['DL'][i, j] += d; self.Fn['LL'][i, j] += l; self.pt_loads.append((x, y, d, l))

    # ------------------------------------------------------------------ design
    def strip_spans(self, sp):
        S = sp['S']
        return [((b - a) * H, k == 0 or k == len(S) - 2) for k, (a, b) in enumerate(zip(S[:-1], S[1:]))]

    def init_p(self):
        for sp in self.strips:
            hs = float(np.median(self.pl.hs[sp['mask']]))
            sp['hs'] = hs
            pmin = PA_MIN * 1e3 * hs; pmax = PA_MAX * 1e3 * hs
            wt = BAL * GAMMA_C * hs
            for k, (L, end) in enumerate(self.strip_spans(sp)):
                req = pmin
                if 4.0 <= L <= 12.5:
                    a = (hs / 2 - CGS) * (1.5 if end else 2.0)
                    req = max(req, wt * L ** 2 / (8 * a))
                sp['pspan'][k] = min(req, PA_INIT_MAX * 1e3 * hs)
            sp['pmin'] = pmin; sp['pmax'] = pmax

    def pfield(self, d):
        pl = self.pl
        p = np.zeros(pl.active.shape)
        for sp in self.strips:
            if sp['dir'] != d: continue
            n = pl.nx if d == 'X' else pl.ny
            line = np.zeros(n)
            S = sp['S']
            for k in range(len(S) - 1):
                line[max(S[k], 0):max(S[k + 1], 0)] = sp['pspan'][k]
            line[:max(S[0], 0)] = sp['pspan'][0]; line[max(S[-1], 0):] = sp['pspan'][-1]
            full = np.broadcast_to(line[None, :] if d == 'X' else line[:, None], p.shape)
            p[sp['mask']] = full[sp['mask']]
        return p

    def solve_pt(self):
        pl = self.pl
        self.px = self.pfield('X'); self.py = self.pfield('Y')
        qx, Fx, Mx_, self.ex = tendon_dir(pl, self.px, self.st['X'], 'X')
        qy, Fy, My_, self.ey = tendon_dir(pl, self.py, self.st['Y'], 'Y')
        self.q['PT'] = qx + qy
        self.res['PT'] = pl.solve(pl.load_vector(q=qx + qy, Fn=Fx + Fy, Mxn=Mx_, Myn=My_))

    def sections(self):
        """design-section results for every strip"""
        pl = self.pl; out = []
        for sp in self.strips:
            d = sp['dir']
            Mk = 'Mx' if d == 'X' else 'My'
            pf = self.px if d == 'X' else self.py
            ef = self.ex if d == 'X' else self.ey
            m = sp['mask']
            ax = 0 if d == 'X' else 1            # axis across the strip (rows for X)
            idxs = np.nonzero(m.any(axis=ax))[0]
            full_w = sp['hi'] - sp['lo']
            rec = dict(strip=sp['id'], dir=d, pos=[], b=[], A=[], P=[], ftop={}, fbot={}, M={}, zb=[], I=[], tmax=[],
                       Mprim=[], bneg=[], dpn=[], dpp=[], hs=[])
            cases = ('SW', 'DL', 'LL', 'PT')
            Mc = {c: [] for c in cases}
            sup = [((pl.xn[v] if d == 'X' else pl.yn[v]), sp['hw'].get(v, 0.0)) for v in sp['stations']]
            for k in idxs:
                pos_k = pl.xc[k] if d == 'X' else pl.yc[k]
                if any(abs(pos_k - xs) < hw_ - 0.05 for xs, hw_ in sup): continue
                cm = (m[:, k] & ~self.rc_beam[:, k]) if d == 'X' else (m[k, :] & ~self.rc_beam[k, :])
                b = cm.sum() * H
                if b < max(1.0, 0.25 * full_w): continue
                tr = (pl.t[:, k] if d == 'X' else pl.t[k, :])[cm]
                hsr = (pl.hs[:, k] if d == 'X' else pl.hs[k, :])[cm]
                A, zb, I, tmax = section_props(tr, None, H)
                P = float(((pf[:, k] if d == 'X' else pf[k, :])[cm]).sum() * H)
                zref = float(hsr.min()) / 2
                for c in cases:
                    Mr = (self.res[c][Mk][:, k] if d == 'X' else self.res[c][Mk][k, :])[cm]
                    Mc[c].append(float(np.nansum(Mr) * H))
                pe = ((pf[:, k] * ef[:, k]) if d == 'X' else (pf[k, :] * ef[k, :]))[cm]
                rec['Mprim'].append(float(pe.sum() * H))
                emean = float(pe.sum() * H / P) if P > 0 else 0.0
                rec['pos'].append((pl.xc[k] if d == 'X' else pl.yc[k]))
                rec['b'].append(b); rec['A'].append(A); rec['P'].append(P); rec['zb'].append(zb); rec['I'].append(I)
                rec['tmax'].append(tmax); rec['hs'].append(float(hsr.min()))
                rec['bneg'].append(float((tr >= tmax - 1e-6).sum() * H))
                rec['dpp'].append(max(zref - emean, 0.06)); rec['dpn'].append(max(tmax - (zref - emean), 0.06))
            for k_ in ('pos', 'b', 'A', 'P', 'zb', 'I', 'tmax', 'Mprim', 'bneg', 'dpn', 'dpp', 'hs'):
                rec[k_] = np.array(rec[k_])
            for c in cases: rec['M'][c] = np.array(Mc[c])
            if len(rec['pos']) == 0:
                out.append(rec); continue
            shift = rec['P'] * (rec['zb'] - rec['hs'] / 2)
            def stress(Mext, kp):
                Mt = Mext + kp * (rec['M']['PT'] + shift)
                top = (-kp * rec['P'] / rec['A'] - Mt * rec['zb'] / rec['I']) / 1e3
                bot = (-kp * rec['P'] / rec['A'] + Mt * (rec['tmax'] - rec['zb']) / rec['I']) / 1e3
                return top, bot
            M = rec['M']
            rec['ftop']['TOT'], rec['fbot']['TOT'] = stress(M['SW'] + M['DL'] + M['LL'], 1.0)
            rec['ftop']['SUS'], rec['fbot']['SUS'] = stress(M['SW'] + M['DL'] + 0.3 * M['LL'], 1.0)
            rec['ftop']['INI'], rec['fbot']['INI'] = stress(M['SW'], 1.15)
            rec['PA'] = rec['P'] / rec['A'] / 1e3
            rec['PAs'] = rec['P'] / (rec['b'] * rec['hs']) / 1e3
            Mhyp = M['PT'] - rec['Mprim']
            rec['Mu'] = np.where(np.abs(1.2 * (M['SW'] + M['DL']) + 1.6 * M['LL'] + Mhyp) >=
                                 np.abs(1.4 * (M['SW'] + M['DL']) + Mhyp),
                                 1.2 * (M['SW'] + M['DL']) + 1.6 * M['LL'] + Mhyp, 1.4 * (M['SW'] + M['DL']) + Mhyp)
            rec['Mhyp'] = Mhyp
            out.append(rec)
        return out

    def run(self, log=print):
        pl = self.pl
        self.res = {}
        for c in ('SW', 'DL', 'LL'):
            self.res[c] = pl.solve(pl.load_vector(q=self.q[c], Fn=self.Fn.get(c)))
        self.init_p()
        for it in range(20):
            self.solve_pt()
            secs = self.sections()
            nfail = 0
            for sp, rec in zip(self.strips, secs):
                if len(rec['pos']) == 0: continue
                ftv = np.maximum(rec['ftop']['TOT'], rec['fbot']['TOT'])
                sp['ftmax'] = float(ftv.max())
                S = sp['S']
                for k in range(len(S) - 1):
                    c0 = (pl.xn if sp['dir'] == 'X' else pl.yn)[min(max(S[k], 0), len(pl.xn if sp['dir'] == 'X' else pl.yn) - 1)]
                    c1 = (pl.xn if sp['dir'] == 'X' else pl.yn)[min(max(S[k + 1], 0), len(pl.xn if sp['dir'] == 'X' else pl.yn) - 1)]
                    sel = (rec['pos'] > c0 - 1.0) & (rec['pos'] < c1 + 1.0)
                    if not sel.any(): continue
                    ft = float(ftv[sel].max())
                    if (c1 - c0) < 4.0 and len(S) > 2: continue
                    if ft > FT_LIM and sp['pspan'][k] < sp['pmax'] - 1e-6:
                        sp['pspan'][k] = min(sp['pspan'][k] * (1.05 + 0.10 * min((ft - FT_LIM) / FT_LIM, 1.0)), sp['pmax']); nfail += 1
            log(f'  {self.name} iter {it}: strips raised {nfail}')
            if nfail == 0: break
        self.solve_pt()
        self.secs = self.sections()
        self.post()

    # ------------------------------------------------------------------ post-processing
    def post(self):
        pl = self.pl; R = self.res; s = self.s
        act = pl.active
        self.area = float(act.sum() * H * H)
        self.vol = float((pl.t * act).sum() * H * H)
        # ---- strength / rebar per section
        top_kg = bot_kg = 0.0
        for sp, rec in zip(self.strips, self.secs):
            n = len(rec['pos'])
            rec['As_top'] = np.zeros(n); rec['As_bot'] = np.zeros(n)
            if n == 0: continue
            stn_pos = [(pl.xn[v] if sp['dir'] == 'X' else pl.yn[v]) for v in sp['stations']]
            for k in range(n):
                Aps = rec['P'][k] / PE * APS
                Mu = rec['Mu'][k]
                if Mu < 0:
                    As, _ = flexure_as(-Mu, max(rec['bneg'][k], 0.5), rec['tmax'][k] - 0.04, rec['dpn'][k], Aps)
                    if rec['tmax'][k] > rec['hs'][k] + 1e-6:      # alternative: slab-only section, take the lesser demand
                        As2, _ = flexure_as(-Mu, rec['b'][k], rec['hs'][k] - 0.04,
                                            max(rec['dpn'][k] - (rec['tmax'][k] - rec['hs'][k]), 0.06), Aps)
                        As = min(As, As2)
                    rec['As_top'][k] = As
                else:
                    As, _ = flexure_as(Mu, rec['b'][k], rec['hs'][k] - 0.04, rec['dpp'][k], Aps)
                    rec['As_bot'][k] = As
                # ACI 8.6.2.3 minimum bonded top reinforcement at supports
                if any(abs(rec['pos'][k] - xs) <= 1.5 for xs in stn_pos):
                    rec['As_top'][k] = max(rec['As_top'][k], 0.00075 * rec['b'][k] * rec['hs'][k] * 1e6)
                # positive moment regions with ft > 0.17 sqrt(fc)
                fb = rec['fbot']['TOT'][k]; ftp = rec['ftop']['TOT'][k]
                if fb > 0.17 * FC ** 0.5 and ftp < fb:
                    hten = rec['tmax'][k] * fb / (fb - ftp) if fb - ftp > 0 else 0
                    Nc = 0.5 * fb * 1e3 * hten * rec['b'][k]            # kN
                    rec['As_bot'][k] = max(rec['As_bot'][k], Nc * 1e3 / (0.5 * FY))
            top_kg += float(np.sum(rec['As_top']) * H * 7850e-6 * 1.25)
            extra = np.maximum(rec['As_bot'] - MESH_AS * rec['b'], 0)
            bot_kg += float(np.sum(extra) * H * 7850e-6 * 1.25)
        drop_area = float(((pl.t >= 0.5 - 1e-9) & act & ~self.beam_mask).sum() * H * H)
        pad = np.pad(act, 1, constant_values=False)
        per = ((act & ~pad[:-2, 1:-1]).sum() + (act & ~pad[2:, 1:-1]).sum() + (act & ~pad[1:-1, :-2]).sum() + (act & ~pad[1:-1, 2:]).sum()) * H
        ntend = (np.sum(self.px * act) + np.sum(self.py * act)) * H * H / PE     # strand-metres
        self.strand_m = float(ntend)
        self.pt_kg = float(ntend * STRAND_KG_M * 1.08)      # +8 % tendon rounding, stressing tails, wastage
        n_anch = 0
        for sp in self.strips:
            n_anch += 2 * float(sp['pspan'].max()) * (sp['hi'] - sp['lo']) / PE / 5.0
        self.rebar = dict(mesh=self.area * 2 * MESH_AS * 7850e-6 * 1.08, top=top_kg, bottom_extra=bot_kg,
                          drops=drop_area * 2 * 565 * 7850e-6 * 1.1, edges=per * 11.6,
                          anchor=n_anch * 6.0, chairs=self.area * 1.8, beams=0.0)
        self.rebar_kg = float(sum(v for k_, v in self.rebar.items() if k_ != 'beams'))     # excl. RC beams (as specialist)
        # ---- RC edge beams (non-prestressed): factored moments from FE, flexural steel
        from scipy import ndimage
        self.beams = []
        beam_kg = 0.0
        Mu_cell = {}
        for nm, pf, ef in (('Mx', self.px, self.ex), ('My', self.py, self.ey)):
            hyp = R['PT'][nm] - pf * ef
            Mu_cell[nm] = 1.2 * (R['SW'][nm] + R['DL'][nm]) + 1.6 * R['LL'][nm] + hyp
        for ax, nm in ((1, 'Mx'), (0, 'My')):         # ax=1: beam along x
            rb = self.rc_beam
            run = np.zeros_like(rb)
            arr = rb if ax == 1 else rb.T
            out = np.zeros_like(arr)
            for i in range(arr.shape[0]):
                dd = np.diff(np.concatenate(([0], arr[i].astype(int), [0])))
                for a_, b_ in zip(np.nonzero(dd == 1)[0], np.nonzero(dd == -1)[0]):
                    if b_ - a_ >= 6: out[i, a_:b_] = True
            run = out if ax == 1 else out.T
            lab, n = ndimage.label(run)
            for k in range(1, n + 1):
                cm = lab == k
                ii, jj = np.nonzero(cm)
                if ax == 1:
                    width = (ii.max() - ii.min() + 1) * H; L = (jj.max() - jj.min() + 1) * H
                    Mline = np.nansum(np.where(cm, Mu_cell[nm], 0.0), axis=0)[jj.min():jj.max() + 1] * H
                    pos = (pl.xc[jj.min()], pl.yc[ii].mean(), pl.xc[jj.max()], pl.yc[ii].mean())
                else:
                    width = (jj.max() - jj.min() + 1) * H; L = (ii.max() - ii.min() + 1) * H
                    Mline = np.nansum(np.where(cm, Mu_cell[nm], 0.0), axis=1)[ii.min():ii.max() + 1] * H
                    pos = (pl.xc[jj].mean(), pl.yc[ii.min()], pl.xc[jj].mean(), pl.yc[ii.max()])
                depth = float(pl.t[cm].max()); dd_ = depth - 0.06
                Mp = float(max(Mline.max(), 0)); Mn = float(max(-Mline.min(), 0))
                asmin = max(0.25 * FC ** 0.5 / FY, 1.4 / FY) * width * dd_ * 1e6
                Asb = max(flexure_as(Mp, width, dd_, dd_, 0)[0], asmin)
                Ast = max(flexure_as(Mn, width, dd_, dd_, 0)[0], asmin)
                kg = (Asb + Ast) * 0.75 * L * 7850e-6 * 1.15 + L * (8.6 if width <= 0.5 else 15.0)
                beam_kg += kg
                self.beams.append(dict(dir='X' if ax == 1 else 'Y', pos=pos, b=width, h=depth, L=L, Mp=Mp, Mn=Mn,
                                       Asb=Asb, Ast=Ast, kg=kg))
        self.rebar['beams'] = float(beam_kg); self.beam_kg = float(beam_kg)
        # ---- reactions & punching
        qu = 1.2 * (GAMMA_C * s['hs_in'] + s['sdl']) + 1.6 * s['ll']
        for c in self.cols:
            i, j = c['i'], c['j']
            r = {}; mx = {}; my = {}
            for k in ('SW', 'DL', 'LL', 'PT'):
                rr = [(float(R[k]['R'][a, b]), pl.xn[b] - pl.xn[j], pl.yn[a] - pl.yn[i]) for (a, b) in c['nodes']]
                r[k] = sum(v for v, _, _ in rr)
                mx[k] = float(R[k]['Rmx'][i, j]) + sum(v * dx for v, dx, _ in rr)
                my[k] = float(R[k]['Rmy'][i, j]) + sum(v * dy for v, _, dy in rr)
            c['Rs'] = r['SW'] + r['DL'] + r['LL'] + r['PT']
            c['Ru'] = max(1.2 * (r['SW'] + r['DL']) + 1.6 * r['LL'] + r['PT'], 1.4 * (r['SW'] + r['DL']) + r['PT'])
            c['Mxs'] = mx['SW'] + mx['DL'] + mx['LL'] + mx['PT']; c['Mys'] = my['SW'] + my['DL'] + my['LL'] + my['PT']
            c['Mxu'] = 1.2 * (mx['SW'] + mx['DL']) + 1.6 * mx['LL'] + mx['PT']
            c['Myu'] = 1.2 * (my['SW'] + my['DL']) + 1.6 * my['LL'] + my['PT']
            c['punch'] = None
            if c['drop'] is not None:
                d1 = 0.5 - 0.045
                v1, vc1, _ = punching(c['Ru'], c['Mxu'], c['Myu'], c['bx'], c['by'], d1)
                dr = c['drop']; hs = float(pl.hs[min(i, pl.ny - 1), min(j, pl.nx - 1)])
                d2 = hs - 0.045
                dx, dy = dr[2] - dr[0], dr[3] - dr[1]
                V2 = max(c['Ru'] - qu * (dx + d2) * (dy + d2), 0)
                v2, vc2, _ = punching(V2, 0, 0, dx, dy, d2)
                ratio = max(v1 / vc1, v2 / vc2)
                vmax = 0.75 * 0.66 * FC ** 0.5
                status = 'OK' if ratio <= 1.0 else ('REINFORCE' if max(v1, v2) <= vmax else 'EXCEED')
                avs = 0.0
                if status == 'REINFORCE' and v1 > vc1:
                    # headed shear studs (ACI 22.6.6): vc limited to 0.25 sqrt(fc) lambda_s
                    lam_s = min(1.0, (2 / (1 + 0.004 * d1 * 1e3)) ** 0.5)
                    vcs = min(vc1 / 0.75, 0.25 * FC ** 0.5 * lam_s)
                    vs = max(v1 / 0.75 - vcs, 0.17 * FC ** 0.5)
                    b0 = 2 * (c['bx'] + c['by'] + 2 * d1)
                    avs = vs * b0 * 1e3 / FY            # mm2 per mm of stud spacing (per peripheral line)
                c['punch'] = dict(v1=v1, vc1=vc1, v2=v2, vc2=vc2, ratio=ratio, status=status, avs=avs)
        # ---- deflection
        self.w_lt = 3 * (R['SW']['w'] + R['DL']['w'] + R['PT']['w']) + 1.5 * R['LL']['w']
        self.w_ll = R['LL']['w']
        self.w_max = float(np.nanmax(self.w_lt)); self.w_min = float(np.nanmin(self.w_lt))
        # ---- global statics check
        tot = {k: float(R[k]['R'].sum()) for k in R}
        app = {k: float((self.q[k] * act).sum() * H * H + (self.Fn[k].sum() if k in self.Fn else 0)) for k in ('SW', 'DL', 'LL')}
        self.statics = dict(reaction=tot, applied=app)

    def summary(self):
        ft = max((max(r['ftop']['TOT'].max(), r['fbot']['TOT'].max()) for r in self.secs if len(r['pos'])), default=0)
        fc = min((min(r['ftop']['TOT'].min(), r['fbot']['TOT'].min()) for r in self.secs if len(r['pos'])), default=0)
        fti = max((max(r['ftop']['INI'].max(), r['fbot']['INI'].max()) for r in self.secs if len(r['pos'])), default=0)
        pr = max((c['punch']['ratio'] for c in self.cols if c['punch']), default=0)
        return dict(name=self.name, area=self.area, vol=self.vol, pt_kg=self.pt_kg, rebar_kg=self.rebar_kg,
                    ft=ft, fc=fc, fti=fti, wmax=self.w_max * 1e3, punch=pr,
                    pt_rate=self.pt_kg / self.area, rb_rate=self.rebar_kg / self.area)
