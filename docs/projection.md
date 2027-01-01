# Try wired projection in Windows CE

Use a simulated phone to test the [RT Android Auto receiver](https://github.com/guilhem/rt-androidauto) and its [Windows CE USB driver](https://github.com/guilhem/rt-androidauto-wince) on a PC. Switch between projection and the lab radio, hear a test tone, interrupt the cable and reconnect without rebooting Windows CE. The default demo needs no Android device, Google app, host microphone or physical USB port. To run Android apps, use the [optional AARE setup](#project-from-an-android-emulator).

![The native Windows CE dashboard with Android Auto connected and Reprendre in the top bar](projection-dashboard.png)

*The top bar shows the connection state on every dashboard tab. Use **Reprendre** to return to a live session or **Relancer** to start a new one. [See the other states](#read-the-connection-status).*

## Build the demo

Use an x86-64 Linux host with the [lab QEMU build and trusted private kernel](emulation.md), the [CE compiler and SDK](development.md#build-the-windows-ce-app) and the [Media Nav Android Auto checkout](development.md#check-android-auto-components), which supplies the audio module and the USB settling timer. Rebuild QEMU after changing the accessory model. The interactive demo needs SDL2 enabled at QEMU build time.

Install GNU Make 4.3 or later, a host C compiler, Python 3.10+ with OpenSSL, the `openssl` command, GNU patch, mtools and the x264 CLI. The demo screens use GStreamer with `rawvideoparse` and `videoconvert`. The automated protocol test also needs Node.js, Clang and LLD for the [web reference](development.md#check-the-web-build). The standalone [USB check](development.md#exercise-usb-on-mips-without-a-rom) uses the Clang MIPS target and LLVM tools.

From the repository root, prepare three external source trees. The archive digest matches the [upstream build](https://github.com/EllieCZSK/medianav-android-auto/blob/2104a4322d5b96d3e65e9abd85e091792e55397d/CMakeLists.txt).

```sh
mkdir -p build
curl -fL https://bearssl.org/bearssl-0.6.tar.gz -o build/bearssl-0.6.tar.gz
echo '6705bba1714961b41a728dfc5debbe348d2966c117649392f8c8139efc83ff14  build/bearssl-0.6.tar.gz' | sha256sum -c -
tar -xf build/bearssl-0.6.tar.gz -C build
git clone --filter=blob:none --sparse https://github.com/oneam/h264bsd.git build/h264bsd
git -C build/h264bsd checkout 42bcb5d753ad86d84903354bf3c68423c28adb7b
git -C build/h264bsd sparse-checkout set src
git clone https://github.com/guilhem/rt-androidauto-wince.git build/rt-androidauto-wince
git -C build/rt-androidauto-wince checkout --detach fba334d802f0f8a504d05fd5dec05c40bc4d9ff2
git -C build/rt-androidauto-wince submodule update --init core
make -j4 demo-projection IMAGE=private/NK.bin
```

With existing checkouts, set `RT`, `BEARSSL`, `H264BSD`, `AA`, `RETRO` and `WINCE_SDK` to their roots. The [build rules](../projection/rt.mk) accept only the pinned, unmodified RT revision. Each project retains its upstream licence. RT is GPL-3.0-only, so `build/rt/projection.exe`, `build/rt/AppMain.exe` and `build/rt/rtaausb.dll` must be shared under that licence with their sources. [h264bsd](https://github.com/oneam/h264bsd/blob/42bcb5d753ad86d84903354bf3c68423c28adb7b/LICENSE.md) includes Apache-2.0 and MIT code.

## Use the controls

Start at low speaker volume. Wait for **Téléphone simulé**. The first boot includes a pause while CE prepares the USB driver.

1. Choose **Voir le poste → Accueil → Navigation**. The phone sends a sample right turn in 300 metres. Choose **Retour au test**, then **Tester le son et le micro**. The phone sends a half-second beep and checks the simulated microphone signal coming back from CE. Look for **Test terminé**. Use **Refaire le test** to repeat it.
2. Choose **Voir le poste → Radio → Rivage FM 103,2**. Under **Audio téléphone**, change the volume with **−** and **+**. Use **Couper** to mute or **Rétablir** to restore the previous level.
3. Open **Médias**. Tap **Précédent**, **Lecture / pause** and **Suivant**. The simulated phone sends back a short low, medium or high tone. Watch **Dernier état reçu** change from **Arrêt** to **En lecture**, **En pause** and **En lecture**. Return to **Radio** and tap **Reprendre** in the top bar.
4. Choose **Simuler la coupure**. The simulator removes and reconnects the phone on the same port. Look for **De retour !**.
5. Choose **Terminer la session**. The phone stays plugged in. The dashboard shows **Session finie** and keeps **FM 103,2** selected. Tap **Relancer** to start a new session from the dashboard. You can repeat either test as often as you like.
6. Choose **Voir le poste → Quitter** or close the QEMU window to finish.

![The reconnected phone in CE with Simuler la coupure above and Terminer la session below](projection.png)

![The simulated phone projects a fictional right turn and a Retour au test button](projection-navigation.png)

**Navigation** appears only if the phone requests the [navigation key](https://github.com/prototux/AARE/blob/9a82bb056faf87413f98d423982bdc592669ccd6/aap/src/main/proto/aap_protobuf/service/media/sink/message/KeyCode.proto#L277). The dashboard sends a press and release, then asks the phone to resume video. The phone chooses what to show. The demo sends one static H.264 picture. It uses no maps, GPS or route calculation. **Reprendre** in the top bar resumes projection without a navigation request.

![The lab radio with Rivage FM 103,2 selected, phone volume at 6, Couper and Reprendre](projection-radio.png)

The phone starts at **6/10**, about 4 dB below full output on the tested CE image. **0** is silent. The level applies to media, speech and alerts, including sound already queued in CE. It survives the simulated cable interruption and resets when the demo exits. It leaves the microphone and the PC's master volume alone. Even with **Couper** enabled, the phone can receive the simulated microphone signal. **Test terminé** confirms that exchange. It cannot tell whether you heard the beep.

![The native media tab showing En lecture above the three buttons the simulated phone requested](projection-media.png)

The phone decides which media buttons are available. Each tap sends one press and release while CE keeps the dashboard on screen. The demo uses 80 ms test signals at 300, 500 and 750 Hz. It has no music player or track list. If USB stalls, CE keeps at most one unsent command and discards it after one second. A new connection starts with no buttons until the phone requests them.

**Dernier état reçu** shows the last playback state sent by the phone. Tapping a button alone never changes it. If the phone stops reporting, that state may go stale. **État non communiqué** means the lab has no usable report for this connection. The phone can report playback even if it requests no buttons.

Changing screens leaves the phone audio playing. Unplugging or ending the session discards queued phone audio. The [lab radio](radio.md) simulates presets and RDS information and produces no FM sound.

The guest borrows the emulated EHCI controller. **Use these binaries only inside the disposable emulator.** The harness supplies its own application and test driver on a temporary eMMC. It provides no vehicle installation path.

## Read the connection status

Open **Accueil** for a short hint. The top bar keeps the same status and action visible on **Radio**, **Médias** and **Affichage**. Your preset, volume, mute and theme survive a new session until you quit.

| Android Auto status | What to do |
| --- | --- |
| **Déconnecté** | Connect the phone. The simulator does this automatically. |
| **Détection...** or **Connexion...** | Wait while CE checks the port and opens the connection. You can still use the dashboard. |
| **Connecté** | Tap **Reprendre** to return to the phone. |
| **Reprise...** | Wait for a picture. CE requests a fresh stream once if the first request times out. |
| **Sans image** | Tap **Réessayer** to request video again in the current session. |
| **Session finie** or **Interrompu** | Check the phone, then tap **Relancer** once. CE starts a new session with the device still attached. |
| **Clé USB** | Remove the stick to free the port. Windows CE keeps control while the stick is mounted. |
| **Indisponible** | Quit and restart the lab. Check the guest log if this persists. |

![An earlier day-mode build after a connection loss with Relancer, FM 103,2 and volume 5](projection-interrupted.png)

## How reconnection works

The dashboard registers the USB driver once per run. Between sessions the native CE driver owns the port. The [upstream connection timer](https://github.com/EllieCZSK/medianav-android-auto/blob/2104a4322d5b96d3e65e9abd85e091792e55397d/platform/wince/wait.h) gives CE five seconds to mount a stick before attempting projection. A mounted stick stays with CE. The dashboard clears the previous phone's picture, gestures, keys and playback status when the session ends.

A confirmed unplug allows a replacement after the detection delay. After a goodbye, timeout or failed connection, the dashboard waits for **Relancer** or a new attachment. Each tap starts one full five-second check. The button disappears during the check. A stick mounted during that time keeps the port. If you prefer to unplug, leave the port empty for at least three seconds so CE can distinguish removal from a USB mode change. **Quitter** cancels a pending check, stops transfers and unloads the test driver.

## Run the checks without a display

Run [`make test`](development.md#start-with-the-shared-interface) without a ROM to check all input colours. The guest tests below also exercise the decoder, CE display driver and touch input.

```sh
make test-aoa-peer
make test-aausb IMAGE=private/NK.bin
make test-projection IMAGE=private/NK.bin
make test-projection-demo IMAGE=private/NK.bin
```

| Target | What success establishes |
| --- | --- |
| `test-aoa-peer` | Without a ROM, the portable USB host and synthetic accessory handle transfers up to 16 KiB, partial socket writes, bad lengths and disconnects. Socket pairs and a mock ADB client check the Android relay and cleanup. |
| `test-aausb` | CE loads the RT driver, reads the port state, exchanges 513 bytes with each peer, recognizes the unplug and [returns the port to storage](development.md#return-the-usb-port-to-windows-ce). |
| `test-projection` | Unplug during video, a blocked USB write and a phone that stops answering each lead to a new session. One boot continues through a goodbye, USB storage, a third phone session and **Quitter** during a pending read. Checks include the client identity, eight services, whole-screen pixels, touch, day/night, video recovery, microphone closure, the selected preset and an unchanged USB disk. Separate runs check audio across screen changes, announcements and disconnections. |
| `test-projection-demo` | Four sessions in one boot include two cable interruptions and one dashboard relaunch. Automated taps test the audio link twice per session and visit the radio and media tabs. The first session also opens navigation. The host checks 12 pairs of microphone packets per audio test, microphone closure, 20 output tones, screen pixels, storage handback and dashboard exit. Captures appear in `build/screenshots/phone-*.ppm`. |
| [`test-aare`](#check-against-a-second-phone-implementation) | A separate JVM runs AARE's phone protocol stack against the same CE binary. The phone and CE each reject a wrong certificate. A paired run then verifies two connections, touch, key reports, playback status, speech, microphone data, day mode and video focus. |

For a visible automated run with SDL audio, build the demo and use `PYTHONPATH=rom python3 -B tests/phone_demo.py build/qemu/qemu-system-mipsel private/NK.bin --display --check`. The WAV checks run in headless mode.

The [phone controls test](../tests/projection.py) tries no buttons, navigation only, next only, all three media keys and removal. Each new request on the open channel replaces the previous one. When a blocked USB write clears, only a fresh press may reach the phone. An expired navigation request falls back to ordinary projection. The AARE test independently decodes eight key reports per session. The dashboard keeps video focus during media commands and returns it after the navigation key release.

The lab uses channel 9 for [playback status](https://github.com/prototux/AARE/blob/9a82bb056faf87413f98d423982bdc592669ccd6/aap/src/main/proto/aap_protobuf/service/mediaplayback/message/MediaPlaybackStatus.proto). Channel 8 remains reserved for Bluetooth. Tests check status changes while projecting, absent reports, closing and reopening each channel, and a track message with 150 KiB of artwork. The lab ignores titles and artwork.

RT ends the session on an invalid message, a request on a closed channel or a damaged record. The dashboard then shows **Interrompu** and keeps the radio. The [receiver tests](https://github.com/guilhem/rt-androidauto/blob/main/tests/test_receiver.c) cover those cases.

The [timeout tests](../tests/projection.py) leave the phone plugged in with its microphone channel open. While the phone has stopped reading, the radio must accept a new preset and show **Reprise...** on demand. Old taps must disappear and a press already sent must receive its release. In one scenario the phone then stops reading for good and the blocked write times out after two seconds. In the other it reads everything but never answers, and the session ends after ten seconds.

On either timeout, CE stops transfers, closes the microphone and restores the radio. The test changes the preset, keeps the silent phone attached for over ten seconds and checks that CE makes no automatic attempt. It then connects a fresh peer.

The [relaunch test](../tests/projection.py) drops the first connection before the phone replies. Two taps must start just one session on the same accessory. The test checks video and touch, ends the session and inserts a read-only stick during the next attempt. CE must read the marker and leave the disk unchanged. Swapping the stick for a phone within three seconds must make **Relancer** available again. The test then quits during detection.

The [voice test](../tests/projection.py) separates local microphone warmup from transmission. A voice session can keep CE capturing the synthetic signal. Only an explicit microphone request on an open channel starts delivery to the phone. Closing or reopening the channel cancels that request. A control ping after channel closure lets the test drain packets already in flight before checking for silence. Outside a voice session, closing the active channel also stops local capture.

For a new request during warmup, the lab drains completed input buffers, skips three more 1,024-sample buffers and clears the speech filter. This covers the block being filled and the driver delay measured on this CE image. It also discards a short part of the sound after the request. The ring still holds 256 ms of mono input at 48 kHz. A cold start keeps its first sample. A repeated request during delivery keeps the stream and its timestamps intact.

The test uses the [numbered input signal](../rom/dma.c) and the board clock to check that the first transmitted block follows the request by at most 250 ms. In QEMU the delay is 25 to 45 ms. The session thread gives way after each USB poll. Without that, the microphone thread waited up to 2.8 seconds for the lock. It also checks the filter startup and continuous capture across voice events. A real driver could buffer different amounts of audio. The delay and the effect on speech recognition need measurement on hardware.

The [audio check](../tests/projection_audio.py) sends two seconds of distinct tones on the left and right media channels, the speech stream and the system stream. It measures each frequency in 20 ms windows during a trip to the radio and back. The test allows up to 128 ms of remaining WAV output for buffered samples and request delivery. It also checks for silence during the next prefill. The WAV omits idle time and cannot predict when a car speaker goes quiet.

A second boot starts with speech at **3/10**. The phone stops acknowledging microphone packets until the capture queue fills. The dashboard must still mute all three output streams. After the touch and audio buffers settle, every recorded sample must be zero through reconnection and the start of new playback. **Rétablir** must bring back all four tones at the previous level. The [CE adapter](../tests/projection_wince.c) applies `waveOutSetVolume` to each open phone stream before its first write and on each adjustment. The gain curve is specific to the tested kernel.

Another check alternates four 80 ms announcements between speech and alerts over silent stereo media. It checks the level and duration of each announcement and every sample in the gaps. Reusing a drained 16 kHz output on this CE image replayed two samples from the previous announcement. The lab now reopens that output when a new packet arrives and all its queued buffers are done. It reapplies the current volume before writing.

On unplug and on orderly shutdown, the lab calls `waveOutReset` on all open outputs and closes the two 16 kHz streams. The 48 kHz media output stays open to preserve the microphone clock.

The [output recovery probe](../tests/recovery_wince.c) runs in its own CE boot. It rejects selected calls to open, prepare, write and release buffers, including a failed write halfway through the initial silence. Other calls go to the CE driver. After cleanup the host checks all 67,200 stereo frames in 70 numbered packets. This crosses the 32-slot queue twice. The lab drops a rejected packet and retries cleanup before reusing its buffer. A persistent driver error can still silence the affected stream.

## Check against a second phone implementation

The optional [AARE](https://github.com/prototux/AARE/tree/9a82bb056faf87413f98d423982bdc592669ccd6/aap) check replaces the Python phone with the project's JVM protocol module and the Annex B parser from [PhoneSim](https://github.com/prototux/AARE/blob/9a82bb056faf87413f98d423982bdc592669ccd6/aap/src/test/kotlin/net/prototux/aare/aap/sim/PhoneSim.kt). The [lab adapter](../tests/aare/Bench.kt) supplies the USB transport, screen choices and test signals. The Android application, Google services and the PhoneSim TCP server stay off.

Start with the demo and web build prerequisites above. Add Git, Bash, curl, GNU coreutils and a JDK (tested with OpenJDK 25 on x86-64 Linux). Set `JAVA_HOME` if the intended JDK is outside `PATH`. Fetch once from the repository root.

```sh
git clone --filter=blob:none --no-checkout https://github.com/prototux/AARE.git build/prototux-aare
git -C build/prototux-aare sparse-checkout set --no-cone /LICENSE /aap/src/main/ /aap/src/test/kotlin/net/prototux/aare/aap/sim/PhoneSim.kt
git -C build/prototux-aare checkout --detach 9a82bb056faf87413f98d423982bdc592669ccd6
bash tests/aare/build.sh --fetch
```

The fetch step checks about 77 MiB of Maven artifacts against [pinned SHA-256 digests](../tests/aare/artifacts.lock). The following command runs offline. Set `AARE=/path/to/checkout` to reuse a clean local tree at the same revision.

```sh
make test-aare IMAGE=private/NK.bin
```

Expect two certificate refusals followed by `PASS: AARE with CE`. In a first disposable boot the phone must reject an unexpected guest certificate during TLS. In a second one CE must reject an unexpected phone. The last boot uses the exact fingerprints. Two JVMs share one temporary phone identity and each opens eight channels. AARE sets up the microphone channel before opening it. Each session starts with no reported playback state. After successive media key releases the JVM sends playing, paused and stopped. The lab compares each full media screen with its reference. It also checks five H.264 pictures via sample pixels, two 400 Hz bursts, 12 pairs of microphone packets per session, daytime colours and the radio preset. It ends with an orderly goodbye and a read from an unchanged USB disk.

Keep the [GPL-3.0 source](https://github.com/prototux/AARE/blob/9a82bb056faf87413f98d423982bdc592669ccd6/LICENSE), toolchain and generated classes in your local build. They retain their own licences. The normal demo and `make test` run without this optional toolchain.

## Project from an Android emulator

Use the [AARE Android app](https://github.com/prototux/AARE/releases/tag/v1.6.0) to run a media player or a Car App Library sample in a second VM. AARE draws the screen. Windows CE decodes it and sends taps and button presses back. This path uses AARE's [developer server](https://github.com/prototux/AARE/wiki/Developers#testing-without-a-car-the-desktop-head-unit). Google's Android Auto app has separate head unit requirements and is outside this test.

![AARE's app list displayed in Windows CE with Auxio and the AndroidX navigation sample installed](projection-aare-app.png)

**Use only an isolated, disposable Android instance without personal accounts or data.** AARE remembers a head unit for the developer connection. Pairing here can replace a previous test receiver's identity.

1. Prepare the [CE demo](#build-the-demo) and a local Linux ADB server with access to the Android VM. Install AARE in the VM. The JVM test and its build tools are optional.
2. In AARE settings enable **Head unit server**. Leave **Accept from the network** and phone screen sharing off. Disconnect any other receiver. Use a short private temporary path if ADB reports a Unix socket path limit.
3. Set the exact serial of the disposable VM. Replace the example below. Check that the first command using ADB reports `device`.

   ```sh
   export AARE_DEVICE=emulator-5554
   adb -s "$AARE_DEVICE" get-state
   make demo-aare-app IMAGE=private/NK.bin
   ```

4. CE accepts only the phone certificate it was given before boot. On the first run the terminal prints the SHA-256 of the certificate CE refused. If it comes from your test instance, close CE and start again with `make demo-aare-app IMAGE=private/NK.bin AARE_PIN=<value>`.
5. The first accepted connection normally closes too. Compare the 16 hexadecimal digits shown by AARE with the start of the printed SHA-256 fingerprint. Only if they match, tap **Trust** in AARE, then **Relancer** on CE. If there is no matching prompt, close the CE window. The same CE identity is used for every retry in this run.
6. Wait for AARE's dashboard and open the app list. Select the exit tile to return to the CE dashboard. Tap **Reprendre** to return to the same session.
7. To start a new session, tap **Disconnect** in AARE. In 1.6.0 this also stops its server. Leave AARE with Android's Back button and reopen it. Tap **Relancer** on CE. If CE shows **Interrompu**, check **Head unit server** on Android and try again. No terminal input is needed.
8. Choose **Quitter** on the CE dashboard or close the QEMU window to finish. Turn off the developer server and forget the test receiver in AARE or discard the VM.

If CE shows **Réessayer** on the first connection, the phone took more than about four seconds to send a picture. Choose it once the phone has caught up.

To hear a media app, use Android 10 or later. In AARE open **Car audio → Screen-capture permission** and accept Android's prompt. The permission ends when AARE's process stops.

The [relay](../tests/aare_app.py) forwards one private Unix socket through ADB to `localabstract:aare_hu`. It translates the USB fixture's length prefixes and leaves the projection stream intact. The ADB server must share the host filesystem with the relay. The relay removes its own forward and temporary CE files on exit. Each new run generates a fresh identity, so AARE may report a changed certificate.

### Results with Android 11

The Android 11 and Android 9 sessions below used an earlier build with another protocol core. They have not been repeated with RT.

With terminal input closed, AARE 1.6.0 and CE completed two projection sessions in one boot. After manual pairing, **Relancer** started the first session. Disconnecting in AARE and tapping **Relancer** while its server was offline left CE on **Interrompu**. After reopening AARE, another tap restored video. Returning to the dashboard showed **FM 103,2**, volume **5/10** and the day theme. **Reprendre** restored video again in that same session.

![Music Player on the projected screen, playing the 450 Hz test track at 0:06](projection-aare-audio.png)

Bliss OS with Android 11 ran in QEMU with VirGL graphics and AARE 1.6.0. Picture, touch and media sound worked in the same session. Three local test tracks at 330, 450 and 750 Hz made it possible to compare the title on screen, Android's media session and the frequency recorded at the CE output.

| Player | Previous and next in CE | Choosing a track on the projected screen |
| --- | --- | --- |
| [Fossify Music Player 1.8.6](https://github.com/FossifyOrg/Music-Player/releases/tag/1.8.6) | Previous restarted the track, then selected the one before it. Next was not tried. | The title, media session and sound all changed to the chosen track. |
| [Auxio 4.1.5](https://github.com/OxygenCobalt/Auxio/releases/tag/v4.1.5) | Both changed the track and the sound. | The title changed to 450 Hz while Auxio kept playing 750 Hz. In the one run that continued, Previous then crashed AARE. |

Use Fossify Music Player for this test. From their source code, AARE can fall back to a play request that Auxio does not handle. Fossify returns whole lists even though AARE asks for 50 items at a time, so a larger library may fail to open. The test had three tracks.

The Android encoder labels its colours with three zeros in the H.264 header. The decoder treats exactly that combination as limited-range BT.601. Eight flat colours recorded on this VM differed from their source by 1.3 levels out of 255 on average. Other unsupported labels are still refused.

The Fossify session had no refused picture or dropped audio packet. Two earlier Auxio sessions dropped 1.4 and 6.7 seconds of sound because packets arrived faster than CE played them. Short gaps of 21 ms were already present in the sound received from Android. These are emulator measurements and say nothing about playback in a car.

Cover art can push a track message to about 150 KB, more than the earlier build accepted. The RT build allows 512 KiB.

### Results with Android 9

On Android-x86 9.0-r2 with AARE 1.6.0, [Auxio 4.1.5](https://github.com/OxygenCobalt/Auxio/releases/tag/v4.1.5) indexed two local test signals. After starting playback in Auxio, **Médias** in CE could pause, advance and go back. Android's media session confirmed the state and file changes. CE received playback status. This run carried no Auxio sound. Android's [playback capture API](https://developer.android.com/media/platform/av-capture#capture_audio_playback) starts at Android 10.

The [AndroidX Navigation Sample](https://github.com/android/car-samples/tree/03440d5e974a060d0216b5e02a7fe3c46b7b9469/car_app_library/navigation) ran as a separate mobile debug app. It needed location permission and a GPS provider. This VM lacked one, so a test provider supplied the interface without reporting a position. **Accueil → Navigation** reopened the sample. **Favorites → Home → Continue to route** displayed changing distances, turns and lanes in CE. The route and drawing come from the sample. This checks neither live positioning nor Google Maps.

## What runs where

| Component | Role |
| --- | --- |
| [Simulated phone](../tests/aa_phone.py) | Python's TLS server checks the guest certificate. Both identities are generated for one run and removed with the temporary directory. The harness stores the SHA-256 of the phone certificate in `System/phone.pin`, and CE accepts no other phone. The server key stays on the host. |
| [QEMU accessory](../rom/usb-lab-aoa.c) | The optional `chardev` carries a four-byte big-endian size followed by 1 to 16,384 bytes. Fixed tests use socket pairs. Both interactive demos open a fresh private Unix socket connection after each accessory reset, even when the device stays attached. No TCP listener is opened by the accessory. |
| [Dashboard](../app/lab.c) | The `phones` table maps each [connection state](../app/lab.h) to a status, hint and optional action. The header, home panel and touch controls use the same entry. The CE adapter tracks USB separately from video focus and handles each action on the existing worker threads. |
| [CE adapter](../tests/projection_wince.c) | The RT driver and receiver, BearSSL, audio module and [software video adapter](../projection/video.c) run as MIPS code. The dashboard requests video focus through `aa_video_focus`. CE sends keep-alive pings even while the radio is visible. The [session](../projection/rt_session.c) connects the receiver to the dashboard. |
| [Phone controls](../projection/phone_media.h) | The receiver advertises Android [media key codes](https://developer.android.com/reference/android/view/KeyEvent) 88, 85 and 87, and navigation key 65538. The dashboard shows the ones the phone has requested. |
| [CE audio adaptation](../third_party/medianav-android-auto/ce-audio.patch) | GNU patch writes a build-only copy of `audio.c`. It opens the 48 kHz media clock before the first prompt, manages per-stream volume and recovers from rejected output buffers. The upstream checkout and [baseline test](development.md#test-simultaneous-speech-and-microphone-audio-in-ce) stay unchanged. |

The CE window handles dashboard input independently of USB writes. A worker sends phone commands under the protocol lock. Two RGB565 buffers let the window copy the last complete picture while the guest decodes the next one. This costs an extra 750 KiB in the guest. The window can hold one pending gesture with its latest move. A press still waiting to be sent after one second expires. A release for an already transmitted press can still go through. Leaving projection clears pending touches. A frozen phone screen still needs a working peer or a driver timeout to return to the dashboard.

With speech first, the original code selected a 16 kHz clock in the guest and the microphone sequence failed at sample 1,056. The patched test sends speech first without a dummy media packet. It checks 12 pairs of microphone messages for timing and continuity against a synthetic signal on each connection. The WAV output must contain both 400 Hz bursts.

## Limits

This is a controlled interoperability fixture. Use trusted media and only the local test peers or a disposable Android VM. CE pins one phone certificate chosen before boot and checks neither its chain nor its name. There is no enrollment for a real phone. The dashboard always reports the vehicle as unrestricted, which is only suitable for the emulator.

The decoder expects complete 800 × 480 Baseline access units in Annex B format with limited-range BT.601 colour. It also accepts streams with no colour label or with the all-zero label seen on Android 11. After a focus change it needs fresh SPS/PPS parameters, either separately or with the first IDR keyframe. It skips dependent pictures that arrive too early. The protocol acknowledges decoding or discarding a message before CE paints the screen. Acknowledgement rates alone cannot establish sustained 30 fps playback.

The [Google Desktop Head Unit](https://developer.android.com/training/cars/testing/dhu) emulates the car side. Here the CE guest fills that role, so the lab supplies a phone-side test peer. Google Maps, voice recognition, actual calls, LG's radio, hardware decoding, the amplifier and camera priority remain untested. Keep the kernel, credentials, private captures and logs out of public commits.
