"""Drawing sheets (A4 landscape, vector PDF) for the AOC PT design report."""
import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.colors import ListedColormap, BoundaryNorm, TwoSlopeNorm
import matplotlib.image as mpimg
import design
from ptfe import PE, FT_LIM, FC

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = mpimg.imread(os.path.join(HERE, '..', 'assets', 'aoc_logo.png'))
PROJECT = 'Tashkeel Business Park - ALASKAR (Dana Tower)'
H = design.H
NAVY = '#0f3b4c'


def sheet(title, level_title, sub=None, date='30/11/2026', ref=''):
    fig = plt.figure(figsize=(11.69, 8.27))
    fig.patches.append(Rectangle((0.012, 0.015), 0.976, 0.97, fill=False, lw=1.2, transform=fig.transFigure))
    # title block
    y0, hh = 0.015, 0.058
    fig.patches.append(Rectangle((0.012, y0), 0.976, hh, fill=False, lw=1.0, transform=fig.transFigure))
    for x in (0.135, 0.80):
        fig.lines.append(plt.Line2D([x, x], [y0, y0 + hh], color='k', lw=0.8, transform=fig.transFigure))
    lax = fig.add_axes([0.016, y0 + 0.004, 0.035, hh - 0.008]); lax.imshow(LOGO); lax.axis('off')
    fig.text(0.056, y0 + 0.036, 'AOC', fontsize=8, weight='bold', color=NAVY)
    fig.text(0.056, y0 + 0.022, 'Architectural Oasis', fontsize=4.6)
    fig.text(0.056, y0 + 0.010, 'Contracting Co.', fontsize=4.6)
    fig.text(0.4675, y0 + 0.036, PROJECT, ha='center', fontsize=10)
    fig.text(0.4675, y0 + 0.012, level_title, ha='center', fontsize=9.5, weight='bold')
    fig.text(0.805, y0 + 0.040, f'Doc: AOC/DT/PT-DES/001  Rev 00', fontsize=6)
    fig.text(0.805, y0 + 0.024, f'Date: {date}    Ref dwg: {ref}', fontsize=6)
    fig.text(0.805, y0 + 0.008, 'AOC in-house FE check - not an ADAPT output', fontsize=5.2, style='italic')
    fig.text(0.5, 0.086, title, ha='center', fontsize=17)
    if sub:
        fig.text(0.02, 0.972, sub, fontsize=7.5, va='top', family='DejaVu Sans')
    ax = fig.add_axes([0.03, 0.125, 0.94, 0.80])
    ax.set_aspect('equal'); ax.axis('off')
    return fig, ax


def extent(m):
    pl = m.pl
    return [pl.x0, pl.x0 + pl.nx * H, pl.y0, pl.y0 + pl.ny * H]


