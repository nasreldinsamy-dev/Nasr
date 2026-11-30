"""Adds the AOC logo to every page of the specialist (Mayar) submission - content is otherwise unchanged."""
import io, os, sys
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import mm

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(HERE, '..', 'assets', 'aoc_logo.png')
LETTER = os.path.join(HERE, '..', 'assets', 'aoc_letterhead.png')
NAVY = colors.HexColor('#0f3b4c')


def stamp(src, dst, mode):
    r = PdfReader(src); w = PdfWriter(); n = len(r.pages)
    for i, pg in enumerate(r.pages):
        W = float(pg.mediabox.width); Hh = float(pg.mediabox.height)
        rot = int(pg.get('/Rotate', 0) or 0)
        buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(W, Hh))
        if mode == 'table':                       # quantity table: letterhead band in the free strip above the table
            bw = 300
            c.drawImage(LETTER, 18, Hh - 8 - bw * 183 / 1015, width=bw, height=bw * 183 / 1015, mask='auto')
        elif W < Hh:                              # portrait report pages: logo only, in a free corner of the header
            s = 12 * mm
            x = (W - 14 * mm - s) if W > 600 else 28
            c.drawImage(LOGO, x, Hh - 30 - s * 162 / 148, width=s, height=s * 162 / 148)
        else:                                     # landscape ADAPT sheets: logo block in the free right margin
            s = 0.062 * W
            x = W * 0.905; y = Hh * 0.30
            c.drawImage(LOGO, x, y, width=s, height=s * 162 / 148)
            c.setFont('Helvetica-Bold', 5.5); c.setFillColor(NAVY)
            c.drawCentredString(x + s / 2, y - 7, 'ARCHITECTURAL OASIS')
            c.drawCentredString(x + s / 2, y - 13.5, 'CONTRACTING CO.')
        c.showPage(); c.save(); buf.seek(0)
        pg.merge_page(PdfReader(buf).pages[0]); w.add_page(pg)
    for p in w.pages: p.compress_content_streams()
    w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    with open(dst, 'wb') as f: w.write(f)
    return n


if __name__ == '__main__':
    print(stamp(sys.argv[1], sys.argv[2], sys.argv[3]))
