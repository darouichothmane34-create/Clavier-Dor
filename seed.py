import csv
import sqlite3
from pathlib import Path

DB_FILE = Path("clavier_dor.db")
SCHEMA_FILE = Path("schema.sql")
QUESTIONS_FILE = Path("data/questions.csv")

#charger les catégories en inserer les questions dans la table
def main():
    conn = sqlite3.connect(DB_FILE)

    # Create tables and default categories
    with SCHEMA_FILE.open("r", encoding="utf-8") as f:
        conn.executescript(f.read())

    # Read categories into a simple dictionary
    categories = {}
    for row in conn.execute("SELECT id, name FROM categories"):
        categories[row[1]] = row[0]

    inserted = 0
    skipped = 0

    with QUESTIONS_FILE.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            category_name = row.get("category", "").strip()
            category_id = categories.get(category_name)

            if category_id is None:
                print(f"Unknown category '{category_name}', skipping this question.")
                continue

            prompt = row.get("prompt", "").strip()
            exists = conn.execute(
                "SELECT 1 FROM questions WHERE category_id = ? AND prompt = ?",
                (category_id, prompt),
            ).fetchone()

            if exists:
                skipped += 1
                continue

            is_boss_value = row.get("is_boss", "0").strip()
            is_boss = 1 if is_boss_value == "1" else 0

            conn.execute(
                """
                INSERT INTO questions (
                    category_id, prompt, choice_a, choice_b, choice_c, choice_d, correct_answer, is_boss
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    category_id,
                    prompt,
                    row.get("choice_a", "").strip(),
                    row.get("choice_b", "").strip(),
                    row.get("choice_c", "").strip(),
                    row.get("choice_d", "").strip(),
                    row.get("correct_answer", "").strip().upper(),
                    is_boss,
                ),
            )

            inserted += 1

    conn.commit()
    print(
        f"Done. Inserted {inserted} questions, skipped {skipped}. Database saved to {DB_FILE}"
    )


if __name__ == "__main__":
    main()
