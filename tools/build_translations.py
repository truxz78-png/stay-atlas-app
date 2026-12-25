"""Traduce el texto de index.html a todos los idiomas del menu y lo guarda en i18n/<idioma>.json.
Asi la app no depende de Google en el telefono: lee su propia traduccion desde el mismo sitio.
Solo traduce los textos nuevos o cambiados. Si Google frena (429), guarda lo hecho y sigue la proxima vez.
Uso: python3 tools/build_translations.py            (todos los idiomas)
     python3 tools/build_translations.py es de      (solo algunos)
"""
import html.parser
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SKIP_TAGS = {"script", "style", "noscript"}
OUT = "i18n"


class TextNodes(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.in_body = False
        self.keys = []

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.in_body = True
            return
        if tag in VOID:
            return
        cls = dict(attrs).get("class") or ""
        skip = "notranslate" in cls.split() or tag in SKIP_TAGS
        self.stack.append((tag, skip))

    def handle_endtag(self, tag):
        if tag == "body":
            self.in_body = False
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not self.in_body or any(s for _, s in self.stack):
            return
        key = data.strip()
        if key and key not in self.keys:
            self.keys.append(key)


def page_keys(src):
    m = re.search(r"var SKIP_WORDS = \[(.*?)\];", src)
    skip = set(w.lower() for w in re.findall(r"'([^']*)'", m.group(1))) if m else set()
    p = TextNodes()
    p.feed(src)
    return [k for k in p.keys if k.lower() not in skip]


def lang_codes(src):
    m = re.search(r"var LANGS = \[(.*?)\];", src, re.S)
    return [c for c in re.findall(r"\['([^']+)','", m.group(1)) if c != "en"]


class Busy(Exception):
    pass


def gtx(text, lang):
    url = ("https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl="
           + urllib.parse.quote(lang) + "&dt=t&q=" + urllib.parse.quote(text))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise Busy()
        raise
    time.sleep(0.6)
    return "".join(seg[0] for seg in data[0] if seg and seg[0])


def fix_case(original, translated):
    f = original.strip()[:1]
    if f and f.upper() == f and f.lower() != f and translated:
        return translated[0].upper() + translated[1:]
    return translated


def flat(k):
    return re.sub(r"\s*\n\s*", " ", k)


def translate_missing(keys, lang, done):
    todo = [k for k in keys if k not in done]
    chunks, cur, size = [], [], 0
    for k in todo:
        if cur and (size + len(k) > 1500 or len(cur) >= 40):
            chunks.append(cur)
            cur, size = [], 0
        cur.append(k)
        size += len(k) + 1
    if cur:
        chunks.append(cur)
    for chunk in chunks:
        out = gtx("\n".join(flat(k) for k in chunk), lang).split("\n")
        if len(out) == len(chunk):
            for k, t in zip(chunk, out):
                if t.strip():
                    done[k] = fix_case(k, t.strip())
        else:
            for k in chunk:
                t = gtx(flat(k), lang).strip()
                if t:
                    done[k] = fix_case(k, t)
    return len(todo)


def main():
    src = open("index.html", encoding="utf-8").read()
    keys = page_keys(src)
    langs = sys.argv[1:] or lang_codes(src)
    os.makedirs(OUT, exist_ok=True)
    print("Textos en la pagina: " + str(len(keys)) + " | idiomas: " + str(len(langs)))
    changed = 0
    for lang in langs:
        path = os.path.join(OUT, lang + ".json")
        old = {}
        if os.path.exists(path):
            try:
                old = json.load(open(path, encoding="utf-8"))
            except Exception:
                old = {}
        done = {k: v for k, v in old.items() if k in keys}
        stopped = False
        try:
            n = translate_missing(keys, lang, done)
        except Busy:
            n, stopped = -1, True
        except Exception as e:
            print("ERROR (" + lang + "): " + str(e))
            n = -1
        ordered = {k: done[k] for k in keys if k in done}
        if ordered != old:
            json.dump(ordered, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=False)
            changed += 1
        print(lang + ": " + str(len(ordered)) + "/" + str(len(keys)) + (" (nuevos: " + str(n) + ")" if n > 0 else ""))
        if stopped:
            print("OCUPADO: Google frena por ahora (429). Lo hecho queda guardado; se sigue en la proxima corrida.")
            break
    print("Archivos cambiados: " + str(changed))


if __name__ == "__main__":
    main()
