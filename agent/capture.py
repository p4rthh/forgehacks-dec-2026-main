"""Keep what each reader actually said, without changing anything in reader/."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

from reader.adapters import ModelAdapter
from reader.preprocess import PageImage
from reader.schema import RawFactExtraction, ReadMode

Readings = dict[str, dict[str, RawFactExtraction]]
_sink: ContextVar[Readings | None] = ContextVar("samedeal_readings", default=None)


class _Recording(ModelAdapter):
    def __init__(self, inner: ModelAdapter, sink: Readings) -> None:
        self.family, self.model_id = inner.family, inner.model_id
        self._inner, self._sink = inner, sink

    def read_document(
        self,
        pages: list[PageImage],
        mode: ReadMode,
        language_hint: str = "ar",
        document_kind: str = "contract",
    ) -> dict[str, RawFactExtraction]:
        result = self._inner.read_document(
            pages=pages, mode=mode, language_hint=language_hint, document_kind=document_kind,
        )
        self._sink[mode] = result
        return result


def recording(adapters: tuple[ModelAdapter, ...]) -> tuple[ModelAdapter, ...]:
    """Wrap the adapters while a capture is open; otherwise return them as they are."""
    sink = _sink.get()
    return adapters if sink is None else tuple(_Recording(adapter, sink) for adapter in adapters)


@contextmanager
def capture() -> Iterator[Readings]:
    readings: Readings = {}
    token = _sink.set(readings)
    try:
        yield readings
    finally:
        _sink.reset(token)
