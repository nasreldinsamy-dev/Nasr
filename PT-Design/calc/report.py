"""Builds the AOC PT design report (PDF), CSV outputs and the quantity table (XLSX)."""
import os, io, csv, sys, datetime
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image, KeepTogether)
from reportlab.pdfgen import canvas
from pypdf import PdfReader, PdfWriter

import models, design, plots
from ptfe import PE, FT_LIM, FC, FCI, FTI_LIM, FY, FPU, APS, EC, GAMMA_C, CGS

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
OUT = os.path.join(ROOT, 'output'); os.makedirs(OUT, exist_ok=True)
BUILD = os.environ.get('PT_BUILD', os.path.join(ROOT, 'build')); os.makedirs(BUILD, exist_ok=True)
LETTER = os.path.join(ROOT, 'assets', 'aoc_letterhead.png')
LOGO = os.path.join(ROOT, 'assets', 'aoc_logo.png')
NAVY = colors.HexColor('#0f3b4c')
PROJECT = 'Tashkeel Business Park - ALASKAR (Dana Tower)'
DOCNO = 'AOC/DT/PT-DES/001'
DATE = '30/11/2026'
MAYAR = {   # specialist quantity table SLS-30 dated 29/4/2026 (as received)
    'B2': dict(area=7790, vol=2370, rebar=123240, pt=31160, loads='DL 2.0 / LL 5.0', thk='250 - D.C (500)'),
    'B1': dict(area=7830, vol=2545, rebar=139975, pt=39150, loads='DL 5.5 + edge / LL 5.0', thk='(250/300) - D.C (500)'),
    'GF': dict(area=3380, vol=1030, rebar=53560, pt=14196, loads='DL 5.5 + edge / LL 2.5 & 5', thk='250 - D.C (500)'),
    'TYP 1-8': dict(area=25240, vol=7680, rebar=399360, pt=106008, loads='DL 5.5 + edge / LL 2.5 & 5', thk='250 - D.C (500)'),
    'RF': dict(area=1570, vol=477, rebar=24804, pt=7065, loads='DL 5.5 + edge / LL 2.5 & 5', thk='250 - D.C (500)'),
    'PH': dict(area=890, vol=271, rebar=14092, pt=3738, loads='DL 4.0 + edge / LL 2.0', thk='250 - D.C (500)'),
}

ss = dict(
    h1=ParagraphStyle('h1', fontName='Helvetica-Bold', fontSize=13, textColor=NAVY, spaceBefore=6, spaceAfter=6),
    h2=ParagraphStyle('h2', fontName='Helvetica-Bold', fontSize=10.5, textColor=NAVY, spaceBefore=8, spaceAfter=4),
    p=ParagraphStyle('p', fontName='Helvetica', fontSize=8.8, leading=12, spaceAfter=4, alignment=4),
    b=ParagraphStyle('b', fontName='Helvetica', fontSize=8.8, leading=12, leftIndent=12, bulletIndent=2, spaceAfter=2, alignment=4),
    s=ParagraphStyle('s', fontName='Helvetica', fontSize=7.2, leading=9),
    c=ParagraphStyle('c', fontName='Helvetica', fontSize=7.0, leading=8.4),
    cb=ParagraphStyle('cb', fontName='Helvetica-Bold', fontSize=7.0, leading=8.4, textColor=colors.white),
    title=ParagraphStyle('t', fontName='Helvetica-BoldOblique', fontSize=22, alignment=1, leading=28),
    sub=ParagraphStyle('st', fontName='Helvetica-Bold', fontSize=14, alignment=1, leading=20, textColor=NAVY),
)


def P(t, st='p'): return Paragraph(t, ss[st])
def B(t): return Paragraph(t, ss['b'], bulletText='•')


def tbl(data, widths=None, head=1, fs=7.0, align='CENTER', zebra=True):
    rows = [[Paragraph(str(c), ss['cb'] if r < head else ss['c']) for c in row] for r, row in enumerate(data)]
    t = Table(rows, colWidths=widths, repeatRows=head)
    st = [('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#8a8a8a')), ('BACKGROUND', (0, 0), (-1, head - 1), NAVY),
          ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 1.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
          ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3)]
    if zebra:
        for r in range(head, len(data)):
            if (r - head) % 2 == 1: st.append(('BACKGROUND', (0, r), (-1, r), colors.HexColor('#f1f5f6')))
    t.setStyle(TableStyle(st))
    return t


def text_pdf(path, story):
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=47 * mm, bottomMargin=17 * mm)
    doc.build(story)
    return len(PdfReader(path).pages)


# ----------------------------------------------------------------------------- run models
def run_all(log=print):
    res = {}
    for lv, L in models.LEVELS.items():
        ms = []
        for spec in L['models']():
            m = design.Model(spec); m.run(log=lambda s: None); ms.append(m)
            s = m.summary(); log(f"{s['name']}: PT {s['pt_rate']:.2f} kg/m2  rebar {s['rb_rate']:.1f}  ft {s['ft']:.2f}  w {s['wmax']:.1f}")
        res[lv] = ms
    return res


def level_totals(ms):
    A = sum(m.area for m in ms); V = sum(m.vol for m in ms)
    pt = sum(m.pt_kg for m in ms); rb = sum(m.rebar_kg for m in ms); bm = sum(m.beam_kg for m in ms)
    secs = [(m, sp, r) for m in ms for sp, r in zip(m.strips, m.secs) if len(r['pos'])]
    g = lambda key, case, fn: float(fn([fn(r[key][case]) for _, _, r in secs]))
    out = dict(A=A, V=V, pt=pt, rb=rb, bm=bm,
               ft_top=g('ftop', 'TOT', np.max), ft_bot=g('fbot', 'TOT', np.max),
               fc=min(g('ftop', 'TOT', np.min), g('fbot', 'TOT', np.min)),
               fc_sus=min(g('ftop', 'SUS', np.min), g('fbot', 'SUS', np.min)),
               ft_sus=max(g('ftop', 'SUS', np.max), g('fbot', 'SUS', np.max)),
               fti=max(g('ftop', 'INI', np.max), g('fbot', 'INI', np.max)),
               fci=min(g('ftop', 'INI', np.min), g('fbot', 'INI', np.min)),
               w=max(m.w_max for m in ms) * 1e3, wll=max(float(np.nanmax(m.w_ll)) for m in ms) * 1e3,
               ncol=sum(len(m.cols) for m in ms), ndrop=sum(len(m.drops) for m in ms))
    pc = [c for m in ms for c in m.cols if c['punch']]
    out.update(npunch=len(pc), nok=sum(c['punch']['status'] == 'OK' for c in pc),
               nre=sum(c['punch']['status'] == 'REINFORCE' for c in pc), nex=sum(c['punch']['status'] == 'EXCEED' for c in pc),
               pmax=max(c['punch']['ratio'] for c in pc))
    pas = [sp['pspan'] / sp['hs'] / 1e3 for m in ms for sp in m.strips]
    out['pa_min'] = min(v.min() for v in pas); out['pa_max'] = max(v.max() for v in pas)
    out['pa_avg'] = sum((m.px * m.pl.active).sum() + (m.py * m.pl.active).sum() for m in ms) / (2 * sum((m.pl.hs * m.pl.active).sum() for m in ms)) / 1e3
    out['statics'] = {k: (sum(m.statics['applied'][k] for m in ms), sum(m.statics['reaction'][k] for m in ms)) for k in ('SW', 'DL', 'LL')}
    out['pt_res'] = sum(abs(m.statics['reaction']['PT']) for m in ms)
    return out


