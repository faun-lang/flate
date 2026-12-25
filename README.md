# flate

DEFLATE, zlib, gzip and zip for [Faun](https://github.com/faun-lang/faun):
compress and decompress data, and read and write archives.

The [documentation](https://faun-lang.github.io/flate/) lists the API, with
examples. [`examples/gzip.fn`](examples/gzip.fn) is a small `gzip`, and
[`examples/zip.fn`](examples/zip.fn) and [`examples/unzip.fn`](examples/unzip.fn)
make and extract archives.

## Which to use

- **Gzip** for a file, or an HTTP body.
- **Zip** for several files, or files that people open on their own computers.
- **Zlib** where a format has it, as PNG does.
- **Deflate** only inside a format that has its own checksum. Alone it cannot
  tell that it was damaged.

For data that only your own programs read,
[zstd](https://github.com/faun-lang/zstd) is usually smaller.

## Decisions

- **The format is an argument,** since the three differ only in what surrounds
  the same data. It is never guessed: the text `x^` is also a zlib header.
- **A level is a name, not a number.** From 1 to 9 most levels differ little,
  and a number means something else in each library. There are four, for the
  four reasons to choose one.
- **Everything is checked.** A wrong checksum or size and bytes left over are
  errors. Where data goes on after the stream, `decompress_prefix` returns the
  rest.
- **Untrusted input needs a limit.** A small input can decompress to a thousand
  times its size, so `decompress_with_limit` stops at the number of bytes that
  you choose.
- **A path in an archive cannot lead outside.** `unzip` rejects an archive with
  an absolute path or a `..`, and one whose entries share bytes, as they do in
  one built to fill a disk. A program that writes entries to a disk must still
  decide what to do with links.
- **Entries are decompressed when their data is asked for.** Listing a large
  archive is cheap, one damaged entry does not hide the others, and an entry
  moves to another archive without being compressed again.
- **The same input gives the same output.** No time is written unless you set
  one.

The library takes and returns whole values, so it does not stream data larger
than memory. It also leaves out preset dictionaries, encrypted archives, and
zip's other compression methods, which few files have.

The levels are those of .NET's
[CompressionLevel](https://learn.microsoft.com/dotnet/api/system.io.compression.compressionlevel).
Decompressing an entry only when its data is read follows Rust's
[zip](https://docs.rs/zip).

## Beside Rust's crates

The time this library takes as a multiple of the time that
[flate2](https://docs.rs/flate2) takes with its default backend, or
[zip](https://docs.rs/zip) for archives, so below 1 is faster. The
[benchmarks](https://github.com/faun-lang/benchmarks) repository has the
programs, in `libraries/flate`.

| Work                 | Server log | Words | Image rows |
| -------------------- | ---------: | ----: | ---------: |
| Decompress           |       1.2x |  1.3x |       1.2x |
| Compress, `Fastest`  |       2.1x |  2.6x |       1.9x |
| Compress, `Default`  |       0.9x |  1.2x |       1.3x |
| Compress, `Smallest` |       1.0x |  1.2x |       1.6x |
| Read an archive      |       1.6x |       |            |
| Write an archive     |       1.0x |       |            |

The log and the words are 4% and 8% smaller from `Fastest` than from flate2's
level 1, which searches less. The log is 6% larger from `Default` than from
level 6. The other sizes differ by about 1% or less.

## How to add to your project

Each [release](https://github.com/faun-lang/flate/releases)'s notes give the
line to add to your package's `uses`.

## Releasing

Push a version tag. The release workflow tests the library, bundles it,
publishes the bundle on the tag's release, and publishes the documentation to
GitHub Pages. A breaking change raises the minor version, and anything else the
patch version.

## License

[Zero-Clause BSD](LICENSE), as Faun is.
