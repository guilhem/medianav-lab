# SPDX-License-Identifier: MIT
"""Read-only FAT32 check of volumes 1 and 4 in a synthetic eMMC image from rom/emmc.py.

check_volume() needs Python 3 and fsck.fat (dosfstools 4.2). Stop QEMU before calling it.
Running this file is the self-test, which also needs mtools.
"""
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MIB = 1 << 20


def check_volume(disk: Path) -> None:
    """Raise ValueError unless volumes 1 and 4 are consistent. Never writes to disk.

    Strict: lost clusters, a stale free-cluster count or a dirty bit fail too.
    """
    fsck = shutil.which("fsck.fat")
    if not fsck:
        raise ValueError("fsck.fat (dosfstools) is missing from PATH")
    if not stat.S_ISREG(disk.lstat().st_mode):
        raise ValueError(f"not a regular image file: {disk}")
    descriptor = os.open(disk, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as image, tempfile.TemporaryDirectory() as scratch:
        info = os.fstat(image.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"not a regular image file: {disk}")
        mbr = image.read(512)
        if len(mbr) != 512 or mbr[510:] != b"\x55\xaa":
            raise ValueError("missing MBR signature")
        entries = [struct.unpack_from("<4xB3xII", mbr, 446 + 16 * i) for i in range(4)]
        end = 1
        for kind, start, sectors in entries:
            if kind != 0x0C or start < end or not sectors:
                raise ValueError("expected four ordered, separate FAT32 LBA partitions")
            end = start + sectors
        if end * 512 > info.st_size:
            raise ValueError("partition table exceeds the image")
        for number in (1, 4):
            _, start, sectors = entries[number - 1]
            copy = Path(scratch) / f"volume{number}.img"
            image.seek(start * 512)
            with copy.open("xb") as output:  # sparse copy of the partition
                remaining = sectors * 512
                while remaining:
                    block = image.read(min(MIB, remaining))
                    if not block:
                        raise ValueError("image was truncated during the check")
                    remaining -= len(block)
                    if block.count(0) == len(block):
                        output.seek(len(block), os.SEEK_CUR)
                    else:
                        output.write(block)
                output.truncate()
            check_fats(copy, number, sectors)
            try:
                result = subprocess.run([fsck, "-n", copy], capture_output=True, text=True,
                                        errors="replace", timeout=600, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as error:
                raise ValueError(f"volume {number}: fsck.fat timed out") from error
            if result.returncode:
                raise ValueError(f"volume {number}: fsck.fat exit {result.returncode}\n"
                                 f"{result.stdout}{result.stderr}")
            copy.unlink()


def check_fats(copy, number, sectors):
    """fsck.fat accepts differing FAT copies (exit 0), so compare every byte here."""
    with copy.open("rb") as volume:
        boot = volume.read(512)
        size, cluster, reserved, fats, roots, total16 = struct.unpack_from("<HBHBHH", boot, 11)
        fat16, total, length, flags = struct.unpack_from("<H8xIIH", boot, 22)
        if (size != 512 or cluster not in (1, 2, 4, 8, 16, 32, 64, 128) or not reserved
                or fats != 2 or roots or total16 or fat16 or not length
                or not reserved + 2 * length < total <= sectors):
            raise ValueError(f"volume {number}: unsupported FAT32 boot sector")
        if flags & 0x80:
            raise ValueError(f"volume {number}: FAT mirroring is disabled")
        for offset in range(0, length * 512, MIB):
            count = min(MIB, length * 512 - offset)
            volume.seek(reserved * 512 + offset)
            first = volume.read(count)
            volume.seek((reserved + length) * 512 + offset)
            if len(first) != count or first != volume.read(count):
                raise ValueError(f"volume {number}: the two FAT copies differ")


def self_test():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rom"))
    import emmc

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        disk, partitions = emmc.format_disk(work, [64] * 4)
        payload = work / "payload"
        payload.write_bytes(b"x" * 1536)  # three 512-byte clusters
        for partition in partitions:
            emmc.tool(disk, "mcopy", "-i", partition, payload, "::/A.BIN")
            emmc.tool(disk, "mcopy", "-i", partition, payload, "::/B.BIN")

        def rejected(reason, edits, path=disk):
            """Apply (offset, bytes) edits, expect a rejection, then undo them."""
            saved = []
            with disk.open("r+b") as stream:
                for offset, data in edits:
                    stream.seek(offset)
                    saved.append((offset, stream.read(len(data))))
                    stream.seek(offset)
                    stream.write(data)
            try:
                check_volume(path)
            except ValueError as error:
                assert reason in str(error), error
            else:
                raise AssertionError(f"accepted an image with: {reason}")
            finally:
                with disk.open("r+b") as stream:
                    for offset, data in reversed(saved):
                        stream.seek(offset)
                        stream.write(data)

        def layout(number):
            with disk.open("rb") as stream:
                stream.seek(446 + 16 * (number - 1) + 8)
                base = struct.unpack("<I", stream.read(4))[0] * 512
                stream.seek(base)
                boot = stream.read(512)
                reserved, length = struct.unpack_from("<H", boot, 14)[0], struct.unpack_from("<I", boot, 36)[0]
                fats = [base + (reserved + i * length) * 512 for i in range(2)]
                stream.seek(base + (reserved + 2 * length) * 512)  # root directory, cluster 2
                root = stream.read(512)
            names = {root[i:i + 11]: i for i in range(0, 512, 32)}
            a, b = (names[name] for name in (b"A       BIN", b"B       BIN"))
            return (base, fats, base + (reserved + 2 * length) * 512 + b + 26,
                    struct.unpack_from("<H", root, a + 26)[0], struct.unpack_from("<H", root, b + 26)[0])

        check_volume(disk)
        for number in (1, 4):
            base, fats, b_start, a, b = layout(number)

            def chain(cluster, *values):
                return [(fat + 4 * cluster, struct.pack(f"<{len(values)}I", *values)) for fat in fats]

            prefix = f"volume {number}: fsck.fat"
            # B shares A's identical content and B's own clusters are released.
            rejected("share clusters", [(b_start, struct.pack("<H", a)), *chain(b, 0, 0, 0)])
            rejected("chain length is 512", chain(a, 0x0FFFFFFF, 0, 0))
            rejected("out of range", chain(a + 1, 0x0FFFFFF0))
            rejected("Circular cluster chain", chain(a + 2, a))
            rejected(prefix, chain(a + 1, 0x0FFFFFF7))  # bad cluster inside a chain
            rejected("FAT copies differ", [(fats[1] + 4000, struct.pack("<I", 0x0FFFFFFF))])
            rejected("mirroring is disabled", [(base + 40, b"\x81\0")])

        # Volumes 2 and 3 are outside the scope of this check.
        other = layout(2)[1][1] + 4000
        with disk.open("r+b") as stream:
            stream.seek(other)
            stream.write(b"\xff\xff\xff\x0f")
        before = disk.stat().st_mtime_ns
        check_volume(disk)
        assert disk.stat().st_mtime_ns == before
        (work / "link").symlink_to(disk)
        rejected("regular image file", [], work / "link")
        rejected("regular image file", [], work)
    print("permanent volume self-test passed")


if __name__ == "__main__":
    self_test()
