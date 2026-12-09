from __future__ import annotations

from types import SimpleNamespace

import pytest
from astrbot.core.message.components import Music

from core.model import Song
from core.sender import MusicSender


class FakeEvent:
    def __init__(self, platform: str, error: Exception | None = None) -> None:
        self.platform = platform
        self.error = error
        self.sent = []

    def get_platform_name(self) -> str:
        return self.platform

    async def send(self, message) -> None:
        if self.error:
            raise self.error
        self.sent.append(message)


def make_sender() -> MusicSender:
    sender = object.__new__(MusicSender)
    sender.cfg = SimpleNamespace(
        send_config=SimpleNamespace(record_unsupported=[], file_unsupported=[])
    )
    return sender


def make_song(**fields) -> Song:
    values = {
        "id": "1",
        "card_type": "163",
        "name": "晴天",
        "artists": "周杰伦",
        "cover_url": "https://cdn.example/sunny.jpg",
        "page_url": "https://music.163.com/song?id=1",
        "audio_url": "https://cdn.example/sunny.mp3",
    }
    return Song(**{**values, **fields})


@pytest.mark.parametrize(
    ("platform", "supported"),
    [("aiocqhttp", True), ("wechat_native", True), ("telegram", False)],
)
def test_native_card_platforms(platform: str, supported: bool) -> None:
    event = FakeEvent(platform)
    assert make_sender()._is_mode_supported("native_card", event) is supported
    assert make_sender()._is_mode_supported("ark_card", event) is (
        platform == "aiocqhttp"
    )


@pytest.mark.asyncio
async def test_wechat_native_card_sends_music_component() -> None:
    event = FakeEvent("wechat_native")
    assert await make_sender()._send_card(event, None, make_song())
    [message] = event.sent
    [component] = message.chain
    assert isinstance(component, Music)
    assert (
        component.url,
        component.audio,
        component.title,
        component.content,
        component.image,
    ) == (
        "https://music.163.com/song?id=1",
        "https://cdn.example/sunny.mp3",
        "晴天",
        "周杰伦",
        "https://cdn.example/sunny.jpg",
    )


@pytest.mark.asyncio
async def test_wechat_native_card_failure_falls_through() -> None:
    event = FakeEvent("wechat_native", ValueError("rejected"))
    assert not await make_sender()._send_card(event, None, make_song())


@pytest.mark.asyncio
async def test_card_without_audio_is_skipped() -> None:
    event = FakeEvent("wechat_native")
    assert not await make_sender()._send_card(event, None, make_song(audio_url=None))
    assert event.sent == []


@pytest.mark.asyncio
async def test_aiocqhttp_card_payload_is_unchanged(monkeypatch) -> None:
    calls = []

    async def send_msg(event, payloads):
        calls.append(payloads)
        return 1

    monkeypatch.setattr(MusicSender, "send_msg", staticmethod(send_msg))
    assert await make_sender()._send_card(FakeEvent("aiocqhttp"), None, make_song())
    assert calls == [
        {
            "message": [
                {
                    "type": "music",
                    "data": {
                        "type": "163",
                        "url": "https://music.163.com/song?id=1",
                        "audio": "https://cdn.example/sunny.mp3",
                        "title": "晴天",
                        "content": "周杰伦",
                        "image": "https://cdn.example/sunny.jpg",
                    },
                }
            ]
        }
    ]
