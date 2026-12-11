//! `.rfb` firmware parsing/verification and the update routine.
//!
//! `.rfb` (RC1, `analysis/realforce-rc1-jis/firmware-analysis.md`), 131,104 bytes:
//! `[0:2]` outer CRC over `[2:]`, `[2:4]` inner CRC over the application `[4:0x20004]`, the 128 KB application linked
//! at 0x08010000, then `"FMT2"`, 8 × FF, the model tag (`C1HJ####` JIS / `C1HK####` US), the version
//! (`0a 00 01 02` = A0.12) and 4 × FF. Both CRCs are CRC-16/MCRF4XX, the HHKB `.hfb`'s and CONNECT's `calcCRC`.
//!
//! The update is CONNECT's: E0 to the application, then E1 (size + CRC of `file[2:]`), E2 (`file[2:]` in 57-byte
//! blocks) and E3 to Topre's bootloader. That bootloader is not in the `.rfb`, so how it enumerates and what it
//! checks are UNVERIFIED on the RC1; `tools/responder/rules/realforce-rc1-jis.py` models it.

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
const APP_START: usize = 4;
const APP_END: usize = 4 + 0x20000;
const FOOTER: usize = APP_END; // "FMT2"
const TAG: usize = FOOTER + 12;
const VERSION: usize = TAG + 8;

pub struct Rfb {
    pub stored_crc: u16,
    pub computed_crc: u16,
    pub inner_crc: (u16, u16),
    /// "C1HJ" / "C1HK" (the tag without its '#' padding).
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
    if bytes.len() != RC1_RFB_SIZE {
        bail!(
            "{} bytes, but an RC1 .rfb is {} bytes — refusing (only the RC1's container is known)",
            bytes.len(),
            RC1_RFB_SIZE
        );
    }
    if &bytes[FOOTER..FOOTER + 4] != b"FMT2" {
        bail!("no FMT2 footer at {FOOTER:#x} — this does not look like an RC1 .rfb");
    }
    let tag: String = bytes[TAG..TAG + 8].iter().map(|&b| b as char).collect();
    Ok(Rfb {
        stored_crc: u16::from_le_bytes([bytes[0], bytes[1]]),
        computed_crc: crc16(&bytes[2..]),
        inner_crc: (u16::from_le_bytes([bytes[2], bytes[3]]), crc16(&bytes[APP_START..APP_END])),
        model_tag: tag.trim_end_matches('#').to_string(),
        version: format_version(&bytes[VERSION..VERSION + 4]),
    })
}

pub struct FlashPlan {
    pub rfb: Rfb,
    pub confirmed: bool,
}

/// Validate an image against the connected keyboard's model (the first four letters of its 0x02 model, e.g. C1HJ).
/// Never writes. CONNECT refuses a wrong model and a CRC mismatch; so does this, with no override.
pub fn plan_flash(bytes: &[u8], device_model: &str, confirm: bool) -> Result<FlashPlan> {
    let rfb = parse_rfb(bytes)?;
    let want = device_model.get(..4).unwrap_or(device_model);
    if rfb.model_tag != want {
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

/// E1–E3 to a keyboard that is running Topre's bootloader (after E0). UNVERIFIED on the RC1.
pub fn send_to_updater(proto: &Proto, bytes: &[u8], mut progress: impl FnMut(usize, usize)) -> Result<()> {
    let stream = &bytes[2..];
    let status = proto.firmup_start(stream.len() as u32, crc16(stream))?;
    if status != 0 {
        bail!(
            "E1 refused (status {status}): the device did not take the update. If it is the application (A0.12 \
refuses E1), the bootloader did not start; the RC1's update steps are unverified"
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

    fn image(tag: &[u8; 8]) -> Vec<u8> {
        let mut b = vec![0xFFu8; RC1_RFB_SIZE];
        b[100] = 0x42;
        b[FOOTER..FOOTER + 4].copy_from_slice(b"FMT2");
        b[TAG..TAG + 8].copy_from_slice(tag);
        b[VERSION..VERSION + 4].copy_from_slice(&[0x0a, 0x00, 0x01, 0x02]);
        let inner = crc16(&b[APP_START..APP_END]);
        b[2..4].copy_from_slice(&inner.to_le_bytes());
        let outer = crc16(&b[2..]);
        b[0..2].copy_from_slice(&outer.to_le_bytes());
        b
    }

    #[test]
    fn crc_check_value() {
        assert_eq!(crc16(b"123456789"), 0x6F91);
    }

    #[test]
    fn checks() {
        let j = image(b"C1HJ####");
        let p = plan_flash(&j, "C1HJ0000", false).unwrap();
        assert_eq!((p.rfb.model_tag.as_str(), p.rfb.version.as_str()), ("C1HJ", "A0.12"));
        assert!(plan_flash(&image(b"C1HK####"), "C1HJ0000", true).is_err()); // other layout
        let mut bad = j.clone();
        bad[100] ^= 1;
        assert!(plan_flash(&bad, "C1HJ0000", true).is_err()); // outer CRC
        let o = crc16(&bad[2..]);
        bad[0..2].copy_from_slice(&o.to_le_bytes());
        assert!(plan_flash(&bad, "C1HJ0000", true).is_err()); // inner CRC
        assert!(plan_flash(&j[..RC1_RFB_SIZE - 1], "C1HJ0000", true).is_err()); // size
    }
}
