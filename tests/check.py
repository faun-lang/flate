"""Checks the examples against Python's zlib, gzip and zipfile, and Info-ZIP.

    tests/check.py DIRECTORY [--seed N] [--inputs N] [--corrupted N]

DIRECTORY has examples/gzip.fn, zip.fn and unzip.fn, built as gzip, zip and
unzip. The `unzip` command checks the archives too.
"""

import argparse
import datetime
import gzip
import io
import pathlib
import random
import re
import subprocess
import tempfile
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor

parser = argparse.ArgumentParser()
parser.add_argument("directory", type=pathlib.Path)
parser.add_argument("--seed", type=int, default=1)
parser.add_argument("--inputs", type=int, default=400)
parser.add_argument("--corrupted", type=int, default=2000)
options = parser.parse_args()

GZIP, ZIP, UNZIP = (
    str((options.directory / name).resolve()) for name in ("gzip", "zip", "unzip")
)
WINDOW_BITS = {"--raw": -15, "--zlib": 15, "--gzip": 31}
SOURCE = b"".join(
    path.read_bytes()
    for path in sorted(pathlib.Path(zipfile.__file__).parent.parent.glob("*.py"))
)


def run(command, data=b"", directory=None):
    done = subprocess.run(command, input=data, capture_output=True, timeout=60, cwd=directory)
    return done.returncode, done.stdout, done.stderr.decode().strip()


def arguments(container):
    return [] if container == "--gzip" else [container]


def reference(container, data):
    """What zlib reads, or None if it rejects the input or some is left."""
    out = b""
    while True:
        decoder = zlib.decompressobj(WINDOW_BITS[container])
        try:
            out += decoder.decompress(data)
        except zlib.error:
            return None
        if not decoder.eof:
            return None
        data = decoder.unused_data
        if container == "--gzip":
            data = b"" if not data.strip(b"\0") else data
        if not data:
            return out
        if container != "--gzip":
            return None


