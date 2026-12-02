// =============================================================================
// ODC Champions 2026 - Bot Programming (C++17, un seul fichier)
// =============================================================================
// Les zones à adapter à l'énoncé sont marquées :   >>> A ADAPTER <<<
//
// Plan du fichier
//   1. Configuration          (temps limites, stratégie, debug)
//   2. Outils                 (debug, chrono, lecture des entrées)
//   3. Modèle du jeu          (Partie = données fixes, Etat = données du tour, Action)
//   4. Lecture des entrées    (init + chaque tour)              >>> A ADAPTER <<<
//   5. Règles du jeu          (actions légales + simulation)    >>> A ADAPTER <<<
//   6. Évaluation             (note d'un état)                  >>> A ADAPTER <<<
//   7. Stratégies             (secours, glouton, beam search)
//   8. Boucle principale      (répond TOUJOURS)
//
// Le protocole actuel est un EXEMPLE (des unités qui ramassent des ressources),
// pour que le fichier tourne tel quel avec tests/exemple_entree.txt.
//
// Règles de sécurité C++ (un plantage = un match perdu) :
//   - pas de pointeurs bruts, pas de new/delete : std::vector, std::array ;
//   - tester avec outils/tester.py, qui compile avec les détecteurs d'erreurs
//     (AddressSanitizer + UBSan + contrôle des index des vector) ;
//   - try/catch rattrape les exceptions, mais PAS une segmentation fault.
// =============================================================================
#pragma GCC optimize("O3,inline,omit-frame-pointer,unroll-loops")

#include <algorithm>
#include <array>
#include <chrono>
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;

// =============================================================================
// 1. CONFIGURATION
// =============================================================================
constexpr bool DEBUG = true;
constexpr bool ECHO_ENTREES = false;   // true : recopie chaque ligne lue sur stderr (rejouer un tour en local)

// Temps limites en millisecondes : les lire dans l'énoncé et garder une GROSSE MARGE (~50 %).
// Vu à l'entraînement (limite 100 ms) : timeouts avec 80 ms PUIS avec 65 ms (à-coup serveur de 50 ms).
constexpr double TEMPS_PREMIER_TOUR_MS = 500.0;   // ex. limite 1000 ms au 1er tour (la moitié)
constexpr double TEMPS_TOUR_MS = 25.0;            // ex. limite 50 ms par tour

enum class Strategie { GLOUTON, BEAM };
constexpr Strategie STRATEGIE = Strategie::BEAM;
constexpr int BEAM_LARGEUR = 200;
constexpr int BEAM_PROFONDEUR = 6;

// =============================================================================
// 2. OUTILS
// =============================================================================
#define DBG(x) do { if (DEBUG) { cerr << x << endl; } } while (0)

struct Chrono {
    chrono::steady_clock::time_point debut = chrono::steady_clock::now();
    double limite_ms = TEMPS_TOUR_MS;

    void demarrer(double limite) { debut = chrono::steady_clock::now(); limite_ms = limite; }
    double ecoule_ms() const {
        return chrono::duration<double, milli>(chrono::steady_clock::now() - debut).count();
    }
    bool fini() const { return ecoule_ms() >= limite_ms; }
};
Chrono CHRONO;

struct FinDePartie {};   // levée quand l'entrée est terminée

string lireLigne() {
    string ligne;
    if (!getline(cin, ligne)) throw FinDePartie{};
    if (!ligne.empty() && ligne.back() == '\r') ligne.pop_back();
    if (ECHO_ENTREES) cerr << "<<" << ligne << endl;
    return ligne;
}

// Lit une ligne et la découpe en valeurs :  int a, b; lireValeurs(a, b);
template <typename... T>
void lireValeurs(T&... valeurs) {
    istringstream flux(lireLigne());
    (flux >> ... >> valeurs);
}

constexpr array<int, 4> DX = {0, 1, 0, -1};
constexpr array<int, 4> DY = {-1, 0, 1, 0};

inline int manhattan(int ax, int ay, int bx, int by) { return abs(ax - bx) + abs(ay - by); }

