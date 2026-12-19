//! Device discovery, model identification and selection for Topre's REALFORCE keyboards.
//!
//! As in openhhkb, a keyboard shows up as several HID interfaces; they are grouped by (vid, pid, serial) and the
//! vendor interface (interface 2, usage page 0xFF00, the one REALFORCE CONNECT talks to) is remembered.
//!
//! `OPENREALFORCE_VIRTUAL` adds a virtual keyboard for testing: its value is a command line that runs
//! `tools/responder/pipe.py` (e.g. `python3 tools/responder/pipe.py realforce-rc1-jis --fast`), and the device it
//! answers for is listed after the real ones. Nothing in that path touches a real keyboard.

use anyhow::{anyhow, bail, Context, Result};
use hidapi::{HidApi, HidDevice};
use std::cell::RefCell;
use std::collections::VecDeque;
use std::ffi::CString;
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::rc::Rc;

pub const TOPRE_VID: u16 = 0x0853;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Model {
    /// REALFORCE RC1, JIS (C1HJ). PID from A0.12's own ID table, with HID country code 15.
    Rc1Jis,
    /// REALFORCE RC1, US (C1HK). Same table, country code 0.
    Rc1Us,
    RealforceX1P,
    RealforceCompact,
    /// Any other Topre PID: possibly a keyboard's updater, which may enumerate under its own PID (ECK found PID
    /// 0x0313 for the R3S's). Listed so that a keyboard in update mode is visible; nothing is sent to it unasked.
    OtherTopre,
}

impl Model {
    pub fn from_ids(vid: u16, pid: u16) -> Option<Model> {
        if vid != TOPRE_VID {
            return None;
        }
        Some(match pid {
            0x031a => Model::Rc1Jis,
            0x031b => Model::Rc1Us,
            0x0322 => Model::RealforceX1P,
            0x0200 => Model::RealforceCompact,
            _ => Model::OtherTopre,
        })
    }

    pub fn label(&self) -> &'static str {
        match self {
            Model::Rc1Jis => "REALFORCE RC1 (JIS)",
            Model::Rc1Us => "REALFORCE RC1 (US)",
            Model::RealforceX1P => "REALFORCE X1P",
            Model::RealforceCompact => "REALFORCE Compact",
            Model::OtherTopre => "Topre (unknown PID; updater?)",
        }
    }

    /// Whether openrealforce speaks the configuration protocol for this model (keymaps and RAM settings). Only the
    /// RC1, whose memory map and A0.12 application are analysed in `analysis/realforce-rc1-jis/`.
    pub fn full_support(&self) -> bool {
        matches!(self, Model::Rc1Jis | Model::Rc1Us)
    }

    /// Whether `firmware-info` and `firmware-flash` work with this model: the RC1, and the X1P, whose `.rfb` and
    /// update commands (E0–E3, `analysis/realforce-x1p-jp-tkl/connect-protocol.md`) are CONNECT's same ones. Its
    /// keymap layout is not mapped, so the configuration commands stay RC1-only.
    pub fn firmware_support(&self) -> bool {
        self.full_support() || matches!(self, Model::RealforceX1P)
    }

    /// What powers the keyboard. This decides whether unplugging USB restarts it.
    pub fn power(&self) -> Power {
        match self {
            // Built-in 720 mAh Li-ion (RC1 manual). The power button is a push switch the firmware reads, so it
            // does not cut power, and a user reports that the RAM heat map survives a USB unplug.
            Model::Rc1Jis | Model::Rc1Us => Power::BuiltInBattery,
            // The old RealForce Compact: one boot-keyboard interface, no radio and no battery.
            Model::RealforceCompact => Power::UsbOnly,
            // The X1P's power source is not recorded in analysis/realforce-x1p-jp-tkl/.
            Model::RealforceX1P | Model::OtherTopre => Power::Unknown,
        }
    }
}

