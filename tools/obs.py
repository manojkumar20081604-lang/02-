import logging
from contextlib import contextmanager
from typing import Iterator

from config import settings
from tools.registry import Permission, Tool

logging.getLogger("obsws_python").setLevel(logging.CRITICAL)


@contextmanager
def _client() -> Iterator[object]:
    try:
        import obsws_python as obs
    except ImportError as exc:
        raise RuntimeError(
            "obsws-python is not installed. Run: pip install obsws-python"
        ) from exc

    try:
        client = obs.ReqClient(
            host=settings.obs_host,
            port=settings.obs_port,
            password=settings.obs_password,
            timeout=5,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Could not connect to OBS at {settings.obs_host}:{settings.obs_port}. "
            "Open OBS, enable Tools > WebSocket Server Settings, and check OBS_PASSWORD. "
            f"({exc})"
        ) from exc

    try:
        yield client
    except Exception as exc:
        raise RuntimeError(f"OBS request failed: {exc}") from exc
    finally:
        try:
            client.disconnect()
        except Exception:
            pass


def obs_status() -> str:
    with _client() as client:
        version = client.get_version()
        scenes = client.get_scene_list()
        stream = client.get_stream_status()
        record = client.get_record_status()

    current = getattr(scenes, "current_program_scene", "unknown")
    streaming = "live" if getattr(stream, "output_active", False) else "offline"
    recording = "recording" if getattr(record, "output_active", False) else "not recording"
    obs_version = getattr(version, "obs_version", "unknown")
    return f"OBS {obs_version} | scene: {current} | stream: {streaming} | recording: {recording}"


def obs_list_scenes() -> str:
    with _client() as client:
        scenes = client.get_scene_list()

    names: list[str] = []
    for scene in getattr(scenes, "scenes", []) or []:
        if isinstance(scene, dict):
            names.append(str(scene.get("sceneName") or scene.get("scene_name") or scene))
        else:
            names.append(str(scene))

    current = getattr(scenes, "current_program_scene", "unknown")
    return f"Current scene: {current}\nAvailable scenes: {', '.join(names) or 'none'}"


def obs_switch_scene(scene_name: str) -> str:
    with _client() as client:
        client.set_current_program_scene(scene_name)
    return f"Switched OBS scene to '{scene_name}'."


def obs_start_stream() -> str:
    with _client() as client:
        client.start_stream()
    return "OBS stream started."


def obs_stop_stream() -> str:
    with _client() as client:
        client.stop_stream()
    return "OBS stream stopped."


def obs_start_recording() -> str:
    with _client() as client:
        client.start_record()
    return "OBS recording started."


def obs_stop_recording() -> str:
    with _client() as client:
        client.stop_record()
    return "OBS recording stopped."


def obs_toggle_mute(input_name: str) -> str:
    with _client() as client:
        response = client.toggle_input_mute(input_name)

    muted = getattr(response, "input_muted", None)
    if muted is None:
        return f"Toggled mute for '{input_name}'."
    return f"'{input_name}' is now {'muted' if muted else 'unmuted'}."


def obs_tools() -> list[Tool]:
    return [
        Tool(
            name="obs_status",
            description="Get OBS version, current scene, and stream/recording state.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=obs_status,
        ),
        Tool(
            name="obs_list_scenes",
            description="List OBS scenes and show the current program scene.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=obs_list_scenes,
        ),
        Tool(
            name="obs_switch_scene",
            description="Switch the OBS program scene. Affects the live stream if streaming.",
            parameters={
                "type": "object",
                "properties": {
                    "scene_name": {"type": "string", "description": "Exact OBS scene name."}
                },
                "required": ["scene_name"],
            },
            permission=Permission.CONFIRM,
            func=obs_switch_scene,
        ),
        Tool(
            name="obs_start_stream",
            description="Start streaming in OBS. Goes live immediately.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=obs_start_stream,
        ),
        Tool(
            name="obs_stop_stream",
            description="Stop the OBS live stream.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=obs_stop_stream,
        ),
        Tool(
            name="obs_start_recording",
            description="Start recording in OBS.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=obs_start_recording,
        ),
        Tool(
            name="obs_stop_recording",
            description="Stop the OBS recording.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=obs_stop_recording,
        ),
        Tool(
            name="obs_toggle_mute",
            description="Toggle mute on an OBS audio input, such as a microphone.",
            parameters={
                "type": "object",
                "properties": {
                    "input_name": {
                        "type": "string",
                        "description": "Exact OBS audio input name.",
                    }
                },
                "required": ["input_name"],
            },
            permission=Permission.CONFIRM,
            func=obs_toggle_mute,
        ),
    ]
