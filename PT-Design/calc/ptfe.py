"""
AOC in-house post-tension flat-slab analysis engine.

Kirchhoff thin-plate finite elements (ACM 12-dof rectangle) on a uniform square grid,
equivalent-load (load balancing) tendon model, full-width design-strip integration and
ACI 318-19 serviceability / strength / punching checks.

Units: kN, m (stresses reported in MPa).  w and loads positive DOWNWARD.
Moments positive SAGGING (tension at bottom fibre).
"""
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

GAMMA_C = 25.0          # kN/m3 reinforced / prestressed concrete
FC = 40.0               # MPa  (28 day)
FCI = 25.0              # MPa  (at stressing)
EC = 31787e3            # kN/m2
NU = 0.2
FY = 420.0
FPU = 1860.0
APS = 99.0              # mm2  12.7 mm (0.5") 7-wire strand
PE = 110.0              # kN   effective force / strand after all losses (fse = 1111 MPa)
STRAND_KG_M = 0.775
CGS = 0.050             # m  CGS cover top / bottom (as specialist report)
COVER = 0.025
FT_LIM = 0.5 * FC ** 0.5        # 3.16 MPa two-way class U
FC_TOT = 0.60 * FC
FC_SUS = 0.45 * FC
FTI_LIM = 0.25 * FCI ** 0.5
FCI_LIM = 0.60 * FCI


# --------------------------------------------------------------------------- element
def _acm(h, nu):
    def P(x, y):   return [1, x, y, x*x, x*y, y*y, x**3, x*x*y, x*y*y, y**3, x**3*y, x*y**3]
    def Px(x, y):  return [0, 1, 0, 2*x, y, 0, 3*x*x, 2*x*y, y*y, 0, 3*x*x*y, y**3]
    def Py(x, y):  return [0, 0, 1, 0, x, 2*y, 0, x*x, 2*x*y, 3*y*y, x**3, 3*x*y*y]
    def Pxx(x, y): return [0, 0, 0, 2, 0, 0, 6*x, 2*y, 0, 0, 6*x*y, 0]
    def Pyy(x, y): return [0, 0, 0, 0, 0, 2, 0, 0, 2*x, 6*y, 0, 6*x*y]
    def Pxy(x, y): return [0, 0, 0, 0, 1, 0, 0, 2*x, 2*y, 0, 3*x*x, 3*y*y]
    nodes = [(0, 0), (h, 0), (h, h), (0, h)]
    C = np.array([r for (x, y) in nodes for r in (P(x, y), Px(x, y), Py(x, y))], float)
    Ci = np.linalg.inv(C)
    D = np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])
    g = np.array([-np.sqrt(0.6), 0, np.sqrt(0.6)]) * h / 2 + h / 2
    wg = np.array([5, 8, 5]) / 9 * h / 2
    K = np.zeros((12, 12)); f = np.zeros(12)
    for a, x in enumerate(g):
        for b, y in enumerate(g):
            B = np.array([[-v for v in Pxx(x, y)], [-v for v in Pyy(x, y)], [-2*v for v in Pxy(x, y)]]) @ Ci
            K += wg[a] * wg[b] * B.T @ D @ B
            f += wg[a] * wg[b] * np.array(P(x, y)) @ Ci
    Bc = np.array([[-v for v in Pxx(h/2, h/2)], [-v for v in Pyy(h/2, h/2)], [-2*v for v in Pxy(h/2, h/2)]]) @ Ci
    return K, f, D @ Bc


