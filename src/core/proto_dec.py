"""Minimal protobuf decoder — replaces protobuf-decoder dependency."""
from typing import Dict, Any, Optional, Tuple

def _varint(data: bytes, off: int) -> Tuple[Optional[int], int]:
    r, shift = 0, 0
    while off < len(data):
        b = data[off]
        off += 1
        r |= (b & 0x7F) << shift
        if not (b & 0x80):
            return r, off
        shift += 7
        if shift > 64:
            return None, off
    return None, off

def decode_protobuf_dict(data: bytes) -> Dict[str, Any]:
    out = {}
    off = 0
    while off < len(data):
        tag, off = _varint(data, off)
        if tag is None:
            break
        wt = tag & 7
        fn = str(tag >> 3)
        if wt == 0:
            v, off = _varint(data, off)
            out[fn] = {"type": "int", "data": v}
        elif wt == 2:
            ln, off = _varint(data, off)
            if ln is None or off + ln > len(data):
                break
            raw = data[off:off+ln]
            off += ln
            try:
                out[fn] = {"type": "str", "data": raw.decode("utf-8")}
            except UnicodeDecodeError:
                nested = decode_protobuf_dict(raw)
                if nested:
                    out[fn] = {"type": "dict", "data": nested}
                else:
                    out[fn] = {"type": "bytes", "data": raw}
        elif wt == 5:
            off += 4
        elif wt == 1:
            off += 8
        else:
            break
    return out
