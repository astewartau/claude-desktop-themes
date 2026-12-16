"""Add the Everforest loader to Claude Desktop's app.asar.

Appends two files to the archive and points the header at them: the loader
(.vite/build/everforest.js) and a package.json whose "main" is the loader.
The loader inserts the theme into the app's windows, then starts the app's
real entry point. The rest of the archive is untouched.

Usage: python3 patch_asar.py <app.asar> <loader.js>   (patches in place, or updates the loader)
       python3 patch_asar.py --check <app.asar>        (exit 0 if patched)
"""
import hashlib
import json
import os
import re
import struct
import sys

LOADER = ".vite/build/everforest.js"
BLOCK = 4 * 1024 * 1024


def read(path):
    with open(path, "rb") as f:
        size_pickle = f.read(8)
        header_size = struct.unpack("<I", size_pickle[4:8])[0]
        header_pickle = f.read(header_size)
        json_len = struct.unpack("<i", header_pickle[4:8])[0]
        header = json.loads(header_pickle[8:8 + json_len])
        data = f.read()
    return header, data


def write(path, header, data):
    js = json.dumps(header, separators=(",", ":")).encode()
    pad = (4 - len(js) % 4) % 4
    header_pickle = struct.pack("<Ii", 4 + len(js) + pad, len(js)) + js + b"\0" * pad
    size_pickle = struct.pack("<II", 4, len(header_pickle))
    # A new file renamed over the old one: the running app keeps reading
    # the archive it opened.
    with open(path + ".tmp", "wb") as f:
        f.write(size_pickle + header_pickle + data)
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


def entry(content, offset):
    return {
        "size": len(content),
        "offset": str(offset),
        "integrity": {
            "algorithm": "SHA256",
            "hash": hashlib.sha256(content).hexdigest(),
            "blockSize": BLOCK,
            "blocks": [hashlib.sha256(content[i:i + BLOCK]).hexdigest()
                       for i in range(0, max(len(content), 1), BLOCK)],
        },
    }


def node(header, path):
    n = header
    for part in path.split("/"):
        n = n["files"][part]
    return n


def file_bytes(data, e):
    off = int(e["offset"])
    return data[off:off + e["size"]]


def main():
    if sys.argv[1] == "--check":
        header, data = read(sys.argv[2])
        pkg = json.loads(file_bytes(data, node(header, "package.json")))
        sys.exit(0 if pkg["main"] == LOADER else 1)

    asar, loader_path = sys.argv[1], sys.argv[2]
    header, data = read(asar)
    pkg = json.loads(file_bytes(data, node(header, "package.json")))
    if pkg["main"] == LOADER:
        old = file_bytes(data, node(header, LOADER)).decode()
        real = pkg.get("everforestRealMain") or re.findall(r'require\("\.\./\.\./([^"]+)"\)', old)[-1]
    else:
        real = pkg["main"]
    loader = open(loader_path, "rb").read().replace(
        b"__REAL_MAIN__", json.dumps("../../" + real).encode())
    if pkg["main"] == LOADER and file_bytes(data, node(header, LOADER)) == loader:
        print("app.asar already patched")
        return
    pkg["main"] = LOADER
    pkg["everforestRealMain"] = real
    new_pkg = json.dumps(pkg, indent=2).encode()

    data = bytearray(data)
    node(header, ".vite/build")["files"]["everforest.js"] = entry(loader, len(data))
    data += loader
    header["files"]["package.json"] = entry(new_pkg, len(data))
    data += new_pkg
    write(asar, header, bytes(data))
    print("patched app.asar")


if __name__ == "__main__":
    main()
