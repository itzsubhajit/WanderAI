
import os
import re
import json
import hmac
import hashlib
import sqlite3

from pathlib import Path
from contextlib import contextmanager


DATABASE_PATH = (
    Path(__file__).resolve().parent.parent / "wanderai.db"
)

PASSWORD_ITERATIONS = 600_000


@contextmanager
def get_connection():

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=15
    )

    connection.row_factory = sqlite3.Row

    connection.execute(
        "PRAGMA foreign_keys = ON"
    )

    try:

        yield connection

        connection.commit()

    except Exception:

        connection.rollback()

        raise

    finally:

        connection.close()


def initialize_database():

    with get_connection() as connection:

        connection.execute(
            "PRAGMA journal_mode = WAL"
        )

        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                username TEXT NOT NULL COLLATE NOCASE UNIQUE,

                password_salt TEXT NOT NULL,

                password_hash TEXT NOT NULL,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP

            );


            CREATE TABLE IF NOT EXISTS trips (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                user_id INTEGER NOT NULL,

                title TEXT NOT NULL,

                destination TEXT NOT NULL,

                start_date TEXT NOT NULL,

                end_date TEXT NOT NULL,

                trip_request_json TEXT NOT NULL,

                itinerary_json TEXT NOT NULL,

                place_data_json TEXT,

                route_data_json TEXT,

                weather_data_json TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE

            );


            CREATE TABLE IF NOT EXISTS chat_messages (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                user_id INTEGER NOT NULL,

                trip_id INTEGER NOT NULL,

                role TEXT NOT NULL CHECK (
                    role IN ('user', 'assistant')
                ),

                content TEXT NOT NULL,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                FOREIGN KEY (trip_id)
                    REFERENCES trips(id)
                    ON DELETE CASCADE

            );


            CREATE INDEX IF NOT EXISTS idx_trips_user
            ON trips(user_id);


            CREATE INDEX IF NOT EXISTS idx_chat_trip
            ON chat_messages(trip_id, id);

            """
        )


def hash_password(password, salt=None):

    if salt is None:

        salt = os.urandom(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS
    )

    return (
        salt.hex(),
        password_hash.hex()
    )


def validate_registration(username, password):

    username = username.strip()

    if not re.fullmatch(
        r"[A-Za-z0-9_.-]{3,30}",
        username
    ):

        raise ValueError(
            "Username must contain 3–30 characters. "
            "Use letters, numbers, dots, underscores or hyphens."
        )

    if len(password) < 10:

        raise ValueError(
            "Password must contain at least 10 characters."
        )

    if len(password.encode("utf-8")) > 1024:

        raise ValueError(
            "Password is too long."
        )

    return username


def register_user(username, password):

    username = validate_registration(
        username,
        password
    )

    salt, password_hash = hash_password(
        password
    )

    try:

        with get_connection() as connection:

            cursor = connection.execute(
                """
                INSERT INTO users (
                    username,
                    password_salt,
                    password_hash
                )
                VALUES (?, ?, ?)
                """,
                (
                    username,
                    salt,
                    password_hash
                )
            )

            user_id = cursor.lastrowid

    except sqlite3.IntegrityError:

        raise ValueError(
            "This username is already registered. "
            "Please choose another username."
        )

    return {
        "id": user_id,
        "username": username
    }


def authenticate_user(username, password):

    username = username.strip()

    with get_connection() as connection:

        user = connection.execute(
            """
            SELECT
                id,
                username,
                password_salt,
                password_hash

            FROM users

            WHERE username = ?
            """,
            (username,)
        ).fetchone()

    if user is None:

        hash_password(
            password,
            salt=b"wanderai-dummy-salt"
        )

        return None

    salt = bytes.fromhex(
        user["password_salt"]
    )

    _, attempted_hash = hash_password(
        password,
        salt=salt
    )

    if not hmac.compare_digest(
        attempted_hash,
        user["password_hash"]
    ):

        return None

    return {
        "id": user["id"],
        "username": user["username"]
    }


def serialize_data(data):

    return json.dumps(
        data,
        ensure_ascii=False,
        default=str
    )


def save_trip(
    user_id,
    trip_id,
    trip_request,
    itinerary,
    place_data=None,
    route_data=None,
    weather_data=None
):

    destination = trip_request["destination"]

    start_date = str(
        trip_request["start_date"]
    )

    end_date = str(
        trip_request["end_date"]
    )

    title = (
        f"{destination} | "
        f"{start_date} to {end_date}"
    )

    trip_json = serialize_data(
        trip_request
    )

    itinerary_json = serialize_data(
        itinerary
    )

    place_json = serialize_data(
        place_data or {}
    )

    route_json = serialize_data(
        route_data or {}
    )

    weather_json = serialize_data(
        weather_data or {}
    )

    with get_connection() as connection:

        if trip_id is None:

            cursor = connection.execute(
                """
                INSERT INTO trips (

                    user_id,
                    title,
                    destination,
                    start_date,
                    end_date,
                    trip_request_json,
                    itinerary_json,
                    place_data_json,
                    route_data_json,
                    weather_data_json

                )

                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    title,
                    destination,
                    start_date,
                    end_date,
                    trip_json,
                    itinerary_json,
                    place_json,
                    route_json,
                    weather_json
                )
            )

            return cursor.lastrowid

        cursor = connection.execute(
            """
            UPDATE trips

            SET
                title = ?,
                destination = ?,
                start_date = ?,
                end_date = ?,
                trip_request_json = ?,
                itinerary_json = ?,
                place_data_json = ?,
                route_data_json = ?,
                weather_data_json = ?,
                updated_at = CURRENT_TIMESTAMP

            WHERE
                id = ?
                AND user_id = ?
            """,
            (
                title,
                destination,
                start_date,
                end_date,
                trip_json,
                itinerary_json,
                place_json,
                route_json,
                weather_json,
                trip_id,
                user_id
            )
        )

        if cursor.rowcount == 0:

            raise ValueError(
                "This trip does not exist or does not belong to this user."
            )

        return trip_id


