# Media Nav Lab

Test a Renault or Dacia Media Nav Evolution dashboard on a Linux PC. Run the controls and radio logic directly on the host, or boot Windows CE in QEMU to exercise the original services with a simulated vehicle and phone.

**[Try the current dashboard](https://medianav-clio.ultimex.chatgpt.site)** · [Firmware source](https://github.com/guilhem/medianav-firmware) · [QEMU setup](docs/emulation.md) · [Original offline demo](#try-the-dashboard)

## Run your first check

On x86-64 Linux, install Git, GNU Make, a C11 compiler and Python 3.10 or later. These checks need no firmware image, Windows CE toolchain or head unit.

```sh
git clone https://github.com/guilhem/medianav-lab.git
cd medianav-lab
make test
```

Look for `PASS` after the video color conversion check and `OK` in the Python test report. The suite also checks the lab dashboard, FM metadata and the Windows CE image reader. Install mtools to include the temporary disk tests.

## Test the firmware dashboard

**Keep the ZIPs on disposable emulator disks.** The published alpha's recovery tool [reported success despite damage to a startup file](docs/rollback.md) in a simulated fault. Review [how LG starts](docs/recovery.md) before interpreting a successful QEMU boot.

To test the replacement 9.1.3 dashboard, clone [Media Nav Firmware](https://github.com/guilhem/medianav-firmware) beside the lab. Run these commands from the lab checkout.

```sh
git clone https://github.com/guilhem/medianav-firmware.git ../medianav-firmware
make test-firmware
```

A successful run ends with the video color conversion `PASS` line. The suite covers touch controls, preferences, vehicle and trip data, radio and USB audio. For an existing checkout, use `make test-firmware FIRMWARE=/path/to/medianav-firmware`.

To [preview the screens](docs/firmware/README.md#preview-every-screen-without-a-rom), run `make screens` in the lab. Open `build/firmware/screens/home-day.ppm` and `home-night.ppm` to compare the themes. The images use about 100 MB.

![The radio screen in QEMU shows a simulated RIVAGE station at 103.2 MHz and the RDS indicator](docs/firmware/radio.png)

*The QEMU tuner scenario supplies the station name and RadioText. See the [audio tests](docs/firmware/audio.md) to reproduce it.*

## Boot Windows CE in QEMU

[Build the lab’s QEMU with SDL2](docs/emulation.md#build-the-emulator) and place a trusted, compatible kernel you have permission to use at `private/NK.bin`. From the lab checkout, inspect the image and boot to the Windows CE desktop.

```sh
python3 rom/run.py inspect private/NK.bin
python3 rom/run.py boot private/NK.bin --desktop --display
```

When the desktop appears, open **My Device** to browse the guest. This desktop is selected by the simulator. Its availability on a failed radio is unverified. To launch the dashboard through the original manager, follow the [firmware test guide](docs/firmware/build.md#boot-in-qemu) for the additional private files and `make test-firmware-appmain`.

Use disposable guest disks and keep images, credentials and logs private. Emulator tests leave physical hardware and real-phone compatibility unverified.

## Contribute

| What you want to test | Start here |
| --- | --- |
| Controls and layout | Edit the [lab prototype](app/lab.c) and run [`make test`](docs/development.md#start-with-the-shared-interface), or edit the [firmware dashboard](https://github.com/guilhem/medianav-firmware/tree/main/app) and run [`make test-firmware`](#test-the-firmware-dashboard). |
| QEMU without firmware, or with a storage backup | [Board model](docs/emulation.md#what-the-machine-models) and [storage setup](docs/emulation.md#boot-from-unpacked-storage) |
| Dashboard controls and original services | [Settings across reboots](docs/firmware/build.md#restore-dashboard-settings), [climate and steering controls](docs/firmware/build.md#check-the-climate-banner-and-steering-keys), [camera](docs/firmware/build.md#test-the-reverse-camera) and [Bluetooth](docs/firmware/build.md#test-the-original-bluetooth-service) |
| Wired projection and reconnects with a simulated phone | [Projection guide](docs/projection.md) |
| Windows CE app builds, simulated GPS, and USB video playback | [Development guide](docs/development.md#build-the-windows-ce-app) |
| FM station names and RadioText from the Windows CE manager | [Radio guide](docs/radio.md) |
| The startup sequence and data from the vehicle | [Manager startup](docs/appmain.md) and [vehicle signals](docs/micom.md) |
| Related projects and the tests they support | [Project notes](docs/projects.md) |

## Try the dashboard

The [online demo](https://medianav-clio.ultimex.chatgpt.site) runs the current dashboard with simulated data. The lab also preserves the original offline prototype.

To build the prototype, install GNU Make, Python 3.10 or later, Clang with WebAssembly support and LLD. Run `make web` and open `build/web/index.html`. Select **Voir la radio → Rivage FM 103,2** to see the station name and simulated program text. Switch to **FM 94,7** to see how the display handles missing RDS data. The page is self-contained and silent. The [browser checks](docs/development.md#check-the-web-build) cover keyboard and touch.

The lab uses the [MIT license](LICENSE) unless a file states otherwise. See the [font notice](third_party/font/SOURCE.md) and [font license](third_party/font/LICENSE) for the bundled glyphs. QEMU and external components retain their upstream licenses. The lab distributes no firmware images.
