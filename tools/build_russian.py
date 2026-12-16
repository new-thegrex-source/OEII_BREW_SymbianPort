"""Convert an OE2 ru-atlas-v1 localization PK3 to native BREW resources.

Requires Python 3 and Pillow. From the project root:
  python tools/build_russian.py <path-to-ru-RU.localization.pk3>
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import zipfile
import zlib

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
# ru-atlas-v1 shares Latin lookalikes. Slots 0xc0..0xff are in-line icons.
ALPHABET = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
SAME = dict(zip("АВЕКМНОРСТХУаеорсху", "ABEKMHOPCTXYaeopcxy"))
GLYPH = {c: ord(g) for c, g in SAME.items()}
GLYPH.update(zip((c for c in ALPHABET + ALPHABET.lower() if c not in SAME),
                 range(0x91, 0xc0)))
assert len(GLYPH) == 66 and len(set(GLYPH.values())) == 66
MOD_IDS = [0x4643c + 4*i for i in range(8)] + [0x470d8]


def encode(s):
    if "\0" in s:
        raise ValueError("Unexpected NUL in localized text")
    return bytes(GLYPH.get(c, ord(c)) for c in s)


def resource(bar, rid):
    """Read one gzip resource from the verified BREW data."""
    count, directory = struct.unpack_from("<HI", bar, 6)
    table, = struct.unpack_from("<I", bar, 0x10)
    for i in range(count):
        kind, first, span, pos = struct.unpack_from("<4H", bar, directory + i*8)
        if kind == 6 and first <= rid <= first + span:
            pos, = struct.unpack_from("<I", bar, table + 4*(pos + rid - first))
            header, = struct.unpack_from("<H", bar, pos)
            return zlib.decompress(bar[pos + header:], 31)
    raise ValueError(f"Missing BAR resource {rid}")


def tokens(s):
    return re.findall(r"%[1-6]|\\[n%]|[|\x7f-\xff]", s)


def string_table(original, strings):
    count, = struct.unpack_from("<I", original)
    if count != 21:
        raise ValueError("Expected 20 BREW string groups")
    old_offsets = struct.unpack_from("<21I", original, 4)
    offsets = [count * 4]
    groups = []
    for group, (a, b) in enumerate(zip(old_offsets, old_offsets[1:])):
        data = original[4+a:4+b].decode("latin-1").split("\0")
        localized = []
        for i, old in enumerate(data):
            key = f"strings.{group}.{i}"
            new = strings[key]
            if tokens(old) != tokens(new) or bool(old) != bool(new):
                raise ValueError(f"Changed placeholders, icons or layout in {key}")
            if group == 19 and old:
                if old.partition(",")[0] != new.partition(",")[0] or old.count(",") != new.count(","):
                    raise ValueError(f"Invalid quip record {key}")
            localized.append(encode(new))
        chunk = b"\0".join(localized)
        if len(chunk) > 32767 or not chunk.endswith(b"\0"):
            raise ValueError(f"Invalid size or end of string group {group}")
        groups.append(chunk)
        offsets.append(offsets[-1] + len(chunk))
    return struct.pack("<22I", count, *offsets) + b"".join(groups)


def glyph_mask(letter, coverage):
    """Snap subpixel accents and narrow counters to the small font grid."""
    mask = coverage.point(lambda v: 255 if v >= 120 else 0)
    if mask.size != (9, 12):
        return mask
    if letter in "ёЙй":
        # There are only two pixels above the x-height. At 4:1 reduction
        # one of the two dots and the tips of the breve can disappear.
        for x in range(9):
            mask.putpixel((x, 1), 255 if coverage.getpixel((x, 1)) >= 60 else 0)
            if letter == "ё":
                mask.putpixel((x, 2), 0)
    if letter in "Щщ":
        # The middle stroke straddles a pixel boundary. Keep one white
        # column and open up the gap on each side of the stroke.
        for y in range(1 if letter == "Щ" else 3, 7):
            mask.putpixel((3, y), 0)
            mask.putpixel((4, y), 255 if coverage.getpixel((4, y)) >= 60 else 0)
            mask.putpixel((5, y), 0)
    return mask


def font(original, png, w, h):
    """Keep the seven original rows pixel-exact, append 47 Cyrillic cells.

    Reduce only each new glyph's white mask. Restore a native one-pixel
    outline, pure white for in-game recolouring and magenta transparency.
    """
    base = Image.open(io.BytesIO(original)).convert("RGB")
    atlas = Image.open(io.BytesIO(png)).convert("RGBA")
    if base.size != (16*w, 7*h) or atlas.size != (64*w, 40*h):
        raise ValueError("Unexpected OE2 font metrics")
    out = Image.new("RGB", (w*16, h*10), (255, 0, 255))
    out.paste(base)
    ink = Image.new("L", atlas.size)
    ink.paste(atlas.getchannel("R"), mask=atlas.getchannel("A"))
    for letter, code in GLYPH.items():
        if code < 0x91:
            continue
        row, col = divmod(code - 33, 16)
        x, y = col*w, row*h
        cell = ink.crop((4*x, 4*y, 4*(x+w), 4*(y+h)))
        mask = glyph_mask(letter, cell.resize((w, h), Image.Resampling.BOX))
        if not mask.getbbox():
            raise ValueError(f"Missing Cyrillic glyph 0x{code:x}")
        out.paste((0, 0, 0), (x, y, x+w, y+h), mask.filter(ImageFilter.MaxFilter(3)))
        out.paste((255, 255, 255), (x, y, x+w, y+h), mask)
    buf = io.BytesIO()
    out.convert("P", palette=Image.Palette.ADAPTIVE, colors=256).save(buf, "BMP")
    if Image.open(buf).convert("RGB").tobytes() != out.tobytes():
        raise ValueError("Palette changed while packing font")
    return buf.getvalue()


def labels(strings):
    # Versioned header followed by Unicode U+0410..U+044F, Ё, ё and
    # zero-terminated chooser/setting labels + MOD text, see oe_lang.c.
    glyphs = encode("".join(chr(c) for c in range(0x410, 0x450)) + "Ёё")
    values = [strings["ui." + k] for k in ("language", "russian", "english", "back", "original")]
    values.extend(["Выберите язык", "Масштаб HUD"])
    values.extend(strings[f"mod.{offset:08x}"] for offset in MOD_IDS)
    return b"OER1" + glyphs + b"".join(encode(s) + b"\0" for s in values)


def build(pk3, data, output):
    bar = (data / "orcsandelves2.bar").read_bytes()
    mod = (data / "orcsandelves2.mod").read_bytes()
    with zipfile.ZipFile(pk3) as source:
        lang = json.loads(source.read("localization/ru-RU.lang"))
        if lang["language"] != "ru-RU" or lang["glyphEncoding"] != "ru-atlas-v1":
            raise ValueError("Expected a Russian ru-atlas-v1 localization")
        for ext, raw in (("bar", bar), ("mod", mod)):
            if hashlib.sha256(raw).hexdigest() != lang["sources"]["orcsandelves2." + ext]:
                raise ValueError(f"Wrong BREW {ext} version")
        strings = lang["strings"]
        resources = {
            "strings.bin": string_table(resource(bar, 1002), strings),
            "Font.bmp": font(resource(bar, 3011), source.read("ui/Font.png"), 9, 12),
            "Font_LG.bmp": font(resource(bar, 3012), source.read("ui/Font_LG.png"), 13, 17),
            "labels.bin": labels(strings),
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w") as archive:
        for name, payload in resources.items():
            archive.writestr(zipfile.ZipInfo(name), payload, zipfile.ZIP_DEFLATED, 9)
    with zipfile.ZipFile(output) as archive:
        for name, payload in resources.items():
            if archive.read(name) != payload:
                raise ValueError(f"Corrupt output file {name}")
    print(f"{output}: 20 groups, {sum(k.startswith('strings.') for k in strings)} strings,"
          f" {len(MOD_IDS)} MOD labels, 2 fonts with {len(GLYPH)} Russian letters each")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pk3", type=Path)
    parser.add_argument("--data", type=Path, default=ROOT / "gamedata")
    parser.add_argument("--output", type=Path, default=ROOT / "Release/oe2/russian.zip")
    args = parser.parse_args()
    build(args.pk3, args.data, args.output)