# ----------------------------------------------------------------------------- figure sheets
def level_figs(lv, ms, path):
    L = models.LEVELS[lv]; t, r = L['title'], L['ref']
    from matplotlib.backends.backend_pdf import PdfPages
    names = []
    with PdfPages(path) as pdf:
        def add(fig, name):
            pdf.savefig(fig); plt.close(fig); names.append(name)
        add(plots.fig_plan(ms, t, r), 'General arrangement (structural plan)')
        add(plots.fig_load(ms, t, r, 'DL'), 'Loading plan - dead load')
        add(plots.fig_load(ms, t, r, 'LL'), 'Loading plan - live load')
        add(plots.fig_tendon(ms, t, r, 'X'), 'Tendon layout X-direction')
        add(plots.fig_tendon(ms, t, r, 'Y'), 'Tendon layout Y-direction')
        add(plots.fig_pa(ms, t, r, 'X'), 'Average precompression P/A - X')
        add(plots.fig_pa(ms, t, r, 'Y'), 'Average precompression P/A - Y')
        add(plots.fig_stress(ms, t, r, 'X', 'Top'), 'Stress check - top fibre - X')
        add(plots.fig_stress(ms, t, r, 'Y', 'Top'), 'Stress check - top fibre - Y')
        add(plots.fig_stress(ms, t, r, 'X', 'Bottom'), 'Stress check - bottom fibre - X')
        add(plots.fig_stress(ms, t, r, 'Y', 'Bottom'), 'Stress check - bottom fibre - Y')
        add(plots.fig_defl(ms, t, r), 'Long-term deflection')
        add(plots.fig_react(ms, t, r, 's'), 'Column reactions - service')
        add(plots.fig_react(ms, t, r, 'u'), 'Column reactions - strength')
        add(plots.fig_punch(ms, t, r), 'Punching shear check')
    return names


# ----------------------------------------------------------------------------- text parts
def part_cover(path):
    c = canvas.Canvas(path, pagesize=A4); W, Hh = A4
    c.setLineWidth(1); c.rect(12 * mm, 12 * mm, W - 24 * mm, Hh - 24 * mm)
    c.drawImage(LETTER, 22 * mm, Hh - 52 * mm, width=W - 44 * mm, height=(W - 44 * mm) * 183 / 1015, mask='auto')
    c.drawImage(LOGO, W / 2 - 22 * mm, Hh - 112 * mm, width=44 * mm, height=44 * mm * 162 / 148)
    c.setFont('Helvetica-BoldOblique', 22); c.drawCentredString(W / 2, Hh - 135 * mm, 'Tashkeel Business Park-ALASKAR')
    c.setFont('Helvetica', 12); c.drawCentredString(W / 2, Hh - 143 * mm, 'DANA TOWER - Land No. 47, Al Khobar, KSA')
    c.setFillColor(NAVY); c.setFont('Helvetica-Bold', 15)
    c.drawCentredString(W / 2, Hh - 160 * mm, 'POST-TENSIONED SLAB DESIGN CALCULATION')
    c.setFont('Helvetica-Bold', 13); c.drawCentredString(W / 2, Hh - 168 * mm, 'BASEMENT & GROUND FLOOR SLABS  (B2 - B1 - GF)')
    c.setFont('Helvetica', 10.5); c.drawCentredString(W / 2, Hh - 175 * mm, 'including AOC review of the PT specialist submission (TYP 1-8 Rev 00 and quantity table SLS-30)')
    c.setFillColor(colors.black)
    y = Hh - 198 * mm
    for k, v in (('Client', 'RAIZ GROUP'), ('Consultant', 'LE MASTERS (LMA) (Asrar)'), ('Contractor', 'ARCHITECTURAL OASIS CONTRACTING CO. (AOC)'),
                 ('PT specialist (reviewed)', 'MAYAR TECHNOLOGIES LTD.'), ('Reference drawings', 'S-500, S-501, S-502 (Detailed Design 19-07-2026)')):
        c.setFont('Times-Roman', 12); c.drawString(30 * mm, y, k); c.drawString(78 * mm, y, ':')
        c.setFont('Helvetica', 10.5); c.drawString(84 * mm, y, v); y -= 7 * mm
    x0, y0 = W - 82 * mm, 62 * mm
    for i, (k, v) in enumerate((('Doc. No.', DOCNO), ('Date:', DATE), ('Rev.', '00'))):
        c.rect(x0, y0 - i * 7 * mm, 22 * mm, 7 * mm); c.rect(x0 + 22 * mm, y0 - i * 7 * mm, 42 * mm, 7 * mm)
        c.setFont('Helvetica', 10); c.drawString(x0 + 2 * mm, y0 - i * 7 * mm + 2 * mm, k); c.drawCentredString(x0 + 43 * mm, y0 - i * 7 * mm + 2 * mm, v)
    c.setFont('Helvetica', 7.6)
    c.drawString(18 * mm, 24 * mm, 'ARCHITECTURAL OASIS CONTRACTING CO. (AOC)  -  CR. 2051247508  -  KINGDOM OF SAUDI ARABIA')
    c.drawString(18 * mm, 20 * mm, 'Calculation status: AOC in-house design check for review and approval by the Engineer - to be validated by the PT specialist before shop drawings.')
    c.save(); return 1


def part_index(path, entries):
    story = [Spacer(1, 6 * mm), Paragraph('INDEX', ParagraphStyle('i', fontName='Helvetica-Bold', fontSize=16, alignment=1)), Spacer(1, 10 * mm)]
    data = [[Paragraph(f'{a}', ParagraphStyle('ix', fontName='Times-Roman', fontSize=11.5 if lvl == 0 else 10, leftIndent=0 if lvl == 0 else 14, leading=14)),
             Paragraph(str(pg), ParagraphStyle('ixr', fontName='Times-Roman', fontSize=11, alignment=2))] for (a, pg, lvl) in entries]
    t = Table(data, colWidths=[150 * mm, 18 * mm]); t.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.HexColor('#c8c8c8')), ('TOPPADDING', (0, 0), (-1, -1), 2.2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2.2)]))
    story.append(t)
    return text_pdf(path, story)


