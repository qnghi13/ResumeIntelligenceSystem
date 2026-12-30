"""Small PDF files written by hand, so tests control the drawing order and hidden text."""

import io

from PIL import Image


def make_pdf(items, image=None, hidden=False, size=(600, 800), encrypted=False) -> bytes:
    """`items` are (x, y, text) drawn in this order at 10 pt. `image` fills the whole page.
    `encrypted` asks for a password that nobody has."""
    width, height = size
    drawing = f"q {width} 0 0 {height} 0 0 cm /Im0 Do Q\n" if image else ""
    mode = "3 Tr " if hidden else ""
    for x, y, text in items:
        escaped = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        drawing += f"BT /F0 10 Tf {mode}{x} {y} Td ({escaped}) Tj ET\n"
    content = drawing.encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Contents 5 0 R "
        f"/Resources << /Font << /F0 4 0 R >> {'/XObject << /Im0 6 0 R >>' if image else ''} >> "
        ">>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
    ]
    if image:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, "JPEG")
        data = buffer.getvalue()
        objects.append(
            f"<< /Type /XObject /Subtype /Image /Width {image.width} /Height {image.height} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(data)} >>"
            "\nstream\n".encode()
            + data
            + b"\nendstream"
        )

    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    total = len(objects) + 1
    secret = "ab" * 32
    lock = (
        f"/ID [<{secret}> <{secret}>] "
        f"/Encrypt << /Filter /Standard /V 1 /R 2 /P -4 /O <{secret}> /U <{secret}> >> "
        if encrypted
        else ""
    )
    return (
        out
        + (
            f"xref\n0 {total}\n0000000000 65535 f \n{table}"
            f"trailer << /Size {total} /Root 1 0 R {lock}>>\nstartxref\n{len(out)}\n%%EOF\n"
        ).encode()
    )


def blank_page(size=(600, 800)) -> Image.Image:
    return Image.new("RGB", size, "white")
