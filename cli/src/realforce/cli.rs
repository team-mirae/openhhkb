//! Command-line surface: openhhkb's commands and arguments, for Topre's REALFORCE protocol. Stateless: every
//! command carries its own `--device` and options; there is no config file or remembered selection.

use clap::{Parser, Subcommand, ValueEnum};
use std::path::PathBuf;

#[derive(Parser)]
#[command(
    name = "openrealforce",
    version,
    about = "Open remapper / updater for REALFORCE (Topre) keyboards, with openhhkb's commands",
    long_about = "Stateless CLI: pass --device (and all options) on every command. \
Run `openrealforce list` to see connected keyboards and their selectors. \
Configuration commands support the REALFORCE RC1; firmware commands support the RC1 and X1P; \
other Topre models are detect-only."
)]
pub struct Cli {
    #[command(subcommand)]
    pub command: Command,
}

#[derive(Subcommand)]
pub enum Command {
    /// List connected supported keyboards and their selectors.
    List,

    /// Show firmware / keyboard information for one device.
    FirmwareInfo {
        #[arg(long, value_name = "SELECTOR", help = DEVICE_HELP)]
        device: String,
    },

    /// Remap a single key on keymap surface A (--confirm only for media/action keys).
    Remap {
        #[arg(long, value_name = "SELECTOR", help = DEVICE_HELP)]
        device: String,
        /// Which layer to change.
        #[arg(long, value_enum)]
        layer: Layer,
        /// Topre key slot, 0-127 (the RC1's slot-to-key map is not charted yet: `export` shows what each slot holds).
        #[arg(long)]
        position: u8,
        /// New key word (16-bit HID usage, as Topre stores it), decimal or 0x-hex (e.g. 0x0b = H, 0x29 = Esc).
        #[arg(long, value_parser = parse_u16)]
        code: u16,
        /// Required only for media/action keys (plain keyboard keys write without it).
        #[arg(long)]
        confirm: bool,
    },

    /// Load a keymap file onto the keyboard (writes; needs --confirm).
    Load {
        #[arg(long, value_name = "SELECTOR", help = DEVICE_HELP)]
        device: String,
        /// Input file: openhhkb-json (REALFORCE flavour). hks is HHKB-only.
        #[arg(long, value_name = "FILE")]
        input: PathBuf,
        /// Input format (default: auto-detect from content).
        #[arg(long, value_enum, default_value_t = Format::Auto)]
        format: Format,
        /// Required to actually write to the keyboard.
        #[arg(long)]
        confirm: bool,
    },

    /// Export the keyboard's current keymap to a file.
    Export {
        #[arg(long, value_name = "SELECTOR", help = DEVICE_HELP)]
        device: String,
        /// Output file path.
        #[arg(long, value_name = "FILE")]
        output: PathBuf,
        /// Output format.
        #[arg(long, value_enum, default_value_t = Format::OpenhhkbJson)]
        format: Format,
    },

    /// Load a recovery image. NOT IMPLEMENTED YET.
    FirmwareRecovery {
        #[arg(long, value_name = "SELECTOR", help = DEVICE_HELP)]
        device: String,
        #[arg(long)]
        confirm: bool,
    },

    /// Flash a firmware .rfb file (writes firmware; needs --confirm). The bootloader steps are UNVERIFIED on the RC1.
    FirmwareFlash {
        #[arg(long, value_name = "SELECTOR", help = DEVICE_HELP)]
        device: String,
        /// Firmware image (.rfb).
        #[arg(long, value_name = "FILE")]
        input: PathBuf,
        /// Required to flash.
        #[arg(long)]
        confirm: bool,
    },
}

const DEVICE_HELP: &str =
    "Device selector: an index, a vid:pid (e.g. 0853:031a), or serial:<serial>. See `openrealforce list`.";

#[derive(Clone, Copy, ValueEnum)]
pub enum Layer {
    /// Standard layer.
    Normal,
    /// Fn layer.
    Fn,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum)]
pub enum Format {
    /// Detect from file content (load only).
    Auto,
    /// openhhkb's native JSON, with 16-bit REALFORCE key words.
    OpenhhkbJson,
    /// Official HHKB Keymap Tool `.hks` profile: HHKB-only, refused here.
    Hks,
}

/// Parse a u16 given as decimal or `0x`-prefixed hex.
fn parse_u16(s: &str) -> Result<u16, String> {
    let r = if let Some(h) = s.strip_prefix("0x").or_else(|| s.strip_prefix("0X")) {
        u16::from_str_radix(h, 16)
    } else {
        s.parse::<u16>()
    };
    r.map_err(|_| format!("'{s}' is not a key word (0-65535, decimal or 0x-hex)"))
}
