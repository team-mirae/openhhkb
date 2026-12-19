//! `.rfb` firmware parsing/verification and the update routine.
//!
//! Two `.rfb` containers are known. Both are `[0:2]` outer CRC over `[2:]`, `[2:4]` inner CRC over the application
//! `[4:len-28]`, the application, then a 28-byte footer: 12 bytes, the model tag (8 bytes, `#`-padded), the version
//! (4 bytes) and 4 × FF. Both CRCs are CRC-16/MCRF4XX, the HHKB `.hfb`'s and CONNECT's `calcCRC`.
//!
//! - RC1 (`analysis/realforce-rc1-jis/firmware-analysis.md`): 131,104 bytes, a 128 KB application linked at
//!   0x08010000, footer `"FMT2"` + 8 × FF, tag `C1HJ####` (JIS) / `C1HK####` (US), version `0a 00 01 02` (A0.12).
//! - X1P (`X1P_verA113.rfb` from Topre's CONNECT server): 1,703,968 bytes, a 0x1A0000-byte application area
//!   (data ends at 0x28A3B, the rest is FF), footer 12 × FF with no `"FMT2"`, tag `X1P#####`, version `0a 01 01 03`
//!   (A1.13).
//!
//! CONNECT's own check (`setFirmwareUpdateData`) is: outer CRC, then the tag read 16 bytes from the end with `#`
//! removed must be a prefix of the keyboard's 0x02 model name (`C1HJ53`, `X1PC11`). This does the same, and also
//! checks the inner CRC and that the file is one of the containers above.
//!
//! The update is CONNECT's: E0 to the application, then E1 (size + CRC of `file[2:]`), E2 (`file[2:]` in 57-byte
//! blocks) and E3 to Topre's bootloader. That bootloader is not in the `.rfb`. Verified on a real X1P (same-version
//! A1.13 re-flash, 2026-12-20: its updater enumerated as `0853:0322`, took E1–E3 and restarted into A1.13 with ROM
//! unchanged) and on a real RC1 (same-version A0.12 re-flash, 2026-12-20: its updater stayed on `0853:031a`, took
//! E1–E3 and restarted into A0.12 with ROM unchanged).

use anyhow::{bail, Result};

use super::proto::{format_version, Proto};

pub fn crc16(data: &[u8]) -> u16 {
    let mut crc: u16 = 0xFFFF;
    for &b in data {
        crc ^= b as u16;
        for _ in 0..8 {
            crc = if crc & 1 != 0 { (crc >> 1) ^ 0x8408 } else { crc >> 1 };
        }
    }
    crc
}

pub const RC1_RFB_SIZE: usize = 0x20020;
pub const X1P_RFB_SIZE: usize = 0x1A0020;
const APP_START: usize = 4;
const FOOTER_LEN: usize = 28;
const FMT2_FOOTER: [u8; 12] = *b"FMT2\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF";

/// A known `.rfb` container: its size, the first 12 bytes of its footer and the tags it may carry.
struct Container {
    name: &'static str,
    size: usize,
    footer: [u8; 12],
    tags: &'static [&'static str],
}

const CONTAINERS: &[Container] = &[
    Container { name: "RC1", size: RC1_RFB_SIZE, footer: FMT2_FOOTER, tags: &["C1HJ", "C1HK"] },
    Container { name: "X1P", size: X1P_RFB_SIZE, footer: [0xFF; 12], tags: &["X1P"] },
];

pub struct Rfb {
    pub stored_crc: u16,
    pub computed_crc: u16,
    pub inner_crc: (u16, u16),
    /// "C1HJ" / "C1HK" / "X1P" (the tag without its '#' padding).
    pub model_tag: String,
    pub version: String,
}

impl Rfb {
    pub fn crc_ok(&self) -> bool {
        self.stored_crc == self.computed_crc
    }
    pub fn inner_crc_ok(&self) -> bool {
        self.inner_crc.0 == self.inner_crc.1
    }
}

pub fn parse_rfb(bytes: &[u8]) -> Result<Rfb> {
    let Some(c) = CONTAINERS.iter().find(|c| c.size == bytes.len()) else {
        let known: Vec<String> = CONTAINERS.iter().map(|c| format!("{} bytes ({})", c.size, c.name)).collect();
        bail!("{} bytes, but a known .rfb is {} — refusing", bytes.len(), known.join(" or "));
    };
    let footer = bytes.len() - FOOTER_LEN;
    if bytes[footer..footer + 12] != c.footer {
        bail!("the footer at {footer:#x} is not the {} .rfb's — refusing", c.name);
    }
    let tag: String = bytes[footer + 12..footer + 20].iter().map(|&b| b as char).collect();
    let model_tag = tag.trim_end_matches('#').to_string();
    if !c.tags.contains(&model_tag.as_str()) {
        bail!("model tag {tag:?} does not belong in a {}-sized .rfb — refusing", c.name);
    }
    Ok(Rfb {
        stored_crc: u16::from_le_bytes([bytes[0], bytes[1]]),
        computed_crc: crc16(&bytes[2..]),
        inner_crc: (u16::from_le_bytes([bytes[2], bytes[3]]), crc16(&bytes[APP_START..footer])),
        model_tag,
        version: format_version(&bytes[footer + 20..footer + 24]),
    })
}

pub struct FlashPlan {
    pub rfb: Rfb,
    pub confirmed: bool,
}

