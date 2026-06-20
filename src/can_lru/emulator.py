"""BMU emulator: pretends to be a real device on the CAN bus.

Runs in a separate thread and periodically sends BMU_Status,
just like a real unit would.
"""
# RU: Эмулятор BMU: притворяется реальным устройством на CAN-шине.
# RU: Живёт в отдельном потоке и периодически шлёт BMU_Status.

import threading
import time
from pathlib import Path

import can
import cantools

# EN: Path to the DBC file: three levels up from this file, then dbc/bmu.dbc
# RU: Путь к DBC-файлу: три уровня вверх от этого файла, затем dbc/bmu.dbc
DBC_PATH = Path(__file__).parent.parent.parent / "dbc" / "bmu.dbc"


class BMUEmulator:
    def __init__(self, channel: str = "test", period_s: float = 0.1):
        self._channel = channel
        # EN: heartbeat period, 0.1 s = 100 ms
        # RU: период heartbeat, 0.1 с = 100 мс
        self._period_s = period_s
        self._db = cantools.database.load_file(DBC_PATH)
        self._status_msg = self._db.get_message_by_name("BMU_Status")

        # EN: bus and thread are created in start(), not here
        # RU: шина и поток создаются в start(), а не здесь
        self._bus = None
        self._thread = None
        # EN: thread-safe "stop" flag for the worker thread
        # RU: потокобезопасный флажок "стоп" для рабочего потока
        self._stop_event = threading.Event()
        self._heartbeat_counter = 0

        # EN: "device state" — what the BMU publishes on the bus.
        # EN: Public attributes: tests will modify them to simulate conditions.
        # RU: "состояние устройства" — то, что BMU публикует на шину.
        # RU: Публичные атрибуты: тесты будут менять их, имитируя условия.
        self.pack_voltage = 400.0
        self.pack_current = -25.5
        self.soc = 80.0
        self.fault_code = 0

    def start(self):
        """Connect to the bus and start the transmitter thread."""
        # RU: Подключаемся к шине и запускаем поток-передатчик.
        self._bus = can.Bus(interface="virtual", channel=self._channel)
        self._stop_event.clear()
        # EN: target=self._run — pass the function itself, no parentheses!
        # EN: daemon=True — thread dies with the main program, won't hang
        # RU: target=self._run — передаём саму функцию, без скобок!
        # RU: daemon=True — поток умрёт вместе с главной программой
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the thread, then disconnect from the bus.

        Order matters: stop the thread FIRST, close the bus SECOND,
        otherwise the thread may write to an already-closed bus.
        """
        # RU: Порядок важен: СНАЧАЛА останавливаем поток, ПОТОМ закрываем
        # RU: шину — иначе поток может писать в уже закрытую шину.
        self._stop_event.set()
        if self._thread is not None:
            # EN: join — wait until the thread actually finishes (max 2 s)
            # RU: join — ждём, пока поток реально завершится (максимум 2 с)
            self._thread.join(timeout=2.0)
        if self._bus is not None:
            self._bus.shutdown()

    def _run(self):
        """Thread body: send BMU_Status every period_s seconds
        until asked to stop."""
        # RU: Тело потока: шлём BMU_Status каждые period_s секунд,
        # RU: пока не попросили остановиться.
        while not self._stop_event.is_set():
            self._send_status()
            time.sleep(self._period_s)

    def _send_status(self):
        # EN: encode physical values into 8 raw bytes per the DBC
        # RU: кодируем физические значения в 8 байт по правилам DBC
        data = self._status_msg.encode({
            "pack_voltage": self.pack_voltage,
            "pack_current": self.pack_current,
            "soc": self.soc,
            "fault_code": self.fault_code,
            "heartbeat_counter": self._heartbeat_counter,
        })
        msg = can.Message(
            arbitration_id=self._status_msg.frame_id,
            data=data,
            is_extended_id=False,
        )
        self._bus.send(msg)
        # EN: counter wraps 0..255, like in real devices
        # RU: счётчик идёт по кругу 0..255, как в реальных устройствах
        self._heartbeat_counter = (self._heartbeat_counter + 1) % 256