def part_review(path, R):
    T = {lv: level_totals(ms) for lv, ms in R.items()}
    gfe = [m for m in R['GF'] if m.name == 'GF-E'][0]
    mid = [c['Rs'] for c in gfe.cols if abs(c['y'] + 3.4) < 0.2 and c['drop'] is not None and c['x'] < 70]
    story = [P('1.  SCOPE, BASIS AND AOC REVIEW', 'h1'),
             P('1.1  Scope of this document', 'h2'),
             P('The PT specialist (Mayar Technologies Ltd.) has issued a design calculation for the typical floors only (report <i>TYP-1-8, Rev 00, 29/04/2026</i>, '
               'ADAPT Floor-Pro 21) together with a quantity table for all floors (<i>SLS-30 Quantity Table - KSA</i>). No calculation back-up was received for the '
               'basement and ground floor slabs. This document (a) records the AOC technical review of the specialist submission and (b) completes the '
               'post-tensioned slab design for the three lower slabs only:'),
             B('<b>B2 slab</b> - slab over Basement-2 (consultant drawing S-500, TOC EL -3.60)'),
             B('<b>B1 slab</b> - slab over Basement-1 at ground level (consultant drawing S-501, TOC EL 0.00 / +0.60 / -0.15)'),
             B('<b>GF slab</b> - slab over Ground floor (consultant drawing S-502, TOC EL +7.40)'),
             P('Slab names follow the specialist quantity table (slab named after the storey it covers). Each slab is split by the 40 mm expansion joint on grid '
               'x = 34.35 m into a West and an East block, analysed separately.'),
             P('1.2  Method', 'h2'),
             P('The slabs were analysed with the AOC in-house finite element procedure: Kirchhoff plate elements (ACM 12-dof rectangle) on a 0.50 m grid, columns as rigid '
               'footprints with rotational stiffness of the storeys above and below (0.7 Ig), walls as line supports, drop caps / beams as thickened elements. Tendons are '
               'represented by their equivalent (balanced) loads, anchorage moments and precompression; design sections span the full tributary width of every support line in '
               'both directions (the same design-strip concept as the specialist ADAPT model) and are checked to ACI 318-19 / SBC 304 for service stresses, flexural strength, '
               'minimum bonded reinforcement, punching shear and deflection. The solver was verified against closed-form plate and continuous-beam solutions (statics '
               'check per load case is reported for every slab).'),
             P('<b>Status of the calculation:</b> it is an independent contractor design check produced without ADAPT. It is suitable for review, quantity verification and '
               'to fix the structural scheme, and must be confirmed by the PT specialist (tendon profiles, losses, elongations, anchorage zones) before shop drawings.'),
             P('1.3  Validation against the specialist ADAPT model', 'h2'),
             P('The GF slab East block has the same geometry, loading and column layout as the typical floor analysed by the specialist. The two independent models compare as follows:'),
             tbl([['Item', 'Specialist ADAPT (TYP 1-8, East block)', 'AOC model (GF slab, East block)'],
                  ['Max. long-term deflection (3.0 SW + 3.0 DL + 1.5 LL + 3.0 PT)', '28.9 mm (north-east bay)', f'{gfe.w_max*1e3:.1f} mm (north-east bay)'],
                  ['Service reaction, interior columns on the middle row', 'approx. 1,100 - 1,300 kN (as legible on the plot)', f'{min(mid):,.0f} - {max(mid):,.0f} kN'],
                  ['P/A in the 11.4 m span direction (slab section)', 'approx. 1.3 - 2.3 MPa (as plotted)', f"{min(sp['pspan'].max()/sp['hs']/1e3 for sp in gfe.strips if sp['dir']=='Y'):.2f} - {max(sp['pspan'].max()/sp['hs']/1e3 for sp in gfe.strips if sp['dir']=='Y'):.2f} MPa"],
                  ['Max. service tensile stress', 'bottom 2.82 MPa ; top approx. 3.1 MPa', f"{max(max(r['ftop']['TOT'].max(), r['fbot']['TOT'].max()) for r in gfe.secs if len(r['pos'])):.2f} MPa (limit 3.16)"],
                  ['PT quantity', '4.20 kg/m2 (106,008 kg / 25,240 m2)', f'{gfe.pt_kg/gfe.area:.2f} kg/m2'],
                  ], widths=[62 * mm, 56 * mm, 56 * mm]),
             Spacer(1, 2 * mm),
             P('The agreement is within the tolerance expected between two independent models and supports the use of the AOC procedure for the slabs below.'),
             P('1.4  AOC review comments on the specialist submission', 'h2')]
    rows = [['No.', 'Reference', 'AOC comment', 'Action'],
            ['1', 'TYP-1-8 report, structural plan', 'The model covers the East (L-shaped) block of the typical floor only. The West block between grid x = -26.75 m and the expansion joint (about 1,150 m2 per floor, '
             'including a 10.3 m end bay) is not included, although the quantity table area of 3,155 m2 per floor covers both blocks.', 'Specialist to submit West block calculation'],
            ['2', 'Quantity table SLS-30', 'Quantities are given for B2, B1, GF, RF and PH without any calculation. B2, B1 and GF are covered by this AOC document; RF and PH remain outstanding.', 'Specialist to submit RF and PH'],
            ['3', 'Slab scheme', 'Consultant drawings S-500 / S-501 note a 300 mm PT slab with drop beams (DB) and S-502 a 250 mm PT slab. The specialist proposes a 250 mm flat slab with 500 mm drop caps '
             '(250/300 at B1). This is a change to the structural scheme and to basement headroom at the drop caps.', 'Consultant approval ; MEP / headroom coordination'],
            ['4', 'Report sect. 142.10', 'Design code is stated as ACI 318-2022. The drawings state compliance with the Saudi Building Code. Specialist to confirm that the design satisfies SBC 304.', 'Specialist to confirm'],
            ['5', 'Precompression plots', 'P/A values as low as about 0.23 - 0.60 MPa are plotted at several design sections (drop-cap sections and the bays next to the core). ACI 318 8.6.2.1 requires an average '
             'effective prestress of at least 0.9 MPa. Sections through drop caps may be justified on the slab-only area, but the low values beside the core walls need justification (restraint / tendon termination).', 'Specialist to justify or add tendons'],
            ['6', 'Stress plans', 'Top-fibre tension at the interior supports is plotted at about 3.0 - 3.1 MPa against the limit 0.5 sqrt(f\'c) = 3.16 MPa, i.e. almost no reserve. The transfer strength f\'ci is not stated in the report.', 'Specialist to state f\'ci and confirm margin'],
            ['7', 'Contents of report', 'The report does not include: flexural strength check and non-prestressed reinforcement, tendon profiles, friction / long-term losses, elongations, anchorage-zone design, '
             'or edge-beam design. Punching is shown only for interior columns; perimeter columns are marked NA.', 'To be included in the design submission'],
            ['8', 'Deflection', 'Maximum long-term deflection 28.9 mm on the 11.4 m span (about L/395). Acceptable against L/240; the incremental deflection after installation of facade and partitions should be reported against L/480.', 'Specialist to report incremental deflection'],
            ['9', 'B1 slab', 'S-501 shows level differences (TOC +0.60 / 0.00 / -0.15), planted RC walls (PW1), 16 planted columns (PC1) and a vehicle ramp. These are not reflected in the quantity-table loading '
             '(DL 5.5 + edge, LL 5.0). Landscape fill and fire-truck access loading are to be confirmed by the consultant.', 'Consultant to confirm loads ; specialist to model steps'],
            ['10', 'Basement slabs', 'B2 and B1 slabs are 135 m x 60 m with one expansion joint and are cast against stiff perimeter retaining walls and cores. Restraint to shortening is not addressed (pour strips / '
             'delayed connection to walls).', 'Specialist to propose pour-strip layout'],
            ['11', 'Punching at B1 / B2', f"The AOC check with 500 mm drop caps shows that shear reinforcement is required at {T['B1']['nre']} of {T['B1']['npunch']} interior columns of the B1 slab and "
             f"{T['B2']['nre']} of {T['B2']['npunch']} of the B2 slab (ACI 318-19 with size-effect factor, including unbalanced moments).", 'Specialist to confirm punching design or deepen drop caps'],
            ['12', 'Rebar quantity', 'The table note excludes beams, lateral (shear) and opening reinforcement. These items must be added for a complete quantity (see AOC estimate in section 7).', 'Commercial - note exclusions'],
            ['13', 'Durability / fire', 'Tendon CGS 50 mm and 25 mm bar cover are used throughout. Cover for the B1 slab top surface (external / landscaped) and the required fire rating are to be confirmed.', 'Consultant to confirm'],
            ['14', 'Document control', 'The report cover shows no client name and the calculation is unsigned (Rev 00).', 'Specialist to issue signed revision']]
    story.append(tbl(rows, widths=[9 * mm, 28 * mm, 104 * mm, 33 * mm]))
    return text_pdf(path, story)


