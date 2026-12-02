import importlib.util
import logging
from pathlib import Path
from typing import Callable

from tools.registry import Tool, ToolRegistry

logger = logging.getLogger(__name__)


def load_plugins(registry: ToolRegistry, plugins_dir: Path) -> list[str]:
    if not plugins_dir.is_dir():
        return []

    loaded: list[str] = []

    for path in sorted(plugins_dir.glob("*.py")):
        if path.name.startswith("_"):
            continue

        module_name = f"assistant_plugin_{path.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                logger.warning("plugin %s could not be loaded", path.name)
                continue

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            factory: Callable[[], list[Tool]] | None = getattr(module, "tools", None)
            if factory is None:
                logger.warning("plugin %s has no tools() function", path.name)
                continue

            tools = factory()
            if not isinstance(tools, list):
                logger.warning("plugin %s tools() must return a list", path.name)
                continue

            for tool in tools:
                registry.register(tool)
            loaded.append(path.stem)
        except Exception:
            logger.exception("failed to load plugin %s", path.name)

    return loaded
