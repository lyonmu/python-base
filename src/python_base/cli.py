import sys
from collections.abc import Sequence

import uvicorn

from python_base.config.loader import SettingsLoader


def main(cli_args: Sequence[str] | None = None) -> None:
    """加载项目配置并使用 Uvicorn 运行 FastAPI ASGI 应用。"""
    args = list(sys.argv[1:] if cli_args is None else cli_args)
    settings = SettingsLoader().load(args)

    from python_base.application import create_app
    from python_base.common.logging import LoggingManager

    LoggingManager.configure(settings.logging, settings.app)
    app = create_app(settings)
    uvicorn.run(
        app,
        host=settings.server.host,
        port=settings.server.port,
        log_level=settings.logging.level.lower(),
        log_config=None,
    )

if __name__ == "__main__":
    main()