// =============================================================================
// 3. MODÈLE DU JEU
// =============================================================================
struct Partie {                 // Données qui NE changent PAS pendant la partie
    int mon_id = 0;
    int largeur = 0, hauteur = 0;
    bool dansGrille(int x, int y) const { return x >= 0 && x < largeur && y >= 0 && y < hauteur; }
    // Pré-calculs du 1er tour (distances BFS, etc.) : à ajouter ici.
};
Partie PARTIE;

struct Entite {
    int id = 0, type = 0, proprio = 0, x = 0, y = 0, valeur = 0;
};

// Etat d'UN tour. Copié à chaque simulation : garder des types simples
// (vector/array d'entiers). Pour aller plus vite plus tard : std::array de taille fixe.
struct Etat {
    int tour = 0;
    vector<Entite> mes_unites, adv_unites, ressources;
    int mon_score = 0, adv_score = 0;
};

enum class TypeAction : uint8_t { WAIT, MOVE };
struct Action {
    TypeAction type = TypeAction::WAIT;
    int id = -1, x = 0, y = 0;
};

// =============================================================================
// 4. LECTURE DES ENTRÉES                                    >>> A ADAPTER <<<
// =============================================================================
Partie lireInit() {
    Partie p;
    lireValeurs(p.mon_id);
    lireValeurs(p.largeur, p.hauteur);
    return p;
}

// Le chrono démarre dès la 1re ligne reçue : c'est là que CodinGame commence à compter.
Etat lireTour(int numero) {
    string premiere = lireLigne();
    CHRONO.demarrer(numero == 0 ? TEMPS_PREMIER_TOUR_MS : TEMPS_TOUR_MS);

    Etat e;
    e.tour = numero;
    int n = stoi(premiere);
    for (int i = 0; i < n; ++i) {
        Entite ent;
        lireValeurs(ent.id, ent.type, ent.proprio, ent.x, ent.y, ent.valeur);
        if (ent.type == 0) {
            (ent.proprio == PARTIE.mon_id ? e.mes_unites : e.adv_unites).push_back(ent);
        } else {
            e.ressources.push_back(ent);
        }
    }
    return e;
}

string formater(const Action& a) {                         // >>> A ADAPTER <<<
    if (a.type == TypeAction::MOVE)
        return "MOVE " + to_string(a.id) + " " + to_string(a.x) + " " + to_string(a.y);
    return "WAIT";
}

// =============================================================================
// 5. RÈGLES DU JEU : actions légales + simulation           >>> A ADAPTER <<<
// =============================================================================
void actionsLegales(const Etat& e, vector<Action>& sortie) {
    sortie.clear();
    sortie.push_back(Action{});                              // WAIT toujours possible
    for (const Entite& u : e.mes_unites) {
        for (int d = 0; d < 4; ++d) {
            int nx = u.x + DX[d], ny = u.y + DY[d];
            if (PARTIE.dansGrille(nx, ny)) sortie.push_back(Action{TypeAction::MOVE, u.id, nx, ny});
        }
    }
}

// Applique notre action à une COPIE de l'état. Plus la simulation colle aux vraies
// règles, plus la recherche est forte.
Etat simuler(const Etat& e, const Action& a) {
    Etat s = e;
    s.tour++;
    if (a.type == TypeAction::MOVE) {
        for (Entite& u : s.mes_unites) {
            if (u.id != a.id) continue;
            u.x = a.x;
            u.y = a.y;
            for (size_t i = 0; i < s.ressources.size(); ++i) {
                if (s.ressources[i].x == a.x && s.ressources[i].y == a.y) {
                    s.mon_score += s.ressources[i].valeur;
                    s.ressources.erase(s.ressources.begin() + i);
                    break;
                }
            }
            break;
        }
    }
    return s;
}

