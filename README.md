# openhhkb

An open-source hardware remapper for the **HHKB Studio** and **HHKB Professional Hybrid Type-S**.

> [!WARNING]
> openhhkb is not affiliated with, nor is it endorsed by HHKB, PFU (a Fujitsu company), or Topre Corporation. It is an independent project which attempts to create an open-source hardware remapper.
>
> You may void your warranty by using openhhkb. **Use at your own risk.**

> [!CAUTION]
> **Dangerous rolling release** — always verify the code you are running before sending anything to your keyboard. It is not guaranteed that the official HHKB keymap tool can recover the damage done!

## Status

This project is based on reverse engineering of the keyboards' configuration protocol. It is experimental, very risky, and **not recommended for normal users**. Nothing here is stable yet.

## REALFORCE

`openrealforce` (in `cli/`) is the same CLI for the **REALFORCE RC1**, using Topre's protocol. It has only been
tested against a virtual RC1; see `cli/README.md`.

## Custom firmware

Custom firmware for the HHKB Professional Hybrid Type-S JIS was built in a separate repository,
[team-mirae/ikarosu](https://github.com/team-mirae/ikarosu), using the protocol and firmware analysis done here.
It is not part of openhhkb.

## Official tools

For everyday use, use the official remap tool:

- **HHKB Studio:** [HHKB Studio Keymap Tool](https://happyhackingkb.com/download/) ([manual](https://happyhackingkb.com/manual/studio/ug-us/en/ug/topic/keymaptool.html))
- **HHKB Professional Hybrid Type-S:** [HHKB Professional Keymap Tool](https://happyhackingkb.com/download/)

Both are available for Windows and macOS on the official download page. The two keyboards use different tools.

## License

[CC0 1.0 Universal](LICENSE) — dedicated to the public domain.
