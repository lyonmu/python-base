from python_base.application import create_app


# ASGI Server 导入此对象时只完成组装，不配置日志或初始化外部连接。
app = create_app()
