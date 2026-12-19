"""Read archived triangular VTU fields in pure Python. Adapted from TLaser cae_fields.read_vtu; no Elmer runtime dependency."""
import base64
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np


def read_vtu(path):
    raw = Path(path).read_bytes()
    start = raw.find(b"<AppendedData")
    payload = None
    if start >= 0:
        header = raw[:start] + b"</VTKFile>"
        end_tag = raw.index(b">", start) + 1
        content = raw[end_tag:raw.rindex(b"</AppendedData>")].lstrip()
        if not content.startswith(b"_"):
            raise ValueError("Missing appended VTU sentinel")
        content = content[1:]
        payload = base64.b64decode(content) if b'encoding="base64"' in raw[start:end_tag] else content
    else:
        header = raw
    root = ET.fromstring(header)
    if root.get("compressor"):
        raise ValueError("Compressed VTU is unsupported; export uncompressed Elmer VTU.")
    endian = ">" if root.get("byte_order") == "BigEndian" else "<"
    header_type = np.dtype(endian + ("u8" if root.get("header_type") == "UInt64" else "u4"))
    types = {"Float64": "f8", "Float32": "f4", "Int32": "i4", "Int64": "i8", "UInt8": "u1"}

    def array(node):
        dtype = np.dtype(endian + types[node.get("type")])
        if node.get("format", "ascii") == "ascii":
            values = np.fromstring(node.text or "", sep=" ", dtype=dtype)
        else:
            if node.get("format") == "appended":
                if payload is None:
                    raise ValueError("Missing VTU payload")
                data = payload[int(node.get("offset")):]
            elif node.get("format") == "binary":
                data = base64.b64decode(node.text or "")
            else:
                raise ValueError("Unsupported VTU encoding")
            count = int(np.frombuffer(data[:header_type.itemsize], dtype=header_type)[0])
            if count > len(data)-header_type.itemsize:
                raise ValueError("Truncated VTU array")
            values = np.frombuffer(data[header_type.itemsize:header_type.itemsize+count], dtype=dtype).copy()
        components = int(node.get("NumberOfComponents", "1"))
        return values.reshape(-1, components) if components > 1 else values

    piece = root.find(".//Piece")
    points = array(piece.find("Points/DataArray"))
    cells = {node.get("Name"): array(node) for node in piece.findall("Cells/DataArray")}
    triangles, previous = [], 0
    for offset, kind in zip(cells["offsets"], cells["types"]):
        vertices = cells["connectivity"][previous:offset]
        if kind == 5 and len(vertices) == 3:
            triangles.append(vertices)
        previous = offset
    fields = {node.get("Name").lower(): array(node) for node in piece.findall("PointData/DataArray")}
    if not triangles or not np.isfinite(points).all():
        raise ValueError("Expected a finite triangular mesh")
    return points, np.asarray(triangles, dtype=int), fields

