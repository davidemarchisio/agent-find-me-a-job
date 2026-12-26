#!/usr/bin/env python3
"""Makes the CV file of an example person from its text. The repo holds no PDF.

Python:  pdf(text) gives the bytes of a PDF with the text, line for line.
Command: make_cv_file.py TEXT_FILE PDF_FILE

Only the Python standard library. Letters outside Windows-1252 become "?".
"""
import sys
import textwrap
import zlib

WIDTH = 90  # letters of one line
LINES = 60  # lines of one page


def pdf(text):
    lines = [part for line in text.splitlines() for part in textwrap.wrap(line, WIDTH) or [""]]
    pages = [lines[start:start + LINES] for start in range(0, len(lines), LINES)] or [[]]
    kids = " ".join(f"{4 + 2 * number} 0 R" for number in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for number, page in enumerate(pages):
        shown = b"BT /F1 10 Tf 12 TL 56 786 Td\n"
        for line in page:
            line = line.encode("cp1252", "replace")
            for sign in (b"\\", b"(", b")"):
                line = line.replace(sign, b"\\" + sign)
            shown += b"(" + line + b" ) Tj T*\n"  # the space keeps two lines apart for a reader that joins them
        packed = zlib.compress(shown + b"ET")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * number} 0 R"
                       " /Resources << /Font << /F1 3 0 R >> >> >>".encode())
        objects.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(packed), packed))
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + (b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
                  % (len(objects) + 1, table, len(objects) + 1, len(out)))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__.strip())
    with open(sys.argv[1], encoding="utf-8") as source, open(sys.argv[2], "wb") as target:
        target.write(pdf(source.read()))
