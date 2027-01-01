# Boot Windows CE on a PC

Use a private working copy of a compatible, trusted image. QEMU executes code from that image. A temporary disk overlay prevents routine guest writes from changing the base file. It provides no isolation against malicious code. Use a separate, disposable host environment for unfamiliar inputs. Keep backups elsewhere.

## Check the input first

From the repository root, store a Windows CE B000FF kernel image at `private/NK.bin`. The inspector uses only Python 3.10+ and prints metadata without executing guest code.

```sh
python3 rom/run.py inspect private/NK.bin
```

The [EvoTech reconstruction](https://disk.yandex.ru/d/j3mjgxOrlujt7A) provided the test kernel from its staged `Storage Card/NK.bin`. The identification below refers to that file alone. It does not establish a factory version, board revision or provenance of a different image.

```text
sha256: 286b1fca4f3c3cc8da6f8d821854f135a42d9fbe116fa58a61301cbef741264a
base: 0x80100000
entry: 0x80100004
modules: 146
files: 49
ULC_launcher.exe: present
explorer.exe: present
UpgradeManager.exe: absent
MicomManager.exe: absent
AppMain.exe: absent
```

The [reader](../rom/nkbin.py) checks record sums, boundaries, overlaps, CE metadata, MIPS machine type and entry coverage. This is a structural check. It cannot authenticate an image. It supports a single region, up to 64 MiB, 4,096 records and 4,096 module and file entries combined. The boot command requires the base and entry shown above. A matching address pair alone cannot establish compatibility.

A software update (`.lgu`), a CE image (`NK.bin`) and a raw storage image are different inputs. The [9.1.3 software inventory](https://github.com/EllieCZSK/medianav-android-auto/blob/2104a4322d5b96d3e65e9abd85e091792e55397d/docs/firmware-9.1.3.md) places the main LG applications on a separate filesystem. The system tests exercise Explorer, the lab applications and a separately built [SnurkPlayer](development.md#play-video-through-windows-ce).

### What the original launcher needs

In the earlier test with the kernel identified above, ULC ran a diagnostic program placed at `\Storage Card\System\UpgradeManager.exe` on synthetic eMMC. The process reported its own path through the CE API. With only diagnostic programs named `AppMain.exe` and `MicomManager.exe`, ULC logged `Launching failed [0x00000002]`. Adding a zero-byte `UpgradeManager.exe` changed the error to `0x00000570`. No second launch was observed within 30 seconds of boot when the diagnostic program returned.

The [9.1.3 recovery study](recovery.md#eleven-windows-ce-boots) used a different, identified kernel and the original LG programs. The same two launcher errors appeared with the updater missing or empty. With a working updater, LG retried a failed manager launch. A missing dashboard could still leave a black screen with the manager running.

For an authorized raw backup, inspect a **private copy** with `sfdisk --json private/emmc.img`. On each FAT partition, multiply the starting sector by the reported sector size and use that byte offset with mtools. For example, the lab partition starts at sector 2048 with 512-byte sectors.

```sh
mdir -i private/emmc.img@@1048576 ::/System
```

Look for the three names above and their resources. Keep listings and UART logs private. If the image and its programs are trusted, the [boot options](#choose-a-boot-path) include a disposable overlay for the whole disk. Other partition layouts, application dependencies and communication with the vehicle controller remain unverified.

## Build the emulator

Tested on x86-64 Linux. You need a C build toolchain, GNU tar, xz, GNU sed, coreutils, curl, pkg-config, Ninja, Python with venv, pip, setuptools and wheel, and development packages for GLib, zlib, libfdt and Pixman. Install SDL2 development files **before** building for a graphical window and host audio. The script selects a headless build if `pkg-config --exists sdl2` fails.

Example package names on Debian and Ubuntu include `build-essential`, `ninja-build`, `pkg-config`, `python3-venv`, `python3-pip`, `python3-setuptools`, `python3-wheel`, `libglib2.0-dev`, `zlib1g-dev`, `libfdt-dev`, `libpixman-1-dev`, `libsdl2-dev`, `curl` and `xz-utils`. Allow a few GiB of working space.

```sh
mkdir -p build
curl -fL https://download.qemu.org/qemu-11.1.4.tar.xz -o build/qemu-11.1.4.tar.xz
rom/build-qemu.sh build/qemu-11.1.4.tar.xz
make test-rom
```

The [build script](../rom/build-qemu.sh) checks a pinned SHA-256 digest before extracting the [QEMU release](https://www.qemu.org/download/). The digest was recorded after verifying the upstream signature. The script links the lab sources into the local extraction and builds just the MIPS little-endian system target. It uses four jobs by default. Set `JOBS` or `PYTHON` to change the build parallelism or interpreter. Rerun the script after adding a device or updating the checkout. For edits to existing C files, run `ninja -C build/qemu qemu-system-mipsel`.

If QEMU reports missing Python packages during its offline setup, make the wheels available locally with the same Python interpreter. Then repeat the build command.

```sh
python3 -m pip download --only-binary=:all: -d build/wheels pip setuptools wheel packaging
export PIP_FIND_LINKS="$PWD/build/wheels"
rom/build-qemu.sh build/qemu-11.1.4.tar.xz
```

The synthetic board test needs no firmware. It verifies UART output, UART3 loopback, FIFO overrun, interrupt acknowledgement, the two [simulated GPS](#synthetic-gps) sentences, LCD interrupts, RGB565 scanout, an eMMC snapshot round-trip and simultaneous playback and capture. It checks silence, numbered test tones, cancellation, pause and restart on both audio devices, and playback timing with an 8 kHz output buffer. A writable eMMC, an invalid capture destination, an unknown audio clock and an unsupported register must all fail.

## Choose a boot path

| Command after `python3 rom/run.py boot private/NK.bin` | What to expect |
| --- | --- |
| `--desktop --display` | The CE desktop with **My Device** and **Recycle Bin**. No disk or compiler for Windows CE is required. |
| `--desktop --usb private/stick.img --display` | A raw USB image appears as **MD** under **My Device** after enumeration. The USB device is read-only. |
| `--desktop --usb private/stick.img --display --sound` | Enable the primary stereo output through SDL. Start at low host volume. The default is muted. |
| `--mic-tone` | Feed synthetic tones to both CE recording devices. Device 0 receives 1 kHz left and 500 Hz right. Device 1 receives a mix of 2 kHz and 250 Hz. The default input is silence. Neither mode opens the host microphone. |
| `--gps-sim` | Send a [synthetic GPS fix](#synthetic-gps) every second to `COM4:`. The default input is silent. The host's location stays private. |
| `--demo --display` | The original ULC launcher starts the lab dashboard from a synthetic eMMC. Build [the Windows CE app](development.md#build-the-windows-ce-app) first. |
| `--demo --gps-sim --display` | Open **Position GPS** to see a new simulated fix each second. Requires the [optional CE GPS build](development.md#read-a-simulated-gps-in-windows-ce). |
| `--demo --player private/SnurkPlayer.exe --usb build/media.img --display` | The dashboard launches a separate player from the eMMC. [Build the app and video stick](development.md#launch-the-player-from-the-dashboard) first. |
| `--storage private/backup --display` | Rebuild a temporary four-partition disk from [unpacked folders](#boot-from-unpacked-storage). The guest can execute programs in those folders. |
| `--disk private/emmc.img --display` | The guest sees a disposable overlay over an existing **raw whole-disk file**. Only a synthetic 4 GiB layout has been tested. |
| `--seconds 10` | A bounded, headless run of the normal launch path with no disk. Expect diagnostic output. The display can stay blank without application storage. |

Close the SDL window or press Ctrl+C in the terminal. With `--seconds`, expiration stops QEMU and returns 124, regardless of guest progress. Boot success requires visible output or a matching test. An `unmodelled` diagnostic with status 2 reports a missing device operation and its program counter. Other invalid inputs can also return 2. Guest UART messages appear on standard error and may include private data.

`--desktop` sets the observed ULC2 `bRunExplorer` field in **guest RAM** using QEMU's [generic loader](https://www.qemu.org/docs/master/system/generic-loader.html). The 16-bit field sits at physical address `0x000ffc00 + 0x94`. This asks the guest to launch its own Explorer. The on-disk kernel is unchanged.

`--demo` requires mtools (`mformat`, `mmd`, `mcopy`). It creates a sparse, 4 GiB temporary disk with a 256 MiB FAT32 partition and places the lab executable at `\Storage Card\System\UpgradeManager.exe`. This name is for the simulated disk only. **Never copy it over files on a head unit.** Choose one of `--demo`, `--storage` and `--disk`. Each can be combined with a USB image.

`--player` requires `--demo` and copies a trusted local executable to `\Storage Card\System\SnurkPlayer.exe`. The dashboard enables its video controls when that file is present. The two programs remain accessible if the virtual stick goes away.

The runner accepts regular image files, disables guest networking and the monitor, and uses [snapshot mode](https://www.qemu.org/docs/master/system/images.html) for the eMMC. Its short-lived kernel and disk files live in a private directory under `build/`. A forced kill can leave files or a child process behind. Confirm that QEMU has exited before removing any leftovers. Running QEMU directly with different drive or monitor options changes these guarantees.

## Boot from unpacked storage

Start with a trusted, offline copy you have permission to use. Keep it private and unchanged while the runner works. Put the folders directly inside `private/backup` with their original names. `Storage Card` is required. The other three folders are optional.

```text
private/backup/
├── Storage Card/
│   └── System/
│       └── UpgradeManager.exe
├── Storage Card2/
├── Storage Card3/
└── Storage Card4/
```

With mtools (`mformat`, `mmd`, `mcopy`) in PATH, try Explorer first.

```sh
python3 rom/run.py boot private/NK.bin --storage private/backup --desktop --display
```

Open **My Device** to see all four volumes. Missing folders produce empty volumes in the same positions. Other top-level entries are ignored. The runner reports file counts and checks for the three LG programs under `Storage Card/System`. Omit `--desktop` to let ULC use its normal launch path. The file names alone cannot establish that the LG software works. Only synthetic folders have been tested.

The runner creates a sparse 4 GiB disk under `build/`. Allow space for the files, one verification copy of the largest volume, FAT overhead and guest writes. Each partition has at least 64 MiB. The distinct labels `LAB1` through `LAB4` matter. With identical labels this kernel read the first partition's marker through all four paths.

Links, special files and ambiguous FAT names are rejected. The runner reads the files back before starting QEMU, reports case changes and fails on missing paths or changed contents. It uses the tested kernel's OEM code page 437 for short names. Where a short name would lose an accent, the runner requests a Unicode entry with mixed case, such as `Voilà.Txt` for `voilà.txt`. Some names still cannot survive the round trip.

The synthetic layout, volume IDs, attributes, short names and timestamps may differ from the original. Prefer `--disk` if you have a raw whole-disk backup and need its original metadata.

## Verify the guest

Run the desired checks from the repository root. The desktop and USB screenshot hashes target the exact kernel listed above at 800 × 480. A different locale or build can render different pixels. Only hashes of CE screens are in the tests.

```sh
make test-desktop IMAGE=private/NK.bin
make test-boot IMAGE=private/NK.bin
make test-usb IMAGE=private/NK.bin
make test-aausb IMAGE=private/NK.bin
make test-projection test-projection-demo IMAGE=private/NK.bin
make test-gps test-gps-ui IMAGE=private/NK.bin
make test-storage IMAGE=private/NK.bin
make test-audio IMAGE=private/NK.bin
make test-mic IMAGE=private/NK.bin
make test-duplex IMAGE=private/NK.bin
```

| Check | Additional tools | Evidence |
| --- | --- | --- |
| `test-desktop` | None beyond Python and the emulator | Desktop, icon selection and a double-click into **My Device** on a diskless guest |
| `test-boot` | [Windows CE and web toolchains](development.md), Node.js, mtools | LG launcher starts the demo. Fourteen whole-screen captures match the WebAssembly reference across 13 taps. |
| `test-usb` | Same as `test-boot` | Explorer opens **MD** on a temporary read-only USB image and launches `Lab.exe`. The same 14 frames match and **Quitter** returns to Explorer. |
| [`test-aausb`](development.md#return-the-usb-port-to-windows-ce) | CE compiler and SDK, RT and BearSSL checkouts, mtools | The stream driver exchanges 513 bytes with a synthetic peer. CE reads another USB disk after the peer disconnects. |
| [`test-projection` and `test-projection-demo`](projection.md) | `test-aausb` tools, Android Auto checkout, h264bsd, x264, GNU patch, OpenSSL, web toolchain, Node.js and GStreamer | Two simulated phone sessions in one boot. The tests verify touch, video, audio, microphone data, dashboard state and USB handback. |
| [`test-gps` and `test-gps-ui`](development.md#read-a-simulated-gps-in-windows-ce) | CE compiler and SDK, minmea, mtools. Web build and Node.js for the screen check. | COM4 receives paired position updates at 1 Hz. The dashboard clears stale coordinates, reacquires a fix and reopens the port. |
| `test-storage` | Windows CE toolchain, mtools | CE reads a distinct marker on each of four volumes, then creates, flushes, reopens and verifies a 4 KiB file on each. The base disk's full SHA-256 is unchanged after exit. |
| `test-audio` | Windows CE toolchain, mtools | Nine half-second waveOut clips. The test checks every channel sign at 48 kHz, the pitch after rate changes, mono duplication and total duration. |
| `test-mic` | Same as `test-audio` and the [Android Auto source checkout](development.md#check-android-auto-components) | The upstream audio thread plays a synthetic speech clip and captures 48 kHz mono through CE. The test checks the resulting 16 kHz blocks, timing, continuity, both input tones and 400 Hz output. |
| `test-duplex` | Same as `test-audio` | Both CE wave devices play and record together for half a second. The guest checks input samples and completion times. The host checks both output streams. |
| [`test-player` and `test-player-h264`](development.md#play-video-through-windows-ce) | External player, GStreamer, mtools and optionally x264 | Video starts over USB, pauses, resumes and closes. The AVI test measures both audio channels. |
| [`test-media` and `test-media-sdl`](development.md#verify-playback-and-removal) | `test-boot` tools, external player, GStreamer and x264. SDL2 for the second test. | The CE dashboard launches both videos, handles removal and reinsertion, and returns to the same screen. |

## What the machine models

The [board](../rom/medianav.c) hands control directly to the kernel. The firmware runs its own memory manager, drivers, window system and launcher. QEMU supplies CPU translation, USB controllers and storage devices. Model addresses are physical. Behaviour reflects the tested image and can differ from real hardware.

| Component | Observed or implemented | Limit |
| --- | --- | --- |
| [CPU](../rom/au13xx.inc), RAM | Single little-endian MIPS32r1 core, 256 MiB RAM at zero, 256 MiB video and media bank at `0x30000000`, entry `0x80100004` | Approximate Alchemy profile, pre-initialized RAM, no boot ROM or cold power sequence |
| System, UART, GPIC | `0x10900000` clocks and counters, `0x10100000` UART group, `0x10200000` interrupt routing | Synthetic pin states and timing. UART2 produces printable diagnostic output. No MICOM peer. |
| [UART3](../rom/uart.c) | `0x10103000`, GPIC 27. The CE `au16550.dll` driver opens `COM4:` at 9600 baud, 8N1. | 16550A receive FIFO and a simulated source. No connection to a serial port on the host. |
| [Display](../rom/display.c) | `0x15000000`, one 800 × 480 RGB565 window, virtual refresh interrupt | Other modes blank the output. Mali initialization is partial. No GPU rendering, video accelerator or camera overlays. |
| [Touch](../rom/touch.c) | PSC3 at `0x10a03000`, 12-bit samples consistent with a [MAX11803](https://www.analog.com/en/products/max11803.html), interrupt 67 | Empirical single-pointer calibration for this image. GPIO 35 is held high. |
| [Storage](../rom/storage.c) | SD0 at `0x10600000`, [DMA](../rom/dma.c) channels at `0x14002000`, controller at `0x14003000` | Observed descriptor formats and order, 512-byte blocks, transfers up to 16 KiB per descriptor |
| [Audio](../rom/dma.c) | PSC2 at `0x10a0201c` and PSC0 at `0x10a0001c` each transfer two S16LE slots per frame over DMA, interrupt 75. | Up to 4 KiB per descriptor. Synthetic input only. No analogue codec or vehicle amplifier. |
| USB | EHCI at `0x14020000`, OHCI at `0x14020400` and `0x14020800`, configuration at `0x14021000` | CE reads USB storage. The [MIPS](development.md#exercise-usb-on-mips-without-a-rom) and [CE](development.md#return-the-usb-port-to-windows-ce) tests add an optional synthetic AOA peer. Device mode reports no cable. No phone or host USB passthrough. |
| Other peripherals | Partial configuration registers for the serial controllers, clocks and media devices | No tuner, Bluetooth calls, live CAN or steering wheel inputs |

### Synthetic GPS

In the tested image, the active `COM4:` device maps to `Drivers\BuiltIn\Serial4`. Opening it enabled GPIC 27 and wrote the divisor `0x35b` to `0x10103028`. The [Linux Au1300 definitions](https://github.com/torvalds/linux/blob/a79543c10b2022bbe6bc557a4c2f945f3b959e9e/arch/mips/include/asm/mach-au1x00/au1000.h#L66-L115) and [Alchemy serial driver](https://github.com/torvalds/linux/blob/a79543c10b2022bbe6bc557a4c2f945f3b959e9e/drivers/tty/serial/8250/8250_rt288x.c#L15-L62) identify UART3 and its register layout. The [EvoTech GPS driver](https://github.com/yosicovich/MediaNavMods/blob/5400541e340e6368a7fbd86c4ccd14d3768694b9/ce/medianav/mods/GPS_driver/GPS_driver.cpp#L28-L72) defaults to this port and speed.

`--gps-sim` enables an independent [test source](../rom/gps.c). It transmits a stationary position near the Eiffel Tower using [RMC and GGA](https://gpsd.gitlab.io/gpsd/NMEA.html) with the simulation indicators `S` and `8`. UTC starts at noon on 1 January 2026 and follows QEMU virtual time. Bytes are spaced by ten bits at 9600 baud. The model drops input outside 8N1 or a 3% baud tolerance. It discards guest transmissions.

The port can overrun when an application closes it while the source keeps transmitting. Clear any prior line errors when opening the port. The [dashboard client](../platform/wince/gps.c) closes the port on a new line error. Leave the page and reopen it to try again. The exact receiver protocol, startup and timing on a physical unit remain unknown.

### Audio clocks and capture

The [Linux Alchemy controller definitions](https://github.com/torvalds/linux/blob/master/arch/mips/include/asm/mach-au1x00/au1xxx_psc.h) and [descriptor definitions](https://github.com/torvalds/linux/blob/master/arch/mips/include/asm/mach-au1x00/au1xxx_dbdma.h) help identify the registers. The primary controller (PSC2, wave device 0) recognizes the settings observed for 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100 and 48000 Hz. QEMU resamples playback to 48 kHz.

When CE disables an active playback channel, QEMU can finish the local copy of one PCM block, up to 4,096 bytes. An immediate restart at the same rate plays those remaining samples before the new block. The cancelled descriptor stays untouched and raises no interrupt. A rate change discards any remaining local copy. This models the end of short announcements in the lab. How much buffered sound the physical unit would play is unknown.

The second controller (PSC0, wave device 1) uses a separate 8 kHz clock. CE sends the same mono sample to both slots and records the average of the two inputs. The runner discards this output. Only the tests request a temporary raw PCM file through a QEMU file chardev named `psc0-tx`. Neither controller takes input from the host microphone.

When CE disables a PSC0 DMA channel, the model discards its unfinished descriptor. Tests observed 32 to 96 missing frames at the end of playback. The [duplex test](../tests/duplex_wince.c) requires all 4,000 ramp samples on both slots and permits up to 96 missing frames only in the trailing silence. This cannot tell how much of a pending descriptor the physical device would play.

The synthetic tones carry a small DC offset that increases by 16 sample units per block and resets every 64 blocks. Both slots carry the same offset to detect dropped or repeated blocks after mono mixing. Blocks span 3,072 frames at 48 kHz on PSC2 and 64 frames at 8 kHz on PSC0. Other PSC2 rates have no offset.

PSC2 capture follows the sample clock across successive DMA transfers. At 48 kHz, two blocks of 1,024 stereo frames finish after about 42.67 ms even if CE acknowledges the first interrupt at 33 ms. The model still delivers one completion per acknowledgement. The [board test](../tests/board.py) uses the 60 Hz display clock to check that a pause, a fresh request, disabling or repointing the channel, or delaying acknowledgement by a whole block starts a new timing interval.

CE's first open stream on device zero selects the shared PSC2 clock in this image. With 48 kHz capture opened first, 16 kHz speech playback still has the expected pitch. In the reverse order, a requested 48 kHz input delivers 3072 samples about every 192 ms instead of 64 ms. This can triple the pitch when a program assumes 48 kHz. The result is specific to this guest and model. Speaker wiring, microphone routing and the physical volume scale remain unknown.

The `--sound` path uses [QEMU clock alignment](https://www.qemu.org/docs/master/system/invocation.html) and requests 512 [SDL sample frames](https://wiki.libsdl.org/SDL2/SDL_OpenAudioDevice) at 48 kHz. With the default buffer on this host the audio clock fell behind and the AVI picture could freeze after pause. The DMA controller limits playback completion to at most 20 ms ahead of the virtual sample clock, even when SDL consumes the entire buffer early. A slow host can still produce audible gaps or a warning that the guest is running late. WAV capture and muted runs use the original virtual clock.

Use the WAV backend in `test-duplex` for repeatable timing checks. While CE catches up with host time, SDL can deliver complete audio but miss the guest timing window. In one run immediately after boot, CE reported device 0 playback completion after 570 ms while 413 ms elapsed on the host. A separate SDL disk capture contained all 24,000 stereo frames. Starting the same four streams after two seconds of guest idle gave 462 ms in CE and 457 ms on the host. These are local observations with simulated audio devices.

Virtual instruction time is independent of physical performance. Passing a regression test here cannot establish camera priority, recovery after power loss, driving safety or timing on a particular head unit.
