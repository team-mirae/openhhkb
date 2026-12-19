//! openrealforce — openhhkb's CLI for Topre's REALFORCE keyboards.
//!
//! Same commands and arguments as `openhhkb`, speaking Topre's R3-generation memory-map protocol
//! (`analysis/realforce-rc1-jis/`). Stateless: every command carries its own `--device` and options. Only the
//! REALFORCE RC1 is supported for configuration and firmware, the X1P for firmware only; other Topre models are
//! detect-only (`list`). Where an
//! HHKB feature has no REALFORCE counterpart, the command says so.

mod cli;
mod device;
mod firmware;
mod keymap;
mod proto;

use anyhow::{Context, Result};
use clap::Parser;
use hidapi::HidApi;

use cli::{Cli, Command, Format, Layer};
use device::{discover, open, require_firmware_support, require_full_support, resolve, Found, Link, Model};
use keymap::Profile;
use proto::Proto;

fn main() {
    if let Err(e) = run() {
        eprintln!("error: {e:#}");
        std::process::exit(1);
    }
}

fn run() -> Result<()> {
    let api = HidApi::new().context("initialising HID API")?;
    match Cli::parse().command {
        Command::List => cmd_list(&api),
        Command::FirmwareInfo { device } => cmd_firmware_info(&api, &device),
        Command::Remap { device, layer, position, code, confirm } => {
            cmd_remap(&api, &device, layer, position, code, confirm)
        }
        Command::Load { device, input, format, confirm } => cmd_load(&api, &device, &input, format, confirm),
        Command::Export { device, output, format } => cmd_export(&api, &device, &output, format),
        Command::FirmwareRecovery { device, confirm } => cmd_firmware_recovery(&api, &device, confirm),
        Command::FirmwareFlash { device, input, confirm } => cmd_firmware_flash(&api, &device, &input, confirm),
    }
}

/// Opens the vendor interface and starts a session (0x01 0), as CONNECT does when it connects.
fn session<T>(api: &HidApi, f: &Found, body: impl FnOnce(&Proto) -> Result<T>) -> Result<T> {
    let link = open(api, f)?;
    let proto = Proto::new(&link);
    proto.session(false)?;
    let r = body(&proto);
    let _ = proto.session(true); // best effort: hands the keyboard back for normal typing
    r
}

fn cmd_list(api: &HidApi) -> Result<()> {
    let found = discover(api);
    if found.is_empty() {
        println!("No recognised keyboards connected.");
        return Ok(());
    }
    println!("{:<3}  {:<9}  {:<34}  {:<10}  support", "idx", "vid:pid", "model", "serial");
    for f in &found {
        println!(
            "{:<3}  {:<9}  {:<34}  {:<10}  {}",
            f.index,
            f.id(),
            if f.virtual_gen.is_some() { format!("{} (virtual)", f.model.label()) } else { f.model.label().into() },
            if f.serial.is_empty() { "-" } else { &f.serial },
            if f.model.full_support() {
                "full"
            } else if f.model.firmware_support() {
                "firmware"
            } else {
                "detect-only"
            },
        );
    }
    Ok(())
}

