"""Pure-Python stdlib PNG codec, contact-sheet stitcher, and pixel diff.

Supports 8-bit non-interlaced RGB (color type 2) and RGBA (color type 6) PNGs
with all five PNG scanline filter types using only Python's standard library.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from cutline.domain.models import CutlineError

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_DIMENSION = 16_384
MAX_PIXELS = 25_000_000
MAX_DECOMPRESSED_BYTES = MAX_PIXELS * 4 + MAX_DIMENSION
MAX_CONTACT_FRAMES = 5
GUTTER_RGBA = bytes((0x11, 0x11, 0x11, 0xFF))
HIGHLIGHT_RGBA = bytes((0xFF, 0x2D, 0x95, 0xFF))


@dataclass(frozen=True, slots=True)
class RgbaImage:
    width: int
    height: int
    pixels: bytes

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise CutlineError("INVALID_INPUT", "Image dimensions must be positive integers.")
        if self.width > MAX_DIMENSION or self.height > MAX_DIMENSION or self.width * self.height > MAX_PIXELS:
            raise CutlineError("INVALID_INPUT", f"Image dimensions {self.width}x{self.height} exceed safety limits.")
        expected = self.width * self.height * 4
        if len(self.pixels) != expected:
            raise CutlineError(
                "INVALID_INPUT",
                f"RGBA pixel buffer length {len(self.pixels)} does not match {self.width}x{self.height}x4 ({expected}).",
            )


@dataclass(frozen=True, slots=True)
class DiffResult:
    diff_ratio: float
    changed_pixels: int
    total_pixels: int
    size_mismatch: bool
    diff_png: bytes | None


def _pack_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type)
    crc = zlib.crc32(data, crc) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _unfilter_scanline(filter_type: int, raw: memoryview, prev: bytearray, bpp: int) -> bytearray:
    stride = len(raw)
    if filter_type == 0:
        return bytearray(raw)
    out = bytearray(stride)
    if filter_type == 1:
        for i in range(bpp):
            out[i] = raw[i]
        for i in range(bpp, stride):
            out[i] = (raw[i] + out[i - bpp]) & 0xFF
        return out
    if filter_type == 2:
        for i in range(stride):
            out[i] = (raw[i] + prev[i]) & 0xFF
        return out
    if filter_type == 3:
        for i in range(bpp):
            out[i] = (raw[i] + (prev[i] >> 1)) & 0xFF
        for i in range(bpp, stride):
            out[i] = (raw[i] + ((out[i - bpp] + prev[i]) >> 1)) & 0xFF
        return out
    if filter_type == 4:
        for i in range(bpp):
            # a = 0, c = 0 -> Paeth(0, b, 0) == b
            out[i] = (raw[i] + prev[i]) & 0xFF
        for i in range(bpp, stride):
            a = out[i - bpp]
            b = prev[i]
            c = prev[i - bpp]
            p = a + b - c
            pa = abs(p - a)
            pb = abs(p - b)
            pc = abs(p - c)
            if pa <= pb and pa <= pc:
                pred = a
            elif pb <= pc:
                pred = b
            else:
                pred = c
            out[i] = (raw[i] + pred) & 0xFF
        return out
    raise CutlineError("INVALID_INPUT", f"Unsupported PNG scanline filter type: {filter_type}")


def decode_png(data: bytes) -> RgbaImage:
    """Decode an 8-bit non-interlaced RGB or RGBA PNG into an RgbaImage."""
    if not isinstance(data, (bytes, bytearray, memoryview)) or len(data) < 33:
        raise CutlineError("INVALID_INPUT", "Input is too short to be a valid PNG.")
    if bytes(data[:8]) != PNG_SIGNATURE:
        raise CutlineError("INVALID_INPUT", "Invalid PNG signature.")

    pos = 8
    total_len = len(data)
    ihdr_seen = False
    iend_seen = False
    width = height = bit_depth = color_type = compression = filter_method = interlace = 0
    idat_parts: list[bytes] = []

    while pos + 12 <= total_len:
        length = struct.unpack_from(">I", data, pos)[0]
        chunk_type = bytes(data[pos + 4 : pos + 8])
        chunk_start = pos + 8
        chunk_end = chunk_start + length
        crc_end = chunk_end + 4
        if crc_end > total_len:
            raise CutlineError("INVALID_INPUT", f"Truncated PNG chunk {chunk_type!r}.")
        chunk_data = bytes(data[chunk_start:chunk_end])
        expected_crc = struct.unpack_from(">I", data, chunk_end)[0]
        actual_crc = zlib.crc32(chunk_data, zlib.crc32(chunk_type)) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise CutlineError("INVALID_INPUT", f"CRC mismatch in PNG chunk {chunk_type!r}.")
        pos = crc_end

        if chunk_type == b"IHDR":
            if ihdr_seen or length != 13:
                raise CutlineError("INVALID_INPUT", "Invalid or duplicate IHDR chunk.")
            width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(
                ">IIBBBBB", chunk_data
            )
            ihdr_seen = True
        elif chunk_type == b"IDAT":
            if not ihdr_seen:
                raise CutlineError("INVALID_INPUT", "IDAT encountered before IHDR.")
            idat_parts.append(chunk_data)
        elif chunk_type == b"IEND":
            iend_seen = True
            break

    if not ihdr_seen or not iend_seen or not idat_parts:
        raise CutlineError("INVALID_INPUT", "PNG is missing required IHDR, IDAT, or IEND chunks.")
    if width <= 0 or height <= 0 or width > MAX_DIMENSION or height > MAX_DIMENSION or width * height > MAX_PIXELS:
        raise CutlineError("INVALID_INPUT", f"PNG dimensions {width}x{height} are invalid or exceed safety limits.")
    if bit_depth != 8:
        raise CutlineError("INVALID_INPUT", f"Unsupported PNG bit depth: {bit_depth} (expected 8).")
    if color_type not in {2, 6}:
        raise CutlineError("INVALID_INPUT", f"Unsupported PNG color type: {color_type} (expected 2 RGB or 6 RGBA).")
    if compression != 0 or filter_method != 0 or interlace != 0:
        raise CutlineError(
            "INVALID_INPUT",
            f"Unsupported PNG encoding (compression={compression}, filter={filter_method}, interlace={interlace}).",
        )

    bpp = 4 if color_type == 6 else 3
    stride = width * bpp
    expected_raw_len = height * (stride + 1)

    decompressor = zlib.decompressobj()
    try:
        raw = decompressor.decompress(b"".join(idat_parts), MAX_DECOMPRESSED_BYTES + 1)
    except zlib.error as error:
        raise CutlineError("INVALID_INPUT", f"Corrupt PNG zlib stream: {error}") from error
    if len(raw) != expected_raw_len or decompressor.unconsumed_tail:
        raise CutlineError(
            "INVALID_INPUT",
            f"Decompressed PNG data size {len(raw)} does not match expected {expected_raw_len}.",
        )

    raw_view = memoryview(raw)
    prev = bytearray(stride)
    rgba = bytearray(width * height * 4)
    dst_offset = 0
    row_stride = stride + 1

    for y in range(height):
        row_start = y * row_stride
        filter_type = raw[row_start]
        recon = _unfilter_scanline(filter_type, raw_view[row_start + 1 : row_start + row_stride], prev, bpp)
        if bpp == 4:
            rgba[dst_offset : dst_offset + stride] = recon
            dst_offset += stride
        else:
            # Expand RGB -> RGBA with opaque alpha 255
            for src in range(0, stride, 3):
                rgba[dst_offset] = recon[src]
                rgba[dst_offset + 1] = recon[src + 1]
                rgba[dst_offset + 2] = recon[src + 2]
                rgba[dst_offset + 3] = 255
                dst_offset += 4
        prev = recon

    return RgbaImage(width=width, height=height, pixels=bytes(rgba))


def encode_png(image: RgbaImage) -> bytes:
    """Encode an RgbaImage into valid 8-bit RGBA PNG bytes."""
    stride = image.width * 4
    rows = bytearray((stride + 1) * image.height)
    src_view = memoryview(image.pixels)
    dst = 0
    for y in range(image.height):
        rows[dst] = 0  # Filter type 0 (None)
        dst += 1
        src = y * stride
        rows[dst : dst + stride] = src_view[src : src + stride]
        dst += stride
    ihdr = struct.pack(">IIBBBBB", image.width, image.height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=6)
    return PNG_SIGNATURE + _pack_chunk(b"IHDR", ihdr) + _pack_chunk(b"IDAT", idat) + _pack_chunk(b"IEND", b"")


def stitch_contact_sheet(frames: list[tuple[int, bytes]], *, gap_px: int = 8) -> bytes:
    """Decode up to 5 PNG frames and stitch them horizontally with a #111111 gutter."""
    if not frames:
        raise CutlineError("INVALID_INPUT", "At least one frame is required to stitch a contact sheet.")
    if gap_px < 0:
        raise CutlineError("INVALID_INPUT", "gap_px must be non-negative.")

    selected = frames[:MAX_CONTACT_FRAMES]
    decoded = [decode_png(png_bytes) for _, png_bytes in selected]
    total_width = sum(img.width for img in decoded) + gap_px * (len(decoded) - 1)
    max_height = max(img.height for img in decoded)
    if total_width > MAX_DIMENSION or max_height > MAX_DIMENSION or total_width * max_height > MAX_PIXELS:
        raise CutlineError("INVALID_INPUT", "Stitched contact sheet exceeds maximum PNG dimensions.")

    canvas = bytearray(GUTTER_RGBA * (total_width * max_height))
    canvas_stride = total_width * 4
    x_offset = 0
    for img in decoded:
        img_stride = img.width * 4
        img_view = memoryview(img.pixels)
        x_bytes = x_offset * 4
        for y in range(img.height):
            dst = y * canvas_stride + x_bytes
            src = y * img_stride
            canvas[dst : dst + img_stride] = img_view[src : src + img_stride]
        x_offset += img.width + gap_px

    return encode_png(RgbaImage(width=total_width, height=max_height, pixels=bytes(canvas)))


