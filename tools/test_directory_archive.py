import gzip
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest

from directory_archive import pack, restore


class DirectoryArchiveTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.archive = self.root / "a7f2"
        self.destination = self.root / "restored"

    def test_round_trip(self):
        (self.source / "nested" / "empty").mkdir(parents=True)
        (self.source / "nested" / "script.py").write_bytes(b"print('hello')\n")
        (self.source / "nested" / "script.py").chmod(0o755)
        (self.source / ".hidden").write_bytes(b"hidden")
        (self.source / "image.png").write_bytes(bytes(range(256)) * 1024)
        (self.source / "no extension").touch()
        (self.source / "name \u00e9.txt").write_bytes(b"\xff\x00")
        (self.source / "link").symlink_to("nested/script.py")
        os.link(self.source / "image.png", self.source / "copy.png")
        timestamp = 1700000000
        os.utime(self.source / "image.png", (timestamp, timestamp))

        pack(self.source, self.archive)
        restore(self.archive, self.destination)

        self.assertEqual(self.archive.suffix, "")
        for original in self.source.rglob("*"):
            restored = self.destination / original.relative_to(self.source)
            if original.is_symlink():
                self.assertTrue(restored.is_symlink())
                self.assertEqual(os.readlink(original), os.readlink(restored))
            elif original.is_dir():
                self.assertTrue(restored.is_dir())
            else:
                self.assertEqual(original.read_bytes(), restored.read_bytes())
        self.assertEqual(
            (self.destination / "nested/script.py").stat().st_mode & 0o777, 0o755,
        )
        self.assertEqual((self.destination / "image.png").stat().st_mtime, timestamp)
        self.assertEqual(
            (self.destination / "image.png").stat().st_ino,
            (self.destination / "copy.png").stat().st_ino,
        )

    def test_existing_paths_are_not_overwritten(self):
        self.archive.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            pack(self.source, self.archive)
        self.assertEqual(self.archive.read_bytes(), b"keep")
        self.destination.mkdir()
        with self.assertRaises(FileExistsError):
            restore(self.archive, self.destination)

    def test_archive_inside_source_is_rejected(self):
        with self.assertRaises(ValueError):
            pack(self.source, self.source / "archive")
        self.assertEqual(list(self.source.iterdir()), [])

    def test_external_symlink_is_rejected(self):
        (self.source / "escape").symlink_to("../outside")
        with self.assertRaises(tarfile.FilterError):
            pack(self.source, self.archive)
        self.assertFalse(self.archive.exists())

    def test_special_files_are_rejected(self):
        os.mkfifo(self.source / "pipe")
        with self.assertRaises(ValueError):
            pack(self.source, self.archive)
        self.assertFalse(self.archive.exists())

    def test_corruption_does_not_publish_destination(self):
        (self.source / "file.txt").write_bytes(b"content")
        pack(self.source, self.archive)
        data = bytearray(self.archive.read_bytes())
        data[-8] ^= 1
        self.archive.write_bytes(data)
        with self.assertRaises(gzip.BadGzipFile):
            restore(self.archive, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertFalse(list(self.root.glob(".restore-*")))

    def test_unsafe_archive_paths_are_rejected(self):
        for name in ("../escaped.txt", "/escaped.txt"):
            with self.subTest(name=name):
                with tarfile.open(self.archive, "w:gz") as archive:
                    info = tarfile.TarInfo(name)
                    info.size = 1
                    archive.addfile(info, io.BytesIO(b"x"))
                with self.assertRaises(tarfile.FilterError):
                    restore(self.archive, self.destination)
                self.assertFalse(self.destination.exists())
                self.assertFalse((self.root / "escaped.txt").exists())

    def test_invalid_archive_does_not_publish_destination(self):
        self.archive.write_bytes(b"not an archive")
        with self.assertRaises(gzip.BadGzipFile):
            restore(self.archive, self.destination)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
