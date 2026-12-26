"""Инструменты для чат-агента (общая логика живёт в disk/network/system_info/location)."""

from langchain_core.tools import tool

from system_tools.disk import get_disk_usage as _get_disk_usage
from system_tools.network import get_network_status as _get_network_status
from system_tools.system_info import get_system_overview as _get_system_overview
from system_tools.location import get_external_ip as _get_external_ip
from system_tools.location import get_current_location as _get_current_location


@tool
def get_disk_usage() -> str:
    """Сводка по состоянию места на жестких дисках.

    Используй этот инструмент, когда пользователь спрашивает о:
    - свободном месте на дисках / заполненности дисков
    - состоянии разделов (root, boot и т.п.)
    Инструмент работает только с дисками. Не вызывай его, если пользователь
    не упоминает диски, место, хранилище или разделы.
    """
    return _get_disk_usage()


@tool
def get_network_status() -> str:
    """Состояние сети: интерфейсы, их статус и адреса, счётчики трафика.

    Используй этот инструмент, когда пользователь спрашивает о:
    - состоянии сети / интернета
    - сетевых интерфейсах и их адресах
    - трафике, пакетах, ошибках по интерфейсам
    Инструмент работает только с сетью. Не вызывай его, если пользователь
    не упоминает сеть, интерфейсы, пакеты или трафик.
    """
    return _get_network_status()


@tool
def get_system_overview() -> str:
    """Общие сведения о системе.

    Используй этот инструмент, когда пользователь спрашивает о:
    - общем состоянии системы (ОС, ядро, хост)
    - загрузке CPU, памяти, swap, аптайме
    - средней загрузке системы
    Инструмент работает только с общими сведениями о системе. Не вызывай его,
    если пользователь упоминает только диски или только сеть.
    """
    return _get_system_overview()


@tool
def get_external_ip() -> str:
    """Внешний IP-адрес этого устройства.

    Используй этот инструмент, когда пользователь спрашивает о:
    - внешнем IP / IP-адресе, с которого идёт соединение
    - адресе устройства в интернете
    Инструмент работает только с внешним IP. Не вызывай его, если пользователь
    спрашивает о сетевых интерфейсах компьютера — для этого нужен get_network_status.
    """
    return _get_external_ip()


@tool
def get_current_location() -> str:
    """Текущее местоположение в координатах (по внешнему IP).

    Используй этот инструмент, когда пользователь спрашивает о:
    - текущем местоположении устройства / геопозиции
    - координатах (широте и долготе), городе или стране
    Инструмент работает только с местоположением. Оценка по IP, не GPS —
    не зови его для точных геоданных.
    """
    return _get_current_location()


SYSTEM_TOOLS = [
    get_disk_usage,
    get_network_status,
    get_system_overview,
    get_external_ip,
    get_current_location,
]
