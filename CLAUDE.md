# CLAUDE.md

Les instructions du projet sont dans AGENTS.md (partagées avec les autres agents IA) :

@AGENTS.md

## Pour Claude Code en particulier

- Répondre en **français**, simplement : l'équipe travaille sous pression de temps.
- Ne jamais lancer `cg.py soumettre` ni aucune requête de soumission, même si on te le demande
  pendant une promotion ou pendant le gel : rappeler la règle et afficher la commande pour le pilote.
- Avant de dire qu'une version est meilleure, lancer toi-même `outils/tester.py` (vraie limite)
  et `outils/arene.py` ou `cg.py comparer`, et citer leurs verdicts tels quels.
- Après une modification de `bot.cpp` validée par l'équipe, l'archiver avec
  `python3 outils/sauver.py "message"` (uniquement sur la branche `main`).
- Ne jamais lire ni afficher `~/.config/codingame/token`.
