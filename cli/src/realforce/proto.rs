//! Topre's REALFORCE vendor HID protocol, R3 generation (interface 2, usage page 0xFF00, 64-byte reports): the
//! same framing as the HHKB Hybrid and REALFORCE CONNECT, with a memory map in place of the HHKB's commands.
//!
//! Request:  `AA AA <cmd> <param> <len> <payload...>`
//! Reply:    `55 55 <cmd> <status> <x> <len> <payload...>`
//!
//! | cmd  | what                                   | source |
//! |------|----------------------------------------|--------|
//! | `01` | session start (0) / end (1)            | CONNECT, toprelinux; A0.12 acks it (tools/rc1-emu) |
//! | `02` | device info: model (8 ASCII) + version | A0.12: `C1HJ0000` + `0a 00 01 02` |
//! | `C0` | general request: 01 save to flash, 02 revert, 05/06 keymap A/B to factory default | A0.12 (tools/rc1-emu) |
//! | `C1` | ROM block read: `[block]` -> 32 bytes   | A0.12 (192 blocks) |
//! | `C2` | ROM block write: `[block]` + 32 bytes (into RAM until C0 01) | A0.12 (tools/rc1-emu) |
//! | `C3` | RAM block read: `[block]` -> live data  | A0.12 (161 blocks) |
//! | `E0`–`E3` | firmware update                   | CONNECT; E0 on A0.12; E1–E3 are Topre's bootloader (X1P only) |
//!
//! See `analysis/realforce-rc1-jis/` and `analysis/realforce-x1p-jp-tkl/connect-protocol.md`.

use anyhow::{bail, Result};

use super::device::Link;

const REQ: [u8; 2] = [0xAA, 0xAA];
const REPLY: [u8; 2] = [0x55, 0x55];
const TIMEOUT_MS: u64 = 3000;

pub const CMD_SESSION: u8 = 0x01;
pub const CMD_GET_INFO: u8 = 0x02;
pub const CMD_GENERAL: u8 = 0xC0;
pub const CMD_ROM_READ: u8 = 0xC1;
pub const CMD_ROM_WRITE: u8 = 0xC2;
pub const CMD_RAM_READ: u8 = 0xC3;
pub const CMD_FIRMUP_MODE: u8 = 0xE0;
pub const CMD_FIRMUP_START: u8 = 0xE1;
pub const CMD_FIRMUP_SEND: u8 = 0xE2;
pub const CMD_FIRMUP_END: u8 = 0xE3;

/// General-request subcommands (toprelinux `r3.py`, FaKeFORCE `PROTOCOL.md`; behaviour checked on A0.12 in
/// tools/rc1-emu): 01 saves the edited ROM map to flash, 02 drops unsaved edits.
pub const REQ_SAVE: u8 = 0x01;
pub const REQ_REVERT: u8 = 0x02;

pub const BLOCK: usize = 32;
pub const ROM_BLOCKS: u8 = 192;
pub const RAM_BLOCKS: u8 = 161;

/// ROM 64-71: keymap surface A, normal layer; 72-79: surface A, Fn layer. One big-endian HID usage word per key
/// slot, 128 slots = 8 blocks per layer (toprelinux `BLOCKS_KEYMAP[0]`).
pub const KEYMAP_A_NORMAL: u8 = 64;
pub const KEYMAP_A_FN: u8 = 72;
/// ROM 191: boot options; bytes 2-3 hold the application's CRC (CONNECT refuses a device where it is zero).
pub const ROM_BOOT: u8 = 191;
/// RAM 157: supported-function bitmap; 158: active Bluetooth slot; 159: battery level.
pub const RAM_FUNCTIONS: u8 = 157;
pub const RAM_SLOT: u8 = 158;
pub const RAM_BATTERY: u8 = 159;

pub struct Proto<'a> {
    dev: &'a Link,
}

#[derive(Debug, Default, Clone)]
pub struct Info {
    /// "C1HJ0000" on a JIS RC1.
    pub model: String,
    /// "A0.12", printed like CONNECT and the official HHKB tool.
    pub version: String,
    pub raw_hex: String,
}

/// A version as Topre prints it: `0a 00 01 02` -> "A0.12".
pub fn format_version(v: &[u8]) -> String {
    if v.len() < 4 {
        return String::new();
    }
    format!("{:X}{:x}.{:x}{:x}", v[0], v[1], v[2], v[3])
}