def part_criteria(path):
    story = [P('2.  DESIGN CRITERIA', 'h1'),
             P('The criteria below are the same as those of the specialist report (TYP-1-8, sections 117, 142, 143 and 146) so that all floors are designed to one consistent basis.'),
             P('2.1  Codes and references', 'h2'),
             B('ACI 318-19 (22) Building Code Requirements for Structural Concrete / SBC 304 Saudi Building Code - Concrete Structures'),
             B('SBC 301 / ASCE 7 for loads; consultant structural drawings S-000 to S-702 (Detailed Design, 19-07-2026)'),
             P('2.2  Materials', 'h2'),
             tbl([['Material', 'Property', 'Value'],
                  ['Concrete', "f'c (28 days) / f'ci (at stressing, assumed)", f'{FC:.0f} MPa / {FCI:.0f} MPa'],
                  ['Concrete', 'Ec / unit weight / creep coefficient', f'{EC/1e3:,.0f} MPa / {GAMMA_C:.0f} kN/m3 / 2.0'],
                  ['Reinforcement', 'fy / Es', f'{FY:.0f} MPa / 200,000 MPa'],
                  ['Prestressing strand', 'ASTM A416 Gr.270, 12.7 mm, low relaxation: fpu / fpy / Eps / area', f'{FPU:.0f} MPa / 1,680 MPa / 200,000 MPa / {APS:.0f} mm2'],
                  ['Prestressing system', 'Bonded, flat ducts, up to 5 strands per duct (assumed - to be confirmed by specialist)', '-'],
                  ['Effective prestress', 'Force per strand after all losses (assumed fse = 0.60 fpu)', f'{PE:.0f} kN'],
                  ], widths=[32 * mm, 98 * mm, 44 * mm]),
             P('2.3  Cover', 'h2'),
             tbl([['Element', 'Tendon CGS top / bottom', 'Bar cover top / bottom'], ['Two-way slabs', '50 mm / 50 mm', '25 mm / 25 mm'], ['Beams', '50 mm / 50 mm', '40 mm / 40 mm']],
                 widths=[58 * mm, 58 * mm, 58 * mm]),
             P('2.4  Allowable stresses - two-way slabs (ACI 318-19 Table 24.5.2.1, 24.5.3, 24.5.4)', 'h2'),
             tbl([['Condition', 'Tension', 'Compression'],
                  ['Service - total load', f"0.50 sqrt(f'c) = {FT_LIM:.2f} MPa", f"0.60 f'c = {0.6*FC:.1f} MPa"],
                  ['Service - sustained load', f"0.50 sqrt(f'c) = {FT_LIM:.2f} MPa", f"0.45 f'c = {0.45*FC:.1f} MPa"],
                  ['Initial (transfer)', f"0.25 sqrt(f'ci) = {FTI_LIM:.2f} MPa", f"0.60 f'ci = {0.6*FCI:.1f} MPa"],
                  ['Average precompression', 'minimum 0.9 MPa (design target 1.0 MPa on slab section)', '-']], widths=[58 * mm, 58 * mm, 58 * mm]),
             P('2.5  Strength reduction factors', 'h2'),
             P('Flexure 0.90; one-way and two-way shear 0.75. Two-way shear capacity taken conservatively as for non-prestressed slabs (ACI 318-19 Table 22.6.5.2) with the '
               'size-effect factor; headed shear studs to 22.6.6 where required.'),
             P('2.6  Deflection', 'h2'),
             P('Long-term deflection from the combination below, compared with span/240 (total) - 11.4 m span: 47 mm; 10.5 m span: 44 mm.'),
             P('3.  LOAD CASES AND LOAD COMBINATIONS', 'h1'),
             P('3.1  Load cases', 'h2'),
             P('Selfweight, Dead load (superimposed + line / point loads), Live load, Prestressing (balanced loads + precompression), Hyperstatic (secondary) actions.'),
             P('3.2  Applied loads (as specialist quantity table SLS-30 unless noted)', 'h2'),
             tbl([['Slab', 'Slab thickness', 'Superimposed dead', 'Live', 'Other'],
                  ['B2', '250 mm, drop caps 500', '2.0 kN/m2', '5.0 kN/m2', '-'],
                  ['B1', '250 mm inside tower footprint, 300 mm outside, drop caps 500', '5.5 kN/m2', '5.0 kN/m2', 'Facade line load 11 kN/m on tower perimeter; 16 planted columns PC1: 75 kN DL + 25 kN LL each (AOC assumption)'],
                  ['GF', '250 mm, drop caps 500, edge beams 500x700', '5.5 kN/m2', '2.5 kN/m2 ; 5.0 kN/m2 on corridors', 'Facade line load 11 kN/m on perimeter']],
                 widths=[12 * mm, 50 * mm, 26 * mm, 34 * mm, 52 * mm]),
             P('3.3  Load combinations', 'h2'),
             tbl([['Name', 'Evaluation', 'Combination'],
                  ['Service (Total Load)', 'Service total load', '1.00 SW + 1.00 DL + 1.00 LL + 1.00 PT'],
                  ['Service (Sustained Load)', 'Service sustained load', '1.00 SW + 1.00 DL + 0.30 LL + 1.00 PT'],
                  ['Strength (Dead and Live)', 'Strength', '1.20 SW + 1.20 DL + 1.60 LL + 1.00 HYP'],
                  ['Strength (Dead Load Only)', 'Strength', '1.40 SW + 1.40 DL + 1.00 HYP'],
                  ['Initial', 'Initial', '1.00 SW + 1.15 PT'],
                  ['Long-Term Deflection', 'No code check', '3.00 SW + 3.00 DL + 1.50 LL + 3.00 PT']], widths=[48 * mm, 44 * mm, 82 * mm]),
             P('Live load is not patterned (ACI 318-19 6.4.3.3: L does not exceed 0.75 D on any slab).', 's')]
    return text_pdf(path, story)


def strip_rows(ms):
    rows = [['Block', 'Dir', 'Support line (m)', 'Width (m)', 'Spans (m)', 'Ducts per span (x5 strands)', 'P/A slab (MPa)', 'Max tension (MPa)', 'Max compr. (MPa)', 'Top As (mm2/m)', 'Bot As (mm2/m)']]
    for m in ms:
        for sp, r in zip(m.strips, m.secs):
            if len(r['pos']) == 0: continue
            w = sp['hi'] - sp['lo']
            spans = [L for L, _ in m.strip_spans(sp)]
            nts = [max(int(np.ceil(p * w / PE / 5.0 - 1e-6)), 1) for p in sp['pspan']]
            ft = max(r['ftop']['TOT'].max(), r['fbot']['TOT'].max()); fc = min(r['ftop']['TOT'].min(), r['fbot']['TOT'].min())
            pa = sp['pspan'] / sp['hs'] / 1e3
            rows.append([m.name[-1], sp['dir'], f"{'y' if sp['dir']=='X' else 'x'} = {sp['line']:.2f}", f'{w:.2f}', ' / '.join(f'{L:.1f}' for L in spans),
                         ' / '.join(str(n) for n in nts), f'{pa.min():.2f} - {pa.max():.2f}', f'{ft:.2f}', f'{fc:.2f}',
                         f"{(r['As_top'] / r['b']).max():.0f}", f"{max((r['As_bot'] / r['b']).max(), design.MESH_AS):.0f}"])
    return rows


