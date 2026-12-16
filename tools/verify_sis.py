"""Validate the single-controller OEII SISX and its nine installer payloads.
Run with OpenSSL on PATH (or set OPENSSL) for independent DSA verification.
"""
import binascii
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
SIS = ROOT / "sis"


def fields(buf, array=False):
    pos = 0
    if array:
        kind, = struct.unpack_from("<I", buf)
        pos = 4
    while pos < len(buf):
        off = pos
        if not array:
            kind, = struct.unpack_from("<I", buf, pos)
            pos += 4
        size, = struct.unpack_from("<I", buf, pos)
        pos += 4
        end = pos + size
        pos = (end + 3) & ~3
        if pos > len(buf):
            raise ValueError(f"Oversized SIS field at {off}")
        yield kind, (buf[off:pos], buf[end-size:end], off)


def child(buf, kind):
    return dict(fields(buf))[kind][1]


def decompress(blob):
    method, size = struct.unpack_from("<IQ", blob)
    raw = blob[12:] if method == 0 else zlib.decompress(blob[12:])
    if len(raw) != size:
        raise ValueError("Invalid SIS compressed field")
    return raw


def verify(package):
    raw = package.read_bytes()
    uid1, uid2, uid3, check = struct.unpack_from("<4I", raw)
    crc = binascii.crc_hqx
    if (uid1, uid2, uid3) != (0x10201A7A, 0, 0xE0E2E002) or check != crc(raw[0:12:2], 0) | (crc(raw[1:12:2], 0) << 16):
        raise ValueError("Invalid SIS UID")
    parts = dict(fields(child(raw[16:], 12)))
    for kind, checksum in [(3, 34), (30, 35)]:
        if crc(parts[kind][0], 0) != int.from_bytes(parts[checksum][1], "little"):
            raise ValueError(f"Bad CRC for field {kind}")
    control = child(decompress(parts[3][1]), 13)
    _, chain, boundary = dict(fields(control))[39]
    signed = control[:boundary]
    cert = child(child(chain, 22), 37)
    sig = child(child(chain, 2)[8:], 37)
    # SignSIS pads short DER DSA signatures to a multiple of four.
    sig = sig[:2 + sig[1]]
    openssl = os.environ.get("OPENSSL") or shutil.which("openssl")
    if openssl:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "cert.der").write_bytes(cert)
            (path / "signature.der").write_bytes(sig)
            (path / "payload").write_bytes(signed)
            subprocess.run([openssl, "x509", "-inform", "DER", "-in", "cert.der", "-noout",
                            "-pubkey", "-out", "pubkey.pem"], cwd=temp, check=True)
            subprocess.run([openssl, "dgst", "-sha1", "-verify", "pubkey.pem",
                            "-signature", "signature.der", "payload"], cwd=temp, check=True)
    else:
        print("OpenSSL unavailable. Skipped independent signature check.")
    paths = re.findall(r'^"(.+?)"-"(.+?)"', (SIS / "oe2.pkg").read_text(), re.M)
    units = list(fields(child(parts[30][1], 2), array=True))
    files = list(fields(child(units[0][1][1], 2), array=True))
    if len(units) != 1 or len(files) != len(paths) or len(files) != 9:
        raise ValueError("Unexpected installation manifest")
    for (_, (_, data, _)), (source, target) in zip(files, paths):
        payload = decompress(child(data, 3))
        if (payload != (SIS / source.replace("\\", "/")).read_bytes()
                or hashlib.sha1(payload).digest() not in signed
                or target.encode("utf-16le") not in signed):
            raise ValueError(f"Payload mismatch: {source}")
    print("SIS UIDs, both CRCs and all nine payloads match the project and signed controller.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Release/OEII.sisx")
