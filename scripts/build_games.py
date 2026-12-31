"""掃描 games/ 資料夾與 games/links.txt，自動產生 games/games.json。

名稱取自網頁的 <title>，簡介取自 <meta name="description">，
封面取自同名圖片、資料夾裡的 cover 圖，或網頁的 og:image。
"""
import datetime
import json
import pathlib
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAMES = ROOT / "games"
OUT = GAMES / "games.json"
IMAGE_EXTS = (".webp", ".png", ".jpg", ".jpeg", ".gif", ".svg")
TAIPEI = datetime.timezone(datetime.timedelta(hours=8))


class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.meta = {}
        self._in_title = False
        self._svg = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "svg":
            self._svg += 1
        elif tag == "title" and not self._svg and not self.title:
            self._in_title = True
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"].strip())

    def handle_endtag(self, tag):
        if tag == "svg":
            self._svg = max(0, self._svg - 1)
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def decode(raw):
    for encoding in ("utf-8-sig", "big5"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def read_info(raw):
    parser = HeadParser()
    parser.feed(decode(raw))
    return {
        "name": " ".join(parser.title.split()),
        "desc": parser.meta.get("description") or parser.meta.get("og:description", ""),
        "image": parser.meta.get("og:image", ""),
    }


def quote(path):
    return urllib.parse.quote(path.relative_to(ROOT).as_posix())


def http_url(url):
    return url if urllib.parse.urlsplit(url).scheme in ("http", "https") else ""


def local_games():
    for path in sorted(GAMES.iterdir()):
        if path.is_dir():
            page, url = path / "index.html", quote(path) + "/"
            stems = [path / "cover", GAMES / path.name]
        elif path.suffix.lower() in (".html", ".htm"):
            page, url, stems = path, quote(path), [path.with_suffix("")]
        else:
            continue
        if not page.is_file():
            print(f"略過 {path.name}：裡面沒有 index.html", file=sys.stderr)
            continue
        info = read_info(page.read_bytes())
        cover = next(
            (quote(f) for s in stems for e in IMAGE_EXTS
             if (f := s.parent / (s.name + e)).is_file()),
            "",
        )
        if not cover and info["image"]:
            image = info["image"]
            if http_url(image):
                cover = image
            elif not urllib.parse.urlsplit(image).scheme:
                target = (page.parent / urllib.parse.unquote(image)).resolve()
                if target.is_file() and target.is_relative_to(ROOT):
                    cover = quote(target)
        yield {"url": url, "name": info["name"] or path.stem, "desc": info["desc"], "cover": cover}


def linked_games(old):
    links = GAMES / "links.txt"
    if not links.is_file():
        return
    for line in links.read_text("utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        url, custom, author, cover, desc, *_ = [p.strip() for p in line.split("|")] + [""] * 4
        if not http_url(url):
            print(f"略過不是網址的一行：{line}", file=sys.stderr)
            continue
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (appshelf)"})
            with urllib.request.urlopen(request, timeout=20) as res:
                info = read_info(res.read(2_000_000))
                image = info["image"] and http_url(urllib.parse.urljoin(res.url, info["image"]))
            entry = {"name": info["name"], "desc": info["desc"], "cover": image}
        except Exception as err:  # 網站暫時連不上時沿用上次的資料
            print(f"讀不到 {url}：{err}", file=sys.stderr)
            entry = {k: old.get(url, {}).get(k, "") for k in ("name", "desc", "cover")}
        entry["name"] = custom or entry["name"] or urllib.parse.urlsplit(url).hostname
        entry["cover"] = cover or entry["cover"]
        entry["desc"] = desc or entry["desc"]
        if author:  # 書櫃依作者分成「我做的」和「收藏的」
            entry["author"] = author
        yield {"url": url, **entry}


def main():
    old = {}
    if OUT.is_file():
        old = {g["url"]: g for g in json.loads(OUT.read_text("utf-8"))}
    today = datetime.datetime.now(TAIPEI).date().isoformat()
    games = {}
    for game in [*local_games(), *linked_games(old)]:
        game["added"] = old.get(game["url"], {}).get("added", today)
        games.setdefault(game["url"], game)
    result = sorted(games.values(), key=lambda g: g["name"])
    result.sort(key=lambda g: g["added"], reverse=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"共 {len(result)} 個遊戲")


if __name__ == "__main__":
    main()