/// A keyboard's power source.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Power {
    /// Bus-powered only: unplugging USB power-cycles it.
    UsbOnly,
    /// User-removable cells (e.g. the AA cells of the R3 battery models): pull USB and the cells to power-cycle.
    /// No model listed above has this yet.
    #[allow(dead_code)]
    RemovableBatteries,
    /// A battery that cannot be removed without opening the case: unplugging USB does not restart it.
    BuiltInBattery,
    /// Not known: treat it like a built-in battery and never rely on unplugging.
    Unknown,
}

/// What to tell the user about restarting a keyboard after a failed or stuck firmware update. Unplugging is only
/// offered as a fix when it really cuts power: USB-only keyboards and those whose batteries come out by hand.
pub fn restart_hint(model: Model) -> String {
    let label = model.label();
    match model.power() {
        Power::UsbOnly => format!(
            "{label} is powered only over USB: unplugging it and plugging it back in power-cycles it, and Topre's \
updater should then come up again."
        ),
        Power::RemovableBatteries => format!(
            "{label} runs on removable batteries: to power-cycle it, unplug USB, take the batteries out, then plug USB \
back in without them (Topre's documented recovery for the R3 battery models). Its updater should then come up again."
        ),
        Power::BuiltInBattery => format!(
            "{label} has a built-in battery: unplugging USB will NOT restart it, and holding the power button only asks \
the firmware to turn off. Leave it plugged in. If it still shows up in `openrealforce list`, run `firmware-flash` \
again to reconnect to it. A real power cut means opening the case to unplug the battery."
        ),
        Power::Unknown => format!(
            "{label}'s power source is not recorded here, so do not count on unplugging to restart it. Leave it \
plugged in and check it with `openrealforce list`."
        ),
    }
}

pub struct Found {
    pub index: usize,
    pub vid: u16,
    pub pid: u16,
    pub model: Model,
    pub serial: String,
    pub product: String,
    pub vendor_path: Option<CString>,
    /// Set for the virtual keyboard: its generation (it changes when the device resets).
    pub virtual_gen: Option<u64>,
}

impl Found {
    pub fn id(&self) -> String {
        format!("{:04x}:{:04x}", self.vid, self.pid)
    }
}

/// Enumerate connected Topre keyboards (and the virtual one, if `OPENREALFORCE_VIRTUAL` is set).
pub fn discover(api: &HidApi) -> Vec<Found> {
    let mut found: Vec<Found> = Vec::new();

    for info in api.device_list() {
        let (vid, pid) = (info.vendor_id(), info.product_id());
        let Some(model) = Model::from_ids(vid, pid) else { continue };
        let serial = info.serial_number().unwrap_or("").to_string();
        let idx = match found.iter().position(|f| f.vid == vid && f.pid == pid && f.serial == serial) {
            Some(i) => i,
            None => {
                found.push(Found {
                    index: 0,
                    vid,
                    pid,
                    model,
                    serial: serial.clone(),
                    product: info.product_string().unwrap_or("").to_string(),
                    vendor_path: None,
                    virtual_gen: None,
                });
                found.len() - 1
            }
        };
        // Vendor HID on interface 2, usage page 0xFF00 (descriptors byte-identical to the X1P's).
        let is_vendor = info.interface_number() == 2 || info.usage_page() == 0xFF00;
        if is_vendor && found[idx].vendor_path.is_none() {
            found[idx].vendor_path = Some(info.path().to_owned());
        }
    }

    if let Some(v) = virtual_link() {
        if let Ok(l) = v.list() {
            if l.present {
                found.push(Found {
                    index: 0,
                    vid: l.vid,
                    pid: l.pid,
                    model: Model::from_ids(l.vid, l.pid).unwrap_or(Model::OtherTopre),
                    serial: l.serial,
                    product: format!("{} (virtual)", l.product),
                    vendor_path: None,
                    virtual_gen: Some(l.gen),
                });
            }
        }
    }

    for (i, f) in found.iter_mut().enumerate() {
        f.index = i;
    }
    found
}

pub enum Selector {
    Index(usize),
    VidPid(u16, u16),
    Serial(String),
}

