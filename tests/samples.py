"""Small sample files for the attachment tests and the smoke, made here from invented content:
a one-page PDF, a PNG, a CSV, a Markdown file, and an HTML page that must never render."""

from __future__ import annotations

import struct
import zlib


def pdf(lines: list[str] | None = None) -> bytes:
    """A valid one-page PDF (Helvetica, the text in `lines`), with a correct xref table."""
    lines = lines or ["Spring Colloquium", "Draft programme, for the committee only."]
    text = ["BT", "/F1 22 Tf", "72 720 Td", "28 TL"]
    for line in lines:
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        text.append(f"({safe}) Tj T*")
    text.append("ET")
    stream = "\n".join(text).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
        b" /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


def png(width: int = 24, height: int = 16, colour: tuple[int, int, int] = (232, 99, 77)) -> bytes:
    """A solid-colour RGB PNG."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    row = b"\x00" + bytes(colour) * width
    raw = row * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


CSV = (
    b"Session,Speaker,Room,Minutes\n"
    b"Opening,Ines Valtorre,Hall A,15\n"
    b"Keynote,Dr. Pell Okafor,Hall A,45\n"
    b"Lightning talks,Various,Hall B,30\n"
    b'"Panel: ""open"" data",Moderated by Ro Amsel,Hall B,50\n'
    b"Closing,Ines Valtorre,Hall A,10\n"
)

MARKDOWN = b"""# Programme notes

The **colloquium** runs for one day. Rooms:

- Hall A, for the keynote
- Hall B, for the panels

```python
print("see you there")
```

<b>raw html stays text</b>
"""

HTML = b"<!doctype html><html><body><script>alert('never runs')</script><p>Hi</p></body></html>"

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
