"""SPEC-1-inspired zero-dependency lazy package facade (PEP 562)."""
from __future__ import annotations

import importlib
from typing import Any, Callable, Iterable, Mapping


def attach(
    package_name: str,
    submodules: Iterable[str] = (),
    submod_attrs: Mapping[str, Iterable[str]] | None = None,
) -> tuple[Callable[[str], Any], Callable[[], list[str]], list[str]]:
    """Return ``(__getattr__, __dir__, __all__)`` for lazy submodule/attribute loading."""
    submod_set = frozenset(submodules)
    attr_to_module: dict[str, str] = {}
    all_names: list[str] = list(submodules)

    for submod, attrs in (submod_attrs or {}).items():
        for attr in attrs:
            attr_to_module[attr] = submod
            if attr not in all_names:
                all_names.append(attr)

    def __getattr__(name: str) -> Any:
        if name in submod_set:
            return importlib.import_module(f"{package_name}.{name}")
        target_submod = attr_to_module.get(name)
        if target_submod is not None:
            module = importlib.import_module(f"{package_name}.{target_submod}")
            return getattr(module, name)
        raise AttributeError(f"module {package_name!r} has no attribute {name!r}")

    def __dir__() -> list[str]:
        return sorted(all_names)

    return __getattr__, __dir__, list(all_names)
