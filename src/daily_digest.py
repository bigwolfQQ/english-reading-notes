"""
每日英文晨練：推播到 LINE 的內容分兩塊——
  1. 當天的「英語晨練」短句/片語練習（你在 claude.ai 用 Artifact 自己挑主題
     產生的，同步進 morning_practice.py 存的 JSON 快照）
  2. 當天處理完的新聞文章標題翻譯/重點單字（Taipei Times/Focus Taiwan 管線）
兩塊都沒有時才不推播；只要有一塊有內容就送出。

用法（排程用，見 scripts/register_daily_digest_task.ps1）:
  python src/daily_digest.py
"""
import datetime as dt
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import linebot
import morning_practice
import storage

PUBLIC_SITE_BASE_URL = "https://bigwolfqq.github.io/english-reading-notes"
VOCAB_PER_ARTICLE = 4
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _pull_latest():
    """雲端排程 agent 會把當天的英語晨練內容同步進 data/morning_practice/ 並 push，
    這裡先 pull 一次，確保讀到的是最新的（失敗也不擋，頂多當天讀到舊資料）。"""
    result = subprocess.run(
        ["git", "pull", "--ff-only"], cwd=PROJECT_ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"git pull 失敗（繼續用本機現有資料）：{result.stderr.strip()}")


def _todays_ready_articles() -> list:
    """今天完成翻譯/解析（status='ready'）的文章。用 fetched_at 當天日期判斷，
    因為 check_new.py 發現文章後會在同一次排程裡立刻處理完，兩者日期幾乎一致。"""
    today = dt.date.today().isoformat()
    articles = storage.list_articles(limit=50, only_ready=True)
    return [a for a in articles if (a["fetched_at"] or "")[:10] == today]


def _todays_practice() -> dict:
    today = dt.date.today().isoformat()
    practice = morning_practice.load_for_date(today)
    return practice


def build_message(practice: dict, articles: list) -> str:
    lines = ["☀️ 每日英文晨練", ""]

    if practice:
        lines.append(f"📝 今日主題：{practice['theme']}")
        items = practice.get("items", [])
        if practice.get("type") == "dialogue":
            for line in items:
                lines.append(f"・{line['speaker']}: {line['en']}")
                lines.append(f"  {line['zh']}")
        elif practice.get("type") == "news_vocab":
            for w in items:
                lines.append(f"・{w['word']} — {w['meaning']}")
                lines.append(f"  {w['example']}")
        else:
            for p in items:
                lines.append(f"・{p['en']} — {p['zh']}")
                lines.append(f"  {p['example']}")
        lines.append(f"👉 {PUBLIC_SITE_BASE_URL}/")
        lines.append("")

    if articles:
        lines.append(f"📰 今天有 {len(articles)} 篇新文章：")
        for a in articles:
            lines.append(f"・{a['title_zh']}（{a['title_en']}）")
            for v in a["vocab"][:VOCAB_PER_ARTICLE]:
                lines.append(f"  - {v['word']} ({v.get('pos', '')}) {v['meaning_zh']}")
            lines.append(f"  👉 {PUBLIC_SITE_BASE_URL}/articles/{a['id']}.html")
        lines.append("")

    return "\n".join(lines).strip()


def main():
    _pull_latest()
    practice = _todays_practice()
    articles = _todays_ready_articles()
    if not practice and not articles:
        print("今天沒有晨練內容也沒有處理完的新文章，不推播")
        return

    message = build_message(practice, articles)
    linebot.send_line_message(message)
    print(f"已推播今日晨練摘要（晨練：{'有' if practice else '無'}，文章 {len(articles)} 篇）")


if __name__ == "__main__":
    main()