def get_user_trips(user_id):

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT
                id,
                title,
                destination,
                start_date,
                end_date,
                created_at,
                updated_at

            FROM trips

            WHERE user_id = ?

            ORDER BY updated_at DESC
            """,
            (user_id,)
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


def load_trip(user_id, trip_id):

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT *

            FROM trips

            WHERE
                id = ?
                AND user_id = ?
            """,
            (
                trip_id,
                user_id
            )
        ).fetchone()

    if row is None:
        return None

    result = dict(row)

    result["trip_request"] = json.loads(
        result["trip_request_json"]
    )

    result["itinerary"] = json.loads(
        result["itinerary_json"]
    )

    result["place_data"] = json.loads(
        result["place_data_json"] or "{}"
    )

    result["route_data"] = json.loads(
        result["route_data_json"] or "{}"
    )

    result["weather_data"] = json.loads(
        result["weather_data_json"] or "{}"
    )

    return result


def delete_trip(user_id, trip_id):

    with get_connection() as connection:

        cursor = connection.execute(
            """
            DELETE FROM trips

            WHERE
                id = ?
                AND user_id = ?
            """,
            (
                trip_id,
                user_id
            )
        )

        return cursor.rowcount > 0


def save_chat_message(
    user_id,
    trip_id,
    role,
    content
):

    if role not in ["user", "assistant"]:

        raise ValueError(
            "Invalid chat message role."
        )

    with get_connection() as connection:

        trip = connection.execute(
            """
            SELECT id

            FROM trips

            WHERE
                id = ?
                AND user_id = ?
            """,
            (
                trip_id,
                user_id
            )
        ).fetchone()

        if trip is None:

            raise ValueError(
                "The selected trip does not belong to this user."
            )

        connection.execute(
            """
            INSERT INTO chat_messages (

                user_id,
                trip_id,
                role,
                content

            )

            VALUES (?, ?, ?, ?)
            """,
            (
                user_id,
                trip_id,
                role,
                content
            )
        )


def get_chat_messages(user_id, trip_id):

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT
                role,
                content

            FROM chat_messages

            WHERE
                user_id = ?
                AND trip_id = ?

            ORDER BY id ASC
            """,
            (
                user_id,
                trip_id
            )
        ).fetchall()

    return [
        {
            "role": row["role"],
            "content": row["content"]
        }
        for row in rows
    ]


def clear_chat_messages(user_id, trip_id):

    with get_connection() as connection:

        connection.execute(
            """
            DELETE FROM chat_messages

            WHERE
                user_id = ?
                AND trip_id = ?
            """,
            (
                user_id,
                trip_id
            )
        )