def compare_png_bytes(baseline: bytes, current: bytes, *, channel_tolerance: int = 8) -> DiffResult:
    """Compare two PNG byte buffers pixel-by-pixel with per-channel tolerance."""
    if channel_tolerance < 0:
        raise CutlineError("INVALID_INPUT", "channel_tolerance must be non-negative.")
    base_img = decode_png(baseline)
    curr_img = decode_png(current)

    if base_img.width != curr_img.width or base_img.height != curr_img.height:
        total = max(base_img.width * base_img.height, curr_img.width * curr_img.height)
        return DiffResult(
            diff_ratio=1.0,
            changed_pixels=total,
            total_pixels=total,
            size_mismatch=True,
            diff_png=None,
        )

    total_pixels = base_img.width * base_img.height
    if base_img.pixels == curr_img.pixels:
        return DiffResult(
            diff_ratio=0.0,
            changed_pixels=0,
            total_pixels=total_pixels,
            size_mismatch=False,
            diff_png=None,
        )

    b_px = base_img.pixels
    c_px = curr_img.pixels
    tol = channel_tolerance
    changed = 0
    diff_buf = bytearray(len(c_px))

    for i in range(0, len(c_px), 4):
        cr = c_px[i]
        cg = c_px[i + 1]
        cb = c_px[i + 2]
        ca = c_px[i + 3]
        if (
            abs(b_px[i] - cr) > tol
            or abs(b_px[i + 1] - cg) > tol
            or abs(b_px[i + 2] - cb) > tol
            or abs(b_px[i + 3] - ca) > tol
        ):
            changed += 1
            diff_buf[i : i + 4] = HIGHLIGHT_RGBA
        else:
            diff_buf[i] = cr // 3
            diff_buf[i + 1] = cg // 3
            diff_buf[i + 2] = cb // 3
            diff_buf[i + 3] = ca

    if changed == 0:
        return DiffResult(
            diff_ratio=0.0,
            changed_pixels=0,
            total_pixels=total_pixels,
            size_mismatch=False,
            diff_png=None,
        )

    diff_png = encode_png(RgbaImage(width=curr_img.width, height=curr_img.height, pixels=bytes(diff_buf)))
    return DiffResult(
        diff_ratio=changed / total_pixels,
        changed_pixels=changed,
        total_pixels=total_pixels,
        size_mismatch=False,
        diff_png=diff_png,
    )
