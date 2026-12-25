"""Make data/hindi.json, the Hindi station names on the signboards. Run again only to refresh it: python build_hindi.py"""
import json
import re

import requests

# Every station code with a Hindi name on Wikidata (public domain, CC0)
QUERY = 'SELECT ?code ?name WHERE { ?s wdt:P5696 ?code; rdfs:label ?name. FILTER(lang(?name) = "hi") }'


def clean(name):
    """Drop notes in brackets and the words for "railway station", which no signboard shows."""
    return " ".join(re.sub(r"\(.*?\)|रेलवे स्टेशन|स्टेशन", " ", name).split())


def main():
    reply = requests.get("https://query.wikidata.org/sparql", {"query": QUERY}, timeout=60,
                         headers={"Accept": "application/json", "User-Agent": "railway-map-build/1.0"})
    reply.raise_for_status()
    found = {row["code"]["value"].upper(): clean(row["name"]["value"]) for row in reply.json()["results"]["bindings"]}
    with open("data/stations.json", encoding="utf-8") as f:
        codes = [s["code"] for s in json.load(f)]
    names = {code: found[code] for code in codes if re.search("[\u0900-\u097f]", found.get(code, ""))}
    with open("data/hindi.json", "w", encoding="utf-8") as f:
        json.dump(names, f, ensure_ascii=False, separators=(",", ":"))
    print(f"hindi: {len(names)} of {len(codes)}")


if __name__ == "__main__":
    main()