// =============================================================================
// 6. ÉVALUATION                                             >>> A ADAPTER <<<
// =============================================================================
// Note un état de NOTRE point de vue : plus c'est haut, mieux c'est.
// Gros poids pour ce qui fait gagner, petits poids pour les heuristiques.
double evaluer(const Etat& e) {
    double note = (e.mon_score - e.adv_score) * 1000.0;
    if (!e.ressources.empty()) {
        for (const Entite& u : e.mes_unites) {
            int meilleure = INT_MAX;
            for (const Entite& r : e.ressources) meilleure = min(meilleure, manhattan(u.x, u.y, r.x, r.y));
            note -= meilleure;
        }
    }
    return note;
}

// =============================================================================
// 7. STRATÉGIES
// =============================================================================
Action actionSecours(const Etat&) { return Action{}; }       // TOUJOURS valide

Action strategieGlouton(const Etat& e) {
    Action meilleure = actionSecours(e);
    double meilleure_note = -1e300;
    vector<Action> actions;
    actionsLegales(e, actions);
    for (const Action& a : actions) {
        if (CHRONO.fini()) break;
        double note = evaluer(simuler(e, a));
        if (note > meilleure_note) { meilleure_note = note; meilleure = a; }
    }
    return meilleure;
}

struct Noeud {
    double note;
    Etat etat;
    Action premiere;
};

// Beam search : garde les BEAM_LARGEUR meilleurs états à chaque profondeur,
// s'arrête proprement quand le temps est écoulé.
Action strategieBeam(const Etat& e) {
    Action meilleure = strategieGlouton(e);                 // une réponse toujours prête
    double meilleure_note = -1e300;

    vector<Noeud> faisceau{Noeud{evaluer(e), e, Action{}}};
    vector<Noeud> candidats;
    vector<Action> actions;
    int profondeur_atteinte = 0;

    for (int prof = 0; prof < BEAM_PROFONDEUR && !CHRONO.fini(); ++prof) {
        candidats.clear();
        for (const Noeud& n : faisceau) {
            actionsLegales(n.etat, actions);
            for (const Action& a : actions) {
                if (CHRONO.fini()) break;
                Etat s = simuler(n.etat, a);
                double note = evaluer(s);
                candidats.push_back(Noeud{note, std::move(s), prof == 0 ? a : n.premiere});
            }
            if (CHRONO.fini()) break;
        }
        if (candidats.empty()) break;
        size_t garder = min(candidats.size(), static_cast<size_t>(BEAM_LARGEUR));
        partial_sort(candidats.begin(), candidats.begin() + garder, candidats.end(),
                     [](const Noeud& a, const Noeud& b) { return a.note > b.note; });
        candidats.resize(garder);
        faisceau.swap(candidats);
        profondeur_atteinte = prof + 1;
        if (faisceau.front().note > meilleure_note) {
            meilleure_note = faisceau.front().note;
            meilleure = faisceau.front().premiere;
        }
    }
    DBG("  beam: profondeur " << profondeur_atteinte);
    return meilleure;
}

// 1er tour uniquement : on a plus de temps. Remplir les pré-calculs de PARTIE.
void precalculer(const Etat&) {}

Action decider(const Etat& e) {
    if (e.tour == 0) precalculer(e);
    return STRATEGIE == Strategie::BEAM ? strategieBeam(e) : strategieGlouton(e);
}

// =============================================================================
// 8. BOUCLE PRINCIPALE
// =============================================================================
int main() {
    try {
        PARTIE = lireInit();
    } catch (const FinDePartie&) {
        return 0;
    }

    for (int tour = 0;; ++tour) {
        Etat etat;
        try {
            etat = lireTour(tour);
        } catch (const FinDePartie&) {
            break;                                           // fin de partie
        }

        Action action = actionSecours(etat);
        try {
            action = decider(etat);
        } catch (const exception& ex) {
            cerr << "EXCEPTION: " << ex.what() << endl;      // visible dans la console...
        } catch (...) {
            cerr << "EXCEPTION inconnue" << endl;            // ...mais on joue quand même
        }

        cout << formater(action) << endl;                    // endl = flush : obligatoire
        DBG("[T" << tour << "] " << CHRONO.ecoule_ms() << " ms -> " << formater(action));
    }
    return 0;
}
