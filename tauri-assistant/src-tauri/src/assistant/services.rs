use std::process::Command;

use serde::Serialize;

/// Status of a local service.
#[derive(Debug, Clone, Serialize, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum ServiceStatus {
    Online,
    Offline,
    Unknown,
}

/// Result of checking the Ollama service.
#[derive(Debug, Clone, Serialize)]
pub struct OllamaStatus {
    pub status: ServiceStatus,
    pub models: Vec<String>,
    pub model_count: usize,
    pub error: Option<String>,
}

impl Default for OllamaStatus {
    fn default() -> Self {
        Self {
            status: ServiceStatus::Offline,
            models: Vec::new(),
            model_count: 0,
            error: None,
        }
    }
}

/// Query the local Ollama service by checking if the ollama process is running.
pub fn get_ollama_status() -> OllamaStatus {
    let (cmd, args) = if cfg!(target_os = "windows") {
        ("tasklist", &["/FI", "IMAGENAME eq ollama.exe"])
    } else {
        ("ps", &["-A"])
    };

    let output = match Command::new(cmd).args(args).output() {
        Ok(o) => o,
        Err(e) => {
            return OllamaStatus {
                status: ServiceStatus::Offline,
                models: Vec::new(),
                model_count: 0,
                error: Some(format!("failed to run {cmd}: {e}")),
            };
        }
    };

    if !output.status.success() {
        return OllamaStatus {
            status: ServiceStatus::Offline,
            models: Vec::new(),
            model_count: 0,
            error: Some(format!("{cmd} returned non-zero exit status")),
        };
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let is_running = stdout
        .lines()
        .any(|line| line.to_ascii_lowercase().contains("ollama"));

    if is_running {
        OllamaStatus {
            status: ServiceStatus::Online,
            models: Vec::new(),
            model_count: 0,
            error: None,
        }
    } else {
        OllamaStatus {
            status: ServiceStatus::Offline,
            models: Vec::new(),
            model_count: 0,
            error: Some("ollama process not found".to_string()),
        }
    }
}
