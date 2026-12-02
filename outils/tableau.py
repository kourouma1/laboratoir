#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Met à jour le tableau de bord (tableau/index.html).

  python3 outils/tableau.py                         # une mise à jour (cible de cible.json)
  python3 outils/tableau.py --puzzle tron-battle    # pour un puzzle d'entraînement
  python3 outils/tableau.py --suivre 60             # mise à jour toutes les 60 s (laisser tourner)

Puis ouvrir tableau/index.html dans le navigateur (double-clic). La page se recharge
toute seule si « Actualisation auto » est cochée.

Ce script lit l'API CodinGame avec VOTRE jeton (il reste sur votre machine : rien n'est
mis en ligne) et les historiques de donnees/ (progres, comparaisons, tests).
"""
import argparse
import datetime
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cg  # noqa: E402

RACINE = cg.RACINE
SORTIE = os.path.join(RACINE, "tableau", "donnees.js")


def lire_jsonl(nom):
    chemin = os.path.join(cg.DOSSIER_DONNEES, nom + ".jsonl")
    lignes = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                l = l.strip()
                if l:
                    try:
                        lignes.append(json.loads(l))
                    except ValueError:
                        pass
    return lignes


def lire_journal_versions():
    chemin = os.path.join(RACINE, "versions", "JOURNAL.md")
    versions = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                cases = [c.strip() for c in l.strip().strip("|").split("|")]
                if len(cases) == 4 and cases[0].startswith("v") and cases[0].endswith(".cpp"):
                    versions.append({"version": cases[0], "heure": cases[1], "marques": cases[2], "note": cases[3]})
    return versions


def code_ligue(nom):
    return re.sub(r"\s+", "", (nom or "")).lower()


def essayer(f, *args, **kw):
    try:
        return f(*args, **kw), None
    except cg.ErreurAPI as e:
        return None, str(e)
    except Exception as e:  # réseau, etc.
        return None, f"{type(e).__name__}: {e}"


def collecter():
    cible = cg.nom_cible()
    base = cg.chemin_cible()
    erreurs = {}
    donnees = {"genere_le": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
               "cible": cible}

    moi, err = essayer(cg.requete, "GET", "/me")
    donnees["pseudo"] = (moi or {}).get("nickname")
    if err:
        erreurs["me"] = err

    progres, err = essayer(cg.requete, "GET", base + "/progress")
    if progres:
        progres.pop("limits", None)
        cg.enregistrer_progres(progres)
    if err:
        erreurs["progres"] = err
    donnees["progres"] = progres

    ligue = code_ligue((progres or {}).get("league"))
    classements = {}
    if ligue:
        r, err = essayer(cg.requete, "GET", base + "/leaderboard", params={"league": ligue, "limit": 20})
        classements["ligue"] = (r or {}).get("rows", [])
        if err:
            erreurs["classement_ligue"] = err
    r, err = essayer(cg.requete, "GET", base + "/leaderboard", params={"around_me": "true", "limit": 15})
    classements["autour"] = (r or {}).get("rows", [])
    if err:
        erreurs["classement_autour"] = err
    pays = next((row.get("country") for row in classements["autour"] if row.get("me")), None)
    if pays:
        r, err = essayer(cg.requete, "GET", base + "/leaderboard", params={"country": pays, "limit": 20})
        classements["pays"] = (r or {}).get("rows", [])
        classements["code_pays"] = pays
        if err:
            erreurs["classement_pays"] = err
    donnees["classements"] = classements

    r, err = essayer(cg.requete, "GET", base + "/battles", params={"limit": 100})
    donnees["combats"] = (r or {}).get("battles", [])
    if err:
        erreurs["combats"] = err

    donnees["historique"] = [h for h in lire_jsonl("progres") if h.get("cible") == cible]
    donnees["comparaisons"] = lire_jsonl("comparaisons")
    donnees["tests"] = lire_jsonl("tests")[-30:]
    donnees["versions"] = lire_journal_versions()
    donnees["erreurs"] = erreurs

    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    tmp = SORTIE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("// Généré par outils/tableau.py - ne pas modifier à la main.\n")
        f.write("window.DONNEES = ")
        json.dump(donnees, f, ensure_ascii=False)
        f.write(";\n")
    os.replace(tmp, SORTIE)
    p = progres or {}
    print(f"  {datetime.datetime.now():%H:%M:%S} tableau à jour : {p.get('league')} "
          f"{p.get('league_rank')}/{p.get('league_total')}, score {p.get('score')}, "
          f"{p.get('percentage')} % des matchs" + (f"  (erreurs : {', '.join(erreurs)})" if erreurs else ""))


def main():
    ap = argparse.ArgumentParser(description="Met à jour tableau/donnees.js")
    ap.add_argument("--puzzle", help="puzzle d'entraînement (sinon : cible.json)")
    ap.add_argument("--suivre", type=int, metavar="SECONDES", help="mettre à jour en boucle")
    args = ap.parse_args()
    if args.puzzle:
        cg.CIBLE_FORCEE = {"type": "puzzles", "id": args.puzzle}
    print(f"  Cible : {cg.chemin_cible()}   page : {os.path.relpath(os.path.join(RACINE, 'tableau', 'index.html'))}")
    while True:
        collecter()
        if not args.suivre:
            break
        time.sleep(max(30, args.suivre))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Arrêté.")
