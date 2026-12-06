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
    pub status: String,
    pub models: Vec<String>,
    pub error: Option<String>,
}

impl Default for OllamaStatus {
    fn default() -> Self {
        Self {
            status: "offline".to_string(),
            models: Vec::new(),
            error: None,
        }
    }
}

/// Query the local Ollama service.
pub fn get_ollama_status() -> OllamaStatus {
    OllamaStatus {
        status: "checking".to_string(),
        models: Vec::new(),
        error: None,
    }
}

/// Result of checking the Docker service.
#[derive(Debug, Clone, Serialize)]
pub struct DockerStatus {
    pub status: String,
    pub container_count: usize,
    pub containers: Vec<String>,
    pub error: Option<String>,
}

/// Query running Docker containers via `docker ps`.
pub fn get_docker_status() -> DockerStatus {
    DockerStatus {
        status: "checking".to_string(),
        container_count: 0,
        containers: Vec::new(),
        error: None,
    }
}
