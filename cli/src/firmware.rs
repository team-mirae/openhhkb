//! `.hfb` firmware parsing/verification and the gated flash routine.
//!
//! `.hfb` = `[outer CRC-16 LE] [inner CRC-16 LE] [64 KB STM32 Bank 2] [nRF52832 section]
//! [model ID "AH?X01" + version (4 bytes)] [FF padding]`. Both CRCs are CRC-16/MCRF4XX (reflected, poly 0x8408,
//! init 0xFFFF): the outer one over `[2..]`, the inner one over `[4..0x10004]` (Bank 2). The version bytes follow
//! the model ID directly (`0A 02 04 09` = A2.49; the leading `0A` is the version's "A", not a newline). The
//! official tool verifies the outer CRC and refuses a wrong model-ID; the device checks only the inner CRC and the
//! nRF section at E3, and stays in its updater if they fail. The Hybrid Type-S JIS container (AHJX01) is
//! 282,672 bytes. See `analysis/firmware/hfb-checksum.md` and `analysis/firmware/hybrid-keycodes.md`.

use anyhow::{bail, Result};

use crate::proto::Proto;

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

/// Size of PFU's Hybrid Type-S JIS (`AHJX01`) container, e.g. HHKB820_FW_JP_A249.hfb.
pub const HYBRID_JIS_HFB_SIZE: usize = 282_672;
/// The inner CRC covers the 64 KB STM32 Bank 2 image at `[4..0x10004]`.
const STM32_START: usize = 4;
const STM32_END: usize = 4 + 0x10000;

pub struct Hfb {
    pub stored_crc: u16,
    pub computed_crc: u16,
    /// Inner (Bank 2) CRC as stored at `[2..4]` and as computed over `[4..0x10004]`; None if the file is too short.
    pub inner_crc: Option<(u16, u16)>,
    pub model_id: String, // e.g. "AHJX01"
    pub version: String,  // e.g. "A2.49", printed like the official tool ("%X%x.%x%x")
}

impl Hfb {
    pub fn crc_ok(&self) -> bool {
        self.stored_crc == self.computed_crc
    }

    pub fn inner_crc_ok(&self) -> bool {
        matches!(self.inner_crc, Some((stored, computed)) if stored == computed)
    }
}

pub fn parse_hfb(bytes: &[u8]) -> Result<Hfb> {
    if bytes.len() < 32 {
        bail!("file is too small to be a .hfb ({} bytes)", bytes.len());
    }
    let stored_crc = u16::from_le_bytes([bytes[0], bytes[1]]);
    let body = &bytes[2..];
    let computed_crc = crc16(body);
    let (model_id, version) = extract_footer(bytes);
    if model_id.is_empty() {
        bail!("no model-ID footer (AH?X01) found — this does not look like a HHKB .hfb");
    }
    let inner_crc = (bytes.len() >= STM32_END)
        .then(|| (u16::from_le_bytes([bytes[2], bytes[3]]), crc16(&bytes[STM32_START..STM32_END])));
    Ok(Hfb {
        stored_crc,
        computed_crc,
        inner_crc,
        model_id,
        version,
    })
}

/// Find the `AH?X01` model-ID footer and the 4 version bytes directly after it.
fn extract_footer(b: &[u8]) -> (String, String) {
    let n = b.len();
    if n < 6 {
        return (String::new(), String::new());
    }
    for i in (0..=n - 6).rev() {
        if &b[i..i + 2] == b"AH" && &b[i + 3..i + 6] == b"X01" {
            let model = String::from_utf8_lossy(&b[i..i + 6]).to_string();
            let version = match b.get(i + 6..i + 10) {
                Some(v) => format_version(v),
                None => String::new(),
            };
            return (model, version);
        }
    }
    (String::new(), String::new())
}

/// A PFU version as the official tool prints it: `0A 02 04 09` -> "A2.49", `0B 02 02 06` -> "B2.26".
pub fn format_version(v: &[u8]) -> String {
    if v.len() < 4 {
        return String::new();
    }
    format!("{:X}{:x}.{:x}{:x}", v[0], v[1], v[2], v[3])
}

/// Expected `.hfb` model-ID for a device, from its GET_KEYBOARD_INFO type number.
/// Returns None when we don't have a verified mapping (then flashing requires explicit --confirm).
pub fn expected_model_id(type_number: &str) -> Option<&'static str> {
    let t = type_number.to_uppercase();
    if t.starts_with("PD-KB820") {
        Some("AHJX01") // HHKB Professional Hybrid, JIS — verified
    } else {
        None
    }
}

pub struct FlashPlan {
    pub hfb: Hfb,
    pub confirmed: bool,
}

