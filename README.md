# Android CTF Challenge Template

A Docker template for hosting mobile (Android) CTF challenges on a locked-down Android 11 emulator that players use from their browser.

## The problem

Hosting an Android challenge usually means handing players an APK or giving them raw `adb` access to a device. Either way they can pull the challenge APK and solve it statically, which defeats challenges designed around runtime behavior (native checks, runtime-derived keys, app state).

## What this template does

It runs the challenge inside an emulator and exposes only what a player needs:

- **Browser access to the device.** Players see and control the emulator through noVNC. No local emulator or phone required.
- **No ADB exposure.** The ADB server stays private inside the container. There is no `adb pull`, `adb shell` or port forwarding for players.
- **Bring your own solver.** A small upload service lets players install their own APK (a Frida-gadget app, an instrumentation helper, a PoC) without being given a shell.
- **Escape routes closed.** Settings, the Play Store, Chrome, the package installer and the Files app are disabled, so players can't uninstall or wipe the challenge app or leave it through the GUI. If a critical restriction can't be applied, the instance refuses to become ready.
- **Hardened boot checks.** Each boot verifies the image is a non-debuggable `user` build with SELinux enforcing.
- **Host protection.** CPU, memory, PID and log limits keep a misbehaving instance from affecting the host.

## Who it's for

CTF authors who build Android challenges and want a reusable, reproducible way to host them, and organizers who need to run those challenges for players without giving up control of the APK.

## Requirements and hosting

- **Linux host with KVM.** The emulator needs hardware acceleration, and the compose file passes `/dev/kvm` into the container. Check with `ls /dev/kvm`. It will not run on Docker Desktop for macOS or Windows. On a cloud VM, nested virtualization must be enabled, or use bare metal.
- **Docker and Docker Compose v2.**
- **Resources:** about 2 CPUs and 4 GB RAM per instance (the limits set in `docker-compose.yml`).
- **One container per player or team.** For multiple teams, use a spawner (for example a CTFd container plugin) or run several copies with different ports and container names.
- **Ports:** noVNC on `6080` and the APK uploader on `8080`, both bound to `127.0.0.1`. For real events, put them behind a reverse proxy with TLS and per-team auth. The uploader has no authentication of its own.
- **Keep the image private.** The challenge APK is baked into the image at build time.

Quick start and full details are in [`USAGE.md`](USAGE.md).

## Limits

This is a speed bump against static analysis, not a wall. A solver APK installed on the device can still read the challenge APK's file from its own sandbox, and outbound traffic is open unless you add the optional host-level egress block described in `USAGE.md`. Design challenges so the flag depends on runtime behavior rather than on a static read of the APK. The template is also untested on a real boot, so use the first-boot checklist in `USAGE.md` before relying on it.

See [`USAGE.md`](USAGE.md) for setup, configuration, the security model and troubleshooting.



## Credits

This project is built on top of **[budtmo/docker-android](https://github.com/budtmo/docker-android)**, which provides the Android emulator container image (`budtmo/docker-android:emulator_playstore_11.0`) and the web-based VNC access this template relies on. Many thanks to its author and contributors for the work. Please refer to the upstream repository for its documentation and license terms.

This template is an independent project and is not affiliated with or endorsed by the docker-android maintainers.