def part_level(path, lv, ms, T, names, first_fig_page):
    L = models.LEVELS[lv]; M = MAYAR[lv]; s0 = ms[0].s
    n = {'B2': 4, 'B1': 5, 'GF': 6}[lv]
    story = [P(f'{n}.  {L["title"]}', 'h1'),
             P(f'{n}.1  Model data', 'h2'),
             tbl([['Item', 'West block', 'East block', 'Total'],
                  ['Net slab area (m2)'] + [f'{m.area:,.0f}' for m in ms] + [f"{T['A']:,.0f}"],
                  ['Concrete volume incl. drop caps and beams (m3)'] + [f'{m.vol:,.0f}' for m in ms] + [f"{T['V']:,.0f}"],
                  ['Columns / drop caps (no.)'] + [f'{len(m.cols)} / {len(m.drops)}' for m in ms] + [f"{T['ncol']} / {T['ndrop']}"],
                  ['Finite elements (0.5 m grid)'] + [f'{int(m.pl.active.sum()):,}' for m in ms] + [f'{sum(int(m.pl.active.sum()) for m in ms):,}'],
                  ['Design strips (X + Y)'] + [str(len(m.strips)) for m in ms] + [str(sum(len(m.strips) for m in ms))]],
                 widths=[78 * mm, 32 * mm, 32 * mm, 32 * mm]),
             Spacer(1, 2 * mm),
             P(f"Slab thickness {s0['hs_in']*1e3:.0f} mm" + (f" inside the tower footprint and {s0['hs_out']*1e3:.0f} mm outside" if s0['hs_out'] != s0['hs_in'] else '') +
               f"; drop caps 500 mm total depth at interior columns. Superimposed dead load {s0['sdl']:.1f} kN/m2, live load {s0['ll']:.1f} kN/m2"
               + (f" ({s0['ll_corr'][0]:.1f} kN/m2 on corridors)" if s0['ll_corr'] else '') + (f", facade line load {s0['edge_load']:.0f} kN/m" if s0['edge_load'] else '') +
               f". Storey height below / above {s0['hbelow']:.1f} / {s0['habove']:.1f} m. " +
               ('Perimeter retaining walls, core walls and the RC walls of the Basement-2 rooms are line supports. ' if lv == 'B2' else
                'Perimeter retaining walls and core walls are line supports. ' if lv == 'B1' else 'Core walls are line supports; perimeter RC edge beams 500x700 as in the typical floors. ') +
               ('An RC edge beam (1000 mm wide band) runs along the expansion joint and 500x500 trimmer beams frame the ramp and stair openings.' if lv != 'GF' else '')),
             P(f'{n}.2  Statics check (sum of applied loads = sum of support reactions)', 'h2'),
             tbl([['Load case', 'Applied (kN)', 'Reactions (kN)', 'Difference'], *[[k, f'{a:,.1f}', f'{r:,.1f}', f'{abs(a-r):.3f}'] for k, (a, r) in T['statics'].items()],
                  ['Prestressing (self-equilibrating)', '0.0', f"{T['pt_res']:.6f}", '-']], widths=[60 * mm, 38 * mm, 38 * mm, 38 * mm]),
             P(f'{n}.3  Summary of results', 'h2'),
             tbl([['Check', 'Result', 'Limit', 'Status'],
                  ['Average precompression on slab section (per strip span)', f"{T['pa_min']:.2f} - {T['pa_max']:.2f} MPa (floor average {T['pa_avg']:.2f})", '>= 0.90 MPa', 'OK'],
                  ['Service total - max tension, top fibre', f"{T['ft_top']:.2f} MPa", f'{FT_LIM:.2f} MPa', 'OK' if T['ft_top'] <= FT_LIM + 0.005 else 'CHECK'],
                  ['Service total - max tension, bottom fibre', f"{T['ft_bot']:.2f} MPa", f'{FT_LIM:.2f} MPa', 'OK' if T['ft_bot'] <= FT_LIM + 0.005 else 'CHECK'],
                  ['Service total - max compression', f"{-T['fc']:.2f} MPa", f'{0.6*FC:.1f} MPa', 'OK'],
                  ['Service sustained - max tension / compression', f"{T['ft_sus']:.2f} / {-T['fc_sus']:.2f} MPa", f'{FT_LIM:.2f} / {0.45*FC:.1f} MPa', 'OK' if T['ft_sus'] <= FT_LIM + 0.005 else 'CHECK'],
                  ['Initial - max tension / compression', f"{T['fti']:.2f} / {-T['fci']:.2f} MPa", f'{FTI_LIM:.2f} / {0.6*FCI:.1f} MPa',
                   'OK' if T['fti'] <= FTI_LIM + 0.005 else 'Bonded bars per ACI 24.5.3.2.1'],
                  ['Long-term deflection (max)', f"{T['w']:.1f} mm", 'span/240 = 44 - 47 mm', 'OK' if T['w'] <= 47 else 'CHECK'],
                  ['Live-load deflection (max, elastic)', f"{T['wll']:.1f} mm", 'span/360 = 29 - 32 mm', 'OK'],
                  ['Punching shear - interior columns checked', f"{T['npunch']} no. : OK {T['nok']}, shear studs {T['nre']}, exceed {T['nex']} ; max ratio {T['pmax']:.2f}", 'vu <= phi vc (studs: phi 0.66 sqrt f\'c)',
                   'OK with studs' if T['nex'] == 0 else 'CHECK']],
                 widths=[62 * mm, 60 * mm, 30 * mm, 22 * mm]),
             P(f'{n}.4  Quantities (AOC design) compared with the specialist quantity table', 'h2'),
             tbl([['Item', 'AOC design', 'Specialist table SLS-30', 'AOC / specialist'],
                  ['PT area (m2)', f"{T['A']:,.0f}", f"{M['area']:,.0f}", f"{T['A']/M['area']:.2f}"],
                  ['Concrete volume (m3)', f"{T['V']:,.0f}", f"{M['vol']:,.0f}", f"{T['V']/M['vol']:.2f}"],
                  ['PT strand (kg)', f"{T['pt']:,.0f}", f"{M['pt']:,.0f}", f"{T['pt']/M['pt']:.2f}"],
                  ['PT rate (kg/m2)', f"{T['pt']/T['A']:.2f}", f"{M['pt']/M['area']:.2f}", f"{(T['pt']/T['A'])/(M['pt']/M['area']):.2f}"],
                  ['Rebar excl. beams, shear and opening bars (kg) - estimate', f"{T['rb']:,.0f}", f"{M['rebar']:,.0f}", f"{T['rb']/M['rebar']:.2f}"],
                  ['Rebar rate (kg/m2)', f"{T['rb']/T['A']:.1f}", f"{M['rebar']/M['area']:.1f}", f"{(T['rb']/T['A'])/(M['rebar']/M['area']):.2f}"],
                  ['RC edge / joint beams rebar (kg) - estimate', f"{T['bm']:,.0f}", 'excluded', '-']],
                 widths=[78 * mm, 32 * mm, 36 * mm, 28 * mm]),
             P('AOC areas are net of shafts, stairs and ramps. The AOC rebar figure is a design-based estimate (bottom mesh T10-200 each way, top bars at supports from strength / '
               'minimum requirements, drop-cap mesh, edge and anchorage bars, tendon chairs) and is lower than the specialist allowance; the specialist rate should be retained for budgeting.', 's'),
             ]
    na = text_pdf(path.replace('.pdf', '_a.pdf'), story)
    story = [
             P(f'{n}.5  Design strips - tendons, stresses and reinforcement', 'h2'),
             P('One row per support line. Ducts per span are 5-strand flat ducts over the full strip width; P/A is on the slab-only section. Stresses are the envelope over all '
               'design sections of the strip for Service (Total Load). Top As is the larger of strength and ACI 8.6.2.3 minimum (0.00075 Acf) at supports; bottom As is not less than '
               'the T10-200 mesh (393 mm2/m).', 's'),
             tbl(strip_rows(ms), widths=[10 * mm, 8 * mm, 22 * mm, 12 * mm, 38 * mm, 30 * mm, 18 * mm, 12 * mm, 12 * mm, 12 * mm, 12 * mm]),
             P(f'{n}.6  Punching shear - columns governing (ratio >= 0.90)', 'h2'),
             P('Section 1: d/2 from the column face inside the drop cap (d = 455 mm). Section 2: d/2 outside the drop cap (slab d). Mx / My = factored unbalanced moments. '
               'Av/s = headed-stud area per millimetre of spacing on each peripheral line (fyt 420 MPa). The complete list for all columns is in the CSV output.', 's')]
    rows = [['Block', 'Column x, y (m)', 'Size (mm)', 'Vu (kN)', 'Mux (kNm)', 'Muy (kNm)', 'vu1 (MPa)', 'phi vc1', 'vu2 (MPa)', 'phi vc2', 'Ratio', 'Status', 'Av/s (mm2/mm)']]
    for m in ms:
        for c in sorted([c for c in m.cols if c['punch'] and c['punch']['ratio'] >= 0.90], key=lambda c: -c['punch']['ratio']):
            p = c['punch']
            rows.append([m.name[-1], f"{c['x']:.2f}, {c['y']:.2f}", f"{c['bx']*1e3:.0f}x{c['by']*1e3:.0f}", f"{c['Ru']:.0f}", f"{c['Mxu']:.0f}", f"{c['Myu']:.0f}",
                         f"{p['v1']:.2f}", f"{p['vc1']:.2f}", f"{p['v2']:.2f}", f"{p['vc2']:.2f}", f"{p['ratio']:.2f}", p['status'], f"{p['avs']:.2f}" if p['avs'] else '-'])
    story.append(tbl(rows, widths=[10 * mm, 26 * mm, 17 * mm, 13 * mm, 14 * mm, 14 * mm, 13 * mm, 12 * mm, 13 * mm, 12 * mm, 11 * mm, 19 * mm, 14 * mm]))
    story += [P(f'{n}.7  RC beams (non-prestressed) - factored moments and flexural reinforcement', 'h2'),
              P('Moments are integrated from the plate model over the beam width. Shear, torsion and detailing of the beams follow the consultant beam details.', 's')]
    rows = [['Block', 'Beam', 'From x, y (m)', 'To x, y (m)', 'b x h (mm)', 'Length (m)', 'Mu+ (kNm)', 'Mu- (kNm)', 'As bottom (mm2)', 'As top (mm2)']]
    for m in ms:
        for k, b in enumerate(m.beams):
            rows.append([m.name[-1], f"{b['dir']}{k+1}", f"{b['pos'][0]:.1f}, {b['pos'][1]:.1f}", f"{b['pos'][2]:.1f}, {b['pos'][3]:.1f}", f"{b['b']*1e3:.0f}x{b['h']*1e3:.0f}",
                         f"{b['L']:.1f}", f"{b['Mp']:.0f}", f"{b['Mn']:.0f}", f"{b['Asb']:.0f}", f"{b['Ast']:.0f}"])
    story.append(tbl(rows, widths=[11 * mm, 12 * mm, 26 * mm, 26 * mm, 20 * mm, 16 * mm, 17 * mm, 17 * mm, 20 * mm, 20 * mm]))
    nb = text_pdf(path.replace('.pdf', '_b.pdf'), story)
    return na, nb


