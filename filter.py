# Фильтр подкаст-ленты.
# Скачивает исходную ленту, убирает эпизоды по правилам из rules.txt
# и сохраняет результат в public/feed.xml.
# Ничего здесь менять не нужно: все настройки — в rules.txt.

import html
import os
import re
import sys
import time
import urllib.request

SOURCE_URL = "https://feedmaster.umputun.com/rss/echo-msk"
RULES_FILE = "rules.txt"
OUT_DIR = "public"
OUT_FILE = os.path.join(OUT_DIR, "feed.xml")
CHANNEL_TITLE = "Мой подкаст"
CHANNEL_DESCRIPTION = "Мой подкаст"
CHANNEL_LINK = "https://ed66eho.github.io/podcast-feed/"


def norm(text):
    return text.casefold().replace("ё", "е").strip()


def read_rules():
    max_minutes = 0
    starts, contains = [], []
    with open(RULES_FILE, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            key, value = norm(key), value.strip()
            if not value:
                continue
            if key == norm("МАКС_МИНУТ"):
                try:
                    max_minutes = float(value.replace(",", "."))
                except ValueError:
                    print("Не понял число в строке:", line)
            elif key == norm("НАЧАЛО"):
                starts.append(norm(value))
            elif key == norm("СОДЕРЖИТ"):
                contains.append(norm(value))
            else:
                print("Непонятная строка в rules.txt (пропущена):", line)
    return max_minutes, starts, contains


def download(url):
    last_error = None
    for attempt in range(1, 5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "podcast-feed-filter"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read().decode("utf-8")
        except Exception as e:
            last_error = e
            print(f"Попытка {attempt}: не удалось скачать ленту: {e}")
            time.sleep(20 * attempt)
    raise SystemExit(f"Лента не скачалась: {last_error}")


def get_tag(item, tag):
    m = re.search(r"<" + tag + r"(?:\s[^>]*)?>(.*?)</" + tag + r">", item, re.S)
    if not m:
        return ""
    text = m.group(1).strip()
    if text.startswith("<![CDATA[") and text.endswith("]]>"):
        text = text[9:-3]
    return html.unescape(text).strip()


def duration_minutes(item):
    d = get_tag(item, "itunes:duration")
    if not d:
        return None
    try:
        parts = [float(p) for p in d.split(":")]
    except ValueError:
        return None
    seconds = 0.0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds / 60


def main():
    max_minutes, starts, contains = read_rules()
    print(f"Правила: до {max_minutes:g} мин, «начинается с»: {len(starts)}, «содержит»: {len(contains)}")

    xml = download(SOURCE_URL)
    items = list(re.finditer(r"<item\b.*?</item>\s*", xml, re.S))
    if not items:
        raise SystemExit("В ленте не найдено ни одного эпизода — оставляю прежнюю версию.")

    kept_parts = []
    removed = 0
    pos = 0
    for m in items:
        kept_parts.append(xml[pos:m.start()])
        pos = m.end()
        item = m.group(0)
        title = norm(get_tag(item, "title"))
        minutes = duration_minutes(item)
        reason = None
        if max_minutes and minutes is not None and minutes > max_minutes:
            reason = f"длиннее {max_minutes:g} мин ({minutes:.0f} мин)"
        elif any(title.startswith(s) for s in starts):
            reason = "начало названия"
        elif any(c in title for c in contains):
            reason = "текст в названии"
        if reason:
            removed += 1
            print(f"Убран [{reason}]: {get_tag(item, 'title')}")
        else:
            kept_parts.append(item)
    kept_parts.append(xml[pos:])
    result = "".join(kept_parts)

    # Своё название и описание канала, без логотипа исходной ленты
    first_item = result.find("<item")
    head = result[:first_item] if first_item != -1 else result
    new_head = re.sub(r"<title>.*?</title>", "<title>" + html.escape(CHANNEL_TITLE) + "</title>",
                      head, count=1, flags=re.S)
    new_head = re.sub(r"<description>.*?</description>",
                      "<description>" + html.escape(CHANNEL_DESCRIPTION) + "</description>",
                      new_head, count=1, flags=re.S)
    new_head = re.sub(r"<link>.*?</link>", "<link>" + CHANNEL_LINK + "</link>",
                      new_head, count=1, flags=re.S)
    new_head = re.sub(r"<atom:link\b[^>]*?(/>|>.*?</atom:link>)\s*", "", new_head, flags=re.S)
    new_head = re.sub(r"<image>.*?</image>\s*", "", new_head, flags=re.S)
    new_head = re.sub(r"<(itunes:image|media:thumbnail)\b[^>]*?(/>|>.*?</\1>)\s*", "", new_head, flags=re.S)
    result = new_head + result[len(head):]

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write(result)
    with open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write('<meta charset="utf-8"><p>Лента: <a href="feed.xml">feed.xml</a></p>')
    print(f"Готово: всего {len(items)}, убрано {removed}, осталось {len(items) - removed}")


if __name__ == "__main__":
    main()
