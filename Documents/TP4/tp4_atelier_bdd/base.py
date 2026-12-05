
"""La base de maintenance avec sqlite3 : schéma, insertions, requêtes et transactions."""
import sqlite3

from exceptions import MachineInconnue

FORMAT_DATE = "%Y-%m-%d %H:%M"

# --- Étape 1 : le schéma ---
SCHEMA = """
CREATE TABLE IF NOT EXISTS machines (
    id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    atelier TEXT NOT NULL,
    temp_max REAL NOT NULL,
    vib_max REAL NOT NULL,
    derniere_revision TEXT
);

CREATE TABLE IF NOT EXISTS releves (
    id INTEGER PRIMARY KEY,
    machine_id TEXT NOT NULL REFERENCES machines(id),
    horodatage TEXT NOT NULL,
    temperature REAL NOT NULL,
    vibration REAL NOT NULL CHECK (vibration >= 0)
);

CREATE TABLE IF NOT EXISTS interventions (
    id INTEGER PRIMARY KEY,
    machine_id TEXT NOT NULL REFERENCES machines(id),
    date TEXT NOT NULL,
    technicien TEXT NOT NULL,
    duree_min INTEGER NOT NULL CHECK (duree_min > 0)
);
"""


def connecter(chemin=":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(chemin)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def creer_schema(conn):
    conn.executescript(SCHEMA)


# --- Étape 2 : insertions ---
def ajouter_machine(conn, fiche):
    conn.execute(
        """INSERT INTO machines
        (id, nom, atelier, temp_max, vib_max)
        VALUES (?, ?, ?, ?, ?)""",
        (
            fiche["id"],
            fiche["nom"],
            fiche["atelier"],
            fiche["temp_max"],
            fiche["vib_max"]
        )
    )



def ajouter_releves(conn: sqlite3.Connection, releves: list) -> int:
    donnees = [
        (
            machine_id,
            horodatage.strftime(FORMAT_DATE),
            temperature,
            vibration
        )
        for machine_id, horodatage, temperature, vibration in releves
    ]

    conn.executemany(
        """INSERT INTO releves
        (machine_id, horodatage, temperature, vibration)
        VALUES (?, ?, ?, ?)""",
        donnees
    )

    return len(donnees)



def importer(conn, machines, releves):
    with conn:
        for fiche in machines.values():
            ajouter_machine(conn, fiche)

        nombre = ajouter_releves(conn, releves)

    return nombre


def chercher_machine(conn, identifiant):
    return conn.execute(
        "SELECT * FROM machines WHERE id = ?",
        (identifiant,)
    ).fetchone()


# --- Étape 3 : requêtes ---
def moyennes(conn):
    lignes = conn.execute("""
        SELECT machine_id,
               ROUND(AVG(temperature), 1),
               ROUND(AVG(vibration), 2)
        FROM releves
        GROUP BY machine_id
        ORDER BY machine_id
    """).fetchall()

    return {
        ligne[0]: (ligne[1], ligne[2])
        for ligne in lignes
    }


def alertes(conn):
    lignes = conn.execute("""
        SELECT r.machine_id, r.horodatage
        FROM releves AS r
        JOIN machines AS m ON m.id = r.machine_id
        WHERE r.temperature > m.temp_max
           OR r.vibration > m.vib_max
        ORDER BY r.horodatage, r.machine_id
    """).fetchall()

    return [(ligne[0], ligne[1]) for ligne in lignes]


def releves_de(conn, machine_id):
    lignes = conn.execute("""
        SELECT horodatage, temperature, vibration
        FROM releves
        WHERE machine_id = ?
        ORDER BY horodatage
    """, (machine_id,)).fetchall()

    return [tuple(ligne) for ligne in lignes]


def machines_silencieuses(conn):
    lignes = conn.execute("""
        SELECT m.id
        FROM machines AS m
        LEFT JOIN releves AS r ON m.id = r.machine_id
        WHERE r.id IS NULL
        ORDER BY m.id
    """).fetchall()

    return [ligne[0] for ligne in lignes]


# --- Étape 4 : transaction ---
def enregistrer_intervention(conn, machine_id, date, technicien, duree_min):
    with conn:
        curseur = conn.execute("""
            UPDATE machines
            SET derniere_revision = ?
            WHERE id = ?
        """, (date, machine_id))

        if curseur.rowcount == 0:
            raise MachineInconnue(machine_id)

        curseur = conn.execute("""
            INSERT INTO interventions
            (machine_id, date, technicien, duree_min)
            VALUES (?, ?, ?, ?)
        """, (machine_id, date, technicien, duree_min))

        return curseur.lastrowid


# --- Étape 7 : classement ---
def classement(conn):
    lignes = conn.execute("""
        SELECT m.id, COUNT(r.id) AS nombre
        FROM machines AS m
        LEFT JOIN releves AS r
            ON m.id = r.machine_id
            AND (
                r.temperature > m.temp_max
                OR r.vibration > m.vib_max
            )
        GROUP BY m.id
        ORDER BY nombre DESC, m.id
    """).fetchall()

    return [(ligne[0], ligne[1]) for ligne in lignes]
def chercher_machine_dangereuse(conn: sqlite3.Connection, machine_id: str):
    """
    Version volontairement vulnérable aux injections SQL.
    Utilisée uniquement pour démontrer le problème.
    """
    requete = f"SELECT * FROM machines WHERE id = '{machine_id}'"
    return conn.execute(requete).fetchall()