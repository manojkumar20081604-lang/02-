use std::time::{SystemTime, UNIX_EPOCH};

use serde::Serialize;
use tauri::{AppHandle, Emitter};

/// Tauri event emitted every second with hardware telemetry.
pub const TELEMETRY_EVENT: &str = "system-metrics-updated";

/// How often telemetry is collected and emitted (seconds).
pub const TELEMETRY_INTERVAL_SECS: u64 = 1;

/// Snapshot of host hardware and network telemetry.
#[derive(Debug, Clone, Serialize)]
pub struct SystemMetrics {
    pub cpu_load_percent: f32,
    pub ram_used_gb: f64,
    pub ram_total_gb: f64,
    pub gpu_utilization_percent: Option<f32>,
    pub vram_used_gb: Option<f64>,
    pub vram_total_gb: Option<f64>,
    pub network_rx_bytes_per_sec: u64,
    pub network_tx_bytes_per_sec: u64,
    pub ping_ms: Option<u64>,
    pub at_ms: u64,
}

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

fn bytes_to_gb(bytes: u64) -> f64 {
    bytes as f64 / (1024.0 * 1024.0 * 1024.0)
}

fn mib_to_gb(mib: f64) -> f64 {
    mib / 1024.0
}

/// Run an external command and capture stdout. Returns `None` if the command
/// cannot be executed (e.g. binary not present).
fn run_cmd_stdout(cmd: &str, args: &[&str]) -> Option<String> {
    std::process::Command::new(cmd)
        .args(args)
        .output()
        .ok()
        .and_then(|out| String::from_utf8(out.stdout).ok())
}

/// Parse a `ping` output line looking for `time=NNms`.
fn parse_ping_ms(output: &str) -> Option<u64> {
    for line in output.lines() {
        let idx = line.find("time=")?;
        let rest = &line[idx + 5..];
        // Stop at the first non-digit character (this truncates the decimal
        // part of values like "12.345" so u64 parsing succeeds).
        let end = rest
            .find(|c: char| !c.is_ascii_digit())
            .unwrap_or(rest.len());
        return rest[..end].parse::<u64>().ok();
    }
    None
}

/// Current ICMP ping to a public DNS resolver. Best-effort; returns `None`
/// when `ping` is unavailable or unreachable.
fn ping_ms() -> Option<u64> {
    let output = if cfg!(target_os = "windows") {
        run_cmd_stdout("ping", &["-n", "1", "1.1.1.1"])?
    } else {
        run_cmd_stdout("ping", &["-c", "1", "1.1.1.1"])?
    };
    parse_ping_ms(&output)
}

/// Query NVIDIA GPU utilization and memory via `nvidia-smi` CLI.
///
/// Falls back to `None` when `nvidia-smi` is not installed or no NVIDIA GPU
/// is present. Memory values are reported in GiB.
fn nvidia_smi() -> (Option<f32>, Option<f64>, Option<f64>) {
    let output = match run_cmd_stdout(
        "nvidia-smi",
        &[
            "--query-gpu=utilization.gpu,memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ],
    ) {
        Some(o) => o,
        None => return (None, None, None),
    };

    let line = match output.lines().next() {
        Some(l) => l,
        None => return (None, None, None),
    };
    let parts: Vec<&str> = line.split(',').collect();
    if parts.len() < 3 {
        return (None, None, None);
    }

    let util = parts[0].trim().parse::<f32>().ok();
    let mem_used = parts[1].trim().parse::<f64>().ok().map(mib_to_gb);
    let mem_total = parts[2].trim().parse::<f64>().ok().map(mib_to_gb);
    (util, mem_used, mem_total)
}

/// Spawn the 1-second telemetry loop on Tauri's async runtime.
///
/// Collects CPU load, RAM usage, NVIDIA GPU stats (via `nvidia-smi` CLI with
/// graceful fallback), network bytes/sec, and ping, then emits each snapshot
/// as a `system-metrics-updated` Tauri event to all webviews.
pub fn spawn(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        let mut sys = sysinfo::System::new_all();
        let mut networks = sysinfo::Networks::new();

        let mut prev_rx: u64 = 0;
        let mut prev_tx: u64 = 0;
        let mut prev_time: u64 = 0;

        loop {
            sys.refresh_cpu_list(sysinfo::CpuRefreshKind::everything());
            sys.refresh_memory();
            networks.refresh();

            let cpu_load_percent = sys.global_cpu_usage();
            let ram_used_gb = bytes_to_gb(sys.used_memory());
            let ram_total_gb = bytes_to_gb(sys.total_memory());

            let mut rx = 0u64;
            let mut tx = 0u64;
            for (_, network) in &networks {
                rx += network.received();
                tx += network.transmitted();
            }

            let now = now_ms();
            let elapsed_secs = (now.saturating_sub(prev_time).max(1)) as f64 / 1000.0;
            let network_rx_bytes_per_sec = if prev_time == 0 {
                0
            } else {
                (rx.saturating_sub(prev_rx) as f64 / elapsed_secs) as u64
            };
            let network_tx_bytes_per_sec = if prev_time == 0 {
                0
            } else {
                (tx.saturating_sub(prev_tx) as f64 / elapsed_secs) as u64
            };
            prev_rx = rx;
            prev_tx = tx;
            prev_time = now;

            let (gpu_util, vram_used, vram_total) = nvidia_smi();
            let ping = ping_ms();

            let metrics = SystemMetrics {
                cpu_load_percent,
                ram_used_gb,
                ram_total_gb,
                gpu_utilization_percent: gpu_util,
                vram_used_gb: vram_used,
                vram_total_gb: vram_total,
                network_rx_bytes_per_sec,
                network_tx_bytes_per_sec,
                ping_ms: ping,
                at_ms: now,
            };

            let _ = app.emit(TELEMETRY_EVENT, &metrics);

            tokio::time::sleep(std::time::Duration::from_secs(TELEMETRY_INTERVAL_SECS)).await;
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bytes_to_gb_conversion() {
        assert!((bytes_to_gb(1024 * 1024 * 1024) - 1.0).abs() < f64::EPSILON);
        assert!((bytes_to_gb(0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn mib_to_gb_conversion() {
        assert!((mib_to_gb(1024.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn parse_ping_extracts_ms() {
        let output = "64 bytes from 1.1.1.1: icmp_seq=1 ttl=56 time=12.345 ms\n";
        assert_eq!(parse_ping_ms(output), Some(12));
    }

    #[test]
    fn parse_ping_returns_none_when_absent() {
        assert_eq!(parse_ping_ms("no ping data here"), None);
    }
}