fn cmd_firmware_info(api: &HidApi, device: &str) -> Result<()> {
    let found = discover(api);
    let f = resolve(&found, device)?;
    println!(
        "device : {} [{}]  product={:?}  serial={}",
        f.model.label(),
        f.id(),
        f.product,
        if f.serial.is_empty() { "-" } else { &f.serial }
    );
    if !f.model.firmware_support() {
        println!("(detect-only model: no protocol-level info in this version)");
        return Ok(());
    }
    session(api, f, |proto| {
        let info = proto.get_info()?;
        let app = proto.answers_rom();
        println!("type number     : {}", info.model);
        println!("revision        : (not reported by the REALFORCE protocol)");
        println!("serial          : (not reported by the REALFORCE protocol; USB serial above)");
        println!("app firmware    : {}", info.version);
        println!("boot firmware   : (not reported: Topre's bootloader version is not in the 0x02 reply)");
        println!(
            "running bank    : {}",
            if app { "application" } else { "not the application (no ROM reads): Topre's bootloader? (unverified)" }
        );
        if app {
            println!("keyboard mode   : (no HHKB mode/DIP switches on a REALFORCE)");
            if let Ok(b) = proto.rom_read(proto::ROM_BOOT) {
                println!("app CRC (ROM 191): {:#06x}", u16::from_be_bytes([b[2], b[3]]));
            }
            // RAM 157–159 are the RC1's (A0.12) layout; the X1P's RAM map is not charted.
            if f.model.full_support() {
                if let Ok(d) = proto.ram_read(proto::RAM_FUNCTIONS) {
                    println!("functions (RAM 157): {}", hex(&d));
                }
                if let Ok(d) = proto.ram_read(proto::RAM_SLOT) {
                    println!("active slot (RAM 158): {}", hex(&d));
                }
                if let Ok(d) = proto.ram_read(proto::RAM_BATTERY) {
                    println!("battery (RAM 159): {}", hex(&d));
                }
            }
        }
        println!("raw info        : {}", info.raw_hex);
        Ok(())
    })
}

fn hex(d: &[u8]) -> String {
    if d.is_empty() {
        return "(empty)".into();
    }
    d.iter().map(|b| format!("{b:02x}")).collect::<Vec<_>>().join(" ")
}

fn cmd_remap(api: &HidApi, device: &str, layer: Layer, position: u8, code: u16, confirm: bool) -> Result<()> {
    let found = discover(api);
    let f = resolve(&found, device)?;
    require_full_support(f)?;
    if position >= 128 {
        anyhow::bail!("position must be 0-127");
    }
    let fn_layer = matches!(layer, Layer::Fn);
    if !keymap::is_plain_key(code) && !confirm {
        anyhow::bail!("{code:#06x} is not a plain keyboard key (media/action/Topre code) — re-run with --confirm to assign it");
    }
    session(api, f, |proto| {
        let (mut normal, mut fnl) = proto.read_keymap()?;
        let slot = if fn_layer { &mut fnl[position as usize] } else { &mut normal[position as usize] };
        let old = *slot;
        *slot = code;
        let blocks = proto.write_keymap(&normal, &fnl)?;
        println!(
            "ok: {} layer position {} {:#06x} -> {:#06x} (surface A, {} ROM block{} written)",
            if fn_layer { "Fn" } else { "Normal" },
            position,
            old,
            code,
            blocks,
            if blocks == 1 { "" } else { "s" }
        );
        Ok(())
    })
}

fn cmd_load(api: &HidApi, device: &str, input: &std::path::Path, format: Format, confirm: bool) -> Result<()> {
    let found = discover(api);
    let f = resolve(&found, device)?;
    require_full_support(f)?;
    let profile = Profile::load(input, format)?;
    println!(
        "loaded {} (model {}, {} normal + {} fn key words)",
        input.display(),
        if profile.model.is_empty() { "?" } else { &profile.model },
        profile.normal.len(),
        profile.fnl.len()
    );
    session(api, f, |proto| {
        let info = proto.get_info()?;
        if !profile.model.is_empty() && !model_compatible(&profile.model, &info.model) {
            anyhow::bail!(
                "file is for model {:?} but the connected keyboard is {:?} — refusing (use a matching file)",
                profile.model,
                info.model
            );
        }
        if !confirm {
            println!("DRY RUN — file validated and model matches. Re-run with --confirm to write.");
            return Ok(());
        }
        let blocks = proto.write_keymap(&profile.normal, &profile.fnl)?;
        println!("ok: keymap written to {} surface A ({blocks} ROM blocks changed) and applied.", info.model);
        Ok(())
    })
}

