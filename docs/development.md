# Develop and test the lab

Run commands from the repository root on x86-64 Linux. Each section stands on its own unless it refers to an earlier build. Keep trusted local images and external binaries under `private/` or `build/`. Both directories are ignored by Git.

## Start with the shared interface

With a C11 compiler, Make and Python 3.10 or later, run the native dashboard, video colour, image reader and runner tests.

```sh
make test
```

Look for `PASS: all 16,777,216 YUV colours and flat I420 blocks`, then `OK` in the Python report and a successful Make exit. The [colour test](../tests/rgb565.c) compares the [projection converter](../projection/rgb565.c) with a direct BT.601 calculation, including inputs beyond the nominal video range. It needs no H.264 decoder. The temporary eMMC tests skip themselves if mtools are missing. If `sfdisk` is installed, one more test checks that the lab writes the same partition table. No car firmware is needed.

[app/lab.c](../app/lab.c) owns the dashboard state, hit testing and rendering. The [web](../platform/web) and [CE](../platform/wince/main.c) adapters present the same RGB565 pixels. The browser also exposes the actions to keyboards and assistive software. Stations are simulated. The [CE projection demo](projection.md#use-the-controls) connects the volume buttons to phone audio. The standalone dashboard simulates volume and can launch an optional video player on CE.

## Check the web build

Use Clang with WebAssembly support and LLD. `make web` produces a self-contained `build/web/index.html`. The optional smoke test needs Playwright and Chromium. It loads a copy of the page with networking disabled, checks French controls, keyboard focus, touch, exit and restart, and writes five screenshots to `build/screenshots/`.

```sh
make web
python3 -m venv .venv
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
make test-web PYTHON=.venv/bin/python
```

To use an existing installation, skip the browser download and pass the executable path to Make. The local run used Playwright 1.66.1 with `CHROMIUM=/usr/bin/google-chrome`.

## Build the Windows CE app

Download `clang-retro-core-linux-x86_64.tar.xz` from [Clang Retro's nightly release](https://github.com/clang-retro/toolchain/releases/tag/nightly) and place it in `build/`. The tested Linux archive requires glibc 2.38 or newer. The nightly is a moving target. Check the digest for an exact match to the [tested build](https://github.com/clang-retro/toolchain/actions/runs/51939178160) before extracting it. Other revisions can produce different results.

```sh
mkdir -p build
echo '4bf0aca6c57662a44ac8e36958e016716b05eb74b84ce7f7d05f94d451d1341a  build/clang-retro-core-linux-x86_64.tar.xz' | sha256sum -c -
tar -xf build/clang-retro-core-linux-x86_64.tar.xz -C build
git clone https://github.com/clang-retro/wince-sdk.git build/wince-sdk
git -C build/wince-sdk checkout 1696452417a0cf06e7e84e0819863e31e58b3868
make wince
file build/medianav.exe
```

Expect a PE32 Windows CE 6.00 executable for MIPS R4000. `RETRO` and `WINCE_SDK` can point to existing checkouts. The lab uses the SDK's `coredll.def` for imports and declares the small set of APIs it uses. The [audio checks](../tests/audio_wince.c) add a separate [wave import list](../tests/wave.def). No CE ROM or Microsoft build environment is required for compilation.

## Compare the MIPS and web builds

Build both applications above. With a recent Rust toolchain, Git and Node.js, compile the interpreter-only CLI of [PocketPC3630](https://github.com/SzupoTseng/PocketPC3630). The first build downloads Rust dependencies.

```sh
git clone https://github.com/SzupoTseng/PocketPC3630.git build/pocket
git -C build/pocket checkout 77d5acc1bf502045aefecbd0cacd5c9c939c597f
cargo build --manifest-path build/pocket/Cargo.toml --release --locked -p pocket-cli --no-default-features
make test-wince POCKETHLE="$PWD/build/pocket/target/release/pockethle"
```

Expect `Matched 14 RGB565 frames`. [The test](../tests/compare.mjs) compares the initial screen and 13 taps pixel by pixel. It checks window and drawing resource cleanup with both **Quitter** and Escape. PocketHLE runs the executable against emulated APIs. For the actual CE kernel, use the [system tests](emulation.md#verify-the-guest).

## Read a simulated GPS in Windows CE

The web demo shows a static example. For a live serial test, build the optional CE dashboard with [minmea](https://github.com/kosma/minmea) in a separate checkout. The default `make wince` and `make web` builds need no parser.

```sh
git clone https://github.com/kosma/minmea.git build/minmea
git -C build/minmea checkout c43c9e7c5ed788122a9d8a5445679e1594f8a030
make test-nmea
```

With a native C11 compiler on Linux, expect `PASS: paired GPS sentences, checksums, bounds, rejection and resynchronization`. Set `MINMEA` to use an existing checkout. The lab selects the [MIT option](https://github.com/kosma/minmea/blob/c43c9e7c5ed788122a9d8a5445679e1594f8a030/LICENSE.grants). Include the upstream [copyright and license](https://github.com/kosma/minmea/blob/c43c9e7c5ed788122a9d8a5445679e1594f8a030/LICENSE.MIT) if distributing a linked executable.

With the [CE compiler and SDK](#build-the-windows-ce-app), [updated QEMU build and private kernel](emulation.md) and mtools, run the following. The graphical command needs SDL support.

```sh
make wince-gps
make test-gps IMAGE=private/NK.bin
python3 rom/run.py boot private/NK.bin --demo --gps-sim --display
```

Choose **Position GPS**. The first valid pair shows **48,8584 N**, **2,2945 E**, eight satellites and 35 m altitude. Check that the UTC clock advances. **Retour** releases the port. The signal comes from a [simulated receiver](emulation.md#synthetic-gps). There is no map or route guidance in this view.

![The CE dashboard displaying the synthetic position and UTC time in QEMU](gps.png)

The runner selects `build/medianav-gps.exe` when `--demo` and `--gps-sim` are both present. The [CE client](../platform/wince/gps.c) opens `COM4:` exclusively while the page is visible and polls without blocking. The [decoder](../gps/stream.c) expects this simulator's RMC and GGA formats, matching times and coordinates, an active RMC status and GGA quality 8. Input is bounded to 82 bytes per sentence and checksums are required. CE uses the raw UTC fields. The build drops minmea's Unix time conversion.

The [guest check](../tests/gps_wince.c) verifies three fixes one second apart, closes the port and repeats. For the touchscreen test, also install the web build tools and Node.js.

```sh
make test-gps-ui IMAGE=private/NK.bin
```

The [test](../tests/boot.py) starts without a signal, enables the source through QEMU's test monitor and compares the screen with WebAssembly frames. It switches the signal off and waits for the dashboard to clear the old coordinates after 2.5 seconds. It then verifies recovery, return and reopening. The runner keeps the monitor disabled outside tests.

## Play video through Windows CE

Use the [custom QEMU build and exact CE kernel](emulation.md), mtools, GStreamer 1.0 command-line tools and the base and good plugin sets. H.264 playback tests also need the `x264` CLI with Matroska output. All clips are generated locally.

Build [SnurkPlayer at 9b1c858](https://github.com/m-a-x-s-e-e-l-i-g/SnurkPlayer/tree/9b1c85851755ec382940c892924a4b6e3921da32) following its [build instructions](https://github.com/m-a-x-s-e-e-l-i-g/SnurkPlayer/tree/9b1c85851755ec382940c892924a4b6e3921da32#build-and-test). Keep it as a separate project. Point `PLAYER` at the resulting executable. Two local builds of that revision produced SHA-256 `71f59c2a87812729d4dade1e0bafcbda8f38c3ae9fc818c231fc8c3f76986690`. The toolchain warned about mixed MIPS ABI flags and a writable executable segment in the intermediate ELF. The final PE has separate code and data sections.

### Launch the player from the dashboard

With the [CE compiler and SDK](#build-the-windows-ce-app), mtools and both video encoders, run the following from the repository root. Start with low PC volume. The AVI clip includes a **600 Hz test tone**. Omit `--sound` for silent playback.

```sh
make wince build/media.img
python3 rom/run.py boot private/NK.bin --demo --player private/SnurkPlayer.exe \
    --usb build/media.img --display --sound
```

Choose **Médias**, select **AVI** or **MKV**, then tap **Lire la vidéo**. Tap the picture to show playback controls. The player's close button returns to the selected format. The AVI clip ends automatically after 15 seconds of media. The MKV clip is silent. If **Vidéo USB introuvable** appears at startup, wait for the guest to mount the stick and tap **Lire la vidéo** again.

![Media tab in the Windows CE guest with video.avi selected and the two format buttons](media.png)

The temporary eMMC holds both executables. The read-only stick contains only `\MD\video.avi` and `\MD\video.mkv`. These are the two fixed names the dashboard opens. It passes the selected path directly to SnurkPlayer and continues processing its own window messages until the player exits. The volume buttons on other pages control only the simulation.

### Verify playback and removal

The [dashboard test](../tests/media.py) additionally needs the web build tools and Node.js. Both commands run without a display or speakers. The second requires a QEMU build with SDL2.

```sh
make test-media IMAGE=private/NK.bin PLAYER=private/SnurkPlayer.exe
make test-media-sdl IMAGE=private/NK.bin PLAYER=private/SnurkPlayer.exe
```

Each test checks motion after pause through the end of the AVI, closes the MKV manually, then removes USB during playback of each format. It checks four clean process exits, the restored tab, the missing-video message, reinsertion and the unchanged USB digest. A frozen video for more than three seconds fails the test. The first run measures stereo WAV output. The second uses SDL's dummy audio driver to exercise host timing. Frame sampling detects stalls and cannot establish a frame rate or lip sync on real hardware.

### Run the player from Explorer

The standalone tests need no CE compiler or eMMC. Keep the stick attached during these tests. Removing a stick that also held the running executable produced an access violation in this guest. That observation motivated the separate disks in the dashboard test.

```sh
make test-player IMAGE=private/NK.bin PLAYER=private/SnurkPlayer.exe
make test-player-h264 IMAGE=private/NK.bin PLAYER=private/SnurkPlayer.exe
```

[The test](../tests/player.py) creates a disposable 64 MiB FAT32 USB image containing the player, a generated clip and a CE shortcut. It opens **My Device → MD → A-Video** through the guest touch driver. It checks the seven colour bars, movement, a still image during pause, movement on resume and return to Explorer. The noise strip is at the top so controls cannot cover it. The original USB image must keep its digest.

| Target | Generated media | Additional check |
| --- | --- | --- |
| `test-player` | 400 × 240 MJPEG/AVI, 8 fps, stereo PCM | Both channels of QEMU's WAV output carry the 600 Hz test signal |
| `test-player-h264` | 400 × 240 H.264 Baseline/MKV, 8 fps, silent | Exercises a second container and software decoder |

Both clips are 15 seconds long. The Explorer tests close the player early.

## Check Android Auto components

For the interactive phone simulator and complete USB session, see the [projection guide](projection.md). The smaller checks below isolate each component.

The projection build uses the CE audio module, resampler and USB settling timer from Media Nav Android Auto. With Git and a host C compiler, run the upstream tests of the last two from a separate checkout.

```sh
git clone https://github.com/EllieCZSK/medianav-android-auto.git build/medianav-android-auto
git -C build/medianav-android-auto checkout 2104a4322d5b96d3e65e9abd85e091792e55397d
make test-aa
```

An existing checkout can be passed as `AA=/path/to/checkout`. The checks cover connection timing, day/night selection and microphone downsampling. They need no phone, certificates, firmware or installer. See the [integration notes](projects.md) for what remains unverified.

### Test another version of these components

Point `AA` at any checkout of Media Nav Android Auto. Changing the path rebuilds everything that uses it. The build applies a [local patch](../third_party/medianav-android-auto) to a copy of `audio.c`. It stops with `FAILED` if the surrounding code changed, or `previously applied` if the new version already contains the change. Your checkout stays unchanged.

The receiver and USB driver come from [RT Android Auto for Windows CE](https://github.com/guilhem/rt-androidauto-wince). To try another revision, update both hashes in [rt.mk](../projection/rt.mk) and set `RT` to that checkout. With the [projection prerequisites](projection.md#build-the-demo), run everything together.

```sh
make RT=/path/to/rt-androidauto-wince IMAGE=private/NK.bin test-aa test-ehci test-aausb test-projection test-projection-demo
```

### Exercise USB on MIPS without a ROM

Use the [RT checkout](projection.md#build-the-demo), [the lab QEMU build](emulation.md#build-the-emulator), Clang with a MIPS target, `ld.lld` and `llvm-objcopy`. After updating the board or the USB fixture, rerun `rom/build-qemu.sh` with the original archive. An older build can miss the pending read used to trigger disconnection. No kernel, CE compiler, physical USB device or phone is needed.

```sh
make test-ehci
```

Look for `PASS: EHCI empty port, storage, ready and negotiated AOA echo, timeout, unplug and idle handback`. The [MIPS guest](../tests/ehci/guest.c) starts the controller with idle schedules and calls the RT driver's [EHCI host](https://github.com/guilhem/rt-androidauto-wince/blob/main/drivers/au1300/ehci.c) unchanged. Each run checks the original command, interrupt mask, asynchronous list and controller state after release.

| Port at startup | Expected result |
| --- | --- |
| Empty | The connection attempt times out with `EHCI_NODEV`. |
| Read-only USB disk | The host recognizes storage and returns `EHCI_NOAOA`. |
| Test device already in accessory mode | The host configures the two bulk endpoints and exchanges data. |
| Test device in its initial mode | The host requests the protocol version, sends six strings and requests a switch. The device disconnects and returns as `18d1:2d00`. |

The [optional QEMU device](../rom/usb-lab-aoa.c) implements the part of [Android Open Accessory 1.0](https://source.android.com/docs/core/interaction/accessories/aoa) used in this test. It accepts six UTF-8 strings in index order and echoes up to 16 KiB locally. It logs request numbers, indices and transfer lengths. With `make test-aoa-peer`, the same guest also tests an external echo over an unnamed socket pair. Neither mode connects to host USB or Android.

Both accessory runs recover from an empty read timeout and compare 13, 512, 513, 1,024 and 16,384 bytes, including the zero-length packet that ends a full one. The [host test](../tests/ehci.py) checks the sequence independently and unplugs the device during a final pending read. The guest must report `EHCI_GONE` before releasing the controller. This covers the portable transport layer. Android Auto projection, CE driver loading and timing on a physical unit are outside this test.

### Return the USB port to Windows CE

This optional test runs the RT USB driver in the guest kernel. Use the [RT and BearSSL checkouts](projection.md#build-the-demo), [CE compiler and SDK](#build-the-windows-ce-app), [lab QEMU build and trusted private kernel](emulation.md) and mtools. **Use only the disposable virtual machine.** Never install the test executable or driver on a head unit.

```sh
make test-aausb IMAGE=private/NK.bin
```

Expect the following line after the guest has read a new USB stick.

```text
PASS: CE AAU1: negotiation, 513-byte echo (fixture and lab phone), disconnect during read and native USB handback
```

1. The [CE harness](../tests/accessory_wince.c) copies the driver from synthetic eMMC into guest RAM. It registers the stream driver, opens `AAU1:` and checks that the driver reports an empty port, then an unavailable one while it holds the controller.
2. The [host test](../tests/aausb.py) runs once with QEMU's echo and again with the Python peer. The driver negotiates accessory mode and the [application](../tests/aausb_wince.c) verifies all 513 bytes of a round trip through the CE transport.
3. QEMU reports the next read waiting on the empty endpoint. The test removes the device and expects `RTAA_EDETACHED`.
4. The application stops, closes and deregisters the driver. Only then does the test attach a fresh read-only FAT32 image to the same port. CE must read the marker at `\MD\HANDOFF.TXT`. The host checks that the image digest is unchanged.

The build compiles the driver from its external checkout. The test uses no installer, network, host USB or phone. It cannot verify projection or physical timing.

#### Why the driver is named `rtaausb.dll`

The [tested linker](https://github.com/clang-retro/llvm/blob/e0948630aa26ab50ac5119ed1b3ae586242281b6/lld/COFF/DLL.cpp#L1285-L1311) puts the export address table immediately after the DLL name. With `aausb.dll` that string occupies ten bytes including the terminator. The resulting 32-bit export tables were misaligned. A minimal test DLL with the same issue loaded, then faulted in `GetProcAddressW` on this MIPS kernel. With aligned tables, lookup, registration and removal succeeded.

The name `rtaausb.dll` takes twelve bytes including the terminator, which keeps the tables aligned. The test harness checks their bounds and alignment, then stages the file as `aausb.dll` on the synthetic eMMC. If the check fails after a toolchain change, inspect the linked PE before running the guest.

### Test simultaneous speech and microphone audio in CE

With the same checkout, the [Windows CE compiler](#build-the-windows-ce-app), [custom QEMU build and kernel](emulation.md) and mtools, run the following from the lab root.

```sh
make test-mic IMAGE=private/NK.bin
```

The [test program](../tests/mic_wince.c) links the upstream [audio.c](https://github.com/EllieCZSK/medianav-android-auto/blob/2104a4322d5b96d3e65e9abd85e091792e55397d/platform/windows/audio.c) and `down3.c` unchanged. The application opens the media stream with zero bytes, plays half a second of 400 Hz audio on the speech channel, and runs the microphone thread for two seconds. A local callback checks 1024-sample blocks, continuous phase, input frequencies and elapsed time. The host checks a temporary WAV file. Expect `PASS: Android Auto audio module on CE`. No phone, network or audio hardware is involved.

Opening 16 kHz speech first can leave the [shared clock at 16 kHz](emulation.md#audio-clocks-and-capture). In a four-second trial, the module delivered 1.28 seconds of audio at triple pitch. Opening the 48 kHz media stream first produced 3.968 seconds at the expected pitch. The zero-byte call is a test setup only. It also sets `audio_playing`, which can change the speaker source through the full application's [watch_sound](https://github.com/EllieCZSK/medianav-android-auto/blob/2104a4322d5b96d3e65e9abd85e091792e55397d/platform/wince/main.c). This test does not run that code.