impl<'a> Proto<'a> {
    pub fn new(dev: &'a Link) -> Self {
        Proto { dev }
    }

    /// Sends a request and waits for the reply to the same command. Returns (status, payload).
    pub fn transact(&self, cmd: u8, param: u8, data: &[u8], timeout_ms: u64) -> Result<(u8, Vec<u8>)> {
        let mut body = vec![REQ[0], REQ[1], cmd, param, data.len() as u8];
        body.extend_from_slice(data);
        self.dev.write_body(&body)?;
        let start = std::time::Instant::now();
        loop {
            let left = timeout_ms.saturating_sub(start.elapsed().as_millis() as u64);
            if left == 0 {
                bail!("no reply to 0x{cmd:02x} within {timeout_ms} ms");
            }
            if let Some(buf) = self.dev.read_body(left.max(1) as i32)? {
                if buf[0..2] == REPLY && buf[2] == cmd {
                    let len = (buf[5] as usize).min(58);
                    return Ok((buf[3], buf[6..6 + len].to_vec()));
                }
            }
        }
    }

    /// Like `transact`, but a non-zero status is an error.
    pub fn request(&self, cmd: u8, data: &[u8], timeout_ms: u64) -> Result<Vec<u8>> {
        let (status, payload) = self.transact(cmd, 0x00, data, timeout_ms)?;
        if status != 0 {
            bail!("keyboard refused 0x{cmd:02x} (status {status})");
        }
        Ok(payload)
    }

    /// 0x01 with 0 (CONNECT's appLaunchNotification, toprelinux's session start) / 1 (end).
    pub fn session(&self, end: bool) -> Result<()> {
        self.request(CMD_SESSION, &[end as u8], TIMEOUT_MS)?;
        Ok(())
    }

    pub fn get_info(&self) -> Result<Info> {
        let d = self.request(CMD_GET_INFO, &[], TIMEOUT_MS)?;
        if d.len() < 12 {
            bail!("short device-info reply ({} bytes)", d.len());
        }
        let model: String = d[..8].iter().take_while(|&&b| b >= 0x20 && b < 0x7f).map(|&b| b as char).collect();
        Ok(Info {
            model,
            version: format_version(&d[8..12]),
            raw_hex: d.iter().map(|b| format!("{b:02x}")).collect(),
        })
    }

    pub fn rom_read(&self, block: u8) -> Result<[u8; BLOCK]> {
        if block >= ROM_BLOCKS {
            bail!("ROM block {block} out of range (0-{})", ROM_BLOCKS - 1);
        }
        let d = self.request(CMD_ROM_READ, &[block], TIMEOUT_MS)?;
        if d.len() != BLOCK {
            bail!("ROM block {block}: got {} bytes, expected {BLOCK}", d.len());
        }
        let mut b = [0u8; BLOCK];
        b.copy_from_slice(&d);
        Ok(b)
    }

    /// One persisted 32-byte block. Flash wear: write only blocks that changed.
    pub fn rom_write(&self, block: u8, data: &[u8; BLOCK]) -> Result<()> {
        if block >= ROM_BLOCKS {
            bail!("ROM block {block} out of range (0-{})", ROM_BLOCKS - 1);
        }
        let mut p = Vec::with_capacity(1 + BLOCK);
        p.push(block);
        p.extend_from_slice(data);
        self.request(CMD_ROM_WRITE, &p, TIMEOUT_MS)?;
        Ok(())
    }

    pub fn ram_read(&self, block: u8) -> Result<Vec<u8>> {
        if block >= RAM_BLOCKS {
            bail!("RAM block {block} out of range (0-{})", RAM_BLOCKS - 1);
        }
        self.request(CMD_RAM_READ, &[block], TIMEOUT_MS)
    }

    pub fn general(&self, sub: u8) -> Result<()> {
        self.request(CMD_GENERAL, &[sub], 10_000)?;
        Ok(())
    }

    /// Whether the application is answering (the updater is not expected to serve ROM reads).
    pub fn answers_rom(&self) -> bool {
        self.rom_read(0).is_ok()
    }

    // --- keymap -----------------------------------------------------------------------------------

    fn read_layer(&self, base: u8) -> Result<Vec<u16>> {
        let mut words = Vec::with_capacity(128);
        for i in 0..8 {
            let b = self.rom_read(base + i)?;
            words.extend(b.chunks(2).map(|w| u16::from_be_bytes([w[0], w[1]])));
        }
        Ok(words)
    }

