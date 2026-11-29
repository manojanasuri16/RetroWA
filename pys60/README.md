# RetroWA (phone app)

A small WhatsApp client for Nokia S60 3rd Edition phones (N79 FP2 and N82 FP1, 240x320) running Python for S60 1.4.5. The phone does not talk to WhatsApp itself. A RetroWA relay on your PC or server holds the WhatsApp linked-device session, and the phone talks to the relay over plain HTTP (old Symbian TLS cannot reach modern servers) using the text protocol in [`../PROTOCOL.md`](../PROTOCOL.md).

## Look (0.3.0)

RetroWA looks like WhatsApp for Android, scaled to 240x320: the **dark theme** by default (colours sampled from the real app) and a **light theme** in Settings. Screens use the full screen; the softkeys work as usual (left = Options, the 3-dot menu; right = Back, Exit on the chat list).

- **Chats:** the WhatsApp top bar (title, 3-dot menu), a rounded search bar, filter chips **All, Unread, Favourites, Groups** (Favourites = pinned chats, the relay's `fav` filter), an **Archived** row with its count (opens the archived chats, hidden when there are none), chat rows with round photos, bold names, the last message with **your ticks** (blue when read) and `You: ` in groups, time and unread badge in green, pin and mute icons, `typing...` in green, and the green new-chat button. At the bottom: **Chats, Updates, Calls** (open Updates and Calls from Options); Updates has a green dot when there are new statuses. Calls lists the WhatsApp calls you received and says honestly that calls are not supported yet.
- **Conversation:** header with back arrow, photo, name and online / typing / group members; dark wallpaper with a faint doodle pattern; tailed bubbles (yours dark green on the right, theirs dark grey on the left) with the time and ticks inside, date pills, the forwarded arrow, underlined links, pictures with the time over them, reply quotes, reaction chips, and WhatsApp's input bar (emoji, Message, paperclip, camera, green mic button that turns into send when there is a draft).
- **Popups, lists and settings** in WhatsApp's dark style: line icons, title, grey subtitle, thin dividers.

## Keys (0.4.0)

Standard S60: **left softkey = Options, right softkey = Back** on every screen and popup (Exit only on the chat list). Options menus show at most six entries, the rest under **More**.

| Where | Key | Does |
|---|---|---|
| Chat list | Up / Down | Move (above the first chat: the Archived row, then the search bar) |
| Chat list | Left / Right | Previous / next filter chip |
| Chat list | Select | Open |
| Chat | Up / Down | Move through the messages; below the newest one is the input bar |
| Chat | Select on the input bar, or any number key | Write a message |
| Chat | Select on a message | Its actions: the media action first (View photo, Play voice note, Play video, Open document), then Reply, React, Copy, Forward, Delete, More (Star, Info, Edit, Save to card, Copy link) |

Updates, Calls, New chat, Search, Settings and the rest are in Options. Back always returns to the screen you came from, with the same chip, row and message selected. Outside a chat the keypad 2/8/4/6/5 also works as the arrows and Select.

## Features (RW/2)


- **Setup and linking** as before: relay address and token, Wi-Fi access point, QR code or pairing code.
- **Chat list:** filter chips and the Archived list (`/chats?filter=`), round profile photos from `/avatar` (cached on the phone), ticks of your last message (from `/msgs?n=1` of the visible chats), pinned and muted icons, online dot, `typing...`, drafts, unread badges.
- **Chat options:** mute (8 h, 1 week, always), archive, pin, mark as unread, chat info, disappearing messages, block/unblock, clear, delete.
- **Emoji drawn as pictures** (Twemoji sheets) in the chat list, bubbles, quotes, reactions, the reply bar, headers and notifications. Settings can turn them off (`?` as before).
- **Conversation:** quotes in bubbles, reaction chips under bubbles, forwarded/edited/starred/deleted marks, links in blue, read ticks, typing and online in the header, a WhatsApp-style input bar and reply bar.
- **Message actions** (Select on a message): the media action first (View photo, Play voice note, Play video, Open document, Show location, Message this contact), then Reply (sent with `&quote=`), React (the six quick reactions first, then every emoji), Copy (then Options > More > Paste), Forward (pick a chat), Delete for me / for everyone; under More: Star/Unstar, Info (own messages), Edit (own text), Save to card, Copy link.
- **Receiving media:** photo thumbnails and a full-screen viewer, voice notes downloaded as AMR (WAV fallback) and played in the bubble with play/pause and position, stickers from `/sticker`, video poster frames and *Play video* (176x144 3GP from `/video`, opened in the phone's player), document cards (type, name, size) that save with their real file name and open in the phone's app, location and contact cards, polls as read-only text.
- **Sending:** text, emoji (Options > Send emoji), photos from the gallery or the camera, voice notes recorded in the app (`audio.Sound.record`, AMR; if recording fails you pick a recording file instead), videos and any file as a document. Files go up with `POST /upload` in 8 KB chunks with a progress bar. All of it is in Options > Attach.
- **Info screens:** contact info and group info from `/chatinfo` (photo, about, number, members with admin marks); group actions rename, description, add/remove member, make/dismiss admin, invite link, leave; *New group*. Own profile from `/me`, edit name and about with `/setme`.
- **New chat** from contacts (`/contacts`) or by number (`/newchat`); search all chats and messages (`/search`) or one chat (`/msgsearch`).
- **Status updates** (`/statuses`, `/status_items`): text statuses on a colour, photo statuses, videos play in the phone's player.
- **Settings:** theme (dark / light), relay address and token, notifications (off / banner in the app / popup note, also used when RetroWA is in the background), beep, download media previews, font size, emoji pictures, access point.
- **Live updates** over the long poll, including reactions, edits, deletes, read and group events. The incoming-call popup (*Reject call / Ignore*) stays; calling is not supported.

## Removed in 0.4.0 (to keep it reliable)

Sending a GPS location (needs a GPS fix and phone setup), opening links in the browser (now *Copy link*), calling a shared contact's number, the camera shortcut on the chat list (Attach > Take a photo in a chat stays), the canvas action overlay (now a standard S60 list) and all number/star/hash shortcuts.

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
| `rwmedia.py` | avatars, thumbnails, stickers, downloads, voice notes, uploads, recorder, camera, file picker (a mix-in of the app) |
| `assets/` | Twemoji sheets pre-blended on RetroWA's colours and `emoji.txt`, built by `tools/make_emoji.py` from RetroTele's emoji list |
| `launcher.py` | installed as `default.py`; imports the app and shows/logs any load error |
| `build_sis.sh` | builds `dist/RetroWA.sis` with ensymble |
| `tests/` | fake S60 modules, a fake relay (Python 3), PC tests, PNG previews |
| `tools/` | `check_py22.py`, `check_ints.py`; `ptools` links to the shared ensymble + Python 2.7 in `../../retrosend/tools` |

## Build

```sh
sh tests/run.sh          # Python 2.2 checks + PC tests against the fake relay
sh tests/preview/preview.sh /tmp/retrowa-preview   # 24 PNG screenshots, dark and light (needs Pillow, Noto Sans)
sh build_sis.sh          # dist/RetroWA.sis
```

- **UID:** `0xE7A3D5F2`.
- **Capabilities:** NetworkServices, LocalServices, ReadUserData, WriteUserData, and UserEnvironment (recording, camera), all user-grantable.
- **Heap:** 4 KB to 16 MB.
- **Install drive:** C:, so no memory-card resource fix is needed.
- **Platform:** S60 3rd Edition as a whole (`0x101F7961`).
- **Signing:** the self-signed certificate is created in `cert/` on the first build and is git-ignored.

To try the app by hand, run `python3 tests/fake_relay.py --host 0.0.0.0 --port 8080 --token secret` and point the phone at it.

## Install

Install Python for S60 1.4.5 first, then `RetroWA.sis`. The phone must accept self-signed apps (Open4All on the N79).

## Credits

Emoji images: [Twemoji](https://github.com/twitter/twemoji) by Twitter, Inc and other contributors, CC-BY 4.0. The emoji lookup and drawing, the reaction strip idea and the file-picker walk are adapted from RetroTele.
