"""Motor ligero de dibujo vectorial PDF 1.4 usando solo la biblioteca estándar de Python."""

from __future__ import annotations

import math
import zlib

Color = tuple[float, float, float]


def hex_color(code: str) -> Color:
    """Convierte `#RRGGBB` a una tupla RGB normalizada `(0..1)`."""
    clean = code.lstrip("#")
    return (
        int(clean[0:2], 16) / 255.0,
        int(clean[2:4], 16) / 255.0,
        int(clean[4:6], 16) / 255.0,
    )


def _encode_pdf_text(text: str) -> str:
    """Codifica texto en WinAnsi (cp1252) escapando caracteres especiales de PDF."""
    safe = (
        text.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2022", "\xb7")
        .replace("\u25b2", "+")
        .replace("\u25bc", "-")
    )
    raw = safe.encode("cp1252", errors="replace")
    out: list[str] = []
    for byte in raw:
        if byte in (0x28, 0x29, 0x5C):  # ( ) \
            out.append("\\" + chr(byte))
        elif 0x20 <= byte <= 0x7E:
            out.append(chr(byte))
        else:
            out.append(f"\\{byte:03o}")
    return "".join(out)


def _approx_text_width(text: str, font: str, size: float) -> float:
    """Estima el ancho de una cadena en puntos para alinear izquierda/centro/derecha."""
    narrow = set("ilI1.,:;|!'`· ")
    wide = set("MWmw@#%ÓÚÁÉÍÑ")
    factor = 0.56 if "Bold" in font else 0.52
    total = 0.0
    for ch in text:
        if ch in narrow:
            total += 0.28
        elif ch in wide:
            total += 0.78
        elif ch.isupper():
            total += 0.66
        else:
            total += factor
    return total * size


