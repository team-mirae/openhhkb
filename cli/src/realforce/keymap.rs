//! Keymap profile for a REALFORCE and its file format.
//!
//! openrealforce keeps openhhkb's `--format` values. `openhhkb-json` is openhhkb's native JSON with the same keys,
//! except that a REALFORCE key slot holds a 16-bit HID usage word (Topre stores one big-endian word per key) where
//! the HHKB holds a byte, and the HHKB-only `dip_switch`, `sleep_setting` and `keyboard_layout` are left out. A file
//! from one tool is refused by the other's model check. `hks` is PFU's HHKB Keymap Tool format and has no REALFORCE
//! equivalent; REALFORCE CONNECT's own profile format is not analysed yet.

use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::path::Path;

use super::cli::Format;

/// Whether a key word is an ordinary keyboard key: a usage on the HID Keyboard page from `a` (0x04) to Right GUI
/// (0xE7), which covers letters, numbers, punctuation, navigation, F-keys, JIS/lang keys and modifiers. Anything
/// else (0x0000, and every word with a high byte, where Topre encodes Fn, media, mouse and its own actions) changes
/// behaviour in ways not decoded here, so `remap` asks for `--confirm`.
pub fn is_plain_key(code: u16) -> bool {
    (0x0004..=0x00E7).contains(&code)
}

pub struct Profile {
    pub model: String,
    pub normal: Vec<u16>, // 128
    pub fnl: Vec<u16>,    // 128
}

#[derive(Serialize, Deserialize)]
struct OpenJson {
    format: String,
    version: u32,
    model: String,
    /// Which Topre keymap surface the layers belong to (only "A" for now).
    #[serde(default = "surface_a")]
    surface: String,
    keymap: OpenLayers,
}

fn surface_a() -> String {
    "A".into()
}

#[derive(Serialize, Deserialize)]
struct OpenLayers {
    normal: Vec<u16>,
    #[serde(rename = "fn")]
    fnl: Vec<u16>,
}

impl Profile {
    pub fn validate(&self) -> Result<()> {
        if self.normal.len() != 128 || self.fnl.len() != 128 {
            bail!("keymap layers must have 128 key slots each");
        }
        Ok(())
    }

    pub fn to_string(&self, format: Format) -> Result<String> {
        match format {
            Format::Hks => bail!(hks_unsupported()),
            Format::OpenhhkbJson | Format::Auto => Ok(serde_json::to_string_pretty(&OpenJson {
                format: "openhhkb-json".into(),
                version: 1,
                model: self.model.clone(),
                surface: surface_a(),
                keymap: OpenLayers { normal: self.normal.clone(), fnl: self.fnl.clone() },
            })?),
        }
    }

    pub fn load(path: &Path, format: Format) -> Result<Profile> {
        let text = std::fs::read_to_string(path).with_context(|| format!("reading {}", path.display()))?;
        let v: serde_json::Value = serde_json::from_str(&text).context("file is not valid JSON")?;
        let detected = match format {
            Format::Auto => {
                if v.get("ToolVersion").is_some() || v.get("Keymap").is_some() {
                    Format::Hks
                } else if v.get("format").is_some() || v.get("keymap").is_some() {
                    Format::OpenhhkbJson
                } else {
                    bail!("could not detect keymap format; pass --format openhhkb-json")
                }
            }
            f => f,
        };
        match detected {
            Format::Hks => bail!(hks_unsupported()),
            _ => {
                if v.get("dip_switch").is_some() {
                    bail!("this is an openhhkb (HHKB) keymap, with byte key codes; use openhhkb for it");
                }
                let o: OpenJson = serde_json::from_value(v).context("parsing openhhkb-json (REALFORCE)")?;
                if o.surface != "A" {
                    bail!("surface {:?}: only surface A is supported", o.surface);
                }
                let p = Profile { model: o.model, normal: o.keymap.normal, fnl: o.keymap.fnl };
                p.validate()?;
                Ok(p)
            }
        }
    }
}

fn hks_unsupported() -> &'static str {
    "hks is the HHKB Keymap Tool's format and has no REALFORCE equivalent; use --format openhhkb-json"
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plain_keys() {
        assert!(is_plain_key(0x0004)); // a
        assert!(is_plain_key(0x00E7)); // Right GUI
        assert!(!is_plain_key(0x0000));
        assert!(!is_plain_key(0x00E8));
        assert!(!is_plain_key(0x0104));
    }

    #[test]
    fn json_round_trip_and_refusals() {
        let dir = std::env::temp_dir().join(format!("openrealforce-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = Profile { model: "C1HJ0000".into(), normal: (0..128).collect(), fnl: vec![0x1234; 128] };
        let f = dir.join("k.json");
        std::fs::write(&f, p.to_string(Format::OpenhhkbJson).unwrap()).unwrap();
        let q = Profile::load(&f, Format::Auto).unwrap();
        assert_eq!((q.model.as_str(), &q.normal, &q.fnl), ("C1HJ0000", &p.normal, &p.fnl));

        std::fs::write(&f, r#"{"format":"openhhkb-json","version":1,"model":"PD-KB820B","dip_switch":[],
            "sleep_setting":0,"keyboard_layout":0,"keymap":{"normal":[],"fn":[]}}"#).unwrap();
        assert!(Profile::load(&f, Format::Auto).is_err());
        std::fs::write(&f, r#"{"ToolVersion":"1","Keymap":{}}"#).unwrap();
        assert!(Profile::load(&f, Format::Auto).is_err());
        assert!(p.to_string(Format::Hks).is_err());
        std::fs::remove_dir_all(&dir).ok();
    }
}