def base(ax, models, drops=True, light=True, labels=False, colour_cols='k'):
    xs = []; ys = []
    for m in models:
        pl = m.pl; ex = extent(m)
        xs += ex[:2]; ys += ex[2:]
        slab = np.where(pl.active, 1.0, np.nan)
        ax.imshow(slab, extent=ex, origin='lower', cmap=ListedColormap(['#f4f4f0']), zorder=0, interpolation='nearest')
        if drops:
            dc = np.where(pl.active & (pl.t > pl.hs + 1e-6) & ~m.beam_mask, 1.0, np.nan)
            ax.imshow(dc, extent=ex, origin='lower', cmap=ListedColormap(['#dcdcd2']), zorder=1, interpolation='nearest')
            bm = np.where(m.beam_mask, 1.0, np.nan)
            ax.imshow(bm, extent=ex, origin='lower', cmap=ListedColormap(['#b9c7b0']), zorder=1, interpolation='nearest')
            for r in m.drops:
                ax.add_patch(Rectangle((r[0], r[1]), r[2] - r[0], r[3] - r[1], fill=False, ec='#444', lw=0.35, ls=(0, (4, 2)), zorder=2))
        ax.contour(np.pad(pl.active.astype(float), 1), levels=[0.5], colors=['#1b6b2a'], linewidths=0.7,
                   extent=[ex[0] - H / 2, ex[1] + H / 2, ex[2] - H / 2, ex[3] + H / 2], zorder=3)
        for (xa, ya, xb, yb) in m.wall_segs:
            if min(xa, xb) > ex[1] + 0.3 or max(xa, xb) < ex[0] - 0.3: continue
            ax.plot([max(min(xa, ex[1]), ex[0]), max(min(xb, ex[1]), ex[0])], [ya, yb], color='#23a9c9', lw=1.6, solid_capstyle='butt', zorder=4)
        for r in m.open_rects:
            if r[0] > ex[1] or r[2] < ex[0]: continue
            x1, x2 = max(r[0], ex[0]), min(r[2], ex[1])
            ax.add_patch(Rectangle((x1, r[1]), x2 - x1, r[3] - r[1], fill=True, fc='white', ec='#a0522d', lw=0.5, zorder=4))
            ax.plot([x1, x2], [r[1], r[3]], color='#a0522d', lw=0.3, zorder=4); ax.plot([x1, x2], [r[3], r[1]], color='#a0522d', lw=0.3, zorder=4)
        for c in m.cols:
            ax.add_patch(Rectangle((c['x'] - c['bx'] / 2, c['y'] - c['by'] / 2), c['bx'], c['by'], fc=colour_cols if isinstance(colour_cols, str) else 'k',
                                   ec='#1a1a8c', lw=0.4, zorder=6))
    pad = 3.0
    ax.set_xlim(min(xs) - pad, max(xs) + pad); ax.set_ylim(min(ys) - pad, max(ys) + pad)
    # north / axes symbol
    x0, y0 = min(xs) - 1.5, min(ys) - 1.0
    ax.annotate('', xy=(x0 + 5, y0), xytext=(x0, y0), arrowprops=dict(arrowstyle='->', lw=0.8), zorder=9)
    ax.annotate('', xy=(x0, y0 + 5), xytext=(x0, y0), arrowprops=dict(arrowstyle='->', lw=0.8), zorder=9)
    ax.text(x0 + 5.4, y0 - 0.4, 'X', fontsize=6); ax.text(x0 - 0.4, y0 + 5.4, 'Y', fontsize=6)


def fig_plan(models, lv_title, ref):
    fig, ax = sheet('Structural Plan', lv_title, ref=ref,
                    sub='Flat slab thickness as noted - drop caps (dashed) total depth 500 mm - RC beams / bands shaded green - walls cyan - openings crossed')
    base(ax, models)
    for m in models:
        pl = m.pl
        for r in m.drops:
            ax.text((r[0] + r[2]) / 2, r[3] + 0.15, f'{(r[2]-r[0])*1e3:.0f}x{(r[3]-r[1])*1e3:.0f}x500', fontsize=2.6, ha='center', va='bottom', zorder=7)
        # thickness tags
        for hv in np.unique(np.round(pl.hs[pl.active], 3)):
            mk = pl.active & (np.abs(pl.hs - hv) < 1e-6) & (pl.t <= pl.hs + 1e-6)
            ii, jj = np.nonzero(mk)
            if len(ii) == 0: continue
            k = len(ii) // 3
            ax.text(pl.xc[jj[k]], pl.yc[ii[k]] + 1.2, f'{hv*1e3:.0f} mm THK\nP.T. SLAB', fontsize=4.5, ha='center', color='#1b6b2a', weight='bold', zorder=8,
                    bbox=dict(fc='white', ec='none', alpha=0.7, pad=0.3))
        for b in m.beams:
            xm, ym = (b['pos'][0] + b['pos'][2]) / 2, (b['pos'][1] + b['pos'][3]) / 2
            ax.text(xm, ym, f"{b['b']*1e3:.0f}x{b['h']*1e3:.0f}", fontsize=3.0, color='#1b6b2a', ha='center', va='center',
                    rotation=0 if b['dir'] == 'X' else 90, zorder=8, bbox=dict(fc='white', ec='none', alpha=0.6, pad=0.1))
    return fig