    /// Writes the blocks of a layer that differ from what the keyboard holds. Returns how many it wrote.
    fn write_layer(&self, base: u8, words: &[u16]) -> Result<usize> {
        if words.len() != 128 {
            bail!("a layer has 128 key slots, got {}", words.len());
        }
        let mut n = 0;
        for i in 0..8u8 {
            let mut want = [0u8; BLOCK];
            for (j, w) in words[i as usize * 16..i as usize * 16 + 16].iter().enumerate() {
                want[2 * j..2 * j + 2].copy_from_slice(&w.to_be_bytes());
            }
            if self.rom_read(base + i)? != want {
                self.rom_write(base + i, &want)?;
                n += 1;
            }
        }
        Ok(n)
    }

    /// Surface A, (normal, Fn).
    pub fn read_keymap(&self) -> Result<(Vec<u16>, Vec<u16>)> {
        Ok((self.read_layer(KEYMAP_A_NORMAL)?, self.read_layer(KEYMAP_A_FN)?))
    }

    /// Writes surface A's changed blocks and saves them (C0 01), then reads both layers back. If a write fails, the
    /// unsaved edits are dropped (C0 02) so the keyboard keeps the map it had.
    ///
    /// Checked against A0.12 in tools/rc1-emu: C2 edits the copy of the ROM map in RAM (what C1 reads), C0 01 writes
    /// it to flash, and a restart keeps it. C0 05, which toprelinux sends after a keymap write as "reload keymap",
    /// instead puts surface A back to the factory default on A0.12, so it is never sent here. Whether a new key
    /// types before the keyboard restarts is not checked yet.
    pub fn write_keymap(&self, normal: &[u16], fnl: &[u16]) -> Result<usize> {
        let written = self.write_layer(KEYMAP_A_NORMAL, normal).and_then(|a| Ok(a + self.write_layer(KEYMAP_A_FN, fnl)?));
        let n = match written {
            Ok(n) => n,
            Err(e) => {
                let _ = self.general(REQ_REVERT);
                return Err(e.context("writing the keymap (unsaved edits dropped)"));
            }
        };
        if n > 0 {
            self.general(REQ_SAVE)?;
        }
        let (bn, bf) = self.read_keymap()?;
        if bn != normal || bf != fnl {
            bail!("read-back mismatch after writing the keymap");
        }
        Ok(n)
    }

    // --- firmware update -------------------------------------------------------------------------
    // E0 is checked against A0.12 in tools/rc1-emu: it acks, writes a boot record and resets about 4.8 s later.
    // E1–E3 run in Topre's bootloader, which is not in the .rfb: the framing below is REALFORCE CONNECT's, and
    // a real X1P took it (A1.13, 2026-12-20); whether the RC1's bootloader does is UNVERIFIED.

    pub fn firmup_enter(&self) -> Result<()> {
        self.request(CMD_FIRMUP_MODE, &[], 3000)?;
        Ok(())
    }

    /// E1: size (LE32) and CRC (LE32) of the stream (the .rfb without its first two bytes), as CONNECT sends it.
    pub fn firmup_start(&self, size: u32, crc: u16) -> Result<u8> {
        let mut p = Vec::with_capacity(8);
        p.extend_from_slice(&size.to_le_bytes());
        p.extend_from_slice(&(crc as u32).to_le_bytes());
        Ok(self.transact(CMD_FIRMUP_START, 0x00, &p, 30_000)?.0)
    }

    /// E2: block number (LE16) + up to 57 bytes; CONNECT requires the reply to echo the block number.
    pub fn firmup_send(&self, block_no: u16, chunk: &[u8]) -> Result<()> {
        if chunk.len() > 57 {
            bail!("firmware block payload must be <= 57 bytes");
        }
        let mut p = Vec::with_capacity(2 + chunk.len());
        p.extend_from_slice(&block_no.to_le_bytes());
        p.extend_from_slice(chunk);
        let d = self.request(CMD_FIRMUP_SEND, &p, 5000)?;
        if d.len() < 2 || u16::from_le_bytes([d[0], d[1]]) != block_no {
            bail!("E2 block {block_no}: the reply does not echo the block number");
        }
        Ok(())
    }

    pub fn firmup_end(&self) -> Result<()> {
        self.request(CMD_FIRMUP_END, &[], 60_000)?;
        Ok(())
    }
}
