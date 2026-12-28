# Pulse · An independent platform app

Pulse records one configured key. Its beat pauses on focus loss. The native
window shows the state in its title and the browser draws a strip. Both
hosts use the same Blood model and can replay each other's checked files.

## Create a separate workspace

From the Bloodsport checkout with Blood 0.0.25 on PATH, run

```sh
examples/platform-runner/external/stage.sh "$HOME/pulse-demo"
cd "$HOME/pulse-demo"
blood check
```

Choose a new directory. The script refuses an existing destination. The
result has its own workspace, application packages, SDK source copies and
web host. It needs no parent checkout, repository registry, graphics backend
or game data. Run the following commands inside that directory.

## Record on Linux

Install Clang and SDL2 development files. Use a local filesystem supporting
anonymous temporary files and linking them into place. Choose a fresh
absolute output path. Native export never replaces an existing file.

```sh
./run.sh record pulse.cfg "$PWD/session.bsic"
./run.sh replay pulse.cfg session.bsic
```

Focus the window, press K twice, then press Escape to close and save.
The title counts presses/releases and displays the current beat. Holding
the key while switching focus counts one release. The beat resets to zero
until focus returns. Replay prints `Replay 2/2` for two complete presses.

Config and replay arguments are relative keys rooted at the staged
directory. The picker receives the absolute output path separately. The
application does not request a general filesystem capability. On commit
failure the session is lost. Use a fresh name for the next run.

## Record in a browser

```sh
./run.sh web
```

Visit http://127.0.0.1:8080 and select the staged pulse.cfg. Only public/
is served. Focus the strip and press K. **Download** requests a new file.
**Save as…** requires a supported secure-context picker and user activation.
The browser may offer to replace an existing file. **Replay** checks a
selected file in scratch storage without changing the live counts. **Stop**
discards live input and releases the host, file requests and WASM allocation.
Reload to start over. Move a download under the staged directory to use
the native replay command. The app never uploads selected files.

## Adapt the app

- Edit pulse.cfg or generate one with `printf J6 > second.cfg`. Use exactly
  one uppercase ASCII letter and one digit from 1 to 9, without a newline.
  The letter selects the physical key using US key positions. The digit
  sets presentation beats per second. Replay requires the same key but
  accepts another rate.
- [model/pulse.blood](model/pulse.blood) owns event filtering, replay rules
  and beat policy. The app samples elapsed periods from a focus epoch,
  skips missed beats and never schedules simulation steps. The native
  loop polls every 8 ms while active and 40 ms while inactive. Browser
  painting follows requestAnimationFrame.
- [native/main.blood](native/main.blood) checks window, keyboard, rooted
  asset and create-only output capabilities. [public/app.js](public/app.js)
  checks local reads, download and picker routes. A capability check does
  not guarantee that a later request will succeed.
- Only the selected key and focus changes enter the log. The app uses the
  key's scancode as its source ID. It accepts those four event tags and
  validates every payload before replay. Up to 256 events fit in 8,208
  bytes. At capacity native saves and closes. The browser freezes the log
  for export. A snapshot ending mid-press can have unequal counts.
- The browser copies the used prefix before calling `input.finish_checked`.
  The native loop finalizes after closing. Both rebase to zero and append
  a 12-byte BSIC trailer. `input.checked_prefix` checks CRC-32, framing and
  supported tags. CRC-32 detects accidental corruption only. Replaying
  the bounded prefix on changes keeps the example simple. For long
  sessions, process events incrementally instead.

## Repeat the integration test

Use Linux with Xvfb, xauth, xwininfo, libXtst, Python Playwright and
Chromium installed. Set CHROMIUM to the browser executable if needed.

```sh
CHROMIUM=/usr/bin/chromium ./run.sh check
```

This builds both entry points. A private Xvfb receives XTest key and focus
events. Headless Chromium exercises the file input and downloads. The test
controls picker callbacks and writes to a real disposable origin file.
It compares exports and replays each host's file on the other. Native OS
picker dialogs, physical keyboard timing, macOS and Windows are unverified.