def fig_load(models, lv_title, ref, case):
    name = 'Dead Load (superimposed)' if case == 'DL' else 'Live Load'
    fig, ax = sheet(f'Loading Plan {name}', lv_title, ref=ref,
                    sub=('Self-weight 25 kN/m3 generated automatically. Values in kN/m2 ; line loads kN/m ; point loads kN'))
    base(ax, models, drops=False)
    for m in models:
        pl = m.pl; ex = extent(m)
        q = np.where(pl.active, m.q[case], np.nan)
        vals = np.unique(np.round(q[pl.active], 2))
        cols = ['#cfe8d8', '#f6d58a', '#f2a48b']
        for k, v in enumerate(vals):
            mk = np.where(np.abs(q - v) < 1e-6, 1.0, np.nan)
            ax.imshow(mk, extent=ex, origin='lower', cmap=ListedColormap([cols[k % 3]]), alpha=0.75, zorder=2, interpolation='nearest')
            ii, jj = np.nonzero(np.abs(q - v) < 1e-6)
            kk = len(ii) // 2
            ax.text(pl.xc[jj[kk]], pl.yc[ii[kk]], f'{"SDL" if case=="DL" else "LL"} = {v:.1f} kN/m²', fontsize=5.5, ha='center', weight='bold', zorder=8,
                    bbox=dict(fc='white', ec='#555', lw=0.3, pad=0.6))
        if case == 'DL' and m.edge_pts:
            ep = np.array(m.edge_pts)
            ax.plot(ep[:, 0], ep[:, 1], '.', ms=1.6, color='#008a8a', zorder=7)
            k = len(ep) // 4
            ax.text(ep[k, 0], ep[k, 1] + 1.0, f"Edge / facade line load {m.s['edge_load']:.0f} kN/m", fontsize=4.5, color='#006a6a', ha='center', zorder=8)
        for (x, y, d_, l_) in m.pt_loads:
            ax.plot(x, y, 'v', ms=3, color='#c0392b', zorder=8)
            ax.text(x + 0.4, y, f'{d_ if case=="DL" else l_:.0f}', fontsize=3.4, color='#c0392b', zorder=8, va='center')
    return fig


def _runs(m, d, perp, a, b, mask):
    """active runs of a tendon line at offset `perp` between node indices a..b"""
    pl = m.pl
    coords = pl.xn if d == 'X' else pl.yn
    idx = int(np.clip(np.floor((perp - (pl.y0 if d == 'X' else pl.x0)) / H), 0, (pl.ny if d == 'X' else pl.nx) - 1))
    line = (pl.active[idx, a:b] & mask[idx, a:b]) if d == 'X' else (pl.active[a:b, idx] & mask[a:b, idx])
    dd = np.diff(np.concatenate(([0], line.astype(int), [0])))
    out = []
    for s0, s1 in zip(np.nonzero(dd == 1)[0], np.nonzero(dd == -1)[0]):
        c0, c1 = coords[a + s0], coords[a + s1]
        out.append((c0, perp, c1, perp) if d == 'X' else (perp, c0, perp, c1))
    return out


