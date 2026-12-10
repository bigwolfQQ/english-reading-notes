"""
主排程（每天跑一次）：抓 RSS 找新文章 -> 用 Gemini 選出當天最熱門的 TOP_N_PER_DAY 篇
-> 下載內文 -> 翻譯/解析 -> 存進資料庫。沒被選中的候選標記成 skipped，不會累積。

用法:
  python src/check_new.py
"""
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyzer
import fetcher
import public_site
import storage
from sources import SOURCE_BY_KEY, SOURCES

ENV_PATH = Path(__file__).resolve().parent.parent / "config" / ".env"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_env_file():
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def discover_new_articles() -> int:
    """掃過所有 RSS 來源，把還沒看過的文章存成 pending，回傳新發現的篇數。"""
    seen = storage.known_urls()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    found = 0
    for source in SOURCES:
        try:
            entries = fetcher.list_new_entries(source, seen)
        except Exception as e:
            print(f"[{source.name}] 抓 RSS 失敗：{e}")
            continue
        for entry in entries:
            storage.insert_pending(
                source.key, source.name, entry["url"], entry["title"],
                entry["published_at"], now,
            )
            found += 1
    return found


def pick_top_popular(top_n: int) -> list:
    """從所有 pending 候選中，用 Gemini 選出當天最熱門的 top_n 篇；其餘標記成 skipped，
    避免候選越堆越多。候選數量不多於 top_n 時就直接全部處理，不用多花一次 API 呼叫去排名。"""
    candidates = storage.list_pending(200)
    if not candidates:
        return []
    if len(candidates) <= top_n:
        return candidates

    chosen_ids = analyzer.rank_popular(candidates, top_n)
    if not chosen_ids:
        # 排名失敗或回傳空清單：保底選最新的 top_n 篇，其餘一樣標記 skipped
        chosen_ids = [a["id"] for a in candidates[-top_n:]]

    chosen = [a for a in candidates if a["id"] in chosen_ids]
    for a in candidates:
        if a["id"] not in chosen_ids:
            storage.mark_skipped(a["id"])
    return chosen


def process_pending(limit: int) -> int:
    """取出最多 limit 篇 pending 文章（依加入順序），翻譯/解析並存檔。
    跟 pick_top_popular 不同：這裡不做熱門排名、也不會把其餘候選標記 skipped，
    單純依序處理，給 manage.py 的 fetch/retry/reanalyze 手動指令用。"""
    articles = storage.list_pending(limit)
    if not articles:
        return 0
    return process_articles(articles)


def process_articles(articles: list) -> int:
    """把文章下載內文（手動貼上的已經有內文）、送去翻譯解析。"""
    processed = 0
    for article in articles:
        try:
            if article.get("body_en_json"):
                paragraphs = json.loads(article["body_en_json"])
            else:
                source = SOURCE_BY_KEY.get(article["source_key"])
                if source is None:
                    storage.mark_error(article["id"], f"未知來源 {article['source_key']}")
                    continue
                paragraphs = fetcher.fetch_body(source, article["url"])
            if not paragraphs:
                storage.mark_error(article["id"], "抓不到文章內文（網站版面可能改了）")
                continue

            result = analyzer.analyze(article["title_en"], paragraphs)
            storage.save_analysis(
                article["id"], result["title_zh"], paragraphs, result["body"],
                result["vocab"], result["grammar"],
            )
            processed += 1
            print(f"已完成：[{article['source_name']}] {article['title_en']}")
        except Exception as e:
            storage.mark_error(article["id"], str(e))
            print(f"處理失敗：[{article['source_name']}] {article['title_en']}：{e}")
    return processed


def _run_git(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True,
    )


def publish_public_site():
    """匯出公開版網頁到 docs/，並自動 commit + push 到 GitHub Pages。
    先 pull 一次：雲端排程 agent 可能已經把當天的英語晨練內容同步進
    data/morning_practice/ 並 push 過，這樣匯出才會把它一起包進去，
    也避免等下 push 自己的 docs/ 變動時跟雲端那次 push 打架。"""
    pull = _run_git("pull", "--ff-only")
    if pull.returncode != 0:
        print(f"git pull 失敗（繼續用本機現有資料匯出）：{pull.stderr.strip()}")

    count = public_site.export()

    status = _run_git("status", "--porcelain", "docs")
    if not status.stdout.strip():
        print("公開網頁內容沒有變化，跳過 commit/push")
        return

    _run_git("add", "docs")
    commit = _run_git("commit", "-m", f"Update public site: {count} articles")
    if commit.returncode != 0:
        print(f"git commit 失敗：{commit.stderr.strip()}")
        return

    push = _run_git("push")
    if push.returncode != 0:
        print(f"git push 失敗（已 commit 在本機，之後可以手動 push）：{push.stderr.strip()}")
        return

    print(f"已將公開網頁（{count} 篇文章）推送到 GitHub Pages")


def main():
    _load_env_file()
    top_n = int(os.environ.get("TOP_N_PER_DAY", "4"))

    found = discover_new_articles()
    if found:
        print(f"發現 {found} 篇新文章")

    top_articles = pick_top_popular(top_n)
    if not top_articles:
        return

    processed = process_articles(top_articles)
    if processed:
        print(f"本次完成翻譯/解析 {processed} 篇")
        publish_public_site()


if __name__ == "__main__":
    main()
