# RetroWA (phone app)

A small WhatsApp client for Nokia S60 3rd Edition phones (N79 FP2 and N82 FP1, 240x320) running Python for S60 1.4.5. The phone does not talk to WhatsApp itself. A RetroWA relay on your PC or server holds the WhatsApp linked-device session, and the phone talks to the relay over plain HTTP (old Symbian TLS cannot reach modern servers) using the text protocol in [`../PROTOCOL.md`](../PROTOCOL.md).

## Features (0.2.0, RW/2)

- **Setup and linking** as before: relay address and token, Wi-Fi access point, QR code or pairing code.
- **Chat list** with tabs **All, Unread, Groups, Archived, Starred** (left/right switches, `/chats?filter=`), round profile photos from `/avatar` (cached on the phone), pinned and muted icons, online dot, `typing...` in the row, drafts, unread badges. `*` searches, `#` opens the chat options.
- **Chat options:** mute (8 h, 1 week, always), archive, pin, mark as unread, chat info, disappearing messages, block/unblock, clear, delete.
- **Emoji drawn as pictures** (Twemoji sheets) in the chat list, bubbles, quotes, reactions, the reply bar, headers and notifications. Settings can turn them off (`?` as before).
- **Conversation:** quotes in bubbles, reaction chips under bubbles, forwarded/edited/starred/deleted marks, links in blue, read ticks, typing and online in the header, a WhatsApp-style input bar and reply bar.
- **Message actions** (Right key, or Options > Message actions): quick reactions (+ a grid with every emoji), Reply (sent with `&quote=`), Copy text (then Options > Paste), Forward (pick a chat), Star/Unstar, Edit (own text), Delete for me / for everyone, Message info, Save to card, and per kind View photo, Play voice note, Play video, Open document, Show location, Message/call a shared contact, Open link.
- **Receiving media:** photo thumbnails and a full-screen viewer, voice notes downloaded as AMR (WAV fallback) and played in the bubble with play/pause and position, stickers from `/sticker`, video poster frames and *Play video* (176x144 3GP from `/video`, opened in the phone's player), document cards (type, name, size) that save with their real file name and open in the phone's app, location and contact cards, polls as read-only text.
- **Sending:** text, emoji (Options > Send emoji), photos from the gallery or the camera, voice notes recorded in the app (`audio.Sound.record`, AMR; if recording fails you pick a recording file instead), videos and any file as a document. Files go up with `POST /upload` in 8 KB chunks with a progress bar. *My location* appears only if the `positioning` module exists.
- **Info screens:** contact info and group info from `/chatinfo` (photo, about, number, members with admin marks); group actions rename, description, add/remove member, make/dismiss admin, invite link, leave; *New group*. Own profile from `/me`, edit name and about with `/setme`.
- **New chat** from contacts (`/contacts`) or by number (`/newchat`); search all chats and messages (`/search`) or one chat (`/msgsearch`).
- **Status updates** (`/statuses`, `/status_items`): text statuses on a colour, photo statuses, videos play in the phone's player.
- **Settings:** relay address and token, notifications (off / banner in the app / popup note, also used when RetroWA is in the background), beep, download media previews, font size, emoji pictures, access point.
- **Live updates** over the long poll, including reactions, edits, deletes, read and group events. The incoming-call popup (*Reject call / Ignore*) stays; calling is not supported.

## Design notes

- PyS60 sockets only work on the main thread, so there are no worker threads. All requests use e32socket's callback forms (`connect/send/recv(..., cb)`) with `e32.Ao_timer` timers, the same approach as RetroTele and RetroSend, and the UI stays responsive while the long poll is pending. Normal requests go through a one-at-a-time queue, which keeps the heap and the socket-server slots small, and the poll has its own connection.
- Sockets are never `close()`d while the app runs (that would stop Wi-Fi for every socket; see RetroSend `docs/PYS60-NOTES.md`). They get `shutdown(2)` instead.
- Big transfers (uploads, saving media, voice notes, videos) use a second one-at-a-time "bulk" lane, so the chat stays usable meanwhile.
- Memory: at most 120 messages and 8 decoded thumbnails/stickers, all for the open chat only, and 24 small avatars. Emoji sheets are decoded on first use. Every screen is drawn into one off-screen image and blitted to the Canvas.
- Log: `E:\retrowa_log.txt`, falling back to `C:\Data\` or `C:\`. The token is never logged.

## Files

| File | What |
|---|---|
| `retrowa.py` | the app (installed as `rwa_app.py`); `VERSION` lives here |
| `rwproto.py` | RW/1 + RW/2 parsing, URL building, text cleanup (emoji to sheet characters), word wrap, times, callback HTTP/1.0 client with chunked POST upload (no S60 imports) |
| `rwemoji.py` | fonts, emoji index and sprite sheets, drawing/measuring/wrapping text with emoji |
| `rwui.py` | every Canvas screen (a mix-in of the app) |
| `rwmedia.py` | avatars, thumbnails, stickers, downloads, voice notes, uploads, recorder, camera, file picker, location (a mix-in of the app) |
| `assets/` | Twemoji sheets pre-blended on RetroWA's colours and `emoji.txt`, built by `tools/make_emoji.py` from RetroTele's emoji list |
| `launcher.py` | installed as `default.py`; imports the app and shows/logs any load error |
| `build_sis.sh` | builds `dist/RetroWA.sis` with ensymble |
| `tests/` | fake S60 modules, a fake relay (Python 3), PC tests, PNG previews |
| `tools/` | `check_py22.py`, `check_ints.py`; `ptools` links to the shared ensymble + Python 2.7 in `../../retrosend/tools` |

## Build

```sh
sh tests/run.sh          # Python 2.2 checks + PC tests against the fake relay
sh tests/preview/preview.sh /tmp/retrowa-preview   # PNG screenshots (needs Pillow, Noto Sans)
sh build_sis.sh          # dist/RetroWA.sis
```

- **UID:** `0xE7A3D5F0`.
- **Capabilities:** NetworkServices, LocalServices, ReadUserData, WriteUserData, UserEnvironment (recording, camera) and Location (GPS), all user-grantable.
- **Heap:** 4 KB to 16 MB.
- **Install drive:** C:, so no memory-card resource fix is needed.
- **Platform:** S60 3rd Edition as a whole (`0x101F7961`).
- **Signing:** the self-signed certificate is created in `cert/` on the first build and is git-ignored.

To try the app by hand, run `python3 tests/fake_relay.py --host 0.0.0.0 --port 8080 --token secret` and point the phone at it.

## Install

Install Python for S60 1.4.5 first, then `RetroWA.sis`. The phone must accept self-signed apps (Open4All on the N79).

## Credits

Emoji images: [Twemoji](https://github.com/twitter/twemoji) by Twitter, Inc and other contributors, CC-BY 4.0. The emoji lookup and drawing, the reaction strip idea and the file-picker walk are adapted from RetroTele.
