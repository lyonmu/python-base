import os
from argparse import ArgumentParser
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

from pydantic_settings import (
    CliSettingsSource,
    EnvSettingsSource,
    YamlConfigSettingsSource,
)

from python_base.config.models import AppSettings


def _deep_merge(
    base: dict[str, Any], override: Mapping[str, Any]
) -> dict[str, Any]:
    """递归合并嵌套配置，确保高优先级来源只覆盖指定字段。"""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(dict(merged[key]), value)
        else:
            merged[key] = value
    return merged


class SettingsLoader:
    """按 CLI、环境变量、YAML、默认值的顺序构建应用配置。"""

    def load(self, cli_args: Sequence[str] | None = None) -> AppSettings:
        """显式合并配置源，返回经过完整校验的不可变配置快照。"""
        args = list(cli_args or ())
        bootstrap = ArgumentParser(add_help=False)
        bootstrap.add_argument(
            "--config-file",
            default=os.getenv("PYTHON_BASE_CONFIG_FILE", "config.yaml"),
        )
        namespace, remaining = bootstrap.parse_known_args(args)
        yaml_path = Path(namespace.config_file)
        yaml_values = (
            YamlConfigSettingsSource(AppSettings, yaml_file=yaml_path)()
            if yaml_path.is_file()
            else {}
        )
        env_values = EnvSettingsSource(AppSettings)()
        cli_values = CliSettingsSource(
            AppSettings,
            cli_parse_args=remaining,
            cli_kebab_case=True,
        )()
        values = _deep_merge(yaml_values, env_values)
        return AppSettings.model_validate(_deep_merge(values, cli_values))


@cache
def get_settings() -> AppSettings:
    """返回进程内共享的配置快照。"""
    return SettingsLoader().load()


def _clear_settings_cache() -> None:
    """清理配置缓存，仅供需要隔离全局状态的测试使用。"""
    get_settings.cache_clear()
