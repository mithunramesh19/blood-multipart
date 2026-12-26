"""Build real, size-matched files offline. No padding or user documents."""
from io import BytesIO
from math import isqrt
from pathlib import Path
from random import Random
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import duckdb
from docx import Document
from docx.shared import Inches
from PIL import Image
from pptx import Presentation
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def texture(pixels):
    """High-entropy RGB pixels make compressed sizes predictable."""
    side = isqrt(pixels)
    return Image.frombytes("RGB", (side, side), Random(41).randbytes(side * side * 3))


def office(document, path):
    # Rewrite the ZIP entries with fixed timestamps so a new run hashes identically.
    source = BytesIO()
    document.save(source)
    with ZipFile(source) as package, ZipFile(path, "w") as target:
        for name in package.namelist():
            target.writestr(ZipInfo(name), package.read(name), compress_type=ZIP_DEFLATED)


def generate(folder):
    for kib in (256, 2048):
        root = Path(folder) / str(kib)
        root.mkdir(parents=True, exist_ok=True)
        size = kib * 1024

        # Row counts vary by encoding to hold file size approximately constant.
        for ext, prefix, template, suffix in (
            ("csv", "id,reading\n", "{},{}\n", ""),
            ("json", "[", '{{"id":{},"reading":{}}},', "]"),
        ):
            rng = Random(41)
            with (root / f"sample.{ext}").open("w", encoding="ascii", newline="") as out:
                out.write(prefix)
                length = len(prefix)
                for i in range(size):
                    row = template.format(i, rng.getrandbits(32))
                    length += len(row)
                    if length >= size:
                        out.write(row.rstrip(",") + suffix)
                        break
                    out.write(row)
        # Two uncompressed 64-bit columns consume 16 bytes per row plus metadata.
        duckdb.sql(f"SELECT i AS id, hash(i) AS reading FROM range({size // 16}) t(i)").write_parquet(
            str(root / "sample.parquet"), compression="uncompressed"
        )

        texture(int(size / 1.18)).save(root / "sample.jpg", quality=95)
        texture(size // 3).save(root / "sample.png")

        # One image-heavy page or slide. Reserve space for the ZIP template
        # and ReportLab's default ASCII85 expansion in the PDF.
        for ext, overhead in (("docx", 37000), ("pptx", 29000)):
            picture = BytesIO()
            texture((size - overhead) // 3).save(picture, format="PNG")
            picture.seek(0)
            if ext == "docx":
                doc = Document()
                doc.add_picture(picture, width=Inches(5))
            else:
                doc = Presentation()
                slide = doc.slides.add_slide(doc.slide_layouts[6])
                slide.shapes.add_picture(picture, Inches(1), Inches(1), width=Inches(5))
            office(doc, root / f"sample.{ext}")

        pdf = Canvas(str(root / "sample.pdf"), invariant=1)
        pdf.drawImage(ImageReader(texture(size * 4 // 15)), 72, 72, 360, 360)
        pdf.save()


if __name__ == "__main__":
    generate(sys.argv[1])
