# Настраивает логирование сразу в консоль и в файл logs/app.log.

import logging
from pathlib import Path


def setup_logger(
    name: str = "flight_monitor",
    log_file: Path = Path("logs/app.log"),
    level: str = "INFO",
) -> logging.Logger:
    """Создаёт и настраивает логгер с записью в консоль и файл."""
    log_file.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Не добавляем дублирующие обработчики при повторном вызове setup_logger()
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger