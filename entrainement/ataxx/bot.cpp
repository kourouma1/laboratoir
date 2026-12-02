// =============================================================================
// ENTRAÎNEMENT - Ataxx (https://www.codingame.com/multiplayer/bot-programming/ataxx)
// Le squelette bot.cpp adapté : mêmes 8 sections. Changements signalés par [ADAPTÉ].
// =============================================================================
#pragma GCC optimize("O3,inline,omit-frame-pointer,unroll-loops")

#include <algorithm>
#include <array>
#include <chrono>
#include <climits>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;

// =============================================================================
// 1. CONFIGURATION                                                     [ADAPTÉ]
// =============================================================================
constexpr bool DEBUG = true;
constexpr bool ECHO_ENTREES = false;

// Énoncé : 1000 ms au 1er tour, 100 ms ensuite -> on en prend la moitié.
constexpr double TEMPS_PREMIER_TOUR_MS = 500.0;
constexpr double TEMPS_TOUR_MS = 50.0;
constexpr int PROFONDEUR_MAX = 30;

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

struct FinDePartie {};

string lireLigne() {
    string ligne;
    if (!getline(cin, ligne)) throw FinDePartie{};
    if (!ligne.empty() && ligne.back() == '\r') ligne.pop_back();
    if (ECHO_ENTREES) cerr << "<<" << ligne << endl;
    return ligne;
}

template <typename... T>
void lireValeurs(T&... valeurs) {
    istringstream flux(lireLigne());
    (flux >> ... >> valeurs);
}

// =============================================================================
// 3. MODÈLE DU JEU                                                     [ADAPTÉ]
// =============================================================================
constexpr int N = 7, NB_CASES = N * N;
constexpr char VIDE = '.', MUR = '#';

inline bool dansPlateau(int x, int y) { return x >= 0 && x < N && y >= 0 && y < N; }
inline int idx(int x, int y) { return y * N + x; }      // y = 0 : rangée du bas (« 1 »)

struct Partie {
    int moi = 0;
};
Partie PARTIE;

struct Etat {
    array<char, NB_CASES> plateau{};    // '.', '#', '0', '1'
    int joueur = 0;                     // joueur qui doit jouer
};

struct Action {
    int8_t depuis = -1;                 // -1 = clonage (spawn), sinon case de départ du saut
    int8_t vers = -1;                   // case d'arrivée ; -1 = aucune action (« random »)
};

// Voisins à distance 1 (clonage + conversion) et à distance 2 (saut), pré-calculés.
array<vector<int8_t>, NB_CASES> VOISINS1, VOISINS2;

void precalculerVoisins() {
    for (int y = 0; y < N; ++y)
        for (int x = 0; x < N; ++x)
            for (int dy = -2; dy <= 2; ++dy)
                for (int dx = -2; dx <= 2; ++dx) {
                    int nx = x + dx, ny = y + dy, d = max(abs(dx), abs(dy));
                    if (d == 0 || !dansPlateau(nx, ny)) continue;
                    (d == 1 ? VOISINS1 : VOISINS2)[idx(x, y)].push_back(static_cast<int8_t>(idx(nx, ny)));
                }
}

// =============================================================================
// 4. LECTURE DES ENTRÉES                                               [ADAPTÉ]
// =============================================================================
vector<string> ACTIONS_ARBITRE;         // coups légaux donnés par l'arbitre (on joue TOUJOURS l'un d'eux)

Partie lireInit() {
    Partie p;
    lireValeurs(p.moi);
    return p;
}

Etat lireTour(int numero) {
    string premiere = lireLigne();
    CHRONO.demarrer(numero == 0 ? TEMPS_PREMIER_TOUR_MS : TEMPS_TOUR_MS);

    Etat e;
    e.joueur = PARTIE.moi;
    // ATTENTION : malgré l'énoncé, la 1re ligne reçue est la rangée du HAUT (« 7 »).
    // Vérifié sur une vraie partie : le pion de la dernière ligne, colonne g, est joué « g1 ».
    for (int i = 0; i < N; ++i) {
        string ligne = (i == 0) ? premiere : lireLigne();
        if (static_cast<int>(ligne.size()) < N) throw runtime_error("ligne de plateau trop courte : " + ligne);
        for (int x = 0; x < N; ++x) e.plateau[idx(x, N - 1 - i)] = ligne[x];
    }
    string dernier = lireLigne();
    (void)dernier;
    int nb = 0;
    lireValeurs(nb);
    ACTIONS_ARBITRE.clear();
    for (int i = 0; i < nb; ++i) {
        string a;
        lireValeurs(a);
        ACTIONS_ARBITRE.push_back(a);
    }
    return e;
}

string caseTexte(int c) {
    return string(1, static_cast<char>('a' + c % N)) + static_cast<char>('1' + c / N);
}

string formater(const Action& a) {
    if (a.vers < 0) return "random";
    return (a.depuis >= 0 ? caseTexte(a.depuis) : "") + caseTexte(a.vers);
}

// =============================================================================
// 5. RÈGLES DU JEU : actions légales + simulation                      [ADAPTÉ]
// =============================================================================
inline char pion(int j) { return static_cast<char>('0' + j); }

// Clonages (une seule fois par case d'arrivée) puis sauts.
void actionsLegales(const Etat& e, int j, vector<Action>& sortie) {
    sortie.clear();
    const char moi = pion(j);
    array<bool, NB_CASES> deja{};
    for (int c = 0; c < NB_CASES; ++c) {
        if (e.plateau[c] != moi) continue;
        for (int8_t v : VOISINS1[c])
            if (e.plateau[v] == VIDE && !deja[v]) { deja[v] = true; sortie.push_back(Action{-1, v}); }
    }
    for (int c = 0; c < NB_CASES; ++c) {
        if (e.plateau[c] != moi) continue;
        for (int8_t v : VOISINS2[c])
            if (e.plateau[v] == VIDE) sortie.push_back(Action{static_cast<int8_t>(c), v});
    }
}

// Joue l'action de e.joueur (sur place) et passe la main.
void jouer(Etat& e, const Action& a) {
    const char moi = pion(e.joueur), lui = pion(1 - e.joueur);
    if (a.vers >= 0) {
        if (a.depuis >= 0) e.plateau[a.depuis] = VIDE;      // saut : la case de départ se vide
        e.plateau[a.vers] = moi;
        for (int8_t v : VOISINS1[a.vers])
            if (e.plateau[v] == lui) e.plateau[v] = moi;     // conversion des voisins
    }
    e.joueur = 1 - e.joueur;
}

int compter(const Etat& e, int j) {
    return static_cast<int>(count(e.plateau.begin(), e.plateau.end(), pion(j)));
}

// =============================================================================
// 6. ÉVALUATION                                                        [ADAPTÉ]
// =============================================================================
constexpr int GAGNE = 1000000;

// Du point de vue du joueur `j` : différence de pions (c'est ce qui décide la partie).
int evaluer(const Etat& e, int j) {
    int a = compter(e, j), b = compter(e, 1 - j);
    if (b == 0) return GAGNE;
    if (a == 0) return -GAGNE;
    return (a - b) * 100;
}

// =============================================================================
// 7. STRATÉGIE : negamax alpha-beta + approfondissement itératif       [ADAPTÉ]
// =============================================================================
struct Temps {};
long long NOEUDS = 0;

// Nombre de pions adverses convertis par l'action : sert à trier les coups (meilleurs d'abord).
int gain(const Etat& e, const Action& a) {
    const char lui = pion(1 - e.joueur);
    int n = 0;
    for (int8_t v : VOISINS1[a.vers]) n += (e.plateau[v] == lui);
    return n * 2 + (a.depuis < 0 ? 1 : 0);                  // à gain égal, un clonage vaut mieux
}

void trier(const Etat& e, vector<Action>& actions) {
    stable_sort(actions.begin(), actions.end(),
                [&](const Action& x, const Action& y) { return gain(e, x) > gain(e, y); });
}

int negamax(const Etat& e, int prof, int alpha, int beta, bool passe_avant) {
    if ((++NOEUDS & 63) == 0 && CHRONO.fini()) throw Temps{};
    const int j = e.joueur;
    if (compter(e, 1 - j) == 0) return GAGNE + prof;
    if (compter(e, j) == 0) return -GAGNE - prof;
    if (prof == 0) return evaluer(e, j);

    vector<Action> actions;
    actionsLegales(e, j, actions);
    if (actions.empty()) {
        if (passe_avant) {                                 // personne ne peut jouer : fin de partie
            int d = compter(e, j) - compter(e, 1 - j);
            return d > 0 ? GAGNE + prof : d < 0 ? -GAGNE - prof : 0;
        }
        Etat s = e;
        s.joueur = 1 - j;                                  // on passe
        return -negamax(s, prof - 1, -beta, -alpha, true);
    }
    trier(e, actions);
    int meilleur = -GAGNE * 2;
    for (const Action& a : actions) {
        Etat s = e;
        jouer(s, a);
        int v = -negamax(s, prof - 1, -beta, -alpha, false);
        meilleur = max(meilleur, v);
        alpha = max(alpha, v);
        if (alpha >= beta) break;
    }
    return meilleur;
}

// Traduit un coup texte de l'arbitre (« b7 » ou « a7c7 ») en Action interne.
bool lireAction(const string& t, Action& a) {
    auto cas = [](const string& s, size_t i) {
        int x = s[i] - 'a', y = s[i + 1] - '1';
        return dansPlateau(x, y) ? idx(x, y) : -1;
    };
    if (t.size() == 2) { int v = cas(t, 0); if (v < 0) return false; a = Action{-1, static_cast<int8_t>(v)}; return true; }
    if (t.size() == 4) {
        int d = cas(t, 0), v = cas(t, 2);
        if (d < 0 || v < 0) return false;
        a = Action{static_cast<int8_t>(d), static_cast<int8_t>(v)};
        return true;
    }
    return false;
}

Action actionSecours(const Etat&) {
    Action a;                                              // « random » : toujours accepté
    if (!ACTIONS_ARBITRE.empty()) lireAction(ACTIONS_ARBITRE[0], a);
    return a;
}

Action decider(const Etat& etat) {
    // Coups candidats = ceux de l'arbitre (jamais de coup illégal).
    vector<Action> racine;
    for (const string& t : ACTIONS_ARBITRE) { Action a; if (lireAction(t, a)) racine.push_back(a); }

    // Contrôle de la simulation : nos coups légaux doivent être EXACTEMENT ceux de l'arbitre
    // (comparer les textes, pas seulement le nombre : un plateau retourné a le même nombre de coups).
    vector<Action> nous;
    actionsLegales(etat, etat.joueur, nous);
    vector<string> a_nous, a_arbitre(ACTIONS_ARBITRE);
    for (const Action& x : nous) a_nous.push_back(formater(x));
    sort(a_nous.begin(), a_nous.end());
    sort(a_arbitre.begin(), a_arbitre.end());
    if (a_nous != a_arbitre)
        DBG("  ECART coups légaux : nous " << a_nous.size() << " / arbitre " << a_arbitre.size()
            << (a_nous.empty() ? "" : " (ex. nous : " + a_nous[0] + ")")
            << (a_arbitre.empty() ? "" : " (ex. arbitre : " + a_arbitre[0] + ")"));

    if (racine.empty()) return Action{};
    trier(etat, racine);
    Action meilleure = racine[0];
    NOEUDS = 0;
    int prof_finie = 0, note_finie = 0;
    try {
        for (int prof = 1; prof <= PROFONDEUR_MAX; ++prof) {
            int alpha = -GAGNE * 3, note_prof = -GAGNE * 3;
            Action meilleure_prof = racine[0];
            for (const Action& a : racine) {
                Etat s = etat;
                jouer(s, a);
                int v = -negamax(s, prof - 1, -GAGNE * 3, -alpha, false);
                if (v > note_prof) { note_prof = v; meilleure_prof = a; }
                alpha = max(alpha, v);
            }
            meilleure = meilleure_prof;
            prof_finie = prof;
            note_finie = note_prof;
            // Le meilleur coup de cette profondeur est essayé en premier à la suivante.
            auto it = find_if(racine.begin(), racine.end(),
                              [&](const Action& a) { return a.depuis == meilleure.depuis && a.vers == meilleure.vers; });
            if (it != racine.end()) rotate(racine.begin(), it, it + 1);
            if (abs(note_prof) >= GAGNE) break;
        }
    } catch (const Temps&) {
    }
    DBG("  negamax: profondeur " << prof_finie << " note " << note_finie << " noeuds " << NOEUDS);
    return meilleure;
}

// =============================================================================
// 8. BOUCLE PRINCIPALE
// =============================================================================
int main() {
    precalculerVoisins();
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
            break;
        }

        Action action = actionSecours(etat);
        try {
            action = decider(etat);
        } catch (const exception& ex) {
            cerr << "EXCEPTION: " << ex.what() << endl;
        } catch (...) {
            cerr << "EXCEPTION inconnue" << endl;
        }

        cout << formater(action) << endl;
        DBG("[T" << tour << "] " << CHRONO.ecoule_ms() << " ms -> " << formater(action));
    }
    return 0;
}