pub fn parse_selector(s: &str) -> Result<Selector> {
    if let Some(rest) = s.strip_prefix("serial:") {
        return Ok(Selector::Serial(rest.to_string()));
    }
    if let Some((a, b)) = s.split_once(':') {
        let hv = u16::from_str_radix(a.trim_start_matches("0x"), 16);
        let hp = u16::from_str_radix(b.trim_start_matches("0x"), 16);
        if let (Ok(v), Ok(p)) = (hv, hp) {
            return Ok(Selector::VidPid(v, p));
        }
    }
    if let Ok(i) = s.parse::<usize>() {
        return Ok(Selector::Index(i));
    }
    bail!("could not parse --device {s:?}; use an index, vid:pid (e.g. 0853:031a), or serial:<s>")
}

pub fn resolve<'a>(found: &'a [Found], device: &str) -> Result<&'a Found> {
    let sel = parse_selector(device)?;
    let matches: Vec<&Found> = found
        .iter()
        .filter(|f| match &sel {
            Selector::Index(i) => f.index == *i,
            Selector::VidPid(v, p) => f.vid == *v && f.pid == *p,
            Selector::Serial(s) => &f.serial == s,
        })
        .collect();
    match matches.len() {
        0 => bail!("no connected device matches that selector (run `openrealforce list`)"),
        1 => Ok(matches[0]),
        n => bail!("selector matches {n} devices; narrow it with an index or serial from `openrealforce list`"),
    }
}

pub fn require_full_support(f: &Found) -> Result<()> {
    if !f.model.full_support() {
        bail!(
            "{} ({}) is detect-only in this version; configuration/firmware commands support the REALFORCE RC1",
            f.model.label(),
            f.id()
        );
    }
    Ok(())
}

pub fn require_firmware_support(f: &Found) -> Result<()> {
    if !f.model.firmware_support() {
        bail!(
            "{} ({}) is detect-only in this version; firmware commands support the REALFORCE RC1 and X1P",
            f.model.label(),
            f.id()
        );
    }
    Ok(())
}

// ---- transport -------------------------------------------------------------------------------

/// The vendor interface of one keyboard: a real HID device or the virtual one.
pub enum Link {
    Hid(HidDevice),
    Virtual { link: Rc<VirtualLink>, gen: u64, queue: RefCell<VecDeque<[u8; 64]>> },
}

impl Link {
    /// Writes one 64-byte request body (the report-ID byte 0x00 is added here).
    pub fn write_body(&self, body: &[u8]) -> Result<()> {
        if body.len() > 64 {
            bail!("request body too long ({} bytes)", body.len());
        }
        let mut buf = [0u8; 65];
        buf[1..1 + body.len()].copy_from_slice(body);
        match self {
            Link::Hid(d) => {
                if d.write(&buf)? == 0 {
                    bail!("HID write returned 0 bytes");
                }
            }
            Link::Virtual { link, gen, queue } => {
                for r in link.request(*gen, &buf[1..])? {
                    queue.borrow_mut().push_back(r);
                }
            }
        }
        Ok(())
    }

    /// Reads one 64-byte reply body; Ok(None) on timeout.
    pub fn read_body(&self, timeout_ms: i32) -> Result<Option<[u8; 64]>> {
        match self {
            Link::Hid(d) => {
                let mut buf = [0u8; 64];
                let n = d.read_timeout(&mut buf, timeout_ms)?;
                Ok((n > 0).then_some(buf))
            }
            Link::Virtual { queue, .. } => match queue.borrow_mut().pop_front() {
                Some(r) => Ok(Some(r)),
                None => {
                    std::thread::sleep(std::time::Duration::from_millis(timeout_ms.clamp(0, 50) as u64));
                    Ok(None)
                }
            },
        }
    }
}

pub fn open(api: &HidApi, f: &Found) -> Result<Link> {
    if let Some(gen) = f.virtual_gen {
        let link = virtual_link().ok_or_else(|| anyhow!("the virtual keyboard has gone"))?;
        return Ok(Link::Virtual { link, gen, queue: RefCell::new(VecDeque::new()) });
    }
    let path = f
        .vendor_path
        .as_ref()
        .ok_or_else(|| anyhow!("no vendor interface found for {} — is it the right device?", f.id()))?;
    api.open_path(path)
        .map(Link::Hid)
        .map_err(|e| anyhow!("could not open {} vendor interface: {e}", f.id()))
}