class Plate:
    """Uniform-grid plate.  cell (i, j): i along +y, j along +x."""

    def __init__(self, x0, y0, nx, ny, h):
        self.x0, self.y0, self.nx, self.ny, self.h = x0, y0, nx, ny, h
        self.xc = x0 + (np.arange(nx) + 0.5) * h
        self.yc = y0 + (np.arange(ny) + 0.5) * h
        self.xn = x0 + np.arange(nx + 1) * h
        self.yn = y0 + np.arange(ny + 1) * h
        self.active = np.zeros((ny, nx), bool)
        self.t = np.zeros((ny, nx))          # structural thickness incl. drops / beams
        self.hs = np.zeros((ny, nx))         # basic slab thickness (no drops)
        self.fixw = np.zeros((ny + 1, nx + 1), bool)
        self.krx = np.zeros((ny + 1, nx + 1))    # rotational spring on wx (bending in x)
        self.kry = np.zeros((ny + 1, nx + 1))

    # -- helpers
    def jn(self, x): return int(round((x - self.x0) / self.h))
    def in_(self, y): return int(round((y - self.y0) / self.h))

    def rect_mask(self, x1, y1, x2, y2):
        X, Y = np.meshgrid(self.xc, self.yc)
        return (X >= x1 - 1e-9) & (X < x2 - 1e-9) & (Y >= y1 - 1e-9) & (Y < y2 - 1e-9)

    def assemble(self):
        nx, ny, h = self.nx, self.ny, self.h
        self.Khat, self.fhat, self.DB = _acm(h, NU)
        ii, jj = np.nonzero(self.active)
        self.ci, self.cj = ii, jj
        n1 = nx + 1
        nd = np.stack([ii * n1 + jj, ii * n1 + jj + 1, (ii + 1) * n1 + jj + 1, (ii + 1) * n1 + jj], 1)
        self.act_nodes = np.zeros((ny + 1) * n1, bool)
        self.act_nodes[nd.ravel()] = True
        self.nmap = -np.ones((ny + 1) * n1, int)
        self.nmap[self.act_nodes] = np.arange(self.act_nodes.sum())
        nn = self.act_nodes.sum()
        cn = self.nmap[nd]
        self.edof = (cn[:, :, None] * 3 + np.arange(3)[None, None, :]).reshape(len(ii), 12)
        ce = EC * self.t[ii, jj] ** 3 / (12 * (1 - NU ** 2))
        self.ce = ce
        rows = np.repeat(self.edof, 12, axis=1).ravel()
        cols = np.tile(self.edof, (1, 12)).ravel()
        vals = (ce[:, None] * self.Khat.ravel()[None, :]).ravel()
        K = sp.coo_matrix((vals, (rows, cols)), shape=(3 * nn, 3 * nn)).tocsr()
        # rotational springs
        diag = np.zeros(3 * nn)
        an = np.nonzero(self.act_nodes)[0]
        diag[self.nmap[an] * 3 + 1] = self.krx.ravel()[an]
        diag[self.nmap[an] * 3 + 2] = self.kry.ravel()[an]
        self.K = (K + sp.diags(diag)).tocsr()
        fixed = np.zeros(3 * nn, bool)
        fx = np.nonzero(self.fixw.ravel() & self.act_nodes)[0]
        fixed[self.nmap[fx] * 3] = True
        self.fixed = fixed
        self.free = np.nonzero(~fixed)[0]
        self.lu = spla.splu(self.K[self.free][:, self.free].tocsc())
        self.nn = nn

    def load_vector(self, q=None, Fn=None, Mxn=None, Myn=None):
        """q: cell pressure (ny,nx) kN/m2 ; Fn: nodal force ; Mxn/Myn: generalised nodal force on wx / wy."""
        F = np.zeros(3 * self.nn)
        if q is not None:
            qe = q[self.ci, self.cj]
            np.add.at(F, self.edof.ravel(), (qe[:, None] * self.fhat[None, :]).ravel())
        an = np.nonzero(self.act_nodes)[0]
        for k, arr in enumerate((Fn, Mxn, Myn)):
            if arr is not None:
                F[self.nmap[an] * 3 + k] += arr.ravel()[an]
        return F

    def solve(self, F):
        u = np.zeros(3 * self.nn)
        u[self.free] = self.lu.solve(F[self.free])
        R = self.K @ u - F
        res = {}
        ue = u[self.edof]                                   # (ne,12)
        M = (ue @ self.DB.T) * self.ce[:, None]             # Mx, My, Mxy  kNm/m
        for k, nm in enumerate(('Mx', 'My', 'Mxy')):
            a = np.full((self.ny, self.nx), np.nan); a[self.ci, self.cj] = M[:, k]; res[nm] = a
        n1 = self.nx + 1
        an = np.nonzero(self.act_nodes)[0]
        for k, nm in enumerate(('w', 'wx', 'wy')):
            a = np.full((self.ny + 1) * n1, np.nan); a[an] = u[self.nmap[an] * 3 + k]
            res[nm] = a.reshape(self.ny + 1, n1)
        r = np.zeros((self.ny + 1) * n1); r[an] = -R[self.nmap[an] * 3]      # support reaction (+ = upward on slab)
        r[~(self.fixw.ravel())] = 0
        res['R'] = r.reshape(self.ny + 1, n1)
        res['Rmx'] = self.krx * np.nan_to_num(res['wx'])     # spring moments
        res['Rmy'] = self.kry * np.nan_to_num(res['wy'])
        return res


