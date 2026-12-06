# Android CTF Challenge Template: Usage Guide

A Docker template for hosting an Android CTF challenge on a stock Android 11 emulator (Play Store image, non-root). Players get the emulator screen in a browser and can install their own solver APK. They do **not** get `adb`, so they can't `adb pull` the challenge APK.

> **Status:** template, not yet verified on a real boot. Run the [first-boot checklist](#first-boot-checklist) the first time you use it with a real challenge.

---

## How it works

```
 Player browser ──► :6080  noVNC  ──► emulator screen (touch/keyboard only)
 Player curl/web ─► :8080  uploader ─► adb install -r -t <solver.apk>
                                         (adb server is private, inside the container)
```

- **Base image:** `budtmo/docker-android:emulator_playstore_11.0`
- **noVNC (6080):** the only way players see and control the device.
- **Uploader (8080):** a small HTTP service inside the container. Its only job is to run `adb install` on an uploaded APK.
- **ADB:** runs inside the container and is **not published**. Nothing on the host or network can reach it.
- **Provisioning (`provision.sh`):** waits for boot, verifies the image is a locked-down build, installs the challenge APK(s), disables escape-route system apps, launches the challenge, then marks the instance ready.

Both published ports are bound to `127.0.0.1`. Put a reverse proxy in front for real events (see [Hosting](#hosting-for-real-players)).

---

## Repository layout

```
android_challenge/
├── apks/                 # put the challenge APK(s) here (git-ignored, baked into the image)
├── .env                  # local config (git-ignored); copy from .env.example
├── .env.example
├── .dockerignore
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── start.sh              # container entrypoint: adb server, provisioning, uploader, emulator
├── provision.sh          # boot wait, security checks, APK install, app restrictions, launch
└── uploader.py           # APK upload service
```

---

## Requirements

- Linux host with Docker and Docker Compose v2
- `/dev/kvm` available (hardware virtualization enabled). The compose file passes it through.
- Roughly 4 GB RAM and 2 CPUs free per instance (matches the compose limits)

---

## Quick start

```bash
cp .env.example .env
# edit .env: set CHALLENGE_PACKAGE (see below)

cp /path/to/challenge.apk apks/

docker compose up --build
```

Then open:

- Emulator screen: <http://127.0.0.1:6080>
- Uploader page: <http://127.0.0.1:8080>

The instance is ready when the logs show `[CTF] INSTANCE READY` and `docker ps` reports the container as `healthy`. First boot takes a couple of minutes.

---

## Configuration

Set these in `.env`:

| Variable | Default | Purpose |
|---|---|---|
| `CHALLENGE_PACKAGE` | empty | Package name of the challenge app (e.g. `com.example.blinds`). If set, it's launched after provisioning. If empty, nothing auto-launches. |
| `DEVICE_PROFILE` | `Nexus 4` | Emulator device profile. |
| `RESTRICT_APPS` | `true` | Disables Settings, Play Store, Chrome, the package installer and the Files app. See below. |

Resource limits (`cpus`, `mem_limit`, `memswap_limit`, `pids_limit`) are set in `docker-compose.yml` to protect the host. Only raise one if a test shows the emulator can't run inside it.

### What `RESTRICT_APPS=true` does

It disables these packages for user 0 (any that aren't on the image are skipped):

`com.android.settings`, `com.android.vending`, `com.android.chrome`, `com.google.android.packageinstaller`, `com.android.packageinstaller`, `com.google.android.documentsui`, `com.android.documentsui`

Why it matters: without it, a player can long-press the challenge app and uninstall it or clear its data, and nothing can reinstall it, so the instance is dead.

**Fail-closed:** if Settings or the package installer exist on the image but can't be disabled, provisioning exits with an error. The instance never becomes ready, the uploader returns 503, and the healthcheck stays red. That's intentional.

Setting `RESTRICT_APPS=false` skips all of this. Only do that for local development.

---

## Player instructions (copy/paste into your challenge description)

> The challenge runs on an Android 11 emulator (non-root). Open the web viewer to interact with the device. You can install your own APKs, but ADB access is not provided.
>
> To install an APK, either use the upload page, or:
>
> ```bash
> curl -X POST \
>   -H 'Content-Type: application/octet-stream' \
>   --data-binary @solver.apk \
>   http://<instance-host>:8080/install
> ```
>
> Limits: 50 MB maximum, one upload every 5 seconds.

### Uploader behavior

| Response | Meaning |
|---|---|
| `200 APK installed successfully.` | Installed (`adb install -r -t`). |
| `400 Installation failed: ...` | Android rejected the APK. The reason is included (bad signature, same package name as the challenge, and so on). |
| `413` | Empty upload or over 50 MB. |
| `415` | `Content-Type` must be `application/octet-stream`. |
| `429` | Rate limited: wait 5 seconds. |
| `503` | Android isn't ready yet, or too many simultaneous connections (max 4). |
| `504` | Install timed out (120 s). |

Notes:

- `-t` is used, so `testOnly` APKs (such as Android Studio "Run" builds) install fine.
- A solver can't replace the challenge app. It would need the same signing key, so the install fails with a signature mismatch.
- Installs are serialized with a lock, so concurrent uploads queue.

---

## Operating it

```bash
docker compose up --build -d        # start in the background
docker logs -f android-challenge    # watch provisioning
docker ps                           # STATUS should become "healthy"
docker stats android-challenge --no-stream
docker inspect -f '{{.State.OOMKilled}}' android-challenge   # should be false

docker compose down                 # stop and remove (next "up" gives a clean emulator)
```

To reset an instance to a clean state, use `docker compose down` then `up`. Don't rely on `restart`.

As the operator you can still get a shell with `docker exec -it android-challenge adb -s emulator-5554 shell`. That's useful for debugging and is a host-side capability players don't have.

---

## Security model

**Protected**

- No ADB exposure: no `adb pull`, no `adb shell`, no `run-as`, no port forwarding.
- Players can't uninstall, clear or replace the challenge app through the GUI.
- Players can't use Settings, the Play Store or Chrome to escape.
- Build sanity is verified on every boot: `ro.build.type=user`, `ro.debuggable=0` and SELinux `Enforcing`. This rules out `adb root`-style tricks and dev builds.
- The uploader can only run `adb install` and has size, rate and concurrency limits.

**Not protected (know these before you design the challenge)**

- **A solver APK can read the challenge APK.** `getApplicationInfo(pkg).sourceDir` points at a world-readable `base.apk`. If the flag is recoverable from a static read of the APK alone, a determined player can read it from their own app. Design challenges so the interesting logic depends on runtime behavior (native checks, runtime-derived keys, state).
- **Egress is open by default.** A solver app can send the APK to an external server. To close that, see below.
- **Special permissions are blocked.** With Settings disabled, players can't enable overlay, accessibility service, notification listener, usage access or all-files access for their solver. Normal runtime permission dialogs still work. If your solve needs a special permission, rework the challenge or the restriction list.
- **The uploader has no authentication.** Add per-team auth at the proxy if it's internet-facing.

### Optional: block outbound traffic from the container

Done on the host, so it doesn't depend on which user the emulator runs as.

```yaml
# docker-compose.yml
networks:
  ctf:
    ipam:
      config: [{ subnet: 172.30.50.0/24 }]
services:
  android:
    networks: [ctf]
```

```bash
# on the host (persist with systemd or iptables-persistent)
iptables -I DOCKER-USER -s 172.30.50.0/24 -m conntrack --ctstate NEW -j DROP
```

This drops new outbound connections from the container but still allows replies to noVNC and the uploader. The emulator doesn't need internet for this setup. If Docker IPv6 is enabled, add the `ip6tables` equivalent. Screen-based exfiltration (photographing or QR-coding the screen) remains possible but impractical for a full APK.

---

## Hosting for real players

- This template is **one container per player or team**. For multiple teams, use a spawner (for example a CTFd container plugin) or run several copies with different published ports and container names.
- Don't publish raw ports to the internet. Put noVNC and the uploader behind a reverse proxy with per-team auth and TLS.
- The challenge APK is baked into the image (`COPY apks/`). Keep the image private. Don't push it to a public registry.

---

## First-boot checklist

Run this once with a real challenge APK before you rely on the template.

1. `docker logs android-challenge` shows `Android security checks passed`, then `Verified disabled: ...` lines, then `Critical restrictions verified` and `INSTANCE READY`.
2. `docker ps` reports `healthy`.
3. In noVNC, long-press the challenge icon. App info and Uninstall should do nothing.
4. Upload a trivial solver APK and confirm `200`. Upload again within 5 seconds and confirm `429`.
5. `docker stats` shows memory and PIDS comfortably under the limits, and `OOMKilled` is `false`.
6. If you use the egress block, confirm the solver app can't reach an external host.
7. Check that noVNC doesn't expose the emulator's side toolbar or extended controls. If it does, hide them.

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Never becomes healthy; uploader returns 503 | Read `docker logs android-challenge` for a `[CTF] ERROR:` line. |
| `Android security checks failed` | The image isn't a `user` build, is debuggable, or SELinux isn't enforcing. Use the intended base image. |
| `Critical package ... is still enabled` | `pm disable-user` didn't work for that package on this image. A possible fallback is `pm uninstall -k --user 0 <pkg>`. Test it. |
| Container exits immediately or the emulator doesn't start | `/dev/kvm` missing or not permitted. Check the host's virtualization and device permissions. |
| Emulator killed or random "cannot fork" errors | Memory or PID limit hit. Check `docker stats`, `docker inspect ... OOMKilled` and the logs, then raise only the limit that tripped. |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` on an upload | The solver uses the challenge's package name with a different signature. Change the solver's package name. |
| Challenge didn't auto-launch | `CHALLENGE_PACKAGE` is empty or wrong in `.env`. |

---

## Known gaps / TODO at challenge-dev time

- Verify the first-boot checklist on the real image (`pm disable-user` on Settings and the package installer is the main unknown).
- Decide whether to apply the egress block, based on whether a static read of the APK would hand over the flag.
- Decide whether the solve needs special permissions. If it does, plan around disabled Settings.
- Decide per-player vs shared instances. A shared uploader would need a per-client rate limit rather than the current global one.
- Consider a reset endpoint or documented "restart your instance" flow for players who wedge the emulator.

**Credits:** : https://github.com/budtmo/docker-android