fn cmd_export(api: &HidApi, device: &str, output: &std::path::Path, format: Format) -> Result<()> {
    let found = discover(api);
    let f = resolve(&found, device)?;
    require_full_support(f)?;
    let profile = session(api, f, |proto| {
        let info = proto.get_info()?;
        let (normal, fnl) = proto.read_keymap()?;
        Ok(Profile { model: info.model, normal, fnl })
    })?;
    let text = profile.to_string(if format == Format::Auto { Format::OpenhhkbJson } else { format })?;
    std::fs::write(output, text).with_context(|| format!("writing {}", output.display()))?;
    println!("exported {} keymap (surface A) to {}", profile.model, output.display());
    Ok(())
}

fn cmd_firmware_recovery(api: &HidApi, device: &str, _confirm: bool) -> Result<()> {
    let found = discover(api);
    let f = resolve(&found, device)?;
    require_full_support(f)?;
    anyhow::bail!(
        "firmware-recovery is not implemented yet (for the RC1, no recovery route is known: Topre's bootloader is \
not in the .rfb, and whether the board exposes STM32 ROM DFU is unknown)"
    );
}

fn cmd_firmware_flash(api: &HidApi, device: &str, input: &std::path::Path, confirm: bool) -> Result<()> {
    let found = discover(api);
    let f = resolve(&found, device)?;
    require_firmware_support(f)?;
    let bytes = std::fs::read(input).with_context(|| format!("reading {}", input.display()))?;

    let link = open(api, f)?;
    let proto = Proto::new(&link);
    proto.session(false)?;
    let info = proto.get_info()?;
    let plan = firmware::plan_flash(&bytes, &info.model, confirm)?;
    println!(
        "firmware {}  model {}  version {}  size {} B  CRC {:#06x} ({})  application CRC {:#06x} ({})",
        input.display(),
        plan.rfb.model_tag,
        plan.rfb.version,
        bytes.len(),
        plan.rfb.stored_crc,
        if plan.rfb.crc_ok() { "ok" } else { "MISMATCH" },
        plan.rfb.inner_crc.0,
        if plan.rfb.inner_crc_ok() { "ok" } else { "MISMATCH" },
    );
    println!("device   {}  current app {}", info.model, info.version);

    if !plan.confirmed {
        let _ = proto.session(true);
        println!("DRY RUN — image validated. Re-run with --confirm to flash.");
        println!(
            "NOTE: E0 is checked against Topre's RC1 A0.12 application; E1–E3 go to Topre's bootloader, which \
openrealforce has driven only on an X1P (A1.13). On the RC1 those steps are UNVERIFIED."
        );
        return Ok(());
    }

    eprintln!("WARNING: flashing firmware. This is irreversible and can brick the keyboard.");
    if f.model != device::Model::RealforceX1P {
        eprintln!("WARNING: this model's bootloader steps (how it enumerates, E1–E3) are UNVERIFIED.");
    }
    if device::Power::BuiltInBattery == f.model.power() {
        eprintln!(
            "WARNING: this keyboard has a built-in battery, so if the update stalls, unplugging will not restart it."
        );
    }
    let model = f.model;
    // Every failure after E0 leaves the keyboard in or near the updater: say how (and whether) it can be restarted.
    let stuck = |e: anyhow::Error| {
        eprintln!();
        eprintln!("{}", device::restart_hint(model));
        e
    };
    let before = Seen::of(f);
    if proto.answers_rom() {
        proto.firmup_enter()?;
        drop(link);
        println!("E0 accepted; waiting for the keyboard to restart into Topre's bootloader (A0.12 resets ~5 s later)...");
        wait_gone(&before, 15).map_err(stuck)?;
    } else {
        drop(link);
    }
    let (updater, seen) = wait_for_updater(&before, 30).map_err(stuck)?;
    println!("found {} [{}]{}", seen.label, seen.id, if seen.id != before.id { " (its own PID)" } else { "" });
    let proto = Proto::new(&updater);
    firmware::send_to_updater(&proto, &bytes, |sent, total| {
        if sent == total || sent % (57 * 256) < 57 {
            eprint!("\r  writing {:3}%", sent * 100 / total);
        }
    })
    .map_err(stuck)?;
    eprintln!();
    drop(updater);
    println!("firmware sent; waiting for the keyboard to restart...");
    let gone_from = seen.clone();
    let _ = wait_gone(&gone_from, 15);
    match wait_for_app(&before, 60) {
        Ok((label, id, info)) => println!("back: {label} ({id}), {} {}", info.model, info.version),
        Err(_) => {
            println!("the keyboard did not come back as the application within 60 s; check it with `openrealforce list`");
            println!("{}", device::restart_hint(model));
        }
    }
    Ok(())
}

