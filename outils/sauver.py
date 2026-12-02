#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Versionne un bot : copie datée + journal + commit git + étiquette (tag) git.

  python3 outils/sauver.py "beam profondeur 4"                          # bot.cpp (compétition)
  python3 outils/sauver.py "v1 valide" --source entrainement/hex/bot.cpp
  python3 outils/sauver.py "rang 3" --soumis --meilleure               # marques

Chaque version :
  - est copiée dans <dossier du bot>/versions/vNNN_HHMMSS.cpp
  - est inscrite dans <dossier du bot>/versions/JOURNAL.md
  - devient un commit git + l'étiquette <jeu>-vNNN   (ex. tron-v004, competition-v002)
  - avec --meilleure : copiée en versions/MEILLEURE.cpp + étiquette <jeu>-meilleure déplacée

Revenir à la meilleure version :   cp <dossier>/versions/MEILLEURE.cpp <dossier>/bot.cpp
Voir l'historique :                git log --oneline   /   git tag -l "tron-*"
Comparer deux versions :           git diff tron-v003 tron-v004 -- entrainement/tron/bot.cpp
"""
import argparse
import datetime
import glob
import os
import shutil
import subprocess

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOT = os.path.join(RACINE, "bot.cpp")


def nom_jeu(source):
    """« competition » pour bot.cpp à la racine, sinon le nom du dossier (ex. « tron »)."""
    dossier = os.path.dirname(os.path.abspath(source))
    return "competition" if os.path.abspath(dossier) == RACINE else os.path.basename(dossier)


def git(*args, verifier=True):
    r = subprocess.run(["git", "-C", RACINE, *args], capture_output=True, text=True)
    if verifier and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} : {r.stderr.strip()}")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("message")
    ap.add_argument("--source", default=BOT, help="fichier du bot (défaut : bot.cpp)")
    ap.add_argument("--soumis", action="store_true", help="version soumise sur CodinGame")
    ap.add_argument("--meilleure", action="store_true", help="marquer comme meilleure version")
    args = ap.parse_args()

    source = os.path.abspath(args.source)
    if not os.path.exists(source):
        raise SystemExit(f"Fichier introuvable : {args.source}")
    jeu = nom_jeu(source)
    versions = os.path.join(os.path.dirname(source), "versions")
    journal = os.path.join(versions, "JOURNAL.md")
    ext = os.path.splitext(source)[1] or ".cpp"

    os.makedirs(versions, exist_ok=True)
    numero = len(glob.glob(os.path.join(versions, f"v[0-9][0-9][0-9]_*{ext}"))) + 1
    nom = f"v{numero:03d}_{datetime.datetime.now():%H%M%S}{ext}"
    shutil.copy2(source, os.path.join(versions, nom))

    marques = []
    if args.soumis:
        marques.append("SOUMIS")
    if args.meilleure:
        shutil.copy2(source, os.path.join(versions, "MEILLEURE" + ext))
        marques.append("MEILLEURE")

    if not os.path.exists(journal):
        with open(journal, "w", encoding="utf-8") as f:
            f.write(f"# Journal des versions - {jeu}\n\n| Version | Heure | Marques | Note |\n|---|---|---|---|\n")
    with open(journal, "a", encoding="utf-8") as f:
        f.write(f"| {nom} | {datetime.datetime.now():%H:%M} | {' '.join(marques)} | {args.message} |\n")

    rel = os.path.relpath(versions, RACINE)
    print(f"Sauvé : {rel}/{nom}" + (f"  [{' '.join(marques)}]" if marques else ""))

    # --- git : commit + étiquettes ---
    if git("rev-parse", "--is-inside-work-tree", verifier=False).returncode != 0:
        print("  (pas de dépôt git : copie et journal seulement)")
        return
    etiquette = f"{jeu}-v{numero:03d}"
    git("add", "--", os.path.relpath(source, RACINE), rel)
    texte = f"{jeu} v{numero:03d} : {args.message}" + (f" [{' '.join(marques)}]" if marques else "")
    if git("diff", "--cached", "--quiet", verifier=False).returncode != 0:
        git("commit", "-q", "-m", texte)
    git("tag", "-f", etiquette)
    if args.meilleure:
        git("tag", "-f", f"{jeu}-meilleure")
    commit = git("rev-parse", "--short", "HEAD").stdout.strip()
    print(f"  git : commit {commit}, étiquette {etiquette}" + (f" + {jeu}-meilleure" if args.meilleure else ""))


if __name__ == "__main__":
    main()
