"""
用 LINE Messaging API 的 broadcast 推播每日英文晨練摘要。

這個專案用自己獨立的一組 LINE 官方帳號（跟 tender-watch/stock-alert/flight-alert
分開，避免共用額度互相排擠），設定寫在 english-reading-coach 自己的 config/.env：
  LINE_CHANNEL_ACCESS_TOKEN

用 broadcast（推播給官方帳號的所有好友）而不是指定 User ID 的 push——因為這個
官方帳號只會加一個好友（你自己），broadcast 省掉另外架 webhook+ngrok 抓 User ID
的步驟，效果完全一樣。
"""
import os
from pathlib import Path

import truststore

truststore.inject_into_ssl()  # 改用 Windows 系統憑證庫驗證憑證鏈（同 stock-alert/tender-watch）

import requests

BROADCAST_URL = "https://api.line.me/v2/bot/message/broadcast"

ENV_PATH = Path(__file__).resolve().parent.parent / "config" / ".env"


class LineConfigError(RuntimeError):
    pass


def _load_env_file():
    """讀取 config/.env（KEY=VALUE 每行一組），不覆蓋已存在的環境變數。"""
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def send_line_message(text: str) -> None:
    _load_env_file()
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")

    if not token:
        raise LineConfigError(
            "尚未設定 LINE_CHANNEL_ACCESS_TOKEN，"
            "請參考 README.md 申請專屬的 LINE Messaging API 並填入 config/.env"
        )

    resp = requests.post(
        BROADCAST_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={"messages": [{"type": "text", "text": text[:4900]}]},
        timeout=10,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"LINE 推播失敗 ({resp.status_code}): {resp.text}")
