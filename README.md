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

You always pass the format, because the formats differ only in what surrounds
the same compressed data, and guessing can go wrong. For example, the text `x^`
is also a valid zlib header.

There are four compression levels, and each has a name. Many libraries number
their levels from 1 to 9 instead, but most of those differ little, and the same
number means something else in each library.

A wrong checksum, a wrong size or extra bytes at the end are errors, except that
a gzip file may end in zeros. If more data follows the stream, use
`decompress_prefix`, which returns the rest.

A small input can decompress to a thousand times its size. For input you don't
trust, use `decompress_with_limit`, which returns an error if there are more
bytes than you allow.

`unzip` rejects an archive if a path in it is absolute or contains `..`. It also
rejects one with entries that share bytes, which is a way to build a small
archive that fills a disk. If your program writes entries to a disk, you still
have to decide what to do with links.

An entry is decompressed when you ask for its data. Listing a large archive is
cheap, you can still read the other entries if one is damaged, and you can copy
an entry to another archive without compressing it again.

zlib has a setting for filtered images, where short matches can take more bits
than the bytes they replace. This library estimates both sizes for each match
and only uses the match if it's smaller, so it doesn't need that setting.

The same input always gives the same output. The library only writes a time if
you set one.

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
programs, in `libraries/flate`. Rust is built with link-time optimization.

| Work                 | Server log | Words | Image rows |
| -------------------- | ---------: | ----: | ---------: |
| Decompress           |       1.0x |  1.4x |       1.3x |
| Compress, `Fastest`  |       2.3x |  3.3x |       3.2x |
| Compress, `Default`  |       0.7x |  1.4x |       2.1x |
| Compress, `Smallest` |       1.2x |  1.3x |       1.9x |
| Read an archive      |       1.6x |       |            |
| Write an archive     |       0.9x |       |            |

The output is not the same size. `Fastest` searches more than flate2's level 1,
and its output is 10% to 17% smaller. That of `Default` is 6% smaller for the
image rows, 4% larger for the log and the same for the words.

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
