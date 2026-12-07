"""
用 Google Gemini API 把一篇英文文章翻譯成繁體中文，並產出單字解析、文法重點。
"""
import json
import os
import re

from google import genai
from google.genai import errors

_DEFAULT_MODEL = "gemini-3.5-flash-lite"

PROMPT_TEMPLATE = """你是專門幫台灣英語學習者精讀英文新聞、並準備 TOEIC（多益）考試的老師。以下是一篇英文新聞文章，
請完成三件事：

1. 把每一段翻譯成流暢、精準的繁體中文（保留新聞語氣，不要漏譯、不要加內容）。
2. 從文章中挑出 8~15 個單字或片語，**選字範圍務必以 TOEIC 多益測驗常考的字彙為主**——
   例如職場溝通、商業、財經、行銷、人資、辦公室日常、會議、契約、客服、旅遊、產業趨勢等
   多益核心主題會出現的中高頻字彙、片語動詞、慣用語。
   如果文章中找不到足夠的 TOEIC 範圍字彙，才退而求其次挑選其他對學習者有幫助的字，
   但仍要避免只在該篇新聞才會用到的人名、地名、機構專有名稱、過於學術冷僻的字。
   每個字都要附詞性、精準的繁體中文解釋、「直接取自文章」的例句，以及該例句的繁體中文翻譯。
3. 找出 3~6 個文章中出現、值得學習的文法或句構重點（例如分詞構句、倒裝句、被動語態、關係子句、
   假設語氣、名詞子句等），附「直接取自文章」的原句，以及用繁體中文解說這個文法點怎麼運作。

文章標題：{title}

文章內文（已依段落編號，一行一段）：
{numbered_paragraphs}

請「只」回傳一個 JSON 物件，不要加任何說明文字、不要用 markdown code fence，格式如下：
{{
  "title_zh": "標題的繁體中文翻譯",
  "paragraphs_zh": ["第1段的繁體中文翻譯", "第2段的繁體中文翻譯", "..."],
  "vocab": [
    {{"word": "單字或片語", "pos": "詞性", "meaning_zh": "繁體中文解釋", "example_en": "文章中的原句", "example_zh": "該例句的繁體中文翻譯"}}
  ],
  "grammar_notes": [
    {{"point": "文法重點名稱", "example_en": "文章中的原句", "explanation_zh": "繁體中文解說"}}
  ]
}}

"paragraphs_zh" 陣列的長度必須跟輸入的段落數完全一樣，且順序要一一對應，不能合併或拆分段落。
"""


RANK_PROMPT_TEMPLATE = """以下是今天抓到的英文新聞標題清單，讀者是正在準備 TOEIC（多益）考試的台灣英語學習者。
請從中選出 {top_n} 篇「最熱門、最值得精讀」的文章——優先選對讀者有新聞價值、
話題性高（財經、職場、產業、生活、國際時事等）的文章，避免選純地方瑣事或過於冷僻的題材。

候選清單（格式：id. [來源] 標題）：
{listing}

請「只」回傳一個 JSON 物件，不要加任何說明文字、不要用 markdown code fence，格式如下：
{{"ids": [選中的 id, ...]}}
"""


class AnalyzeError(RuntimeError):
    pass


def _client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or "請貼上" in api_key:
        raise AnalyzeError("尚未設定 GEMINI_API_KEY，請先在 config/.env 填入 Gemini API key")
    # 一定要設 timeout：SDK 預設沒有逾時限制，網路卡住時單一呼叫會整個掛住，
    # 排程排到下一次也不會啟動（MultipleInstances IgnoreNew），實測發生過。
    return genai.Client(api_key=api_key, http_options={"timeout": 60000})


def analyze(title: str, paragraphs: list) -> dict:
    """回傳 {"title_zh", "body": [{"en","zh"}...], "vocab": [...], "grammar": [...]}"""
    numbered = "\n".join(f"{i + 1}. {p}" for i, p in enumerate(paragraphs))
    prompt = PROMPT_TEMPLATE.format(title=title, numbered_paragraphs=numbered)
    model = os.environ.get("GEMINI_MODEL") or _DEFAULT_MODEL

    client = _client()
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
    except errors.APIError as e:
        raise AnalyzeError(f"Gemini API 呼叫失敗（{e.code}）：{e.message}") from e

    data = _parse_json(response.text or "")

    paragraphs_zh = data.get("paragraphs_zh") or []
    if len(paragraphs_zh) != len(paragraphs) and paragraphs:
        # 段數對不上時的保底處理：把譯文全部塞進第一段，寧可排版跑掉也別遺失翻譯內容
        joined = "\n".join(paragraphs_zh)
        paragraphs_zh = [joined] + [""] * (len(paragraphs) - 1)

    body_pairs = [{"en": en, "zh": zh} for en, zh in zip(paragraphs, paragraphs_zh)]
    return {
        "title_zh": data.get("title_zh", ""),
        "body": body_pairs,
        "vocab": data.get("vocab", []),
        "grammar": data.get("grammar_notes", []),
    }


def rank_popular(articles: list, top_n: int) -> list:
    """用 Gemini 從候選標題中挑出最熱門/最值得精讀的 top_n 篇，回傳文章 id 清單。"""
    listing = "\n".join(f"{a['id']}. [{a['source_name']}] {a['title_en']}" for a in articles)
    prompt = RANK_PROMPT_TEMPLATE.format(top_n=top_n, listing=listing)
    model = os.environ.get("GEMINI_MODEL") or _DEFAULT_MODEL

    client = _client()
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
    except errors.APIError as e:
        raise AnalyzeError(f"Gemini API 呼叫失敗（{e.code}）：{e.message}") from e

    data = _parse_json(response.text or "")
    valid_ids = {a["id"] for a in articles}
    raw_ids = data.get("ids", [])
    ids = []
    for i in raw_ids:
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        if i in valid_ids:
            ids.append(i)
    return ids[:top_n]


def _parse_json(text: str) -> dict:
    text = text.strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        text = match.group(0)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise AnalyzeError(f"Gemini 回傳的內容不是有效 JSON：{e}") from e