/// Validate a firmware image against the connected device. Returns a plan; never writes.
pub fn plan_flash(bytes: &[u8], type_number: &str, confirm: bool) -> Result<FlashPlan> {
    let hfb = parse_hfb(bytes)?;

    match expected_model_id(type_number) {
        Some(expected) => {
            if hfb.model_id != expected {
                bail!(
                    "firmware is for model {} but the device ({}) expects {} — refusing",
                    hfb.model_id,
                    type_number,
                    expected
                );
            }
        }
        None => {
            if !confirm {
                bail!(
                    "no verified model mapping for device type {:?}; cannot confirm firmware {} is compatible. \
Re-run with --confirm only if you are certain.",
                    type_number,
                    hfb.model_id
                );
            }
        }
    }

    if hfb.model_id == "AHJX01" && bytes.len() != HYBRID_JIS_HFB_SIZE {
        bail!(
            "{} bytes, but a Hybrid Type-S JIS container (AHJX01) is {} bytes — refusing",
            bytes.len(),
            HYBRID_JIS_HFB_SIZE
        );
    }

    if !hfb.crc_ok() && !confirm {
        bail!(
            "checksum mismatch (stored {:#06x}, computed {:#06x}); re-run with --confirm to flash anyway",
            hfb.stored_crc,
            hfb.computed_crc
        );
    }

    // The updater checks this one at E3; on a mismatch it refuses and the keyboard stays in the updater.
    if !hfb.inner_crc_ok() && !confirm {
        let (stored, computed) = hfb.inner_crc.unwrap_or((0, 0));
        bail!(
            "inner (Bank 2) checksum mismatch (stored {stored:#06x}, computed {computed:#06x}): the keyboard's \
updater would refuse it at E3; re-run with --confirm to send it anyway"
        );
    }

    Ok(FlashPlan {
        hfb,
        confirmed: confirm,
    })
}

/// Send the container to a device that is already running its updater (after E0): E1-E3.
///
/// The framing is the one the official tool sends: E1 carries the whole file's size and its stored outer
/// CRC; E2 sends everything after that CRC in 57-byte blocks. The device checks the inner CRC (and the nRF section) at E3; it gets the outer one in E1 but never checks it.
pub fn send_to_updater(proto: &Proto, bytes: &[u8], mut progress: impl FnMut(usize, usize)) -> Result<()> {
    let body = &bytes[2..];
    proto.firmup_start(bytes.len() as u32, [bytes[0], bytes[1]])?;
    let mut sent = 0;
    for (i, chunk) in body.chunks(57).enumerate() {
        proto.firmup_send(i as u16, chunk)?;
        sent += chunk.len();
        progress(sent, body.len());
    }
    proto.firmup_end()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn crc_check_value() {
        assert_eq!(crc16(b"123456789"), 0x6F91); // CRC-16/MCRF4XX check value
    }

    #[test]
    fn footer_version_follows_model_id_directly() {
        // "AHJX01" then 0A 02 04 09 (A2.49): the leading 0x0A is part of the version, not a newline.
        let mut b = vec![0xFFu8; 64];
        b[20..26].copy_from_slice(b"AHJX01");
        b[26..30].copy_from_slice(&[0x0A, 0x02, 0x04, 0x09]);
        assert_eq!(extract_footer(&b), ("AHJX01".to_string(), "A2.49".to_string()));
        b[26..30].copy_from_slice(&[0x0A, 0x02, 0x05, 0x00]);
        assert_eq!(extract_footer(&b).1, "A2.50");
    }

    #[test]
    fn inner_crc_and_size_are_checked() {
        let mut h = vec![0xFFu8; HYBRID_JIS_HFB_SIZE];
        let fi = HYBRID_JIS_HFB_SIZE - 16;
        h[fi..fi + 6].copy_from_slice(b"AHJX01");
        h[fi + 6..fi + 10].copy_from_slice(&[0x0A, 0x02, 0x04, 0x09]);
        let inner = crc16(&h[STM32_START..STM32_END]);
        h[2..4].copy_from_slice(&inner.to_le_bytes());
        let outer = crc16(&h[2..]);
        h[0..2].copy_from_slice(&outer.to_le_bytes());
        assert!(plan_flash(&h, "PD-KB820BS", false).is_ok());

        let mut bad = h.clone();
        bad[100] ^= 1; // Bank 2 changed, both CRCs stale
        let outer = crc16(&bad[2..]);
        bad[0..2].copy_from_slice(&outer.to_le_bytes()); // outer fixed, inner still stale
        assert!(plan_flash(&bad, "PD-KB820BS", false).is_err());

        assert!(plan_flash(&h[..HYBRID_JIS_HFB_SIZE - 1], "PD-KB820BS", true).is_err());
    }
}
