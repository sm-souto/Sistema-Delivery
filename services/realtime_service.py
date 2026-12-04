import logging
import threading
from typing import Callable

logger = logging.getLogger(__name__)


class RealtimeOrderWatcher:
    """Atualiza periodicamente a tela de pedidos enquanto a sessao estiver ativa."""

    def __init__(self, interval_seconds: int = 10) -> None:
        self._interval = max(5, interval_seconds)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self, on_tick: Callable[[], None], is_active: Callable[[], bool]) -> None:
        """Inicia o monitoramento em segundo plano sem bloquear a interface."""
        self.stop()
        with self._lock:
            stop_event = threading.Event()
            self._stop_event = stop_event

            def _worker() -> None:
                while not stop_event.wait(self._interval):
                    if not is_active():
                        break
                    try:
                        on_tick()
                    except Exception as exc:
                        logger.warning("Falha ao atualizar pedidos em segundo plano: %s", exc)

            self._thread = threading.Thread(target=_worker, daemon=True, name="order-watcher")
            self._thread.start()

    def stop(self) -> None:
        """Encerra o monitoramento em segundo plano de forma segura e idempotente."""
        with self._lock:
            self._stop_event.set()
            self._thread = None
