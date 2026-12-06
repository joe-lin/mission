import logging
from pathlib import Path

def setup_logger(name: str = "to_kindle", log_file: str = "output/app.log"):
    """设置日志记录器"""
    Path(log_file).parent.mkdir(exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.INFO)

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)

    # Mission 的 script 节点约定：stderr 非空即视为脚本失败。
    # INFO 日志只写文件，不能走 StreamHandler（默认 stderr），否则会被误判为失败。
    logger.addHandler(file_handler)

    return logger
