import datetime
import json
import re
import sys
import time
import urllib.error
import urllib.request

# Revisa el traductor de Stay Atlas en cada cambio y cada dia.
# Lee los archivos del repositorio (no la pagina publicada), asi sirve justo despues de subir un cambio.
PAGES = ["index.html", "privacy.html", "terms.html"]
HEADERS = {"User-Agent": "Mozilla/5.0"}
MIN_LANGS = 100


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", "replace")


def check_translator(lang):
    url = ("https://translate.googleapis.com/translate_a/single"
           "?client=gtx&sl=en&tl=" + lang + "&dt=t&q=Find%20your%20stay")
    try:
        data = json.loads(fetch(url))
        text = "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
        if text:
            print("OK (" + lang + "): " + text)
            return "ok"
        print("FAIL (" + lang + "): respuesta vacia")
        return "fail"
    except urllib.error.HTTPError as e:
        if e.code == 429:
            print("OCUPADO (" + lang + "): Google frena al servidor de GitHub (429). No es un error de la pagina.")
            return "busy"
        print("FAIL (" + lang + "): HTTP " + str(e.code))
        return "fail"
    except Exception as e:
        print("FAIL (" + lang + "): " + str(e))
        return "fail"


def check_lang_list(html):
    problems = 0
    m = re.search(r"LANGS-START.*?var LANGS = \[(.*?)\];\s*/\* LANGS-END", html, re.S)
    if not m:
        print("FAIL: no se encontro la lista de idiomas (LANGS) en index.html")
        return 1, []
    rows = re.findall(r"\['([^']+)','([^']*)','([^']*)'\]", m.group(1))
    codes = [r[0] for r in rows]
    print("Idiomas en el menu: " + str(len(codes)))
    if len(codes) < MIN_LANGS:
        print("FAIL: hay menos de " + str(MIN_LANGS) + " idiomas")
        problems += 1
    if codes[:2] != ["en", "es"]:
        print("FAIL: el orden debe empezar con ingles y luego espanol (hay " + ", ".join(codes[:2]) + ")")
        problems += 1
    dup = sorted(set(c for c in codes if codes.count(c) > 1))
    if dup:
        print("FAIL: idiomas repetidos: " + ", ".join(dup))
        problems += 1
    empty = [r[0] for r in rows if not r[1].strip() or not r[2].strip()]
    if empty:
        print("FAIL: idiomas sin nombre: " + ", ".join(empty))
        problems += 1
    for need in ['id="lang-btn"', "buildPicker", "stayatlas_tr_", "phoneLang"]:
        if need not in html:
            print("FAIL: falta una parte del traductor en index.html: " + need)
            problems += 1
    if not problems:
        print("OK: lista de idiomas correcta (ingles, espanol y luego el resto, sin repetidos)")
    return problems, codes


def check_prebuilt(codes):
    # Traducciones guardadas en i18n/ (las hace el robot Build Translations). Solo avisa, no falla.
    import os
    try:
        sys.path.insert(0, "tools")
        import build_translations as bt
        keys = bt.page_keys(open("index.html", encoding="utf-8").read())
    except Exception as e:
        print("AVISO: no se pudo leer los textos de la pagina: " + str(e))
        return
    full, partial, missing = 0, [], []
    for c in codes:
        if c == "en":
            continue
        path = os.path.join("i18n", c + ".json")
        if not os.path.exists(path):
            missing.append(c)
            continue
        try:
            have = json.load(open(path, encoding="utf-8"))
        except Exception:
            missing.append(c)
            continue
        n = sum(1 for k in keys if k in have)
        if n == len(keys):
            full += 1
        else:
            partial.append(c + " " + str(n) + "/" + str(len(keys)))
    print("Traducciones guardadas completas: " + str(full) + " de " + str(len(codes) - 1) + " idiomas")
    if partial:
        print("AVISO: incompletas (el robot las termina en la proxima corrida): " + ", ".join(partial[:15]))
    if missing:
        print("AVISO: sin archivo todavia: " + str(len(missing)) + " idiomas")

def main():
    problems = 0
    html_index = ""
    for page in PAGES:
        try:
            html = open(page, encoding="utf-8").read()
            if page == "index.html":
                html_index = html
            if "translate_a/single" in html and 'content="notranslate"' in html:
                print("OK: " + page + " tiene el traductor")
            else:
                print("FAIL: a " + page + " le falta el traductor o la etiqueta notranslate")
                problems += 1
        except Exception as e:
            print("FAIL (no se pudo abrir " + page + "): " + str(e))
            problems += 1

    p, codes = check_lang_list(html_index)
    problems += p
    check_prebuilt(codes)

    # Prueba real con Google: espanol y 2 idiomas que cambian cada dia, asi en dos meses se prueban todos.
    sample = ["es"]
    others = [c for c in codes if c not in ("en", "es")]
    if others:
        day = datetime.date.today().toordinal()
        sample += [others[(day * 2) % len(others)], others[(day * 2 + 1) % len(others)]]
    results = []
    for lang in sample:
        results.append(check_translator(lang))
        time.sleep(3)
    if "fail" in results:
        print("FAIL: el traductor dio un error real")
        problems += 1
    elif "ok" in results:
        print("OK: el traductor responde")
    else:
        print("AVISO: Google estaba ocupado con GitHub y no se pudo probar hoy. Se vuelve a probar en la proxima revision.")

    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
