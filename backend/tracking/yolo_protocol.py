"""Length-prefixed JSON and BGR frames for a local, owned inference process."""
import json
import struct

MAX_HEADER = 1024 * 1024
MAX_IMAGE = 64 * 1024 * 1024


def read_exact(stream, size):
    chunks = []
    remaining = size
    while remaining:
        chunk = stream.read(remaining)
        if not chunk:
            raise EOFError("inference process pipe closed")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def read_message(stream):
    size = struct.unpack("!I", read_exact(stream, 4))[0]
    if not 0 < size <= MAX_HEADER:
        raise ValueError("invalid inference message size")
    header = json.loads(read_exact(stream, size).decode("utf-8"))
    payload_size = header.get("payload_size", 0)
    if type(payload_size) is not int or not 0 <= payload_size <= MAX_IMAGE:
        raise ValueError("invalid inference image size")
    return header, read_exact(stream, payload_size)


def write_message(stream, header, payload=b""):
    if len(payload) > MAX_IMAGE:
        raise ValueError("inference frame too large")
    header = {**header, "payload_size": len(payload)}
    encoded = json.dumps(header, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_HEADER:
        raise ValueError("inference metadata too large")
    stream.write(struct.pack("!I", len(encoded)))
    stream.write(encoded)
    stream.write(payload)
    stream.flush()
