import sqlite3
from pathlib import Path

DB_FILE = Path("clavier_dor.db")

print("""
╔══════════════════════════════════════════════╗

║                                              ║

║   👑✨🏆  C L A V I E R   D ' O R  🏆✨👑    ║

║                                              ║

╚══════════════════════════════════════════════╝
""")

#connexion à la base de donnée
def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

#lecture du fichier schema.sql et l'éxecute
def ensure_schema(conn):
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())

#recuperer les categories
def get_categories(conn):
    cur = conn.execute("SELECT id, name FROM categories ORDER BY id")
    return cur.fetchall()

#ajout d'un joueur ou la recherche d'un joueur
def get_or_create_player(conn, name):
    row = conn.execute("SELECT id FROM players WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    cur = conn.execute("INSERT INTO players (name) VALUES (?)", (name,))
    conn.commit()
    return cur.lastrowid

#création d'une nouvelle partie
def create_session(conn, player_id):
    cur = conn.execute("INSERT INTO sessions (player_id) VALUES (?)", (player_id,))
    conn.commit()
    return cur.lastrowid

#la garde de la reponse et l'ajout d'un point s'elle est vraie
def save_answer(conn, session_id, question_id, answer, correct):
    conn.execute(
        """
        INSERT OR REPLACE INTO session_answers
            (session_id, question_id, selected_answer, is_correct, answered_at)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        (session_id, question_id, answer, int(correct)),
    )
    if correct:
        conn.execute(
            "UPDATE sessions SET score = score + 1, last_saved_at = CURRENT_TIMESTAMP WHERE id = ?",
            (session_id,),
        )
    else:
        conn.execute(
            "UPDATE sessions SET last_saved_at = CURRENT_TIMESTAMP WHERE id = ?",
            (session_id,),
        )
    conn.commit()

#recuperer les questions qui n'ont pas encore repondus
def unanswered_questions(conn, session_id, category_id):
    cur = conn.execute(
        """
        SELECT q.*
        FROM questions q
        WHERE q.category_id = ?
          AND q.id NOT IN (SELECT question_id FROM session_answers WHERE session_id = ?)
        ORDER BY q.is_boss, q.id
        """,
        (category_id, session_id),
    )
    return cur.fetchall()

#la fermeture d'une partie en enregistrement de la date et l'heure
def complete_session(conn, session_id):
    conn.execute(
        "UPDATE sessions SET status = 'completed', completed_at = CURRENT_TIMESTAMP WHERE id = ?",
        (session_id,),
    )
    conn.commit()

#calcule des réponses
def session_summary(conn, session_id):
    answered = conn.execute(
        "SELECT COUNT(*) FROM session_answers WHERE session_id = ?",
        (session_id,),
    ).fetchone()[0]
    correct = conn.execute(
        "SELECT COUNT(*) FROM session_answers WHERE session_id = ? AND is_correct = 1",
        (session_id,),
    ).fetchone()[0]
    return answered, correct

#poser la question et verifier la reponse et la garde
def ask_question(conn, session_id, question):
    print("\nQuestion :")
    print(question["prompt"])
    print(f"A) {question['choice_a']}")
    print(f"B) {question['choice_b']}")
    print(f"C) {question['choice_c']}")
    print(f"D) {question['choice_d']}")

    while True:
        answer = input("Votre réponse (A/B/C/D ou S pour sauvegarder et quitter) : ").strip().upper()
        if answer == "S":
            print("Partie sauvegardée. Retour au menu principal.")
            return True
        if answer in {"A", "B", "C", "D"}:
            break
        print("Merci de taper A, B, C, D ou S.")

    correct = answer == question["correct_answer"]
    save_answer(conn, session_id, question["id"], answer, correct)
    if correct:
        print("Bonne réponse ! +1 point")
    else:
        print(f"Mauvaise réponse. La bonne réponse était {question['correct_answer']}")
    return False


def play_category(conn, session_id, category):
    questions = unanswered_questions(conn, session_id, category["id"])
    if not questions:
        return

    print(f"\n--- Catégorie : {category['name']} ---")
    for q in questions:
        if q["is_boss"]:
            print("\nQuestion boss ! Répondez pour terminer la catégorie.")
        quit_menu = ask_question(conn, session_id, q)
        if quit_menu:
            return True
    return False

# Lance et termine une partie de jeu.
def play_session(conn, session_id):
    categories = get_categories(conn)
    for cat in categories:
        quit_menu = play_category(conn, session_id, cat)
        if quit_menu:
            return
    complete_session(conn, session_id)
    answered, correct = session_summary(conn, session_id)
    print("\nSession terminée !")
    print(f"Questions répondues : {answered}, Bonnes réponses : {correct}")

# Démarre une nouvelle partie
def start_new_game(conn):
    name = input("Entrez votre nom de joueur : ").strip()
    if not name:
        print("Le nom ne peut pas être vide.")
        return
    player_id = get_or_create_player(conn, name)
    session_id = create_session(conn, player_id)
    print(f"Nouvelle partie #{session_id} pour {name}.")
    play_session(conn, session_id)

# Affiche les parties en cours, permet d’en choisir une et reprend la partie sélectionnée.
def continue_game(conn):
    cur = conn.execute(
        """
        SELECT s.id, p.name AS player, s.score, s.started_at, s.last_saved_at
        FROM sessions s
        JOIN players p ON p.id = s.player_id
        WHERE s.status = 'in_progress'
        ORDER BY s.last_saved_at DESC
        """
    )
    sessions = cur.fetchall()
    if not sessions:
        print("Aucune partie à reprendre.")
        return

    print("Parties en cours :")
    for row in sessions:
        print(
            f"ID {row['id']} - Joueur {row['player']} - Score {row['score']} (dernière sauvegarde {row['last_saved_at']})"
        )
    choice = input("Entrez l ID de la partie à reprendre : ").strip()
    try:
        session_id = int(choice)
    except ValueError:
        print("ID invalide.")
        return

    ids = [row["id"] for row in sessions]
    if session_id not in ids:
        print("Partie introuvable.")
        return

    play_session(conn, session_id)

# Affiche l’historique de toutes les parties
def view_history(conn):
    cur = conn.execute(
        """
        SELECT s.id, p.name AS player, s.score, s.status, s.started_at, s.completed_at
        FROM sessions s
        JOIN players p ON p.id = s.player_id
        ORDER BY s.started_at DESC
        """
    )
    history = cur.fetchall()
    if not history:
        print("Aucun historique pour le moment.")
        return

    print("\nHistorique des parties :")
    for row in history:
        done = row["completed_at"] if row["completed_at"] else "-"
        started = row["started_at"]
        print(
            f"ID {row['id']} | Joueur {row['player']} | Statut {row['status']} | Score {row['score']} | Début {started} | Fin {done}"
        )

# Gère le menu principal du jeu et le choix de l'utilisateur
def main():
    conn = get_conn()
    ensure_schema(conn)

    while True:
        print("\nClavier d'Or - Menu principal")
        print("1) Nouvelle partie")
        print("2) Reprendre une partie")
        print("3) Voir l'historique")
        print("4) Quitter")
        choice = input("Choisissez une option : ").strip()

        if choice == "1":
            start_new_game(conn)
        elif choice == "2":
            continue_game(conn)
        elif choice == "3":
            view_history(conn)
        elif choice == "4":
            print("À bientôt !")
            break
        else:
            print("Merci de choisir 1, 2, 3 ou 4.")

    conn.close()


if __name__ == "__main__":
    main()