# --------------------------------------------------------------------------- tendons
def tendon_dir(pl, p, stations, direction):
    """Equivalent loads of smeared tendons running in `direction` ('X' or 'Y').
    p        : (ny,nx) force density kN per metre width (0 where no tendons)
    stations : (ny,nx+1) for X / (ny+1,nx) for Y, bool - high-point (support line) location per tendon row
    returns q (cell load), Fn, Mn (nodal, on wx or wy), e (cell tendon height above slab mid-plane, m)
    """
    if direction == 'Y':
        act, pp, st, hs = pl.active.T, p.T, stations.T, pl.hs.T
    else:
        act, pp, st, hs = pl.active, p, stations, pl.hs
    nr, nc = act.shape
    h = pl.h
    q = np.zeros((nr, nc)); e = np.zeros((nr, nc))
    Fn = np.zeros((nr + 1, nc + 1)); Mn = np.zeros((nr + 1, nc + 1))
    for i in range(nr):
        on = act[i] & (pp[i] > 0)
        if not on.any():
            continue
        d = np.diff(np.concatenate(([0], on.astype(int), [0])))
        for j0, j1 in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
            inner = [j for j in range(j0 + 1, j1) if st[i, j]]
            S = [j0] + inner + [j1]
            for k in range(len(S) - 1):
                ja, jb = S[k], S[k + 1]
                L = (jb - ja) * h
                jm = (ja + jb) // 2 if jb - ja > 1 else ja
                pm = float(np.mean(pp[i, ja:jb]))
                hsl = float(np.min(hs[i, ja:jb]))
                etop = hsl / 2 - CGS; ebot = hsl / 2 - CGS
                enda = (k == 0); endb = (k == len(S) - 2)
                e1 = 0.0 if enda else etop
                e2 = 0.0 if endb else etop
                if (enda or endb):
                    a = 0.0 if L < 3.0 else (e1 + e2) / 2 + ebot
                    if enda and endb and L < 4.0:
                        a = 0.0
                else:
                    a = 0.0 if L < 2.5 else (e1 + e2) / 2 + ebot
                ph = pm * h
                q[i, ja:jb] -= 8 * pm * a / L ** 2
                f1 = ph * (4 * a / L - (e2 - e1) / L); f2 = ph * (4 * a / L + (e2 - e1) / L)
                Fn[i, ja] += f1 / 2; Fn[i + 1, ja] += f1 / 2
                Fn[i, jb] += f2 / 2; Fn[i + 1, jb] += f2 / 2
                Mn[i, ja] += ph * e1 / 2; Mn[i + 1, ja] += ph * e1 / 2
                Mn[i, jb] -= ph * e2 / 2; Mn[i + 1, jb] -= ph * e2 / 2
                xi = (np.arange(ja, jb) + 0.5 - ja) / (jb - ja)
                e[i, ja:jb] = e1 + (e2 - e1) * xi - 4 * a * xi * (1 - xi)
    if direction == 'Y':
        return q.T, Fn.T, Mn.T, e.T
    return q, Fn, Mn, e


# --------------------------------------------------------------------------- section design
def section_props(t_row, hs, h):
    """t_row: thicknesses of the cells across a design section (top flush). returns A, zbar(from top), I, tmax"""
    A = np.sum(t_row) * h
    zb = np.sum(t_row * h * t_row / 2) / A
    I = np.sum(h * t_row ** 3 / 12 + h * t_row * (t_row / 2 - zb) ** 2)
    return A, zb, I, float(np.max(t_row))


def flexure_as(Mu, b, d, dp, Aps_mm2):
    """Required passive steel (mm2) for factored moment Mu (kNm, >0) on width b (m); bonded tendons Aps at dp."""
    if Mu <= 0:
        return 0.0, 0.0
    beta1 = max(0.65, 0.85 - 0.05 * (FC - 28) / 7)
    rho_p = Aps_mm2 / (b * 1e3 * dp * 1e3) if Aps_mm2 > 0 else 0
    fps = FPU * (1 - 0.28 / beta1 * rho_p * FPU / FC) if Aps_mm2 > 0 else 0
    def phiMn(As):
        T = Aps_mm2 * fps + As * FY                 # N
        a = T / (0.85 * FC * b * 1e3)               # mm
        return 0.9 * (Aps_mm2 * fps * (dp * 1e3 - a / 2) + As * FY * (d * 1e3 - a / 2)) / 1e6
    cap0 = phiMn(0.0)
    if cap0 >= Mu:
        return 0.0, cap0
    # upper bound: tension-controlled limit  c <= 0.375 d
    Tmax = 0.85 * FC * b * 1e3 * beta1 * 0.375 * d * 1e3
    hi = max((Tmax - Aps_mm2 * fps) / FY, 0.0)
    if phiMn(hi) < Mu:
        return hi, cap0            # section at its tension-controlled limit (flagged by caller)
    lo = 0.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if phiMn(mid) >= Mu: hi = mid
        else: lo = mid
    return hi, cap0


def punching(Vu, Mux, Muy, cx, cy, d, alpha_s=40):
    """ACI 318-19 22.6 two-way shear, interior rectangular critical section at d/2. Vu kN, M kNm, dims m.
    returns vu (MPa), phi*vc (MPa), b0"""
    b1 = cx + d; b2 = cy + d
    b0 = 2 * (b1 + b2)
    beta = max(cx, cy) / min(cx, cy)
    vc = min(0.33, 0.17 * (1 + 2 / beta), 0.083 * (2 + alpha_s * d / b0)) * FC ** 0.5
    lam_s = min(1.0, (2 / (1 + 0.004 * d * 1e3)) ** 0.5)
    vc *= lam_s
    # unbalanced moment transfer, both axes
    def jc(ba, bb):   # ba parallel to moment span direction
        return d * ba ** 3 / 6 + ba * d ** 3 / 6 + d * bb * ba ** 2 / 2
    gvx = 1 - 1 / (1 + (2 / 3) * (b1 / b2) ** 0.5)
    gvy = 1 - 1 / (1 + (2 / 3) * (b2 / b1) ** 0.5)
    vu = Vu / (b0 * d) + gvx * abs(Mux) * (b1 / 2) / jc(b1, b2) + gvy * abs(Muy) * (b2 / 2) / jc(b2, b1)
    return vu / 1e3, 0.75 * vc, b0
