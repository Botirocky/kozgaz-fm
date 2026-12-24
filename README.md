<p align="center"><img src="src/kozgaz_fm/kepek/logo.png" width="180" alt="Közgáz FM"></p>

# Közgáz FM

A school bell system and break-time music player. It rings the bells by itself according to the bell schedule, plays music during breaks from local MP3s, YouTube or Spotify, and can make PA announcements.

![Control panel](docs/vezerlopult.png)

The user interface is in Hungarian.

## Features

- **Automatic bells:** start-of-lesson, end-of-lesson and warning bells (X minutes before), several bell schedules (Normal, Shortened…), weekly plan, schedule generator.
- **Break music:** folder, MP3 files / .m3u, YouTube (link, playlist or search), Spotify (Premium, Web API). Only in breaks longer than a set length; fades out before the bell; morning music.
- **YouTube prefetch:** the next songs are cached, so playback does not stutter and keeps going through short network outages.
- **Calendar:** days off, school holidays, Hungarian public holidays with one button, exception days.
- **Announcements:** immediate or scheduled, read-out text (TTS) or an audio file, with a gong; the music ducks meanwhile.
- **Alarm:** a continuous alarm sound with one button, with confirmation, on its own page (not on the control panel).
- **Today switches:** no bells today / no music today / today's schedule (for example shortened lessons).
- **Hallway display:** full-screen clock, countdown, the song now playing, the song-request QR code (F11).
- **Operation:** runs in the tray, starts automatically, single instance, audio output selection, log, settings export/import, built-in help, clock sync monitoring.
- **Custom sounds:** your own bell sound, tune or jingle copied into the app folder; if a sound is missing, the built-in one plays.
- **Crossfade:** break songs fade into each other (adjustable; stops instantly for the bell).
- **PIN code:** the settings pages can be locked with an admin PIN, while the control panel stays free to use.
- **Special events:** preset fire drill (starts and stops by itself), extra bells (for example the start of a ceremony) and quiet periods (final exams, tests: no music or announcements, the bell is muted or quiet).
- **Web control from a phone:** bells, music (with the list of upcoming songs and skipping), announcements with editable templates, today switches, quiet period with one button and the alarm, from a browser on the school network, password-protected; can be added to the phone's home screen. Every web action is logged.
- **Song requests by QR code, automatically:** a student scans the QR code and types a song (or scans a song's own QR code), and if the song passes the checks it goes straight into the next free slot of the break music. Anything that cannot be checked goes to the admin for approval. Daily limit per phone, length limit, blocklist, duplicate filter; approval for everything can be turned back on with one switch. With a separate song-request server the request page also works on mobile data (the app fetches the requests from it), and a printable A4 poster (PDF) with the QR code can be saved. The PHP source of the server is in `zenekeres-szerver/` (Docker).
- **Backup machine:** two machines (for example the Windows PC that drives the speakers and a Pi) watch each other; if the main one fails, the backup takes over the bells within about 15 seconds and hands them back when the main one works again. The backup copies the bell schedule and the calendar by itself.
- **Loudness normalization:** every song plays at the same loudness (EBU R128 measured once with ffmpeg in the background); bell and alarm sounds are not changed.
- **Statistics:** what played, how often, how many requests, how accurate the bells are; daily music time, top list, CSV export (for example for royalty reporting), weekly summary on the web panel.
- **School year import:** from the school's website (kghsz.hu, together with the bell schedule), from an .ics file or a Google Calendar/webcal link with one click: holidays as days off, shortened and Saturday workdays as exception days, with a preview.
- **Sound zones:** several audio outputs (for example hallway, yard, staff room), with bells, music and announcements switchable per zone and separate volumes; the alarm always plays everywhere.
- **Admin notifications:** ntfy (phone) or e-mail when a bell is missed, there is an error, the audio output disappears, an alarm starts or the backup machine takes over; morning self-test on school days.
- **Music blocks:** a different music source per break and per day, by the break's number (also on shortened days).
- **Filter:** swear words (also starred and leetspeak forms), "Explicit" tags, your own blocklist, skipping age-restricted YouTube videos.
- **Moderation:** block the current song with one button, remove a requested song from the queue, ban an abusing phone for a week, from the app and from the web panel.
- **Lyrics filter:** downloads the song's lyrics, scores the swear words and removes very explicit songs from the queue; three sensitivity levels; works for MP3, YouTube, Spotify and requests.
- **Light and dark theme**, today's timeline on the control panel.
- **Automatic updates from GitHub:** its own update window with a changelog; installs by itself only outside school hours, from a SHA-256-verified package (Windows installer, Linux and Debian packages, the Pi too).
- **Közgáz FM OS:** its own Raspberry Pi system: starts in kiosk mode after power-on, can be managed remotely over VNC, works as a Spotify Connect speaker, hardware watchdog and freeze detection. Docs: [pi-os/OLVASS-EL.md](pi-os/OLVASS-EL.md).

### Web control and song requests

<p>
  <img src="docs/webpanel.png" width="560" alt="Web control: bells, break music with the next songs, approving requests, today switches and schedule">
  <img src="docs/zenekeres.png" width="220" alt="The students' request page on a phone">
</p>

### Backup machine

![Backup machine settings](docs/tartalek.png)

### Updates

![Updates](docs/frissites.png)

## How the lyrics filter works

1. Clean the title: the app removes "(Official Video)", "ft. …" and similar suffixes, and splits artist and song.
2. Look up the lyrics with the public [LRCLIB](https://lrclib.net) API. Only the song title and the search text typed by the student are sent, never the student's name or phone. A match only counts if the title, the artist and the length all fit. If there are several versions (for example radio and original), the most explicit one decides.
3. Score: strong words are worth 5 points, medium ones 3, mild ones 1. The app recognizes inflected, unaccented, starred and leetspeak forms (`f*ck`, `sh1t`, `kurvára`), but leaves similar innocent words alone (`szarvas`, `baszk`, `pocsolya`).
4. Decide: the song is explicit if it reaches a certain number of strong words, or goes over a score density (points / 100 words).

| Sensitivity | Strong words at most | Score density at most |
| --- | --- | --- |
| Strict | 1 | below 3 |
| Normal (default) | 4 | below 5 |
| Relaxed | 14 | below 20 |

The app stores the results on the machine (only the scores, not the lyrics), so it looks up each song only once.

**Limits.** This is not a perfect filter. The service does not know many Hungarian songs, and it is sometimes overloaded. If the lyrics are not found, a song from your own lists can still play after the title and age filters, but a requested song is not added automatically; it waits for approval. The app checks what the video title claims, so it cannot catch a mislabelled video. A mildly swearing song can pass on Normal.

## Song request API

The QR code leads to `http://<machine>:8080/keres`. You can request a specific song directly like this (the code made with the *Song's QR code* button contains this too); the phone sends the request as soon as the page opens:

```
http://<machine>:8080/keres?szam=Queen%20Don't%20Stop%20Me%20Now
```

Your own front end can call the API too, without login, on the school network. The device is identified by the `kfm_eszkoz` cookie, which the first response sets:

```
GET  /api/v1/zenekeres    state of the request page and your own requests today
POST /api/v1/zenekeres    {"szoveg": "Artist – title or YouTube link", "nev": "10.B"}
```

`POST` needs the `X-Kozgaz-FM: 1` header. Follow the request state in the response and with `GET`: `kereses` (searching), `varakozik` (waiting), `elfogadva` (accepted), `szol` (playing), `elutasitva` (rejected, with the reason in the `ok` field).

## Install

- **Windows:** `KozgazFM-<version>-telepito.exe` from the Releases page (no admin rights needed).
- **Debian / Ubuntu:** `sudo apt install ./kozgaz-fm_<version>_amd64.deb` with the file from the Releases page (uninstall: `sudo apt remove kozgaz-fm`; settings in the user folder are kept).
- **Linux (other distros):** `tar xzf KozgazFM-<version>-linux-x86_64.tar.gz && ./KozgazFM-*/telepites.sh`
- **Raspberry Pi:** write `KozgazFM-OS-<version>-arm64.img.xz` to an SD card with Raspberry Pi Imager.
- **Server in one step (Debian / Ubuntu / Raspberry Pi OS):** `curl -fsSL https://raw.githubusercontent.com/Botirocky/kozgaz-fm/main/szerver-telepito.sh | sudo bash`. It installs the latest `kozgaz-fm-szerver` package (checksum verified), PipeWire audio, opens the web port in ufw/firewalld, starts the web Közgáz FM, checks that it answers and prints the address and first password. A `zenekeres-kulcs.txt` next to the script (or `--zenekeres <file>`) also turns on song requests. Options: `--help`.

Installed copies get new versions by themselves through the updater (outside school hours).

## Development

```bash
uv venv -p 3.14 && uv pip install -e ".[dev]"
.venv/bin/python -m kozgaz_fm
.venv/bin/pytest -q
.venv/bin/pyinstaller --noconfirm packaging/kozgaz-fm.spec
```

`eszkozok/hangok.py` generates the built-in bell sounds, and `eszkozok/kepernyokep.py` makes the UI screenshots. A `v*` tag starts the release (GitHub Actions: Windows installer, Linux package, Debian package, wheel and Pi image). Build the .deb locally after the PyInstaller build with `packaging/debian/epit-deb.sh`, and the Pi image with `pi-os/epit.sh`.

User guide (Hungarian): [src/kozgaz_fm/sugo.md](src/kozgaz_fm/sugo.md) (also on the *Help* page in the app).

## Changelog

<details>
<summary>What's new, by version</summary>

### 1.25.4
- Fix: the program could freeze for good, without any bells, if the volume changed at the moment a playback was closing. It happened mostly on computers with no working sound device.

### 1.25.3
- Fix: if the program freezes for more than 20 seconds, a bell that is at most a minute late still rings. Older ones are only reported as missed.
- Fix: if the updater cannot start the new version, the old one keeps running and ringing.
- Fix: long background jobs (downloads, music sync) no longer hold up announcements, notifications, song requests or the backup computer.
- Fix: wrong web panel passwords only lock out the device they come from, not everyone.
- Fix: deleting cookies no longer gives a new daily song request limit on the built-in request page.
- Fix: only the owner can read the settings file and the Spotify token (Linux), and the log file is limited to 5 MB plus one older file.
- Web version: a QR code text starting with a hyphen works.

### 1.25.2
- Fix: a scheduled fire drill no longer stops the clock when the settings are locked with a PIN. Before, the drill did not end by itself and the bells were skipped until the PIN window was closed.
- Fix: a malformed link in a song request no longer stops the connection to the request server.
- Fix: a playback error no longer deletes your own music file; only files downloaded by the app are removed.
- Fix: music that was still loading when it was stopped (bell, alarm, stop button) no longer starts during the lesson.
- Fix: if a bell sound file is damaged, the built-in sound plays instead and the app reports the problem. The same damaged file played twice in a row no longer blocks the bells.
- Fix: music stopped by hand stays off for the rest of that break when a setting is saved.
- Fix: a downloaded song starts even if an earlier one left the queue meanwhile; stopping an announcement keeps the waiting bell; setting the clock back by up to a minute does not ring twice; an invalid time in the settings no longer silences the whole day.

### 1.25.1
- The *Maintenance* and *Overloaded* buttons are in the web (PHP) version too: *Settings → Song requests*, they take effect at once without pressing Save.

### 1.25.0
- Pause the request page with one click: the *Maintenance* and *Overloaded* buttons on the song request card make the students' page say that requests are unavailable because of maintenance or overload. New requests are refused until the button is switched off.

### 1.24.0
- Song requests survive a restart: the request list, the queue of accepted songs and the votes are saved and come back when the app (or the web server) starts again. A request that was still being searched is refused with "restarted, please request again" and does not count against the daily limit.
- Profanity filter also reads YouTube's own captions. YouTube hides swear words as `[ __ ]` in its automatic captions; each one now counts as a strong word, so songs without lyrics on LRCLIB are caught too.
- Only music can be requested: Shorts links, vertical videos and clearly non-music categories (comedy, gaming, news, how-to, science, sports…) are refused. Entertainment, vlog, film and education videos without lyrics are no longer accepted automatically; they wait for manual approval.

### 1.23.2
- Fix: requested songs are now always ordered by votes. Before, the next requested song after a break (for example one requested the day before) was treated as "now playing" and never moved, even if other songs had more votes.

### 1.23.1
- Fix: the web panel's Bells page no longer stops with a script error on a fresh install (the sound pickers with the ▶ button now appear).

### 1.23.0
- Search on every page (desktop and web): the box in the header (Ctrl+F, Esc clears) filters the page's lists and tables, accents ignored – songs, folders, requests, log.
- Separate window: any menu item can be dragged out of the sidebar (or right click, or the *Separate window* button) into its own large window; closing it puts the page back. The web panel opens the page in a large window without the sidebar.
- Song requests: one vote per song per IP address (IPv6: per /64), so opening the page from a new link no longer gives a new vote.
- Song requests: optional nightly clearing of the request queue (*Clear requested songs every night*, off by default).

### 1.22.2
- Fix: trying a sound or an announcement during a bell or an alarm no longer crashes the app (two internal functions had the same name since 1.21.0).
- Type check (pyright) is clean, so VS Code no longer shows errors in the source.

### 1.22.1
- Song requests: the request server writes far less to its database while students keep the page open, so a busy break does not run into the daily write limit.
- IP block: an IPv4 address written in IPv6 form (`::ffff:…`) now blocks only that address, not every such address.

### 1.22.0
- Song requests: by default 2 requests a day per phone, and a requested song must be between 1:20 and 5:00 long. The new minimum length can be set on the Song requests card and in the web panel. Machines still on the old defaults (3 a day, 7 minutes) switch to the new ones.
- Voting: everyone can vote for a song in the queue once; a vote cannot be taken back and given again. The daily vote limit is gone.
- The request page shows the school machine's real settings: daily limit, length range, the active filters and the voting rule.

### 1.21.0
- Song requests use less bandwidth: an accepted request is played from a local file when the same song is already in the request MP3 archive or in a music folder; YouTube is only used when there is no local copy.
- Song requests only from Hungary: the request page and voting answer only Hungarian internet connections, so a VPN does not get around the limits.
- Limits per person, not per browser: a device is recognised by its saved ID and by a device fingerprint together with its network, so clearing the browser or switching network does not give 3 new requests or new votes.
- Votes: a vote is not given back when the voted song has played, so nobody can vote more than 5 times a day.
- Moderation: besides a phone, an IP address can also be blocked for a week (for mobile IPv6 the whole /64 network).

### 1.20.1
- Volume levelling: a downloaded YouTube song is measured right after the download, so it already plays at the right loudness the first time (desktop and web).

### 1.20.0
- Song progress: the Dashboard, the Music page and both web interfaces show the elapsed time, a progress bar and the length of the current song.
- Main and next playlist: pick a "Then" playlist next to the main one. When the last song of the main playlist has played, the next playlist starts and becomes the main one. Without it the main playlist starts over, as before.
- Song requests: the Cloudflare Worker now only receives requests and votes and passes them to the school machine. Daily limits, blocked phones, the queue limit and vote counting are all decided on the school machine; the Worker just shows students what the machine published.

### 1.19.2
- More polished interface: better contrast, more consistent font weights, corner radii and spacing in the desktop app, the web panel and the PHP interface.

### 1.19.1
- DJ-style mixing: songs crossfade with an equal-power curve, silence at the start and end is trimmed. Manual changes (next, skip, request) use a short crossfade; for the bell the music fades out within 0.25 s and the bell is not delayed. Setting on the Music page and in the web interface: on/off (on by default), length 0–12 s (5 s by default).
- Redesigned student request page: made for phones, light and dark mode, separate views for loading, error and success.
- Plan for the final song-request setup: `docs/tervek/zenekeres-vegleges.md`.

### 1.18.2
- Own alarm sound: a rising siren sweep repeated every second, clearly different from the bells. Realistic sound: loudspeaker siren timbre, hallway echo and small variations between sweeps. It is the new default alarm sound; earlier custom settings are kept. It can be chosen for any sound as "Riasztó" on the Bell schedule page.

### 1.18.1
- The desktop app's web panel also shows the vote counts of requested songs.

### 1.18.0
- **Voting on requests:** the request page shows the (accepted) requests in the queue, and students get 5 votes a day for them (not for their own). Requests with more votes play first; ties go by request order; the song now playing does not move. The Requested songs list shows the vote count.

### 1.17.0
- **Place in the queue:** for an accepted request the request page shows its position in the queue ("3rd in line", "Next song"). Both the desktop and the web Közgáz FM send it to the relay.

### 1.16.1
- **Turn on song requests with one command:** `sudo kozgaz-fm-szerver zenekeres-be <key file>` sets the relay address, the key and the request page in the web Közgáz FM, then waits for the radio to connect. It tells you if the machine cannot reach the relay or the key is wrong. Turn off: `zenekeres-ki`.

### 1.16.0
- **Song requests without school WiFi:** a new, free Cloudflare Worker relay ([zenekeres-worker/](zenekeres-worker/README.md)). Students send requests on mobile data from the request page, and the school machine only polls outwards, so nothing needs to be opened on the school network. The request page (botirocky.github.io/kozgaz-fm) already uses it; the poster and QR code stay the same. On the school machine, enter the server address and key in the Song request settings.

### 1.15.0
- **Web Közgáz FM in the server package:** the `kozgaz-fm-szerver` Debian package also installs the full browser-managed Közgáz FM (PHP, no Docker, source: [php/](php/README.md)). Turn on: `sudo kozgaz-fm-szerver fm-be <user>`; audio plays on the machine's output, the interface is password-protected and reachable remotely over Tailscale. It has every current feature of the desktop app (separate request queue, mixing, music from the server, new poster, Log PIN).

### 1.14.1
- The Log page also asks for the PIN (if one is set).

### 1.14.0
- **Requested songs in a separate queue:** requests always play first, in request order; when they run out, the base list continues where it stopped. A played request does not come back. The Music page, the control panel and the web panel show the playback position (for example base list: 4/12).

### 1.13.1
- New song-request poster (Music → Song requests → Poster): big title, prominent vector QR code to the request page, three steps.

### 1.13.0
- Shuffle in the web controller too: *Random order (shuffle)* switch and *Shuffle now* button, which reorders the remaining songs (the current song and the requests stay in place). The control panel has a shuffle button too. API: `PATCH /api/v1/zene {"keveres": true|false}`, `POST /api/v1/zene/keveres`.

### 1.12.0
- The school's own bell sounds became the built-in sounds: start, end and warning bells. The earlier generated sounds (classic, short, melodic, gong, alarm) were removed; old settings switch over by themselves (gong → warning bell, alarm → end bell repeated). Custom sounds can still be chosen.

### 1.11.1
- Fixed the Windows release build (this is what ships the 1.10.0 and 1.11.0 changes).

### 1.11.0
- The song-request server got a Debian package (`kozgaz-fm-szerver_VERSION_all.deb`): it runs as a systemd service without Docker on Debian, Ubuntu and Raspberry Pi OS, generates the key at install time, and is managed with the `kozgaz-fm-szerver` command. Docs: [zenekeres-szerver/README.md](zenekeres-szerver/README.md).

### 1.10.1
- If the music USB stick is not in the server (empty music folder), the app does not delete the music it already downloaded, it only reports the error; the server returns 503 in that case.

### 1.10.0
- Music from the server: the app downloads the song-request server's music folder (for example a USB stick in the server) to this machine and plays it from here, so nothing streams over the network. It only downloads new or changed files, resumes interrupted downloads, and the speed can be limited (Music → Music from the server).
- New endpoints on the song-request server: `GET /api/zenek` and `GET /api/zenek/fajl` (with key, resumable).

### 1.9.0
- The Alarm page is also behind the admin PIN.
- Accepted requests are saved as MP3 into a folder (by default "Közgáz FM kért számok" in your home folder).
- You can choose which breaks have no music (Music → Break music settings).
- Request page on GitHub (https://botirocky.github.io/kozgaz-fm/): students can request on mobile data too; the QR code and the poster can point here (Music → Song requests → Request page address).

### 1.8.0
- Song requests: for a song longer than the length limit the app looks for its radio edit and plays only that; if there is none, the request is rejected.

### 1.7.0
- The alarm is back (button, web panel, fire drill, alarm sound, notification), now on its own page (*Alarm*, Ctrl+2), not on the control panel. On an alarm the app jumps to this page.
- Scrolling no longer changes settings by accident (drop-downs, number fields, times, sliders): the wheel always scrolls the page.

### 1.6.0
- Debian package (`.deb`): one-command install on Debian 12/13 and Ubuntu 22.04+, with a menu entry and an icon. The self-updater also updates .deb installs: a small system helper (pkexec) installs the package downloaded from GitHub and verified with SHA-256, and it only accepts the package of the latest official release.

### 1.4.0
- Clearer control panel: a coloured marker shows whether it is a lesson or a break, the next bell is shown in words (tomorrow, on Thursday), no empty timeline on days off, today's schedule highlights the next event.
- Grouped sidebar, *Ctrl+1* … *Ctrl+9* shortcuts.
- Visible arrows on drop-downs and number fields, consistent checkboxes, more space between button icons and text, calendar arrows visible in dark mode.
- The cards on the Music and Calendar pages fit in a default-size window.

### 1.3.0
- School data from kghsz.hu: the *From the school website* button in the *School year…* window downloads the school holidays, non-teaching workdays and the bell schedule with a preview; tick what to import.
- New installs start with the real bell schedule (07:30–15:55, 9 lessons) and the 2026/27 holidays; updates do not overwrite existing settings.

### 1.2.0
- Moderation in the app and on the web panel: block the current song with one button, remove a request from the queue, ban a phone for a week; everything can be undone and is logged.
- A blocked song is skipped from every source (also other uploads with the same title) and cannot be requested again.

### 1.1
- Lyrics filter: filters very explicit songs by scoring the lyrics, three sensitivities, for every source.
- Automatic song requests: a checked song requested by QR code goes into the queue without approval (can be turned off).
- A song's own QR code: scanning it sends the request right away.
- The title filter also recognizes starred and leetspeak swear words.
- A song that played recently cannot be requested again for a while.

### 1.0.0
The first stable release: every feature of the 0.x series (bells, break music, announcements, calendar, web control, song requests, backup machine, sound zones, notifications, statistics), tested, in one package.

### 0.10.0
- Music blocks: a different music source per break and per day (for example a calm list in the morning, hits in the long break, a party list on Friday); the app remembers where it was in each source.
- Filter: built-in swear word list and "Explicit" tags, your own blocklist (whole word or word start), skipping age-restricted YouTube videos; also applies to requests and Spotify.

### 0.9.1
- Sound zones: several audio outputs at once, bells / music / announcements and volume per zone, test sound per zone.
- Read-out announcements play with eSpeak NG in the chosen zones.

### 0.8.0
- Admin notifications to a phone (ntfy) or by e-mail: missed bell, errors, lost audio output, alarm, backup takeover, app restart.
- Morning self-test on school days: today's schedule, audio output, music source, yesterday's accuracy, updates.

### 0.7.0
- Loudness normalization: no more songs that are too quiet or too loud in the hallway.
- Statistics page: music time, top list, requests, bell accuracy, CSV export; weekly summary on the web panel.
- School year import from the school website, an .ics file or a calendar link, with preview.
- Dialog buttons appear in Hungarian (Mégse, Igen, Nem).

### 0.6.0
- Special events in the calendar: fire drill, extra bell, quiet period.
- Song requests from students by QR code, with approval.
- Backup machine: automatic takeover and handback, settings sync.
- Web panel: music queue and skipping, announcement templates (shared with the app), quiet period from a phone, installable icon.
- Song titles always appear as plain text; requested songs are only searched on YouTube.

</details>