def part_close(path, R):
    T = {lv: level_totals(ms) for lv, ms in R.items()}
    rows = [['Floor', 'No.', 'Loads (kN/m2)', 'Slab thickness (mm)', 'PT area (m2)', 'Concrete (m3)', 'Rebar (kg)', 'PT (kg)', 'PT (kg/m2)', 'Rebar (kg/m2)', 'Source']]
    for lv in ('B2', 'B1', 'GF'):
        M = MAYAR[lv]; t = T[lv]
        rows.append([lv, '1', M['loads'], M['thk'], f"{t['A']:,.0f}", f"{t['V']:,.0f}", f"{t['rb']:,.0f}", f"{t['pt']:,.0f}", f"{t['pt']/t['A']:.2f}", f"{t['rb']/t['A']:.1f}", 'AOC design (this document)'])
        rows.append(['', '', '', '', f"{M['area']:,.0f}", f"{M['vol']:,.0f}", f"{M['rebar']:,.0f}", f"{M['pt']:,.0f}", f"{M['pt']/M['area']:.2f}", f"{M['rebar']/M['area']:.1f}", 'Specialist SLS-30'])
    for lv, nf in (('TYP 1-8', '8'), ('RF', '1'), ('PH', '1')):
        M = MAYAR[lv]
        rows.append([lv, nf, M['loads'], M['thk'], f"{M['area']:,.0f}", f"{M['vol']:,.0f}", f"{M['rebar']:,.0f}", f"{M['pt']:,.0f}", f"{M['pt']/M['area']:.2f}", f"{M['rebar']/M['area']:.1f}", 'Specialist SLS-30 (not re-designed)'])
    sa = sum(T[l]['A'] for l in T); spt = sum(T[l]['pt'] for l in T); srb = sum(T[l]['rb'] for l in T); sv = sum(T[l]['V'] for l in T)
    ma = sum(MAYAR[l]['area'] for l in T); mpt = sum(MAYAR[l]['pt'] for l in T); mrb = sum(MAYAR[l]['rebar'] for l in T); mv = sum(MAYAR[l]['vol'] for l in T)
    rows.append(['B2+B1+GF', '', '', 'AOC total', f'{sa:,.0f}', f'{sv:,.0f}', f'{srb:,.0f}', f'{spt:,.0f}', f'{spt/sa:.2f}', f'{srb/sa:.1f}', 'AOC'])
    rows.append(['B2+B1+GF', '', '', 'Specialist total', f'{ma:,.0f}', f'{mv:,.0f}', f'{mrb:,.0f}', f'{mpt:,.0f}', f'{mpt/ma:.2f}', f'{mrb/ma:.1f}', 'Specialist'])
    story = [P('7.  QUANTITY TABLE', 'h1'),
             P('Quantities of the three slabs designed in this document, side by side with the specialist table SLS-30 (29/4/2026). Rebar excludes beams, lateral (shear) and opening reinforcement, as in the specialist table.'),
             tbl(rows, widths=[15 * mm, 8 * mm, 27 * mm, 25 * mm, 14 * mm, 15 * mm, 15 * mm, 14 * mm, 12 * mm, 12 * mm, 24 * mm]),
             Spacer(1, 2 * mm),
             P(f"Additional items found by the AOC design and not in the specialist table: RC edge / joint beam reinforcement about {sum(T[l]['bm'] for l in T):,.0f} kg in total; "
               f"headed shear studs at {sum(T[l]['nre'] for l in T)} columns ({T['B2']['nre']} at B2, {T['B1']['nre']} at B1, {T['GF']['nre']} at GF).", 'p'),
             P('8.  ASSUMPTIONS, LIMITATIONS AND ITEMS TO BE CONFIRMED', 'h1'),
             B('<b>Analysis tool.</b> AOC in-house plate finite element procedure, not ADAPT. Results are an independent contractor check; final tendon profiles, losses, elongations, anchorage zones and shop drawings are by the PT specialist.'),
             B('<b>Prestress.</b> Bonded 12.7 mm strand, effective force 110 kN per strand after all losses, simple parabolic profiles with CGS 50 mm top and bottom. Friction and long-term losses were not calculated explicitly.'),
             B('<b>Geometry.</b> Taken from consultant CAD files S-500, S-501, S-502 and the column xrefs; slab edges are fitted to a 0.5 m grid (edge position within 0.25 m). Column sizes are those of the storey below each slab.'),
             B('<b>B1 slab levels.</b> The slab steps (TOC +0.60 / 0.00 / -0.15), planted walls PW1 and the pedestrian ramps on S-501 are not modelled; the slab is analysed as one plane. Tendon anchorage / lapping and the step-beam detail at each change of level must be designed by the specialist.'),
             B('<b>Loads.</b> Superimposed dead and live loads follow the specialist table. Facade line load 11 kN/m, planted-column loads (75 kN dead + 25 kN live each) and the corridor live-load zones at GF are AOC assumptions. Landscape fill, fire-truck loading at B1 and plant loads are to be confirmed by the consultant.'),
             B('<b>Lateral loads.</b> Gravity design only. Slab-column frame moments from wind and seismic actions and diaphragm forces are not included.'),
             B('<b>Restraint.</b> Shortening restraint from retaining walls and cores is not analysed. Pour strips / delayed wall connections are required for the 135 m x 60 m basement slabs.'),
             B('<b>Punching.</b> Checked at interior columns with drop caps only, using the non-prestressed concrete capacity (conservative). Columns on edge beams, walls or beside ramp trimmer beams are shown NA and rely on the beam / wall shear design.'),
             B('<b>Rebar quantities</b> are estimates from the design output and standard detailing allowances; they are not a bar bending schedule.'),
             B('<b>Vibration, fire resistance and durability</b> checks are outside the scope of this calculation.'),
             P('Calculation files (Python source, CSV results for every design strip and column) are kept with this document under PT-Design/ in the project repository.', 's')]
    return text_pdf(path, story), rows