/// Validate an image against the connected keyboard's 0x02 model name (e.g. `C1HJ53`, `X1PC11`): like CONNECT, the
/// file's tag must be a prefix of it. Never writes. CONNECT refuses a wrong model and a CRC mismatch; so does this,
/// with no override.
pub fn plan_flash(bytes: &[u8], device_model: &str, confirm: bool) -> Result<FlashPlan> {
    let rfb = parse_rfb(bytes)?;
    if rfb.model_tag.is_empty() || !device_model.starts_with(rfb.model_tag.as_str()) {
        bail!("firmware is for model {} but the keyboard reports {} — refusing", rfb.model_tag, device_model);
    }
    if !rfb.crc_ok() {
        bail!("checksum mismatch (stored {:#06x}, computed {:#06x}) — refusing", rfb.stored_crc, rfb.computed_crc);
    }
    if !rfb.inner_crc_ok() {
        bail!(
            "application checksum mismatch (stored {:#06x}, computed {:#06x}) — refusing",
            rfb.inner_crc.0,
            rfb.inner_crc.1
        );
    }
    Ok(FlashPlan { rfb, confirmed: confirm })
}

/// E1–E3 to a keyboard that is running Topre's bootloader (after E0). Verified on the X1P and the RC1.
pub fn send_to_updater(proto: &Proto, bytes: &[u8], mut progress: impl FnMut(usize, usize)) -> Result<()> {
    let stream = &bytes[2..];
    let status = proto.firmup_start(stream.len() as u32, crc16(stream))?;
    if status != 0 {
        bail!(
            "E1 refused (status {status}): the device did not take the update. If it is the application (the RC1's \
A0.12 refuses E1), the bootloader did not start; Topre's update steps are unverified on this model"
        );
    }
    let mut sent = 0;
    for (i, chunk) in stream.chunks(57).enumerate() {
        proto.firmup_send(i as u16, chunk)?;
        sent += chunk.len();
        progress(sent, stream.len());
    }
    proto.firmup_end()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn image(size: usize, footer: &[u8; 12], tag: &[u8; 8], version: [u8; 4]) -> Vec<u8> {
        let mut b = vec![0xFFu8; size];
        b[100] = 0x42;
        let f = size - FOOTER_LEN;
        b[f..f + 12].copy_from_slice(footer);
        b[f + 12..f + 20].copy_from_slice(tag);
        b[f + 20..f + 24].copy_from_slice(&version);
        let inner = crc16(&b[APP_START..f]);
        b[2..4].copy_from_slice(&inner.to_le_bytes());
        let outer = crc16(&b[2..]);
        b[0..2].copy_from_slice(&outer.to_le_bytes());
        b
    }

    fn rc1(tag: &[u8; 8]) -> Vec<u8> {
        image(RC1_RFB_SIZE, &FMT2_FOOTER, tag, [0x0a, 0x00, 0x01, 0x02])
    }

    fn x1p() -> Vec<u8> {
        image(X1P_RFB_SIZE, &[0xFF; 12], b"X1P#####", [0x0a, 0x01, 0x01, 0x03])
    }

    #[test]
    fn crc_check_value() {
        assert_eq!(crc16(b"123456789"), 0x6F91);
    }

    #[test]
    fn checks() {
        let j = rc1(b"C1HJ####");
        let p = plan_flash(&j, "C1HJ0000", false).unwrap();
        assert_eq!((p.rfb.model_tag.as_str(), p.rfb.version.as_str()), ("C1HJ", "A0.12"));
        assert!(plan_flash(&j, "C1HJ53", false).is_ok()); // the real RC1's model name
        assert!(plan_flash(&rc1(b"C1HK####"), "C1HJ0000", true).is_err()); // other layout
        let mut bad = j.clone();
        bad[100] ^= 1;
        assert!(plan_flash(&bad, "C1HJ0000", true).is_err()); // outer CRC
        let o = crc16(&bad[2..]);
        bad[0..2].copy_from_slice(&o.to_le_bytes());
        assert!(plan_flash(&bad, "C1HJ0000", true).is_err()); // inner CRC
        assert!(plan_flash(&j[..RC1_RFB_SIZE - 1], "C1HJ0000", true).is_err()); // size
    }

    #[test]
    fn x1p_container() {
        let x = x1p();
        let p = plan_flash(&x, "X1PC11", false).unwrap(); // the real X1P's model name
        assert_eq!((p.rfb.model_tag.as_str(), p.rfb.version.as_str()), ("X1P", "A1.13"));
        assert!(plan_flash(&x, "C1HJ53", true).is_err()); // X1P image, RC1 keyboard
        assert!(plan_flash(&rc1(b"C1HJ####"), "X1PC11", true).is_err()); // RC1 image, X1P keyboard
        let mut bad = x.clone();
        bad[0x28A00] ^= 1;
        assert!(plan_flash(&bad, "X1PC11", true).is_err()); // outer CRC
        let o = crc16(&bad[2..]);
        bad[0..2].copy_from_slice(&o.to_le_bytes());
        assert!(plan_flash(&bad, "X1PC11", true).is_err()); // inner CRC
        // A tag in the wrong container, and an X1P-sized image with the RC1's footer, are refused even with good CRCs.
        assert!(parse_rfb(&image(X1P_RFB_SIZE, &[0xFF; 12], b"C1HJ####", [0x0a, 0x00, 0x01, 0x02])).is_err());
        assert!(parse_rfb(&image(X1P_RFB_SIZE, &FMT2_FOOTER, b"X1P#####", [0x0a, 0x01, 0x01, 0x03])).is_err());
        assert!(plan_flash(&x[..X1P_RFB_SIZE - 1], "X1PC11", true).is_err()); // size
    }
}
