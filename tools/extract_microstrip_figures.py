#!/usr/bin/env python3
"""Extract Chapter 6 circuit plates. Requires: python -m pip install pymupdf."""
import hashlib
import json
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'papers/Microstrip Filters for RF-Microwave Applications.pdf'
OUT = ROOT / 'docs/textbook-study/chapter-6-circuits'
# Coordinates in PDF points; PDF pages are one-based. Circuit panels only,
# except 6.12, whose lowpass starting circuit provides transformation context.
PLATES = [
 ('fig-6-05', 182, (40, 49, 358, 373), '6.5(a,b)', 'Electric and magnetic coupling to half-wave resonators', 'signal-path'),
 ('fig-6-07', 183, (68, 325, 347, 558), '6.7(a,b)', 'Shunt series-LC and series parallel-LC notch equivalent circuits', 'equivalent-circuit'),
 ('fig-6-08', 186, (40, 429, 356, 568), '6.8', 'Five L-shaped coupled resonators', 'signal-path'),
 ('fig-6-10a', 188, (74, 49, 329, 224), '6.10(a)', 'Photograph of the fabricated L-resonator filter', 'photograph'),
 ('fig-6-11a', 189, (64, 48, 343, 124), '6.11(a)', 'Quarter-wave open stubs separated by quarter-wave unit elements', 'signal-path'),
 ('fig-6-12', 191, (42, 48, 362, 458), '6.12(a–d)', 'Lowpass-to-bandstop transformation and Kuroda intermediate networks', 'synthesis'),
 ('fig-6-13a', 195, (81, 48, 331, 257), '6.13(a)', 'Wide-band three-stub microstrip bandstop layout', 'signal-path'),
 ('fig-6-14a', 199, (81, 48, 331, 239), '6.14(a)', 'Optimum three-stub microstrip bandstop layout', 'signal-path'),
 ('fig-6-15a', 201, (76, 49, 335, 321), '6.15(a)', 'Radial-stub bias T: RF rejection in the DC bias branch', 'bias-feed'),
]

def main():
 OUT.mkdir(parents=True, exist_ok=True)
 book = pymupdf.open(SOURCE)
 collection = pymupdf.open()
 items = []
 for stem, page_no, coordinates, figure, title, role in PLATES:
  crop = pymupdf.Rect(coordinates)
  page = book[page_no - 1]
  page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=crop, alpha=False).save(OUT / f'{stem}.png')
  plate = collection.new_page(width=612, height=792)
  plate.insert_text((36, 37), f'Figure {figure} | printed p. {page_no - 12} | PDF p. {page_no}', fontsize=12)
  plate.insert_textbox(pymupdf.Rect(36, 48, 576, 95), title, fontsize=11)
  plate.show_pdf_page(pymupdf.Rect(36, 105, 576, 734), book, page_no - 1, clip=crop)
  plate.insert_text((36, 762), 'Source: Hong & Lancaster, Microstrip Filters for RF/Microwave Applications (2001).', fontsize=8)
  items.append(dict(file=f'{stem}.png', figure=figure, printed_page=page_no-12, pdf_page=page_no, crop_points=list(coordinates), title=title, role=role))
 collection.save(OUT / 'chapter-6-circuit-plates.pdf', garbage=4, deflate=True)
 (OUT / 'manifest.json').write_text(json.dumps(dict(source=str(SOURCE.relative_to(ROOT)), sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(), render_dpi=216, figures=items), indent=2)+'\n')
 print(f'Extracted {len(items)} plates to {OUT}')

if __name__ == '__main__':
 main()
