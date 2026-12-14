from __future__ import annotations

import struct
import zlib

import pytest

from cutline.domain.models import CutlineError
from cutline.domain.png_codec import (
    DiffResult,
    RgbaImage,
    compare_png_bytes,
    decode_png,
    encode_png,
    stitch_contact_sheet,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _encode_with_filter(
    width: int,
    height: int,
    raw_rows: list[bytes],
    *,
    color_type: int,
    filter_type: int,
) -> bytes:
    bpp = 4 if color_type == 6 else 3
    stride = width * bpp
    out = bytearray()
    prev = bytes(stride)
    for row in raw_rows:
        assert len(row) == stride
        out.append(filter_type)
        for i in range(stride):
            x = row[i]
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if filter_type == 0:
                val = x
            elif filter_type == 1:
                val = (x - a) & 0xFF
            elif filter_type == 2:
                val = (x - b) & 0xFF
            elif filter_type == 3:
                val = (x - ((a + b) >> 1)) & 0xFF
            elif filter_type == 4:
                val = (x - _paeth(a, b, c)) & 0xFF
            else:
                raise ValueError(filter_type)
            out.append(val)
        prev = row
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    idat = zlib.compress(bytes(out))
    return PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _solid_image(width: int, height: int, rgba: tuple[int, int, int, int]) -> RgbaImage:
    return RgbaImage(width=width, height=height, pixels=bytes(rgba) * (width * height))


def test_encode_decode_round_trip():
    width, height = 5, 4
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            pixels.extend(((x * 47 + y * 13) % 256, (y * 61) % 256, (x * 29 + 10) % 256, 255 - (x + y) * 10))
    image = RgbaImage(width=width, height=height, pixels=bytes(pixels))
    encoded = encode_png(image)
    assert encoded.startswith(PNG_SIGNATURE)
    decoded = decode_png(encoded)
    assert decoded == image


@pytest.mark.parametrize("filter_type", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("color_type", [2, 6])
def test_decode_all_five_scanline_filters_rgb_and_rgba(filter_type: int, color_type: int):
    width, height = 6, 5
    bpp = 4 if color_type == 6 else 3
    raw_rows: list[bytes] = []
    expected_rgba = bytearray()
    for y in range(height):
        row = bytearray()
        for x in range(width):
            r = (x * 37 + y * 53 + 17) % 256
            g = (x * 19 + y * 71 + 43) % 256
            b = (x * 89 + y * 23 + 91) % 256
            a = (x * 41 + y * 11 + 120) % 256 if bpp == 4 else 255
            row.extend((r, g, b, a) if bpp == 4 else (r, g, b))
            expected_rgba.extend((r, g, b, a))
        raw_rows.append(bytes(row))
    png = _encode_with_filter(width, height, raw_rows, color_type=color_type, filter_type=filter_type)
    decoded = decode_png(png)
    assert decoded.width == width
    assert decoded.height == height
    assert decoded.pixels == bytes(expected_rgba)


def test_decode_rejects_malformed_and_unsupported_pngs():
    with pytest.raises(CutlineError) as err:
        decode_png(b"not a png at all")
    assert err.value.code == "INVALID_INPUT"

    # Unsupported interlaced PNG
    ihdr_interlaced = struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 1)
    bad_interlace = PNG_SIGNATURE + _chunk(b"IHDR", ihdr_interlaced) + _chunk(b"IDAT", zlib.compress(b"\x00" * 16)) + _chunk(b"IEND", b"")
    with pytest.raises(CutlineError) as err2:
        decode_png(bad_interlace)
    assert err2.value.code == "INVALID_INPUT"

    # Unsupported palette color type (3)
    ihdr_palette = struct.pack(">IIBBBBB", 2, 2, 8, 3, 0, 0, 0)
    bad_color = PNG_SIGNATURE + _chunk(b"IHDR", ihdr_palette) + _chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\x00\x00")) + _chunk(b"IEND", b"")
    with pytest.raises(CutlineError) as err3:
        decode_png(bad_color)
    assert err3.value.code == "INVALID_INPUT"


def test_stitch_contact_sheet_dimensions_and_gutter():
    f1 = encode_png(_solid_image(10, 6, (255, 0, 0, 255)))
    f2 = encode_png(_solid_image(12, 10, (0, 255, 0, 255)))
    f3 = encode_png(_solid_image(8, 8, (0, 0, 255, 255)))
    stitched_bytes = stitch_contact_sheet([(0, f1), (150, f2), (350, f3)], gap_px=8)
    stitched = decode_png(stitched_bytes)
    assert stitched.width == 10 + 8 + 12 + 8 + 8
    assert stitched.height == 10

    def pixel_at(img: RgbaImage, x: int, y: int) -> tuple[int, int, int, int]:
        idx = (y * img.width + x) * 4
        return tuple(img.pixels[idx : idx + 4])  # type: ignore[return-value]

    # First frame pixel
    assert pixel_at(stitched, 0, 0) == (255, 0, 0, 255)
    # Gutter pixel between frame 1 and frame 2 is #111111
    assert pixel_at(stitched, 12, 0) == (17, 17, 17, 255)
    # Vertical padding below shorter first frame is also dark #111111
    assert pixel_at(stitched, 0, 9) == (17, 17, 17, 255)
    # Second frame pixel
    assert pixel_at(stitched, 18, 9) == (0, 255, 0, 255)
    # Third frame pixel
    assert pixel_at(stitched, 38, 0) == (0, 0, 255, 255)


def test_stitch_contact_sheet_caps_to_five_frames():
    frame = encode_png(_solid_image(4, 4, (10, 20, 30, 255)))
    stitched = decode_png(stitch_contact_sheet([(i * 100, frame) for i in range(7)], gap_px=2))
    assert stitched.width == 5 * 4 + 4 * 2
    assert stitched.height == 4


def test_compare_identical_and_tolerance_boundary():
    base = encode_png(_solid_image(4, 4, (100, 100, 100, 255)))
    same = compare_png_bytes(base, base)
    assert isinstance(same, DiffResult)
    assert same.diff_ratio == 0.0
    assert same.changed_pixels == 0
    assert same.total_pixels == 16
    assert same.size_mismatch is False
    assert same.diff_png is None

    # Within channel tolerance (delta == 8) -> unchanged
    within = encode_png(_solid_image(4, 4, (108, 92, 105, 255)))
    res_within = compare_png_bytes(base, within, channel_tolerance=8)
    assert res_within.changed_pixels == 0
    assert res_within.diff_ratio == 0.0
    assert res_within.diff_png is None

    # Exceeds channel tolerance by 1 (delta == 9) -> changed
    exceeds = encode_png(_solid_image(4, 4, (109, 100, 100, 255)))
    res_exceeds = compare_png_bytes(base, exceeds, channel_tolerance=8)
    assert res_exceeds.changed_pixels == 16
    assert res_exceeds.diff_ratio == 1.0
    assert res_exceeds.diff_png is not None


def test_compare_changed_pixel_highlights_hot_pink_over_dimmed_current():
    base_pixels = bytearray([120, 120, 120, 255] * 4)
    curr_pixels = bytearray([120, 120, 120, 255] * 4)
    # Change pixel (1, 0)
    curr_pixels[4:8] = bytes((200, 120, 120, 255))
    res = compare_png_bytes(
        encode_png(RgbaImage(2, 2, bytes(base_pixels))),
        encode_png(RgbaImage(2, 2, bytes(curr_pixels))),
        channel_tolerance=8,
    )
    assert res.changed_pixels == 1
    assert res.total_pixels == 4
    assert res.diff_ratio == pytest.approx(0.25)
    assert res.size_mismatch is False
    assert res.diff_png is not None
    diff_img = decode_png(res.diff_png)
    assert diff_img.width == 2 and diff_img.height == 2
    # Pixel (1, 0) highlighted in #ff2d95 = (255, 45, 149, 255)
    assert tuple(diff_img.pixels[4:8]) == (255, 45, 149, 255)
    # Unchanged pixel (0, 0) is dimmed compared to original 120
    assert diff_img.pixels[0] < 120


def test_compare_size_mismatch():
    a = encode_png(_solid_image(4, 4, (10, 10, 10, 255)))
    b = encode_png(_solid_image(5, 4, (10, 10, 10, 255)))
    res = compare_png_bytes(a, b)
    assert res.size_mismatch is True
    assert res.diff_ratio == 1.0
    assert res.total_pixels == 20
    assert res.changed_pixels == 20
    assert res.diff_png is None
