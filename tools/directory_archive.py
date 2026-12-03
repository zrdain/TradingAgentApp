#!/usr/bin/env python3
"""Pack a directory into an extensionless archive, or restore an archive."""

import argparse
import gzip
import os
from pathlib import Path
import sys
import tarfile
import tempfile


def require_safe_extraction():
    if not hasattr(tarfile, "data_filter"):
        raise RuntimeError("Python 3.12 or newer is required for safe extraction.")


def pack(source: Path, output: Path):
    require_safe_extraction()
    source = source.expanduser().resolve(strict=True)
    output = output.expanduser().absolute()
    if not source.is_dir():
        raise ValueError(f"Source is not a directory: {source}")
    if output.resolve().is_relative_to(source):
        raise ValueError("The archive must be outside the source directory.")
    if os.path.lexists(output):
        raise FileExistsError(f"Archive already exists: {output}")

    def add_entry(archive, path):
        name = path.relative_to(source).as_posix()
        info = archive.gettarinfo(str(path), arcname=name)
        if info is None or not (
            info.isfile() or info.isdir() or info.issym() or info.islnk()
        ):
            raise ValueError(f"Unsupported filesystem entry: {path}")
        # Reject links that the safe restore filter would refuse.
        tarfile.data_filter(info, str(source))
        if info.isfile():
            with path.open("rb") as contents:
                archive.addfile(info, contents)
        else:
            archive.addfile(info)
        if info.isdir():
            with os.scandir(path) as entries:
                children = sorted((Path(entry.path) for entry in entries))
            for child in children:
                add_entry(archive, child)

    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".archive-") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w|", format=tarfile.PAX_FORMAT) as archive:
                add_entry(archive, source)
        raw.flush()
        os.fsync(raw.fileno())
        # Publish without replacing an existing file, even if created concurrently.
        os.link(raw.name, output)
    return output


def restore(archive_path: Path, destination: Path):
    require_safe_extraction()
    archive_path = archive_path.expanduser().absolute()
    destination = destination.expanduser().absolute()
    if os.path.lexists(destination):
        raise FileExistsError(f"Destination already exists: {destination}")

    def safe_member(member, target):
        if member.name.startswith("/"):
            raise tarfile.AbsolutePathError(member)
        return tarfile.data_filter(member, target)

    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".restore-") as staging:
        tree = Path(staging) / "tree"
        tree.mkdir()
        with gzip.open(archive_path, "rb") as compressed:
            with tarfile.open(fileobj=compressed, mode="r|") as archive:
                archive.extractall(tree, filter=safe_member)
            # Tar stops at its end marker; drain gzip to verify its CRC and length.
            while compressed.read(1024 * 1024):
                pass
        # Reserve the destination atomically; never replace a pre-existing path.
        destination.mkdir()
        try:
            os.rename(tree, destination)
        except OSError:
            destination.rmdir()
            raise
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack_parser = commands.add_parser("pack", help="Create a compressed binary archive")
    pack_parser.add_argument("output", type=Path, help="Output filename (no extension needed)")
    pack_parser.add_argument(
        "--source", type=Path, default=Path("~/robinhood-day-agent"),
        help="Source directory (default: ~/robinhood-day-agent)",
    )
    restore_parser = commands.add_parser("restore", help="Restore into a new directory")
    restore_parser.add_argument("archive", type=Path)
    restore_parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "pack":
            result = pack(args.source, args.output)
        else:
            result = restore(args.archive, args.destination)
    except (OSError, ValueError, RuntimeError, tarfile.TarError, EOFError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"{'Created' if args.command == 'pack' else 'Restored'}: {result}")


if __name__ == "__main__":
    main()
