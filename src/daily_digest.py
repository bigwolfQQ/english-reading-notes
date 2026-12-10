"""
每日英文晨練：把今天處理完的新文章整理成一則 LINE 摘要（標題翻譯 + 重點單字 +
連回公開版網頁的連結），推播出去。

用法（排程用，見 scripts/register_daily_digest_task.ps1）:
  python src/daily_digest.py
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import linebot
import storage

PUBLIC_SITE_BASE_URL = "https://bigwolfqq.github.io/english-reading-notes"
VOCAB_PER_ARTICLE = 4


def _todays_ready_articles() -> list:
    """今天完成翻譯/解析（status='ready'）的文章。用 fetched_at 當天日期判斷，
    因為 check_new.py 發現文章後會在同一次排程裡立刻處理完，兩者日期幾乎一致。"""
    today = dt.date.today().isoformat()
    articles = storage.list_articles(limit=50, only_ready=True)
    return [a for a in articles if (a["fetched_at"] or "")[:10] == today]


def build_message(articles: list) -> str:
    lines = ["☀️ 每日英文晨練", f"今天有 {len(articles)} 篇新文章：", ""]
    for a in articles:
        lines.append(f"📰 {a['title_zh']}")
        lines.append(f"({a['title_en']})")
        for v in a["vocab"][:VOCAB_PER_ARTICLE]:
            lines.append(f"・{v['word']} ({v.get('pos', '')}) {v['meaning_zh']}")
        lines.append(f"👉 {PUBLIC_SITE_BASE_URL}/articles/{a['id']}.html")
        lines.append("")
    return "\n".join(lines).strip()


def main():
    articles = _todays_ready_articles()
    if not articles:
        print("今天還沒有處理完的新文章，不推播")
        return

    message = build_message(articles)
    linebot.send_line_message(message)
    print(f"已推播今日晨練摘要（{len(articles)} 篇文章）")


if __name__ == "__main__":
    main()
