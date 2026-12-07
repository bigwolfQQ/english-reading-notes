"""
一次性清佇列工具：把目前所有 pending 文章跑完，503（Gemini 暫時過載）會自動重試，
真正失敗（非 503，或重試用盡）才標成 error。不影響排程任務本身的行為。

用法:
  python scripts/clear_backlog.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import analyzer
import fetcher
import storage
from check_new import _load_env_file
from sources import SOURCE_BY_KEY

BATCH = 5
MAX_RETRIES = 4
BACKOFF_BASE = 20  # seconds, doubles each retry
PAUSE_BETWEEN_ARTICLES = 3  # seconds, be gentle on the API either way


def process_one(article) -> bool:
    if article.get("body_en_json"):
        paragraphs = json.loads(article["body_en_json"])
    else:
        source = SOURCE_BY_KEY.get(article["source_key"])
        if source is None:
            storage.mark_error(article["id"], f"未知來源 {article['source_key']}")
            return False
        try:
            paragraphs = fetcher.fetch_body(source, article["url"])
        except Exception as e:
            storage.mark_error(article["id"], f"抓內文失敗：{e}")
            return False

    if not paragraphs:
        storage.mark_error(article["id"], "抓不到文章內文（網站版面可能改了）")
        return False

    for attempt in range(MAX_RETRIES):
        try:
            result = analyzer.analyze(article["title_en"], paragraphs)
            storage.save_analysis(
                article["id"], result["title_zh"], paragraphs, result["body"],
                result["vocab"], result["grammar"],
            )
            print(f"已完成：[{article['source_name']}] {article['title_en']}", flush=True)
            return True
        except analyzer.AnalyzeError as e:
            msg = str(e)
            if "503" in msg and attempt < MAX_RETRIES - 1:
                wait = BACKOFF_BASE * (2 ** attempt)
                print(f"503 過載，{wait}s 後重試第 {attempt + 2} 次：{article['title_en']}", flush=True)
                time.sleep(wait)
                continue
            storage.mark_error(article["id"], msg)
            print(f"處理失敗：[{article['source_name']}] {article['title_en']}：{msg}", flush=True)
            return False
    return False


def main():
    _load_env_file()
    done = failed = 0
    start = time.time()
    while True:
        pending = storage.list_pending(BATCH)
        if not pending:
            break
        for article in pending:
            try:
                ok = process_one(article)
            except Exception as e:
                storage.mark_error(article["id"], str(e))
                print(f"處理失敗：[{article['source_name']}] {article['title_en']}：{e}", flush=True)
                ok = False
            done += ok
            failed += not ok
            time.sleep(PAUSE_BETWEEN_ARTICLES)
        remaining = storage.count_pending()
        elapsed = int(time.time() - start)
        print(f"進度：完成 {done}，失敗 {failed}，剩餘 {remaining}（已耗時 {elapsed}s）", flush=True)
    print(f"backlog 清空完成：共完成 {done} 篇，失敗 {failed} 篇", flush=True)


if __name__ == "__main__":
    main()