def tendon_lines(m, d):
    """discrete representation: 5-strand flat-duct tendons. Through tendons (min count of the strip) run full length,
    added tendons are shown over the spans that need them (dead-ended ~1 m past the support line)."""
    pl = m.pl; base_l = []; add_l = []; lab = []
    coords = pl.xn if d == 'X' else pl.yn
    for sp in m.strips:
        if sp['dir'] != d: continue
        S = [min(max(v, 0), len(coords) - 1) for v in sp['S']]; w = sp['hi'] - sp['lo']
        nts = [max(int(np.ceil(sp['pspan'][k] * w / PE / 5.0 - 1e-6)), 1) for k in range(len(S) - 1)]
        nb = min(nts)
        for t in range(nb):
            base_l += _runs(m, d, sp['lo'] + (t + 0.5) * w / nb, S[0], S[-1], sp['mask'])
        for k in range(len(S) - 1):
            a, b = S[k], S[k + 1]
            if b <= a: continue
            ex = nts[k] - nb
            a2 = max(a - 2, S[0]); b2 = min(b + 2, S[-1])
            for t in range(ex):
                add_l += _runs(m, d, sp['lo'] + (t + 0.5) * w / ex + 0.2, a2, b2, sp['mask'])
            if coords[b] - coords[a] >= 4.0:
                mid = (coords[a] + coords[b]) / 2
                lab.append(((mid, sp['lo'] + 0.5 * w) if d == 'X' else (sp['lo'] + 0.5 * w, mid), nts[k]))
    return base_l, add_l, lab


def fig_tendon(models, lv_title, ref, d):
    fig, ax = sheet(f'Tendon {d}-Dir', lv_title, ref=ref,
                    sub='Bonded flat-duct tendons, 12.7 mm strand, 5 strands / duct.  Dark red = through tendons, orange = added tendons over the span.\n'
                        'Label = total ducts in the design-strip span.  High points over support lines, CGS 50 mm top / bottom.')
    base(ax, models)
    for m in models:
        base_l, add_l, labs = tendon_lines(m, d)
        for (x1, y1, x2, y2) in base_l:
            ax.plot([x1, x2], [y1, y2], color='#a51d1d', lw=0.5, zorder=5)
        for (x1, y1, x2, y2) in add_l:
            ax.plot([x1, x2], [y1, y2], color='#f08a24', lw=0.5, zorder=5)
        for (xy, nt) in labs:
            ax.text(xy[0], xy[1], f'{nt}T', fontsize=3.3, ha='center', va='center', color='#5a0000', zorder=8,
                    bbox=dict(fc='white', ec='none', alpha=0.75, pad=0.15))
    return fig


def strip_field(m, d, key, sub=None):
    """paint a per-section quantity over the strip area"""
    pl = m.pl
    out = np.full(pl.active.shape, np.nan)
    for sp, rec in zip(m.strips, m.secs):
        if sp['dir'] != d or len(rec['pos']) == 0: continue
        v = rec[key][sub] if sub else rec[key]
        coords = pl.xc if d == 'X' else pl.yc
        line = np.interp(coords, rec['pos'], v, left=np.nan, right=np.nan)
        # do not paint inside supports that were skipped: keep interpolation (continuous display)
        full = np.broadcast_to(line[None, :] if d == 'X' else line[:, None], out.shape)
        mk = sp['mask'] & ~m.rc_beam
        out[mk] = full[mk]
    return out


