#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prépare un nouveau jeu d'entraînement à partir du squelette C++.

  python3 outils/nouveau_jeu.py ataxx

Crée entrainement/<jeu>/ avec :
  bot.cpp              copie du squelette (bot.cpp de la racine) à adapter
  enonce.md            énoncé de la ligue actuelle (API)
  enonce_entrees.txt   format exact des entrées (générateur de code de CodinGame)
  arbitre.py           règles pour l'arène locale (modèle à remplir)
  tests/               entrées de test (remplies par : cg.py --puzzle <jeu> test --code ... --extraire)
  versions/            versions numérotées + JOURNAL.md (+ commit et étiquette git <jeu>-v001)
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cg  # noqa: E402


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage : python3 outils/nouveau_jeu.py <pretty_id du puzzle>")
    jeu = sys.argv[1].strip().lower()
    dossier = os.path.join(cg.RACINE, "entrainement", jeu)
    if os.path.exists(os.path.join(dossier, "bot.cpp")):
        raise SystemExit(f"entrainement/{jeu}/bot.cpp existe déjà : rien n'est écrasé.")

    r = cg.requete("GET", f"/puzzles/{jeu}")
    print(f"  {r.get('title')} | ligue actuelle : {r.get('league')} | "
          f"{r.get('players_min')} à {r.get('players_max')} joueurs")
    langages = [l.get("id") for l in r.get("languages") or []]
    if langages and cg.LANGAGE not in langages:
        raise SystemExit(f"  {cg.LANGAGE} n'est pas proposé pour ce jeu : {langages}")

    os.makedirs(os.path.join(dossier, "tests"), exist_ok=True)
    shutil.copy2(os.path.join(cg.RACINE, "bot.cpp"), os.path.join(dossier, "bot.cpp"))
    shutil.copy2(os.path.join(cg.RACINE, "modeles", "arbitre_modele.py"), os.path.join(dossier, "arbitre.py"))
    with open(os.path.join(dossier, "enonce.md"), "w", encoding="utf-8") as f:
        f.write(r.get("statement") or "")
    try:
        s = cg.requete("GET", f"/puzzles/{jeu}/stub-generator")
        with open(os.path.join(dossier, "enonce_entrees.txt"), "w", encoding="utf-8") as f:
            f.write(s.get("stub_generator") or "")
    except cg.ErreurAPI as e:
        print(f"  (format des entrées indisponible : {e})")

    subprocess.run([sys.executable, os.path.join(cg.RACINE, "outils", "sauver.py"),
                    "squelette initial (avant adaptation)", "--source", os.path.join(dossier, "bot.cpp")],
                   check=True)
    # Les fichiers d'énoncé vont dans le même historique.
    subprocess.run(["git", "-C", cg.RACINE, "add", os.path.relpath(dossier, cg.RACINE)], check=False)
    subprocess.run(["git", "-C", cg.RACINE, "commit", "-q", "-m", f"{jeu} : énoncé et format des entrées"],
                   check=False, capture_output=True)
    rel = os.path.relpath(dossier, cg.RACINE)
    print(f"\n  Prêt : {rel}/")
    print(f"  1. Lire {rel}/enonce.md et {rel}/enonce_entrees.txt")
    print(f"  2. Adapter les sections 1, 4, 5, 6 de {rel}/bot.cpp")
    print(f"  3. python3 outils/tester.py --source {rel}/bot.cpp --limite <moitié de la limite>")
    print(f"  4. python3 outils/cg.py --puzzle {jeu} test --code {rel}/bot.cpp --extraire")
    print(f"  5. Remplir {rel}/arbitre.py puis : python3 outils/arene.py {rel}/bot.cpp {rel}/versions/MEILLEURE.cpp -n 40")
    print(f"  6. python3 outils/cg.py --puzzle {jeu} soumettre \"v1\" --code {rel}/bot.cpp")


if __name__ == "__main__":
    main()