class PdfCanvas:
    """Lienzo vectorial PDF (Letter 612x792 pt, origen en la esquina inferior izquierda)."""

    FONT_MAP = {
        "regular": "F1",  # Helvetica
        "bold": "F2",     # Helvetica-Bold
        "serif": "F3",    # Times-Roman
        "serif_bold": "F4",  # Times-Bold
    }

    def __init__(self, width: float = 612.0, height: float = 792.0) -> None:
        self.width = width
        self.height = height
        self._ops: list[str] = []

    def _fill(self, color: Color) -> str:
        return f"{color[0]:.4f} {color[1]:.4f} {color[2]:.4f} rg"

    def _stroke(self, color: Color) -> str:
        return f"{color[0]:.4f} {color[1]:.4f} {color[2]:.4f} RG"

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        fill: Color | None = None,
        stroke: Color | None = None,
        line_width: float = 1.0,
    ) -> None:
        self._ops.append("q")
        if fill:
            self._ops.append(self._fill(fill))
        if stroke:
            self._ops.append(self._stroke(stroke))
            self._ops.append(f"{line_width:.2f} w")
        self._ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        self._ops.append("B" if (fill and stroke) else ("f" if fill else "S"))
        self._ops.append("Q")

    def rounded_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        r: float,
        *,
        fill: Color | None = None,
        stroke: Color | None = None,
        line_width: float = 1.0,
    ) -> None:
        r = min(r, w / 2.0, h / 2.0)
        k = 0.5522847498 * r
        x2, y2 = x + w, y + h
        self._ops.append("q")
        if fill:
            self._ops.append(self._fill(fill))
        if stroke:
            self._ops.append(self._stroke(stroke))
            self._ops.append(f"{line_width:.2f} w")
        self._ops.extend(
            [
                f"{x + r:.2f} {y:.2f} m",
                f"{x2 - r:.2f} {y:.2f} l",
                f"{x2 - r + k:.2f} {y:.2f} {x2:.2f} {y + r - k:.2f} {x2:.2f} {y + r:.2f} c",
                f"{x2:.2f} {y2 - r:.2f} l",
                f"{x2:.2f} {y2 - r + k:.2f} {x2 - r + k:.2f} {y2:.2f} {x2 - r:.2f} {y2:.2f} c",
                f"{x + r:.2f} {y2:.2f} l",
                f"{x + r - k:.2f} {y2:.2f} {x:.2f} {y2 - r + k:.2f} {x:.2f} {y2 - r:.2f} c",
                f"{x:.2f} {y + r:.2f} l",
                f"{x:.2f} {y + r - k:.2f} {x + r - k:.2f} {y:.2f} {x + r:.2f} {y:.2f} c",
                "h",
                "B" if (fill and stroke) else ("f" if fill else "S"),
                "Q",
            ]
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        *,
        stroke: Color,
        line_width: float = 1.0,
        dash: tuple[float, float] | None = None,
    ) -> None:
        self._ops.append("q")
        self._ops.append(self._stroke(stroke))
        self._ops.append(f"{line_width:.2f} w")
        if dash:
            self._ops.append(f"[{dash[0]:.1f} {dash[1]:.1f}] 0 d")
        self._ops.append(f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")
        self._ops.append("Q")

    def bezier_path(
        self,
        start: tuple[float, float],
        curves: list[tuple[float, float, float, float, float, float]],
        *,
        stroke: Color,
        line_width: float = 2.0,
    ) -> None:
        self._ops.append("q")
        self._ops.append(self._stroke(stroke))
        self._ops.append(f"{line_width:.2f} w 1 J 1 j")
        self._ops.append(f"{start[0]:.2f} {start[1]:.2f} m")
        for x1, y1, x2, y2, x3, y3 in curves:
            self._ops.append(f"{x1:.2f} {y1:.2f} {x2:.2f} {y2:.2f} {x3:.2f} {y3:.2f} c")
        self._ops.append("S")
        self._ops.append("Q")

    def donut_ring(
        self,
        cx: float,
        cy: float,
        r_outer: float,
        r_inner: float,
        segments: list[tuple[float, Color]],
        *,
        bg_color: Color,
    ) -> None:
        """Dibuja una gráfica de dona vectorial empezando a las 12 en punto en sentido horario."""
        total = sum(val for val, _ in segments if val > 0)
        if total <= 0:
            self._ring_slice(cx, cy, r_outer, r_inner, 0.0, 2 * math.pi, bg_color)
            return

        angle = math.pi / 2.0
        for value, color in segments:
            if value <= 0:
                continue
            sweep = (value / total) * 2 * math.pi
            self._ring_slice(cx, cy, r_outer, r_inner, angle, angle - sweep, color)
            angle -= sweep

    def _ring_slice(
        self,
        cx: float,
        cy: float,
        r_outer: float,
        r_inner: float,
        start_rad: float,
        end_rad: float,
        color: Color,
    ) -> None:
        steps = max(8, int(abs(end_rad - start_rad) * 24))
        self._ops.append("q")
        self._ops.append(self._fill(color))
        for i in range(steps + 1):
            t = start_rad + (end_rad - start_rad) * (i / steps)
            px = cx + r_outer * math.cos(t)
            py = cy + r_outer * math.sin(t)
            self._ops.append(f"{px:.2f} {py:.2f} {'m' if i == 0 else 'l'}")
        for i in range(steps, -1, -1):
            t = start_rad + (end_rad - start_rad) * (i / steps)
            px = cx + r_inner * math.cos(t)
            py = cy + r_inner * math.sin(t)
            self._ops.append(f"{px:.2f} {py:.2f} l")
        self._ops.append("h f Q")

    def text(
        self,
        x: float,
        y: float,
        content: str,
        *,
        font: str = "regular",
        size: float = 10.0,
        color: Color = (0.1, 0.1, 0.1),
        align: str = "left",
    ) -> None:
        pdf_font = self.FONT_MAP.get(font, "F1")
        if align != "left":
            width = _approx_text_width(content, font, size)
            if align == "center":
                x -= width / 2.0
            elif align == "right":
                x -= width
        encoded = _encode_pdf_text(content)
        self._ops.extend(
            [
                "q",
                self._fill(color),
                "BT",
                f"/{pdf_font} {size:.2f} Tf",
                f"1 0 0 1 {x:.2f} {y:.2f} Tm",
                f"({encoded}) Tj",
                "ET",
                "Q",
            ]
        )

    def to_bytes(self) -> bytes:
        """Serializa el lienzo a bytes PDF 1.4 comprimidos con flate."""
        stream_data = "\n".join(self._ops).encode("latin-1")
        compressed = zlib.compress(stream_data, level=6)

        objects: list[bytes] = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width:.0f} {self.height:.0f}] "
                "/Resources << /Font << /F1 4 0 R /F2 5 0 R /F3 6 0 R /F4 7 0 R >> >> "
                "/Contents 8 0 R >>"
            ).encode("ascii"),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold /Encoding /WinAnsiEncoding >>",
            (
                f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
                + compressed
                + b"\nendstream"
            ),
        ]

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for idx, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(body)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for pos in offsets[1:]:
            out.extend(f"{pos:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)
