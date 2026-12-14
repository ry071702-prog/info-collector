"""組織インテリジェンス・ブリーフの出典 URL を表示名で隠さないことの確認 (外部通信なし)"""
from __future__ import annotations

import pytest

from src.jobs import org_intel


def test_show_urls_unhides_slack_labeled_link() -> None:
    body = "本文です <https://example.com/a?b=1|出典> <https://example.org/x|出典>"
    assert org_intel._show_urls(body) == "本文です <https://example.com/a?b=1> <https://example.org/x>"


def test_show_urls_unhides_markdown_link() -> None:
    assert org_intel._show_urls("出典: [出典](https://example.com/p)") == "出典: <https://example.com/p>"


def test_show_urls_keeps_plain_urls() -> None:
    body = "出典: <https://example.com/p>\n出典: https://example.org/q"
    assert org_intel._show_urls(body) == body


def test_post_slack_disables_unfurl(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict = {}

    class _Resp:
        def raise_for_status(self) -> None:
            return None

    def fake_post(url: str, json: dict, timeout: float) -> _Resp:
        sent["url"] = url
        sent["json"] = json
        return _Resp()

    monkeypatch.setenv("SLACK_WEBHOOK_INTEL", "https://hooks.example.invalid/x")
    monkeypatch.setattr(org_intel.httpx, "post", fake_post)
    org_intel._post_slack("hello <https://example.com>")
    assert sent["json"] == {
        "text": "hello <https://example.com>",
        "unfurl_links": False,
        "unfurl_media": False,
    }
