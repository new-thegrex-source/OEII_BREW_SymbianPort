#!/usr/bin/env python3
"""Unpack a BREW .bar: tools/barextract.py orcsandelves2.bar outdir
Writes <resid>_<original gzip name> (decompressed) for each resource."""
import struct, gzip, os, sys
b = open(sys.argv[1], 'rb').read(); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
ntypes = struct.unpack_from('<H', b, 6)[0]
typedir = struct.unpack_from('<I', b, 0x08)[0]
tbl, _, tblend = struct.unpack_from('<III', b, 0x10)   # entry offset table .. first entry
offs = [struct.unpack_from('<I', b, tbl + 4*i)[0] for i in range((tblend - tbl)//4)] + [len(b)]
for k in range(ntypes):
    t, first, last_rel, idx = struct.unpack_from('<HHHH', b, typedir + 8*k)
    if t != 6: continue   # 6 = binary/data blobs; type 1 = strings (unused here)
    for j in range(last_rel + 1):
        o, e = offs[idx+j], offs[idx+j+1]
        ml = struct.unpack_from('<H', b, o)[0]
        data = b[o+ml:e]; name = 'res'
        if data[:2] == b'\x1f\x8b':
            p = 10
            if data[3] & 4: p += 2 + struct.unpack_from('<H', data, p)[0]
            if data[3] & 8: name = data[p:data.index(b'\0', p)].decode()
            data = gzip.decompress(data)
        open(os.path.join(out, f'{first+j}_{name}'), 'wb').write(data)
print('ok')