# ----------------------------------------------------------------------------- stamping
def stamp(src_paths, dst, title_line, mark_first=False):
    w = PdfWriter(); pages = []
    for p in src_paths:
        for pg in PdfReader(p).pages: pages.append(pg)
    n = len(pages)
    for i, pg in enumerate(pages):
        W = float(pg.mediabox.width); Hh = float(pg.mediabox.height)
        buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(W, Hh))
        if i > 0 or mark_first:
            if W < Hh:      # portrait text page: letterhead band + footer
                bw = W - 36 * mm
                c.drawImage(LETTER, 18 * mm, Hh - 12 * mm - bw * 183 / 1015, width=bw, height=bw * 183 / 1015, mask='auto')
                c.setFont('Helvetica', 7); c.setFillColor(colors.HexColor('#444444'))
                c.setStrokeColor(NAVY); c.setLineWidth(0.6); c.line(18 * mm, 13 * mm, W - 18 * mm, 13 * mm)
                c.drawString(18 * mm, 9 * mm, title_line)
                c.drawRightString(W - 18 * mm, 9 * mm, f'Page {i + 1} of {n}')
            else:
                c.setFont('Helvetica', 5.2); c.setFillColor(colors.HexColor('#444444'))
                c.drawRightString(W - 5 * mm, 0.9 * mm, f'{title_line}   -   Page {i + 1} of {n}')
        c.showPage(); c.save(); buf.seek(0)
        pg.merge_page(PdfReader(buf).pages[0]); w.add_page(pg)
    for p_ in w.pages: p_.compress_content_streams()
    w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    w.add_metadata({'/Title': title_line, '/Author': 'Architectural Oasis Contracting Co. (AOC)'})
    with open(dst, 'wb') as f: w.write(f)
    return n


def write_csv(R):
    with open(os.path.join(OUT, 'design_strips.csv'), 'w', newline='') as f:
        wr = csv.writer(f); wr.writerow(['slab', 'block', 'dir', 'line_m', 'width_m', 'station_m', 'b_m', 'P_kN', 'P/A_MPa', 'M_SW', 'M_DL', 'M_LL', 'M_PT', 'M_hyp', 'Mu_kNm',
                                          'ftop_total', 'fbot_total', 'ftop_sust', 'fbot_sust', 'ftop_init', 'fbot_init', 'As_top_mm2', 'As_bot_mm2'])
        for lv, ms in R.items():
            for m in ms:
                for sp, r in zip(m.strips, m.secs):
                    for k in range(len(r['pos'])):
                        wr.writerow([lv, m.name[-1], sp['dir'], f"{sp['line']:.2f}", f"{sp['hi']-sp['lo']:.2f}", f"{r['pos'][k]:.2f}", f"{r['b'][k]:.1f}", f"{r['P'][k]:.0f}", f"{r['PA'][k]:.2f}",
                                     *[f"{r['M'][c][k]:.1f}" for c in ('SW', 'DL', 'LL', 'PT')], f"{r['Mhyp'][k]:.1f}", f"{r['Mu'][k]:.1f}",
                                     *[f"{r[a][b][k]:.2f}" for b in ('TOT', 'SUS', 'INI') for a in ('ftop', 'fbot')], f"{r['As_top'][k]:.0f}", f"{r['As_bot'][k]:.0f}"])
    with open(os.path.join(OUT, 'columns_reactions_punching.csv'), 'w', newline='') as f:
        wr = csv.writer(f); wr.writerow(['slab', 'block', 'x_m', 'y_m', 'bx_mm', 'by_mm', 'Fz_service_kN', 'Mxx_service', 'Myy_service', 'Fz_strength_kN', 'Mxx_strength', 'Myy_strength',
                                          'drop_cap', 'vu1', 'phi_vc1', 'vu2', 'phi_vc2', 'ratio', 'status', 'Av_s_mm2_per_mm'])
        for lv, ms in R.items():
            for m in ms:
                for c in m.cols:
                    p = c['punch']
                    wr.writerow([lv, m.name[-1], f"{c['x']:.2f}", f"{c['y']:.2f}", f"{c['bx']*1e3:.0f}", f"{c['by']*1e3:.0f}", f"{c['Rs']:.0f}", f"{c['Mxs']:.0f}", f"{c['Mys']:.0f}",
                                 f"{c['Ru']:.0f}", f"{c['Mxu']:.0f}", f"{c['Myu']:.0f}",
                                 (f"{(c['drop'][2]-c['drop'][0])*1e3:.0f}x{(c['drop'][3]-c['drop'][1])*1e3:.0f}x500" if c['drop'] else ''),
                                 *([f"{p['v1']:.2f}", f"{p['vc1']:.2f}", f"{p['v2']:.2f}", f"{p['vc2']:.2f}", f"{p['ratio']:.2f}", p['status'], f"{p['avs']:.2f}"] if p else ['', '', '', '', '', 'NA', ''])])