// ---- the virtual keyboard (tools/responder/pipe.py) -------------------------------------------

pub struct VirtualLink {
    _child: Child,
    io: RefCell<(ChildStdin, BufReader<ChildStdout>)>,
}

pub struct VirtualListing {
    pub present: bool,
    pub gen: u64,
    pub vid: u16,
    pub pid: u16,
    pub product: String,
    pub serial: String,
}

thread_local! {
    static VIRTUAL: RefCell<Option<Option<Rc<VirtualLink>>>> = const { RefCell::new(None) };
}

/// The virtual keyboard named by `OPENREALFORCE_VIRTUAL`, started once per process.
pub fn virtual_link() -> Option<Rc<VirtualLink>> {
    VIRTUAL.with(|v| {
        v.borrow_mut()
            .get_or_insert_with(|| {
                let cmd = std::env::var("OPENREALFORCE_VIRTUAL").ok()?;
                match VirtualLink::start(&cmd) {
                    Ok(l) => Some(Rc::new(l)),
                    Err(e) => {
                        eprintln!("warning: OPENREALFORCE_VIRTUAL: {e:#}");
                        None
                    }
                }
            })
            .clone()
    })
}

impl VirtualLink {
    fn start(cmd: &str) -> Result<VirtualLink> {
        let mut parts = cmd.split_whitespace();
        let prog = parts.next().ok_or_else(|| anyhow!("empty command"))?;
        let mut child = Command::new(prog)
            .args(parts)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .with_context(|| format!("starting {cmd:?}"))?;
        let stdin = child.stdin.take().unwrap();
        let stdout = BufReader::new(child.stdout.take().unwrap());
        Ok(VirtualLink { _child: child, io: RefCell::new((stdin, stdout)) })
    }

    fn call(&self, msg: serde_json::Value) -> Result<serde_json::Value> {
        let mut io = self.io.borrow_mut();
        writeln!(io.0, "{msg}")?;
        io.0.flush()?;
        let mut line = String::new();
        if io.1.read_line(&mut line)? == 0 {
            bail!("the virtual keyboard's process exited");
        }
        Ok(serde_json::from_str(&line)?)
    }

    pub fn list(&self) -> Result<VirtualListing> {
        let v = self.call(serde_json::json!({"op": "list"}))?;
        Ok(VirtualListing {
            present: v["present"].as_bool().unwrap_or(false),
            gen: v["gen"].as_u64().unwrap_or(0),
            vid: v["vid"].as_u64().unwrap_or(0) as u16,
            pid: v["pid"].as_u64().unwrap_or(0) as u16,
            product: v["product"].as_str().unwrap_or("").to_string(),
            serial: v["serial"].as_str().unwrap_or("").to_string(),
        })
    }

    fn request(&self, gen: u64, body: &[u8]) -> Result<Vec<[u8; 64]>> {
        let hex: String = body.iter().map(|b| format!("{b:02x}")).collect();
        let v = self.call(serde_json::json!({"op": "req", "gen": gen, "hex": hex}))?;
        if !v["ok"].as_bool().unwrap_or(false) {
            bail!("device disconnected ({})", v["error"].as_str().unwrap_or("?"));
        }
        let mut out = Vec::new();
        for r in v["replies"].as_array().into_iter().flatten() {
            let bytes: Vec<u8> = (0..r.as_str().unwrap_or("").len() / 2)
                .filter_map(|i| u8::from_str_radix(&r.as_str().unwrap()[2 * i..2 * i + 2], 16).ok())
                .collect();
            let mut b = [0u8; 64];
            let n = bytes.len().min(64);
            b[..n].copy_from_slice(&bytes[..n]);
            out.push(b);
        }
        Ok(out)
    }
}