def fig_pa(models, lv_title, ref, d):
    fig, ax = sheet(f'Precompression-(P/A)- {d}-Dir', lv_title, ref=ref,
                    sub='Average precompression on each design section (N/mm2), full tributary width incl. drop caps.  Label = P/A on slab-only section per strip span.')
    base(ax, models, drops=False)
    bounds = [0, 0.6, 0.9, 1.2, 1.6, 2.0, 2.5, 3.6]
    cmap = ListedColormap(['#ff7de9', '#f7b2d9', '#d9d9d9', '#b5e0b0', '#7fcf78', '#38b34a', '#1d7f35'])
    norm = BoundaryNorm(bounds, cmap.N)
    im = None
    for m in models:
        f = strip_field(m, d, 'PA')
        im = ax.imshow(f, extent=extent(m), origin='lower', cmap=cmap, norm=norm, zorder=2, alpha=0.9, interpolation='nearest')
        pl = m.pl; coords = pl.xn if d == 'X' else pl.yn
        for sp in m.strips:
            if sp['dir'] != d: continue
            S = sp['S']
            for k in range(len(S) - 1):
                a, b = min(max(S[k], 0), len(coords) - 1), min(max(S[k + 1], 0), len(coords) - 1)
                if coords[b] - coords[a] < 4.0: continue
                mid = (coords[a] + coords[b]) / 2; pc = (sp['lo'] + sp['hi']) / 2
                xy = (mid, pc) if d == 'X' else (pc, mid)
                i_, j_ = int((xy[1] - pl.y0) / H), int((xy[0] - pl.x0) / H)
                if 0 <= i_ < pl.ny and 0 <= j_ < pl.nx and pl.active[i_, j_]:
                    ax.text(xy[0], xy[1], f"-{sp['pspan'][k] / sp['hs'] / 1e3:.2f}", fontsize=3.4, ha='center', va='center', zorder=8)
    cax = fig.add_axes([0.70, 0.905, 0.26, 0.012])
    cb = fig.colorbar(im, cax=cax, ticks=bounds, orientation='horizontal'); cb.ax.tick_params(labelsize=5); cb.set_label('P/A (MPa, compression)', fontsize=5.5)
    return fig


def fig_stress(models, lv_title, ref, d, face):
    key = 'ftop' if face == 'Top' else 'fbot'
    mx = max((rec[key]['TOT'].max() for m in models for sp, rec in zip(m.strips, m.secs) if sp['dir'] == d and len(rec['pos'])), default=0)
    mn = min((rec[key]['TOT'].min() for m in models for sp, rec in zip(m.strips, m.secs) if sp['dir'] == d and len(rec['pos'])), default=0)
    fig, ax = sheet('Stress Plan', lv_title, ref=ref,
                    sub=f'Design Sections, Stresses, {face} (N/mm2) - {d}-direction strips\nLoad Combination: Service(Total Load) (SERVICE_TOTAL_LOAD)\n'
                        f'Tensile stress positive      Max: {mx:.2f}   Min: {mn:.2f}      Allowable tension 0.50 sqrt(f\'c) = {FT_LIM:.2f} ; compression 0.60 f\'c = {0.6*FC:.1f}')
    base(ax, models, drops=False)
    norm = TwoSlopeNorm(vmin=-9, vcenter=0, vmax=FT_LIM)
    im = None
    for m in models:
        f = strip_field(m, d, key, 'TOT')
        im = ax.imshow(f, extent=extent(m), origin='lower', cmap='RdBu_r', norm=norm, zorder=2, alpha=0.9, interpolation='nearest')
        pl = m.pl
        for sp, rec in zip(m.strips, m.secs):
            if sp['dir'] != d or len(rec['pos']) == 0: continue
            v = rec[key]['TOT']
            for kk in (int(np.argmax(v)), int(np.argmin(v))):
                pc = (sp['lo'] + sp['hi']) / 2
                xy = (rec['pos'][kk], pc) if d == 'X' else (pc, rec['pos'][kk])
                ax.text(xy[0], xy[1], f'{v[kk]:.2f}', fontsize=3.3, ha='center', va='center', zorder=8,
                        color='#7a0000' if v[kk] > 0 else '#00205a', bbox=dict(fc='white', ec='none', alpha=0.65, pad=0.1))
    cax = fig.add_axes([0.70, 0.905, 0.26, 0.012])
    cb = fig.colorbar(im, cax=cax, orientation='horizontal'); cb.ax.tick_params(labelsize=5); cb.set_label('Stress (MPa)  + tension', fontsize=5.5)
    return fig


