"""Relève les mods Dirt Town publiés sur Nexus -> en_ligne/nexus.json (noms, auteurs, liens : aucun fichier n'est copié).

    py -3.13 nexus.py
"""
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SORTIE = Path(__file__).parent / "en_ligne" / "nexus.json"
JEU, NUMERO = "dirttown", 11121
VIGNETTES = "https://staticdelivery.nexusmods.com/"
# Autres mod loaders : ils remplaceraient celui que l'appli pose (87, déjà fourni)
IGNORES = {87, 77, 575, 392}
VIEUX = re.compile(r"deprecated|outdated|obsolete|mod loader", re.I)
ACTUELS = {"MAIN", "OPTIONAL", "UPDATE", "MISCELLANEOUS"}


def demande(requete: str) -> dict:
    """Interroge l'interface publique de Nexus."""
    q = urllib.request.Request("https://api.nexusmods.com/v2/graphql", json.dumps({"query": requete}).encode(),
                               {"Content-Type": "application/json", "User-Agent": "ModInstaller/0.1"})
    with urllib.request.urlopen(q, timeout=40) as r:
        rep = json.load(r)
    if "errors" in rep:
        raise RuntimeError(rep["errors"][0]["message"])
    return rep["data"]


def liste() -> list[dict]:
    """Tous les mods publiés, les plus téléchargés d'abord."""
    mods: list[dict] = []
    while True:
        d = demande('{ mods(filter:{gameDomainName:{value:"%s",op:EQUALS}}, sort:{downloads:{direction:DESC}}, count:80, offset:%d)'
                    '{ totalCount nodes{ modId name author version thumbnailUrl summary adultContent status } } }' % (JEU, len(mods)))["mods"]
        mods += d["nodes"]
        if not d["nodes"] or len(mods) >= d["totalCount"]:
            return mods


def fichiers(ids: list[int]) -> dict[int, list[dict]]:
    """Fichiers proposés aujourd'hui pour chaque mod."""
    d = demande("{" + " ".join(f"m{i}: modFiles(modId:{i}, gameId:{NUMERO}){{ version date category sizeInBytes }}" for i in ids) + "}")
    return {i: [f for f in d[f"m{i}"] if f["category"] in ACTUELS] for i in ids}


def main() -> int:
    vus: dict[int, dict] = {m["modId"]: m for m in liste()}
    garde = [m for m in vus.values() if m["status"] == "published" and not m["adultContent"] and m["modId"] not in IGNORES and not VIEUX.search(m["name"])]
    ids = [m["modId"] for m in garde]
    with ThreadPoolExecutor(3) as pool:
        f = {k: v for d in pool.map(fichiers, [ids[i:i + 20] for i in range(0, len(ids), 20)]) for k, v in d.items()}
    sortie = []
    for m in garde:
        l = f[m["modId"]]
        if not l:
            continue        # plus rien à télécharger
        p = max((x for x in l if x["category"] == "MAIN"), key=lambda x: x["date"], default=max(l, key=lambda x: x["date"]))
        image = m["thumbnailUrl"] or ""
        sortie.append({"id": m["modId"], "nom": m["name"].strip(), "auteur": (m["author"] or "").strip(), "version": p["version"] or "", "taille": int(p["sizeInBytes"] or 0),
                       "dates": sorted({x["date"] for x in l}), "image": image if image.startswith(VIGNETTES) else "", "resume": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m["summary"] or "")).strip()[:300]})
    if len(sortie) < 100:
        raise RuntimeError(f"liste trop courte ({len(sortie)}), l'ancienne est gardée")
    tmp = SORTIE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"format": 1, "mods": sortie}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    tmp.replace(SORTIE)
    print(f"{len(sortie)} mods d'autres créateurs ({len(vus)} sur Nexus), {SORTIE.stat().st_size / 1000:.0f} Ko")
    return 0


if __name__ == "__main__":
    sys.exit(main())