def input_of(generator):
    """Data of one of the kinds that take different paths."""
    edges = [0, 1, 2, 3, 258, 259, 32_768, 65_535, 65_536, 131_070]
    size = generator.choice(
        [generator.randrange(40), generator.randrange(3_000), generator.randrange(300_000), generator.choice(edges)]
    )
    start = generator.randrange(len(SOURCE) - size)
    kind = generator.randrange(6)
    if kind == 0:
        return generator.randbytes(size)
    if kind == 1:
        return bytes([generator.randrange(256)]) * size
    if kind == 2:
        slope = generator.random()
        weights = [2.0 ** -min(slope * byte, 60) for byte in range(256)]
        return bytes(generator.choices(range(256), weights, k=size))
    if kind == 3:
        data = bytearray(generator.randbytes(20))
        while len(data) < size:
            at = generator.randrange(max(0, len(data) - 33_000), len(data))
            data += generator.randbytes(generator.randrange(30))
            data += data[at : at + generator.choice([3, 4, 20, 300])] * generator.choice([1, 3])
        return bytes(data[:size])
    if kind == 4:
        half = SOURCE[start : start + size // 2]
        return half + generator.randbytes(size // 9) + half
    return SOURCE[start : start + size]


def written(name, container, level, data, largest=None):
    """zlib reads back what the library compresses, and so does the library."""
    status, packed, message = run([GZIP, level, *arguments(container)], data)
    if status != 0:
        return f"{name}: {message}"
    if reference(container, packed) != data:
        return f"{name}: zlib reads other data"
    if run([GZIP, "-d", *arguments(container)], packed)[:2] != (0, data):
        return f"{name}: read back as other data"
    if largest and len(packed) > largest:
        return f"{name}: {len(packed)} bytes, more than {largest}"


def compressed():
    generator = random.Random(options.seed)
    for level in "169":
        largest = len(zlib.compress(SOURCE[:2_000_000], int(level))) * 101 // 100
        yield written, f"source {level}", "--zlib", f"-{level}", SOURCE[:2_000_000], largest
    for index in range(options.inputs):
        container = generator.choice(list(WINDOW_BITS))
        level = "-" + "0169"[index % 4]
        yield written, f"input {index} {level} {container}", container, level, input_of(generator)


def read(name, container, packed, data):
    status, out, message = run([GZIP, "-d", *arguments(container)], packed)
    if (status, out) != (0, data):
        return f"{name}: status {status} {message}"


def pack(generator, container, data):
    strategy = generator.choice(
        [zlib.Z_DEFAULT_STRATEGY, zlib.Z_FIXED, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE, zlib.Z_FILTERED]
    )
    encoder = zlib.compressobj(
        generator.randrange(10), zlib.DEFLATED, WINDOW_BITS[container], generator.randint(1, 9), strategy
    )
    out = b""
    while data and generator.random() < 0.5:
        size = generator.randrange(1, len(data) + 1)
        out += encoder.compress(data[:size]) + encoder.flush(
            generator.choice([zlib.Z_SYNC_FLUSH, zlib.Z_FULL_FLUSH, zlib.Z_PARTIAL_FLUSH, zlib.Z_BLOCK])
        )
        data = data[size:]
    return out + encoder.compress(data) + encoder.flush()


def decompressed():
    generator = random.Random(options.seed)
    for index in range(options.inputs):
        container = generator.choice(list(WINDOW_BITS))
        data = input_of(generator)
        packed = pack(generator, container, data)
        if container == "--gzip" and index % 2:
            more = input_of(generator)
            file = io.BytesIO()
            with gzip.GzipFile("a.txt", "wb", mtime=index, fileobj=file) as member:
                member.write(more)
            packed, data = packed + file.getvalue() + bytes(index % 3), data + more
        yield read, f"packed {index} {container}", container, packed, data


def agree(name, container, packed):
    """Corrupted input ends with zlib's data or an error, no other way."""
    status, out, message = run([GZIP, "-d", *arguments(container)], packed)
    if status not in (0, 1):
        return f"{name}: status {status}"
    expected = reference(container, packed)
    if status == 0 and out != expected:
        return f"{name}: accepted, and zlib has {'other data' if expected else 'an error'}"
    if status == 1 and expected is not None:
        return f"{name}: rejected: {message}"


def damaged(generator, data):
    if generator.random() < 0.2:
        return data[: generator.randrange(len(data))]
    data = bytearray(data)
    for _ in range(generator.randint(1, 3)):
        data[generator.randrange(min(len(data), generator.choice([20, 100, 10**9])))] = generator.randrange(256)
    return bytes(data)


def corrupted():
    generator = random.Random(options.seed)
    packed = [
        (container, pack(generator, container, input_of(generator)[:5_000]))
        for container in WINDOW_BITS
        for _ in range(60)
    ]
    for index in range(options.corrupted):
        container, data = generator.choice(packed)
        # A window smaller than a match reaches is an error to zlib alone.
        damage = damaged(generator, data)
        if container == "--zlib" and damage[:2] != data[:2]:
            damage = data[:2] + damage[2:]
        yield agree, f"corrupted {index} {container}", container, damage


def archive(generator, index):
    """An archive that zipfile writes, and its entries."""
    file, entries = io.BytesIO(b"#!/bin/sh\n" * (index % 2)), {}
    file.seek(0, io.SEEK_END)
    with zipfile.ZipFile(file, "a") as target:
        target.comment = b"a comment" * (index % 3)
        for number in range(generator.randrange(6)):
            info = zipfile.ZipInfo(generator.choice(["é", "a b", "folder/x"]) + str(number))
            info.date_time = (1980 + index % 120, 2, 28, 23, 59, 58)
            info.compress_type = generator.choice([zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
            data = input_of(generator)[:20_000]
            with target.open(info, "w", force_zip64=generator.random() < 0.3) as entry:
                entry.write(data)
            entries[info.filename] = (info.date_time, data)
    return file.getvalue(), entries


def read_archive(name, data, entries):
    status, listing, message = run([UNZIP], data)
    lines = [
        f"File {len(content)} {datetime.datetime(*time).isoformat()}Z {path}"
        for path, (time, content) in entries.items()
    ]
    if (status, listing.decode().splitlines()) != (0, lines):
        return f"{name}: lists {listing.decode()} {message}"
    for path, (_, content) in entries.items():
        if run([UNZIP, path], data)[:2] != (0, content):
            return f"{name}: {path} has other data"


def write_archive(name, files):
    with tempfile.TemporaryDirectory() as folder:
        for path, content in files.items():
            pathlib.Path(folder, path).write_bytes(content)
        status, data, message = run([ZIP, *files], directory=folder)
        if status != 0:
            return f"{name}: {message}"
        with zipfile.ZipFile(io.BytesIO(data)) as source:
            if {path: source.read(path) for path in source.namelist()} != files:
                return f"{name}: zipfile reads other data"
        if files:
            path = pathlib.Path(folder, "out.zip")
            path.write_bytes(data)
            status, out, _ = run(["unzip", "-t", path])
            if status != 0:
                return f"{name}: Info-ZIP says {out.decode()}"


def rejected(name, data, reason):
    status, _, message = run([UNZIP], data)
    if status != 1 or not re.fullmatch(f"unzip: {reason}", message):
        return f"{name}: status {status} {message}"


def damaged_archive(name, data):
    """Damage is found, or is where neither program looks."""
    status, listing, _ = run([UNZIP], data)
    if status not in (0, 1):
        return f"{name}: status {status}"
    for line in listing.decode().splitlines():
        path = line.split(" ", 3)[3]
        status, out, _ = run([UNZIP, path], data)
        if status not in (0, 1):
            return f"{name}: {path}: status {status}"
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as source:
                content = source.read(path)
        except Exception:
            continue
        if status == 0 and out != content:
            return f"{name}: {path} has other data"


def archives():
    generator = random.Random(options.seed)
    for index in range(options.inputs // 4):
        data, entries = archive(generator, index)
        yield read_archive, f"archive {index}", data, entries
        files = {f"é {number}": input_of(generator) for number in range(index % 4)}
        yield write_archive, f"written {index}", files
        yield damaged_archive, f"damaged archive {index}", damaged(generator, data)

    for path, reason in [("../a", "InvalidPath.*"), ("/a", "InvalidPath.*"), ("a\\..\\b", "InvalidPath.*")]:
        file = io.BytesIO()
        with zipfile.ZipFile(file, "w") as target:
            target.writestr(path, b"")
        yield rejected, path, file.getvalue(), reason

    # Two entries for one file's data.
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as target:
        target.writestr("a", b"data")
        target.filelist.append(target.filelist[0])
    yield rejected, "overlap", file.getvalue(), "Overlap.*"

    # More entries than the short record at the end can count.
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as target:
        for index in range(65_536):
            target.writestr(zipfile.ZipInfo(f"{index}"), b"")
    names = "".join(f"File 0 - {index}\n" for index in range(65_536)).encode()

    def many():
        if run([UNZIP], file.getvalue())[:2] != (0, names):
            return "many entries: another list"

    yield (many,)


with ThreadPoolExecutor(4) as pool:
    failed = False
    for cases in (compressed, decompressed, corrupted, archives):
        results = [pool.submit(*case) for case in cases()]
        problems = [problem for result in results if (problem := result.result())]
        print(f"{cases.__name__}: {len(results) - len(problems)} of {len(results)} pass", flush=True)
        for problem in problems[:20]:
            print(f"  {problem[:300]}")
        failed |= bool(problems)
raise SystemExit(failed)
