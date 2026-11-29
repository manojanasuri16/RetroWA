# RetroWA

A small WhatsApp client for **Nokia S60 3rd Edition** phones (tested by its author on the N82 so far; made for the N79 and N82, 240x320), written in Python for S60 1.4.5.

The phone does not speak WhatsApp itself: modern WhatsApp needs crypto and TLS that old Symbian cannot do. Instead a small **relay** ([retrowa-relay](https://github.com/manojanasuri16/retrowa-relay)) runs on a PC or server, holds your linked-device WhatsApp session (the same way WhatsApp Web works) and exposes a tiny text-over-HTTP protocol ([PROTOCOL.md](PROTOCOL.md)). The phone only talks to your relay. You link the app once by scanning a QR code (or typing a pairing code) from your main phone.

## What it does (0.2.1)

Chats with tabs (All, Unread, Groups, Archived, Starred), emoji drawn as pictures, replies with quotes, reactions, edit, delete, forward, star, message info, photos, voice notes (record and play), stickers, videos, documents, locations and contact cards, group and contact info with group management, search, new chat, Status viewer, typing and read ticks, new-message and call alerts. The full list is in [pys60/README.md](pys60/README.md).

**No WhatsApp calls** (parked for now: the phone side needs a VoIP stack). An incoming call shows a popup with Reject.

## Status

- The PC tests pass (195 checks against a fake relay) and the relay is tested against a mock WhatsApp backend.
- The first version (0.1.0) was linked with a real WhatsApp account and showed chats on a real Nokia N82. Everything added since (0.2.x) has **not been run on a phone or against real WhatsApp yet**; expect rough edges. Please report what breaks.

## Unofficial client: read this

This is not made or endorsed by WhatsApp or Meta. The relay uses the open-source Baileys library to act like WhatsApp Web, which is against WhatsApp's terms, and accounts that use unofficial clients can be **banned**. Use a spare number if you care about the account. Your messages pass through your own relay, so run it on a machine you trust.

## Install

1. Run the relay (needs Node 20+, and ffmpeg and ImageMagick for voice notes, stickers and video): see [retrowa-relay](https://github.com/manojanasuri16/retrowa-relay).
2. Install Python for S60 1.4.5 on the phone, then `RetroWA.sis` from the [releases](https://github.com/manojanasuri16/RetroWA/releases). The package is self-signed and uses only user-grantable capabilities, but on a stock phone you may need an unlocked (Open4All) phone to install self-signed software.
3. In RetroWA > Settings enter the relay address (`http://<your PC's address>:1760/`) and token, then link with the QR code.

The phone and the relay must be on a network they can both reach (the same Wi-Fi, or the relay on a public address behind your own protection: the relay speaks plain HTTP).

## Build

```sh
cd pys60
sh tests/run.sh      # Python 2.2 checks + tests against the fake relay
sh build_sis.sh      # dist/RetroWA.sis
```

The build needs ensymble and a Python 2.7; the [symbian-dev-kit](https://github.com/manojanasuri16/symbian-dev-kit) sets that up (`tools/ptools` in the author's tree is a link to the same tools).

## Credits

Emoji pictures are [Twemoji](https://github.com/jdecked/twemoji) graphics (CC-BY 4.0, see `pys60/assets/TWEMOJI-LICENSE.txt`). The relay uses [Baileys](https://github.com/WhiskeySockets/Baileys). Sibling apps: [RetroTele](https://github.com/manojanasuri16/RetroTele), [RetroSend](https://github.com/manojanasuri16/RetroSend).

MIT licensed, see [LICENSE](LICENSE).