def fig_defl(models, lv_title, ref):
    wmax = max(m.w_max for m in models) * 1e3; wmin = min(m.w_min for m in models) * 1e3
    fig, ax = sheet('Z-Translation', lv_title, ref=ref,
                    sub=f'Long-Term Deflection: 3.00 x Selfweight + 3.00 x Dead load + 1.50 x Live load + 3.00 x Prestressing  (gross section, mm, downward +)\n'
                        f'Max: {wmax:.1f} mm    Min: {wmin:.1f} mm')
    base(ax, models, drops=False)
    top = max(np.ceil(wmax / 5) * 5, 10)
    levels = np.arange(-5, top + 0.1, 2.5)
    cs = None
    for m in models:
        pl = m.pl
        w = m.w_lt * 1e3
        X, Y = np.meshgrid(pl.xn, pl.yn)
        cs = ax.contourf(X, Y, w, levels=levels, cmap='turbo', zorder=2, alpha=0.9, extend='both')
        i, j = np.unravel_index(np.nanargmax(w), w.shape)
        ax.plot(pl.xn[j], pl.yn[i], 'k+', ms=5, zorder=9)
        ax.text(pl.xn[j] + 0.6, pl.yn[i] + 0.6, f'{w[i, j]:.1f}', fontsize=5.5, weight='bold', zorder=9)
    cax = fig.add_axes([0.70, 0.905, 0.26, 0.012])
    cb = fig.colorbar(cs, cax=cax, orientation='horizontal'); cb.ax.tick_params(labelsize=5); cb.set_label('mm', fontsize=5.5)
    return fig


def fig_react(models, lv_title, ref, kind):
    nm = 'Service(Total Load)' if kind == 's' else 'Strength(Dead and Live)'
    fig, ax = sheet(f'Column Reactions Plan_{nm}', lv_title, ref=ref,
                    sub='Fz (kN) at each column ; Mxx / Myy (kNm) = unbalanced moment for bending in X / Y direction.  '
                        + ('1.0 SW + 1.0 DL + 1.0 LL + 1.0 PT' if kind == 's' else 'max(1.2 D + 1.6 L , 1.4 D) + 1.0 HYP'))
    base(ax, models)
    for m in models:
        for c in m.cols:
            fz = c['Rs'] if kind == 's' else c['Ru']; mx_ = c['Mxs'] if kind == 's' else c['Mxu']; my_ = c['Mys'] if kind == 's' else c['Myu']
            ax.text(c['x'] + 0.35, c['y'] - 0.7, f'Fz={fz:.0f}\nMxx={mx_:.0f}\nMyy={my_:.0f}', fontsize=2.6, color='#1a1a8c', va='top', zorder=8, linespacing=0.95)
    return fig


def fig_punch(models, lv_title, ref):
    fig, ax = sheet('Punching Shear Check', lv_title, ref=ref,
                    sub='Punching Shear, Stress Check (ACI 318-19 22.6, non-prestressed vc with size effect, incl. unbalanced moment).  Number = vu / (phi vc)')
    base(ax, models, colour_cols='#bbbbbb')
    colr = {'OK': '#56d364', 'REINFORCE': '#ff5cf0', 'EXCEED': '#ff4d4d', None: '#bdbdbd'}
    for m in models:
        for c in m.cols:
            st = c['punch']['status'] if c['punch'] else None
            s = 1.6
            ax.add_patch(Rectangle((c['x'] - s * c['bx'] / 2, c['y'] - s * c['by'] / 2), s * c['bx'], s * c['by'], fc=colr[st], ec='k', lw=0.3, zorder=7))
            if c['punch']:
                ax.text(c['x'] + 0.6, c['y'] + 0.5, f"{c['punch']['ratio']:.2f}", fontsize=3.4, zorder=8)
    for k, (lab, col) in enumerate((('NA  (edge column on beam / wall, core)', '#bdbdbd'), ('OK', '#56d364'),
                                    ('REINFORCE  (shear studs required)', '#ff5cf0'), ('EXCEED CODE', '#ff4d4d'))):
        fig.patches.append(Rectangle((0.02, 0.93 - 0.016 * k), 0.018, 0.012, fc=col, ec='k', lw=0.3, transform=fig.transFigure))
        fig.text(0.042, 0.932 - 0.016 * k, lab, fontsize=6.5)
    return fig