/// One enumeration of a device: a reset gives it a new HID path (or a new generation, for the virtual keyboard).
#[derive(Clone)]
struct Seen {
    vid: u16,
    pid: u16,
    label: &'static str,
    id: String,
    path: Option<std::ffi::CString>,
    virtual_gen: Option<u64>,
    is_virtual: bool,
}

impl Seen {
    fn of(f: &Found) -> Seen {
        Seen {
            vid: f.vid,
            pid: f.pid,
            label: f.model.label(),
            id: f.id(),
            path: f.vendor_path.clone(),
            virtual_gen: f.virtual_gen,
            is_virtual: f.virtual_gen.is_some(),
        }
    }
    fn same(&self, f: &Found) -> bool {
        f.vid == self.vid && f.pid == self.pid && f.vendor_path == self.path && f.virtual_gen == self.virtual_gen
    }
}

fn poll<T>(secs: u64, mut step: impl FnMut(&HidApi, Vec<Found>) -> Option<T>) -> Option<T> {
    let start = std::time::Instant::now();
    loop {
        if let Ok(api) = HidApi::new() {
            let found = discover(&api);
            if let Some(t) = step(&api, found) {
                return Some(t);
            }
        }
        if start.elapsed().as_secs() >= secs {
            return None;
        }
        std::thread::sleep(std::time::Duration::from_millis(250));
    }
}

fn wait_gone(s: &Seen, secs: u64) -> Result<()> {
    poll(secs, |_, found| (!found.iter().any(|f| s.same(f))).then_some(()))
        .ok_or_else(|| anyhow::anyhow!("the keyboard did not restart within {secs} s"))
}

/// After E0: the keyboard back under its own PID, or under a Topre PID that no model claims (the R3S's updater uses
/// its own PID, 0x0313, per ECK; the X1P's came back as 0x0322; for the RC1 this is UNVERIFIED). More than one candidate is refused.
fn wait_for_updater(before: &Seen, secs: u64) -> Result<(Link, Seen)> {
    poll(secs, |api, found| {
        let c: Vec<&Found> = found
            .iter()
            .filter(|f| {
                f.vid == before.vid
                    && f.virtual_gen.is_some() == before.is_virtual
                    && (f.pid == before.pid || f.model == Model::OtherTopre)
            })
            .collect();
        match c.len() {
            0 => None,
            1 => open(api, c[0]).ok().map(|l| Ok((l, Seen::of(c[0])))),
            _ => Some(Err(anyhow::anyhow!("more than one Topre device appeared after E0; unplug the others and retry"))),
        }
    })
    .unwrap_or_else(|| Err(anyhow::anyhow!("no Topre device came back within {secs} s after E0")))
}

fn wait_for_app(before: &Seen, secs: u64) -> Result<(&'static str, String, proto::Info)> {
    poll(secs, |api, found| {
        let f = found
            .iter()
            .find(|f| f.vid == before.vid && f.pid == before.pid && f.virtual_gen.is_some() == before.is_virtual)?;
        let link = open(api, f).ok()?;
        let p = Proto::new(&link);
        if !p.answers_rom() {
            return None;
        }
        let info = p.get_info().ok()?;
        Some((f.model.label(), f.id(), info))
    })
    .ok_or_else(|| anyhow::anyhow!("not back within {secs} s"))
}

/// The first four letters of the model are the layout-specific part (C1HJ / C1HK).
fn model_compatible(file_model: &str, device_model: &str) -> bool {
    let k = |s: &str| s.trim().to_uppercase().chars().take(4).collect::<String>();
    k(file_model) == k(device_model)
}
