"""
每日英文晨練（獨立於 Taipei Times/Focus Taiwan 新聞管線之外）。

這些內容來自你每天在 claude.ai 用「英語晨練」系列 Artifact 自己挑主題產生的
短句/片語練習（跟「晨練選題」那個選主題用的 Artifact 連動），不是自動抓新聞。
存成這裡的 JSON 快照，讓公開版網頁跟每日 LINE 推播都能讀到最新一天的內容，
接在新聞筆記下方一起瀏覽。

新的一天有新的 Artifact 產生後，由我（Claude）讀取該 Artifact 內容，呼叫
save() 寫一個新的 JSON 檔進來——這一步需要讀 Artifact，沒辦法用純 Python
排程自動做，只能在對話中手動同步，或之後设一個有 Artifact 工具權限的排程
agent 來做。
"""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "morning_practice"


def save(date: str, weekday: str, theme: str, phrases: list, artifact_url: str = "") -> Path:
    """寫一天的晨練內容，檔名用日期（YYYY-MM-DD.json），同一天重跑會覆蓋。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / f"{date}.json"
    path.write_text(
        json.dumps(
            {"date": date, "weekday": weekday, "theme": theme, "phrases": phrases, "artifact_url": artifact_url},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


def load_latest() -> dict:
    """回傳日期最新的一份晨練內容，沒有任何快照時回傳 None。"""
    if not DATA_DIR.exists():
        return None
    files = sorted(DATA_DIR.glob("*.json"))
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))


def load_for_date(date: str) -> dict:
    path = DATA_DIR / f"{date}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