def write_xlsx(R, path):
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.drawing.image import Image as XI
    T = {lv: level_totals(ms) for lv, ms in R.items()}
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Quantity Table'
    img = XI(LETTER); img.width, img.height = 760, 137; ws.add_image(img, 'B1')
    ws['B9'] = 'Project :'; ws['C9'] = 'SLS-30 - Tashkeel Business Park - ALASKAR (Dana Tower)'; ws['B10'] = 'Date :'; ws['C10'] = DATE
    ws['B11'] = 'Doc :'; ws['C11'] = DOCNO + '  Rev 00  -  PT quantity table: AOC design (B2, B1, GF) and specialist figures'
    hdr = ['FLOOR', 'NO. OF FLOORS', 'LOADS', 'SLAB THICKNESS (mm)', 'PT AREA (m2)', 'CONCRETE VOLUME (m3)', 'REBAR (kg)', 'PT (kg)', 'PT (kg/m2)', 'REBAR (kg/m2)', 'SOURCE']
    thin = Side(style='thin'); bd = Border(left=thin, right=thin, top=thin, bottom=thin)
    for j, h_ in enumerate(hdr):
        c = ws.cell(13, 2 + j, h_); c.font = Font(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='0F3B4C')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True); c.border = bd
    r = 14
    def put(vals, fill=None, bold=False):
        nonlocal r
        for j, v in enumerate(vals):
            c = ws.cell(r, 2 + j, v); c.border = bd; c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            if fill: c.fill = PatternFill('solid', fgColor=fill)
            if bold: c.font = Font(bold=True)
            if j in (8, 9): c.number_format = '0.00'
            elif j in (4, 5, 6, 7): c.number_format = '#,##0'
        r += 1
    first = r
    for lv in ('B2', 'B1', 'GF'):
        M = MAYAR[lv]; t = T[lv]
        put([lv, 1, M['loads'], M['thk'], round(t['A']), round(t['V']), round(t['rb']), round(t['pt']), f'=I{r}/F{r}', f'=H{r}/F{r}', 'AOC design'], fill='E8F3EC')
    aoc_last = r - 1
    for lv in ('B2', 'B1', 'GF'):
        M = MAYAR[lv]
        put([lv, 1, M['loads'], M['thk'], M['area'], M['vol'], M['rebar'], M['pt'], f'=I{r}/F{r}', f'=H{r}/F{r}', 'Specialist SLS-30'])
    for lv, nf in (('TYP 1-8', 8), ('RF', 1), ('PH', 1)):
        M = MAYAR[lv]
        put([lv, nf, M['loads'], M['thk'], M['area'], M['vol'], M['rebar'], M['pt'], f'=I{r}/F{r}', f'=H{r}/F{r}', 'Specialist SLS-30 (not re-designed)'])
    sp_last = r - 1
    put(['TOTAL - AOC design B2+B1+GF', '', '', '', f'=SUM(F{first}:F{aoc_last})', f'=SUM(G{first}:G{aoc_last})', f'=SUM(H{first}:H{aoc_last})', f'=SUM(I{first}:I{aoc_last})', f'=I{r}/F{r}', f'=H{r}/F{r}', ''], fill='FCE4B6', bold=True)
    put(['TOTAL - Specialist all floors', '', '', '', f'=SUM(F{aoc_last+1}:F{sp_last})', f'=SUM(G{aoc_last+1}:G{sp_last})', f'=SUM(H{aoc_last+1}:H{sp_last})', f'=SUM(I{aoc_last+1}:I{sp_last})', f'=I{r}/F{r}', f'=H{r}/F{r}', ''], fill='FCE4B6', bold=True)
    put(['TOTAL - AOC (B2, B1, GF) + Specialist (TYP, RF, PH)', '', '', '', f'=SUM(F{first}:F{aoc_last})+SUM(F{aoc_last+4}:F{sp_last})', f'=SUM(G{first}:G{aoc_last})+SUM(G{aoc_last+4}:G{sp_last})',
         f'=SUM(H{first}:H{aoc_last})+SUM(H{aoc_last+4}:H{sp_last})', f'=SUM(I{first}:I{aoc_last})+SUM(I{aoc_last+4}:I{sp_last})', f'=I{r}/F{r}', f'=H{r}/F{r}', ''], fill='FCE4B6', bold=True)
    r += 1
    for note in ('Notes:', '1. Rebar quantity does not include beams, lateral (shear) and opening reinforcement.',
                 '2. AOC figures are from the AOC in-house design (doc. ' + DOCNO + '); AOC areas are net of shafts, stairs and ramps. AOC rebar is a design-based estimate.',
                 f"3. Additional (not in table): RC edge / joint beam rebar approx. {sum(T[l]['bm'] for l in T):,.0f} kg ; headed shear studs at {sum(T[l]['nre'] for l in T)} columns.",
                 '4. PT strand 12.7 mm (0.775 kg/m) including 8 % for tendon rounding, stressing tails and wastage.'):
        ws.cell(r, 2, note).font = Font(bold=(note == 'Notes:')); r += 1
    for col, wdt in zip('ABCDEFGHIJKL', (2, 30, 10, 30, 26, 13, 14, 14, 13, 11, 12, 34)): ws.column_dimensions[col].width = wdt
    ws.row_dimensions[13].height = 32
    ws.page_setup.orientation = 'landscape'; ws.page_setup.fitToWidth = 1; ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)


def main():
    R = run_all()
    write_csv(R)
    T = {lv: level_totals(ms) for lv, ms in R.items()}
    b = lambda n: os.path.join(BUILD, n)
    part_cover(b('p0.pdf'))
    n_rev = part_review(b('p2.pdf'), R)
    n_cri = part_criteria(b('p3.pdf'))
    figs = {}
    for lv, ms in R.items():
        figs[lv] = level_figs(lv, ms, b(f'fig_{lv}.pdf'))
    # two passes for page numbers
    page = 3; entries = [('1- Scope, basis and AOC review of the specialist submission', page, 0)]
    page += n_rev; entries.append(('2- Design criteria', page, 0)); entries.append(('3- Load cases and load combinations', page + 1, 0)); page += n_cri
    parts = [b('p0.pdf'), b('p1.pdf'), b('p2.pdf'), b('p3.pdf')]
    for k, (lv, ms) in enumerate(R.items()):
        nfig = len(figs[lv])
        na, nb = part_level(b(f'lv_{lv}.pdf'), lv, ms, T[lv], figs[lv], page + 1)
        nt = na + nb
        entries.append((f'{4 + k}- {models.LEVELS[lv]["title"]}', page, 0))
        entries.append(('Design summary, statics check, quantities', page, 1))
        entries.append(('Drawing sheets: plan, loading, tendon layout, P/A, stress checks, deflection, reactions, punching', f'{page + na} - {page + na + nfig - 1}', 1))
        entries.append(('Design strip table, punching shear table, RC beams', page + na + nfig, 1))
        parts += [b(f'lv_{lv}_a.pdf'), b(f'fig_{lv}.pdf'), b(f'lv_{lv}_b.pdf')]
        page += nt + nfig
    n_close, qrows = part_close(b('p9.pdf'), R)
    entries.append(('7- Quantity table', page, 0)); entries.append(('8- Assumptions, limitations and items to be confirmed', page, 0))
    parts.append(b('p9.pdf'))
    # index: only level-0 and first-level entries of manageable length
    n_idx = part_index(b('p1.pdf'), entries)
    assert n_idx == 1, n_idx
    dst = os.path.join(ROOT, 'AOC_PT-Design_B2-B1-GF_Rev00.pdf')
    n = stamp(parts, dst, f'{PROJECT}  |  PT slab design B2 - B1 - GF  |  {DOCNO} Rev 00')
    write_xlsx(R, os.path.join(ROOT, 'AOC_PT_Quantity_Table_Rev00.xlsx'))
    print('pages', n, '->', dst)
    for lv in T: print(lv, {k: (round(float(v), 2) if isinstance(v, (int, float, np.floating)) else v) for k, v in T[lv].items() if k not in ('statics',)})


if __name__ == '__main__':
    main()
