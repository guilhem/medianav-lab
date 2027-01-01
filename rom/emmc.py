# SPDX-License-Identifier: MIT
"""Build a disposable eMMC from trusted, offline files without mounting it."""

import filecmp
import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile
from pathlib import Path

MIB = 1 << 20
CARDS = ("Storage Card", "Storage Card2", "Storage Card3", "Storage Card4")
PROGRAMS = ("UpgradeManager.exe", "MicomManager.exe", "AppMain.exe")


def tool(disk, name, *args, data=None):
    # GetOEMCP() on the tested CE image returns 437. mtools defaults to 850.
    try:
        subprocess.run([name, *args], cwd=disk.parent, check=True, timeout=600,
                       env={**os.environ, "LC_ALL": "C.UTF-8", "DEFAULT_CODEPAGE": "437",
                            "MTOOLS_NO_VFAT": "0"},
                       stdin=subprocess.DEVNULL if data is None else None, input=data,
                       stdout=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{name} timed out while preparing storage") from error


def chs(sector):
    """Cylinder, head and sector with 255 heads and 63 sectors, below cylinder 1024."""
    cylinder, sector = divmod(sector, 255 * 63)
    head, sector = divmod(sector, 63)
    return bytes((head, sector + 1 | cylinder >> 2 & 0xC0, cylinder & 0xFF))


def write_mbr(disk, layout):
    """Write up to four FAT32 LBA partitions, given as (start, sectors), as sfdisk does."""
    if not 1 <= len(layout) <= 4 or any(start + sectors > 1024 * 255 * 63
                                        for start, sectors in layout):
        raise ValueError("expected one to four partitions below cylinder 1024")
    table = b"".join(
        struct.pack("<B3sB3sII", 0, chs(start), 0x0C, chs(start + sectors - 1), start, sectors)
        for start, sectors in layout)
    with disk.open("r+b") as stream:
        stream.seek(440)  # Random disk identifier, two zero bytes, then the table.
        stream.write(os.urandom(4) + bytes(2) + table.ljust(64, b"\0") + b"\x55\xaa")


def format_disk(directory, sizes):
    """Create a sparse 4 GiB disk. Sizes are in MiB, with 1 MiB for the MBR."""
    tools = ("mformat", "mcopy", "mmd")
    missing = [name for name in tools if not shutil.which(name)]
    if missing:
        raise ValueError(f"missing storage tools in PATH: {', '.join(missing)}")
    if min(sizes) < 64 or sum(sizes) > 4095:
        raise ValueError("storage does not fit the 4 GiB lab eMMC")
    disk = directory.resolve() / "emmc.img"
    with disk.open("xb") as stream:
        stream.truncate(4 << 30)

    start = 2048
    layout = []
    for size in sizes:
        sectors = size * 2048
        layout.append((start, sectors))
        start += sectors
    write_mbr(disk, layout)
    partitions = []
    for index, (start, sectors) in enumerate(layout, 1):
        partition = f"{disk.name}@@{start * 512}"
        # CE can alias different partitions with the same FAT volume label.
        tool(disk, "mformat", "-i", partition, "-F", "-H", str(start), "-T", str(sectors),
             "-v", f"LAB{index}", "::")
        partitions.append(partition)
    return disk, partitions


def inventory(root):
    """Include empty directories. Reject links and ambiguous FAT names."""
    entries = {}
    pending = [root]
    while pending:
        parent = pending.pop()
        if not stat.S_ISDIR(parent.lstat().st_mode):
            raise ValueError(f"expected a real directory: {parent}")
        names = set()
        for path in parent.iterdir():
            name = path.name
            name.encode("utf-8")  # reject undecodable host names before calling mtools
            if (name.casefold() in names or name.endswith((" ", "."))
                    or re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
                    or re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)", name)):
                raise ValueError(f"ambiguous or unsupported FAT name: {path!r}")
            names.add(name.casefold())
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
                size = None
            elif stat.S_ISREG(info.st_mode):
                size = info.st_size
            else:
                raise ValueError(f"refusing link or special file: {path!r}")
            entries[path.relative_to(root)] = size
    return entries


def fat_name(name):
    # Mixed case asks mtools for a Unicode entry when the 8.3 form loses accents.
    if not name.isascii() and re.fullmatch(r"[^. ]{1,8}(\.[^. ]{1,3})?", name):
        try:
            name.upper().encode("cp437")
        except UnicodeEncodeError:
            if not any(c.isalpha() and c.lower() != c.upper() for c in name if not c.isascii()):
                return name
            mixed = name.title()
            if mixed.lower() != name.lower() or not any(
                part != part.lower() and part != part.upper() for part in mixed.split(".")
            ):
                raise ValueError(f"cannot preserve short FAT name: {name!r}")
            return mixed
    return name


def copy_tree(disk, partition, source, tree):
    # Reserve literal 8.3 names such as FILE~1.TXT before mtools creates aliases.
    groups = {}
    for path, size in tree.items():
        key = (path.parent.parts, "~" not in path.name, size is None)
        groups.setdefault(key, []).append((path, fat_name(path.name)))
    for (parts, _, folder), paths in sorted(groups.items()):
        # mtools treats brackets in existing path components as wildcards.
        target = "::/" + "".join(part.replace("[", "[[]") + "/" for part in parts)
        for offset in range(0, len(paths), 128):
            batch = paths[offset:offset + 128]
            if folder:
                tool(disk, "mmd", "-i", partition, "-D", "s", *(target + name for _, name in batch))
                continue
            files = []
            for path, name in batch:
                if name != path.name:
                    tool(disk, "mcopy", "-i", partition, "-Qm", "-D", "s", source / path, target + name)
                else:
                    files.append(source / path)
            if files:
                tool(disk, "mcopy", "-i", partition, "-Qm", "-D", "s", *files, target)


def verify(source, tree, copy):
    """FAT can uppercase accented letters in short names. Check every byte."""
    recovered = inventory(copy)
    names = {str(p).lower(): p for p in recovered}
    if len(names) != len(recovered) or len(recovered) != len(tree):
        raise ValueError(f"{source.name} entry count changed in the FAT round trip")
    changes = 0
    for path, size in tree.items():
        target = names.pop(str(path).lower(), None)
        if target is None or recovered[target] != size or (
            size is not None and not filecmp.cmp(source / path, copy / target, shallow=False)
        ):
            raise ValueError(f"{source.name} changed in the FAT round trip at {path!r} "
                             "(the guest uses code page 437 for short names)")
        changes += path != target
    if inventory(source) != tree:
        raise ValueError(f"{source.name} changed while copying")
    if changes:
        print(f"{source.name}: FAT letter case changes={changes}")


def from_folders(directory: Path, root: Path) -> Path:
    """Map the four named volumes by position, even when some are absent."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("--storage needs a real directory")
    root = root.resolve()
    present = {p.name for p in root.iterdir()}
    if CARDS[0] not in present:
        raise ValueError("--storage needs a Storage Card directory")
    extra = present.difference(CARDS)
    if any(entry.casefold() == card.casefold() for entry in extra for card in CARDS):
        raise ValueError(f"--storage volume folder names must match {CARDS}")
    if extra:
        print(f"Ignoring {len(extra)} unrelated top-level entries")
    if any(directory.resolve().is_relative_to(root / card) for card in CARDS):
        raise ValueError("the temporary disk cannot be inside the backup volumes")

    trees = [inventory(root / card) if card in present else {} for card in CARDS]
    totals = [sum(n for n in tree.values() if n is not None) for tree in trees]
    # Allow for FAT tables, directory entries and partly used clusters.
    sizes = [max(64, 32 + (n + 4096 * len(tree)) // MIB) for n, tree in zip(totals, trees)]
    if sum(sizes) > 4095:
        raise ValueError("storage does not fit the 4 GiB lab eMMC")
    if shutil.disk_usage(directory).free < sum(totals) + max(totals) + 64 * MIB:
        raise ValueError("not enough free space for the lab eMMC and verification copy")
    sizes[-1] += 4095 - sum(sizes)
    disk, partitions = format_disk(directory, sizes)
    for card, partition, tree, total in zip(CARDS, partitions, trees, totals):
        source = root / card
        if tree:
            copy_tree(disk, partition, source, tree)
            with tempfile.TemporaryDirectory(dir=disk.parent) as scratch:
                copy = Path(scratch)
                tool(disk, "mcopy", "-i", partition, "-sQ", "::/", copy)
                verify(source, tree, copy)
        count = sum(n is not None for n in tree.values())
        status = f"files={count}, bytes={total}" if card in present else "absent, created empty"
        print(f"{card}: {status}")
    paths = {str(p).casefold() for p, n in trees[0].items() if n is not None}
    for program in PROGRAMS:
        found = f"system/{program.casefold()}" in paths
        print(f"System/{program}: {'present' if found else 'absent'}")
    return disk
