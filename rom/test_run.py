# SPDX-License-Identifier: MIT

import contextlib
import io
import os
import shutil
import signal
import struct
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import emmc
import run
from test_nkbin import container, records


def bootable(entry=run.ENTRY, **options):
    return container(records(**options) + [(run.ENTRY, bytes(4))], entry=entry)


class RunTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        patcher = mock.patch.object(run, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.image = self.write("nk.bin", bootable())
        self.qemu = self.write("qemu", b"#!/bin/sh\nexec sleep 30\n")
        self.qemu.chmod(0o700)

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = run.main([str(item) for item in argv])
            except SystemExit as stop:
                status = stop.code
        return status, out.getvalue(), err.getvalue()

    def boot(self, *options):
        return self.main("boot", self.image, "--qemu", self.qemu, *options)

    def leftovers(self):
        return list(self.root.glob("build/run-*"))

    def test_inspect(self):
        self.image.write_bytes(bootable(modules=("appmain.EXE",), files=("MicomManager.exe",)))
        status, out, _ = self.main("inspect", self.image)
        self.assertEqual(status, 0)
        for line in ("base: 0x80100000", "entry: 0x80100004", "modules: 1", "files: 1",
                     "AppMain.exe: present", "MicomManager.exe: present",
                     "ULC_launcher.exe: absent", "UpgradeManager.exe: absent"):
            self.assertIn(line + "\n", out)
        self.assertRegex(out, r"sha256: [0-9a-f]{64}\n")

    def test_command(self):
        qemu, kernel = Path("/q"), Path("/k")
        expected = [
            "/q", "-M", "medianav", "-no-user-config", "-nodefaults", "-display", "none",
            "-monitor", "none", "-serial", "none", "-nic", "none", "-no-reboot",
            "-kernel", "/k", "-icount", "shift=1",
            "-audio", "none,out.frequency=48000",
        ]
        self.assertEqual(run.board_command(qemu, kernel, None, False), expected)
        disk = self.write("a,snapshot=off .img", b"x")
        command = run.board_command(qemu, kernel, disk, True)
        self.assertEqual(command[command.index("-display") + 1], "sdl,show-cursor=on")
        self.assertEqual(command[-2:], [
            "-drive",
            f"if=sd,file={self.root}/a,,snapshot=off .img,format=raw,snapshot=on",
        ])

    def test_usb_is_an_independent_read_only_drive(self):
        usb = self.write("stick,readonly=off.img", b"raw")
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as vm:
            self.assertEqual(self.boot("--usb", usb, "--disk", self.image)[0], 0)
        command = vm.call_args.args[0]
        self.assertIn(f"if=none,id=stick,file={self.root}/stick,,readonly=off.img,format=raw,readonly=on",
                      command)
        self.assertIn(f"if=sd,file={self.image},format=raw,snapshot=on", command)
        self.assertIn("usb-storage,id=lab-usb,drive=stick,removable=on,bus=usb-bus.0,port=1", command)
        self.assertEqual(self.boot("--usb", os.devnull)[0], 2)

    def test_desktop_boot_flag(self):
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as vm:
            self.assertEqual(self.boot("--desktop", "--display", "--sound")[0], 0)
        command = vm.call_args.args[0]
        self.assertEqual(command[command.index("-device") + 1], "loader,addr=0xffc94,data=1,data-len=2")
        self.assertEqual(command[command.index("-display") + 1], "sdl,show-cursor=on")
        self.assertIn("sdl,out.buffer-length=10667,out.frequency=48000", command)
        self.assertIn("medianav", command)
        self.assertIn("shift=1,align=on", command)
        self.assertNotIn("-drive", command)
        self.assertEqual(self.leftovers(), [])

    def test_synthetic_microphone_does_not_enable_sound(self):
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as vm:
            self.assertEqual(self.boot("--mic-tone")[0], 0)
        command = vm.call_args.args[0]
        self.assertIn("medianav,mic-tone=on", command)
        self.assertIn("none,out.frequency=48000", command)

    def test_storage_must_be_a_regular_file(self):
        link = self.root / "link"
        link.symlink_to(os.devnull)
        for disk in (self.root, Path(os.devnull), link, self.root / "missing"):
            with self.subTest(disk=disk), mock.patch("subprocess.run") as process:
                status, _, err = self.boot("--disk", disk)
                self.assertEqual(status, 2)
                self.assertIn("error:", err)
                process.assert_not_called()
        self.assertEqual(self.leftovers(), [])

    def test_synthetic_gps_uses_only_the_machine_option(self):
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as vm:
            self.assertEqual(self.boot("--gps-sim", "--mic-tone")[0], 0)
        command = vm.call_args.args[0]
        self.assertIn("medianav,mic-tone=on,gps-sim=on", command)
        self.assertNotIn("-chardev", command)
        self.assertEqual(command[command.index("-serial") + 1], "none")
        self.assertEqual(command[command.index("-nic") + 1], "none")

    def test_gps_dashboard_only_for_demo_with_simulated_receiver(self):
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)), \
                mock.patch("run.make_demo", return_value=self.image) as make:
            self.assertEqual(self.boot("--demo", "--gps-sim")[0], 0)
            self.assertEqual(make.call_args.args[1], self.root / "build/medianav-gps.exe")
            self.assertEqual(self.boot("--demo")[0], 0)
            self.assertIsNone(make.call_args.args[1])

    def test_rejects_bad_images_and_options(self):
        with mock.patch("subprocess.run") as process:
            for data in (bootable(entry=0x80100100), b"not an image"):
                self.image.write_bytes(data)
                self.assertEqual(self.boot()[0], 2)
            self.image.write_bytes(bootable())
            for options in (
                ("--seconds", "0"), ("--seconds", "-1"), ("--seconds", "nan"),
                ("--seconds", "inf"), ("--demo", "--disk", self.image), ("-drive", "x"),
                ("--player", self.image), ("--demo", "--player", os.devnull),
                ("--storage", self.root, "--demo"), ("--storage", self.root, "--disk", self.image),
                ("--storage", self.root, "--player", self.image),
            ):
                with self.subTest(options=options):
                    self.assertEqual(self.boot(*options)[0], 2)
            process.assert_not_called()

    def test_boot_uses_an_ephemeral_kernel(self):
        seen = []

        def fake(command, timeout, env):
            kernel = Path(command[command.index("-kernel") + 1])
            self.assertEqual(env["TMPDIR"], str(kernel.parent))
            seen.append((kernel.parent.parent, kernel.read_bytes(), timeout))
            return subprocess.CompletedProcess(command, -9)

        with mock.patch("subprocess.run", fake):
            status, _, err = self.boot()
        self.assertEqual(status, 137)
        self.assertIn("status -9", err)
        self.assertEqual(seen, [(self.root / "build", run.read_image(self.image).data, None)])
        self.assertEqual(self.leftovers(), [])

    def test_interruption_removes_private_kernel(self):
        for sig in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=sig):
                self.qemu.write_text(
                    '#!/bin/sh\nprintf "%s" "$TMPDIR" > "$0.path"\n'
                    f'kill -{int(sig)} "$PPID"\nexec sleep 30\n'
                )
                result = subprocess.run(
                    [sys.executable, "-B", run.__file__, "boot", self.image, "--qemu", self.qemu],
                    timeout=5,
                )
                self.assertEqual(result.returncode, 128 + sig)
                directory = Path((self.root / "qemu.path").read_text())
                self.assertTrue(directory.name.startswith("run-"))
                self.assertFalse(directory.exists())

    def test_time_limit(self):
        status, _, err = self.boot("--seconds", "0.2")
        self.assertEqual(status, 124)
        self.assertIn("Time limit reached", err)
        self.assertEqual(self.leftovers(), [])

    def test_backup_rejects_bad_inputs_before_copying(self):
        backup = self.root / "backup"
        card = backup / "Storage Card"
        backup.mkdir()
        with mock.patch("subprocess.run") as process:
            self.assertEqual(self.boot("--storage", backup)[0], 2)
            card.symlink_to(self.root)
            self.assertEqual(self.boot("--storage", backup)[0], 2)
            card.unlink()
            card.mkdir()
            (backup / "storage card2").mkdir()
            self.assertEqual(self.boot("--storage", backup)[0], 2)
            (backup / "storage card2").rmdir()
            (card / "SYSTEM").mkdir()
            for name in ("system", "trailing.", "space ", "AUX.ini", "x:y", "b?d",
                         "bad\x01", os.fsdecode(b"\xff")):
                with self.subTest(name=name):
                    (card / name).touch()
                    self.assertEqual(self.boot("--storage", backup)[0], 2)
                    (card / name).unlink()
            link = card / "SYSTEM" / "link"
            for target in (self.image, self.root, self.root / "missing"):
                link.symlink_to(target)
                self.assertEqual(self.boot("--storage", backup)[0], 2)
                link.unlink()
            os.mkfifo(link)
            self.assertEqual(self.boot("--storage", backup)[0], 2)
            link.unlink()
            with link.open("wb") as stream:
                stream.truncate(4 << 30)
            self.assertEqual(self.boot("--storage", backup)[0], 2)
            process.assert_not_called()
        self.assertEqual(self.leftovers(), [])

    def empty_disk(self, name):
        path = self.root / name
        with path.open("wb") as stream:
            stream.truncate(4 << 30)
        return path

    def first_sector(self, path):
        with path.open("rb") as stream:
            return stream.read(512)

    def test_partition_table(self):
        disk = self.empty_disk("disk.img")
        emmc.write_mbr(disk, [(2048, 524288), (526336, 131072)])
        sector = self.first_sector(disk)
        self.assertEqual(sector[:440], bytes(440))
        self.assertEqual(sector[444:446], bytes(2))
        # Start and end are stored as head, sector, cylinder with 255 heads and 63 sectors.
        self.assertEqual(sector[446:478].hex(" "),
                         "00 20 21 00 0c c2 22 20 00 08 00 00 00 00 08 00 "
                         "00 c2 23 20 0c eb 03 28 00 08 08 00 00 00 02 00")
        self.assertEqual(sector[478:510], bytes(32))
        self.assertEqual(sector[510:], b"\x55\xaa")
        self.assertEqual(disk.stat().st_size, 4 << 30)

    def test_partition_table_limits(self):
        disk = self.empty_disk("disk.img")
        for layout in ([], [(2048, 2048)] * 5, [(2048, 1024 * 255 * 63)]):
            with self.subTest(partitions=len(layout)), self.assertRaises(ValueError):
                emmc.write_mbr(disk, layout)
        self.assertEqual(self.first_sector(disk), bytes(512))

    @unittest.skipUnless(shutil.which("sfdisk"), "needs sfdisk in PATH")
    def test_partition_table_matches_sfdisk(self):
        for layout in (
            [(2048, 524288)],
            [(2048, 131072), (133120, 131072), (264192, 131072), (395264, 7993344)],
        ):
            with self.subTest(layout=layout):
                ours, theirs = self.empty_disk("ours.img"), self.empty_disk("theirs.img")
                emmc.write_mbr(ours, layout)
                script = "label: dos\n" + "".join(
                    f"start={start}, size={size}, type=c\n" for start, size in layout)
                subprocess.run(["sfdisk", "--no-reread", "--no-tell-kernel", theirs],
                               input=script.encode(), check=True, stdout=subprocess.DEVNULL)
                a, b = self.first_sector(ours), self.first_sector(theirs)
                # Bytes 440 to 443 are a random disk identifier in both.
                self.assertEqual(a[:440] + a[444:], b[:440] + b[444:])

    def partitions(self, disk):
        sector = self.first_sector(disk)
        starts = (struct.unpack_from("<I", sector, 454 + 16 * n)[0] for n in range(4))
        return [f"{disk}@@{start * 512}" for start in starts if start]

    @unittest.skipUnless(
        all(map(shutil.which, ("mformat", "mmd", "mcopy", "mtype", "mdir"))),
        "needs mtools in PATH",
    )
    def test_backup_boot(self):
        backup = self.root / "input with spaces"
        system = backup / "Storage Card/System"
        nav = backup / "Storage Card4/NNG"
        (system / "empty").mkdir(parents=True)
        nav.mkdir(parents=True)
        (nav / "café.txt").write_bytes(b"short")
        (nav / "pause café.txt").write_bytes(b"test")
        (nav / "longfilename.txt").write_bytes(b"long")
        (nav / "LONGFI~1.TXT").write_bytes(b"literal")
        (nav / "longdirectory").mkdir()
        (nav / "LONGDI~1").mkdir()
        (nav / "hôtel").mkdir()
        (nav / "hôtel/voilà.txt").write_bytes(b"short Unicode")
        for folder in ("$RECYCLE.BIN", "!old", "#recycle", "maps [eu]", "[1]", "音楽", "שיר"):
            directory = backup / "Storage Card" / folder
            (directory / "sub").mkdir(parents=True)
            (directory / "a.txt").write_bytes(b"plain")
            (directory / "voilà.txt").write_bytes(b"accent")
            (directory / "曲").write_bytes(b"uncased")
        (backup / "ignored.txt").write_bytes(b"outside")
        program = system / "upgrademanager.EXE"
        program.write_bytes(b"MZ test")
        execute = subprocess.run

        def boot_or_copy(command, **options):
            if command[0] != str(self.qemu):
                return execute(command, **options)
            disk = Path(options["env"]["TMPDIR"]) / "emmc.img"
            self.assertIn(f"if=sd,file={disk},format=raw,snapshot=on", command)
            parts = self.partitions(disk)
            self.assertEqual(len(parts), 4)
            self.assertEqual(subprocess.check_output(
                ["mtype", "-i", parts[0], "::/System/UpgradeManager.exe"]), b"MZ test")
            for part in parts[1:3]:
                self.assertEqual(subprocess.check_output(["mdir", "-b", "-i", part, "::/"]), b"")
            self.assertEqual(subprocess.check_output(
                ["mtype", "-i", parts[3], "::/NNG/pause café.txt"],
                env={**os.environ, "LC_ALL": "C.UTF-8"}), b"test")
            return subprocess.CompletedProcess(command, 0)

        with mock.patch("subprocess.run", boot_or_copy), mock.patch.dict(os.environ, LC_ALL="C"):
            status, out, err = self.boot("--storage", backup, "--desktop")
            self.assertEqual(status, 0, err)
            self.assertIn("System/UpgradeManager.exe: present", out)
            self.assertIn("System/AppMain.exe: absent", out)
            self.assertIn("Storage Card3: absent", out)
            self.assertNotIn("ignored.txt", out)
            with mock.patch.object(emmc.filecmp, "cmp", return_value=False):
                status, _, err = self.boot("--storage", backup)
                self.assertEqual(status, 2)
                self.assertIn("round trip", err)
            (nav / "à").mkdir()
            (nav / "à/x.txt").touch()
            status, _, err = self.boot("--storage", backup)
            self.assertEqual(status, 2)
            self.assertIn("cannot preserve short FAT name", err)
        self.assertEqual(program.read_bytes(), b"MZ test")
        self.assertEqual(self.leftovers(), [])

    def test_backup_tool_timeout(self):
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("mcopy", 600)):
            with self.assertRaisesRegex(ValueError, "mcopy timed out"):
                emmc.tool(self.image, "mcopy")

    def test_backup_verification(self):
        original, copy = self.root / "source", self.root / "copy"
        original.mkdir()
        copy.mkdir()
        (original / "café.txt").write_bytes(b"abc")
        restored = copy / "cafÉ.txt"
        restored.write_bytes(b"abc")
        tree = emmc.inventory(original)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            emmc.verify(original, tree, copy)
        self.assertIn("letter case", out.getvalue())
        added = original / "late.txt"
        added.touch()
        with self.assertRaisesRegex(ValueError, "changed while copying"):
            emmc.verify(original, tree, copy)
        added.unlink()
        restored.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            emmc.verify(original, tree, copy)
        restored.rename(copy / "different.txt")
        with self.assertRaises(ValueError):
            emmc.verify(original, tree, copy)
        (copy / "different.txt").unlink()
        with self.assertRaises(ValueError):
            emmc.verify(original, tree, copy)

    @unittest.skipUnless(
        all(map(shutil.which, ("mformat", "mmd", "mcopy", "mtype"))),
        "needs mtools in PATH",
    )
    def test_demo_disk(self):
        (self.root / "build").mkdir()
        self.write("build/medianav.exe", b"MZ synthetic")
        disk = run.make_demo(self.root)
        self.assertTrue(disk.is_absolute())
        self.assertEqual(disk.stat().st_size, 4 << 30)
        content = subprocess.run(
            ["mtype", "-i", f"{disk}@@1048576", "::/System/UpgradeManager.exe"],
            check=True, capture_output=True,
        ).stdout
        self.assertEqual(content, b"MZ synthetic")
        with self.assertRaises(FileExistsError):
            run.make_demo(self.root)
        other = self.root / "other"
        other.mkdir()
        player = self.write("external player.exe", b"MZ player")
        disk = run.make_demo(other, self.write("check.exe", b"MZ other"), player=player)
        content = subprocess.run(
            ["mtype", "-i", f"{disk}@@1048576", "::/System/UpgradeManager.exe"],
            check=True, capture_output=True,
        ).stdout
        self.assertEqual(content, b"MZ other")
        content = subprocess.run(
            ["mtype", "-i", f"{disk}@@1048576", "::/System/SnurkPlayer.exe"],
            check=True, capture_output=True,
        ).stdout
        self.assertEqual(content, b"MZ player")


if __name__ == "__main__":
    unittest.main()
