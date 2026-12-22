"""
High School Management System API

A super simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles


DEFAULT_ACTIVITIES = {
    "Chess Club": {
        "description": "Learn strategies and compete in chess tournaments",
        "schedule": "Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 12,
        "participants": ["michael@mergington.edu", "daniel@mergington.edu"],
    },
    "Programming Class": {
        "description": "Learn programming fundamentals and build software projects",
        "schedule": "Tuesdays and Thursdays, 3:30 PM - 4:30 PM",
        "max_participants": 20,
        "participants": ["emma@mergington.edu", "sophia@mergington.edu"],
    },
    "Gym Class": {
        "description": "Physical education and sports activities",
        "schedule": "Mondays, Wednesdays, Fridays, 2:00 PM - 3:00 PM",
        "max_participants": 30,
        "participants": ["john@mergington.edu", "olivia@mergington.edu"],
    },
    "Soccer Team": {
        "description": "Join the school soccer team and compete in matches",
        "schedule": "Tuesdays and Thursdays, 4:00 PM - 5:30 PM",
        "max_participants": 22,
        "participants": ["liam@mergington.edu", "noah@mergington.edu"],
    },
    "Basketball Team": {
        "description": "Practice and play basketball with the school team",
        "schedule": "Wednesdays and Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["ava@mergington.edu", "mia@mergington.edu"],
    },
    "Art Club": {
        "description": "Explore your creativity through painting and drawing",
        "schedule": "Thursdays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["amelia@mergington.edu", "harper@mergington.edu"],
    },
    "Drama Club": {
        "description": "Act, direct, and produce plays and performances",
        "schedule": "Mondays and Wednesdays, 4:00 PM - 5:30 PM",
        "max_participants": 20,
        "participants": ["ella@mergington.edu", "scarlett@mergington.edu"],
    },
    "Math Club": {
        "description": "Solve challenging problems and participate in math competitions",
        "schedule": "Tuesdays, 3:30 PM - 4:30 PM",
        "max_participants": 10,
        "participants": ["james@mergington.edu", "benjamin@mergington.edu"],
    },
    "Debate Team": {
        "description": "Develop public speaking and argumentation skills",
        "schedule": "Fridays, 4:00 PM - 5:30 PM",
        "max_participants": 12,
        "participants": ["charlotte@mergington.edu", "henry@mergington.edu"],
    },
}

SCHEMA_VERSION = 1


class ActivityNotFound(Exception):
    """Raised when an operation references an unknown activity."""


class StudentNotRegistered(Exception):
    """Raised when a student is not registered for an activity."""


class StudentAlreadyRegistered(Exception):
    """Raised when a student is already registered for an activity."""


class ActivityStore:
    def __init__(
        self, database_path: str | Path, import_path: str | Path | None = None
    ):
        self.database_path = Path(database_path)
        self.import_path = Path(import_path) if import_path is not None else None
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema version {version} is newer than "
                    f"supported version {SCHEMA_VERSION}"
                )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS activities (
                    name TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    schedule TEXT NOT NULL,
                    max_participants INTEGER NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS participants (
                    id INTEGER PRIMARY KEY,
                    activity_name TEXT NOT NULL
                        REFERENCES activities(name) ON DELETE CASCADE,
                    email TEXT NOT NULL,
                    UNIQUE (activity_name, email)
                )
                """
            )

            if version == 0:
                activity_count = connection.execute(
                    "SELECT COUNT(*) FROM activities"
                ).fetchone()[0]
                if activity_count == 0 and self.import_path is not None:
                    self._seed(connection, self._read_import())
                elif activity_count == 0:
                    self._seed(connection, DEFAULT_ACTIVITIES)
                elif self.import_path is not None:
                    raise RuntimeError(
                        "Refusing to import activities into a non-empty database"
                    )
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

            connection.commit()

    @staticmethod
    def _seed(connection: sqlite3.Connection, activities: dict) -> None:
        for name, activity in activities.items():
            connection.execute(
                """
                INSERT INTO activities
                    (name, description, schedule, max_participants)
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    activity["description"],
                    activity["schedule"],
                    activity["max_participants"],
                ),
            )
            connection.executemany(
                "INSERT INTO participants (activity_name, email) VALUES (?, ?)",
                [(name, email) for email in activity["participants"]],
            )

    def _read_import(self) -> dict:
        if self.import_path is None:
            raise RuntimeError("No activity import file was configured")
        data = json.loads(self.import_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data:
            raise ValueError("Activity import must be a non-empty JSON object")

        for name, activity in data.items():
            if not isinstance(name, str) or not name:
                raise ValueError("Imported activity names must be non-empty strings")
            if not isinstance(activity, dict):
                raise ValueError(f"Imported activity {name!r} must be an object")
            if not isinstance(activity.get("description"), str):
                raise ValueError(f"Imported activity {name!r} needs a description")
            if not isinstance(activity.get("schedule"), str):
                raise ValueError(f"Imported activity {name!r} needs a schedule")
            if type(activity.get("max_participants")) is not int:
                raise ValueError(
                    f"Imported activity {name!r} needs an integer max_participants"
                )
            participants = activity.get("participants")
            if (
                not isinstance(participants, list)
                or any(not isinstance(email, str) for email in participants)
                or len(participants) != len(set(participants))
            ):
                raise ValueError(
                    f"Imported activity {name!r} needs unique participant emails"
                )
        return data

    def get_activities(self) -> dict:
        with closing(self._connect()) as connection:
            activities = {
                row["name"]: {
                    "description": row["description"],
                    "schedule": row["schedule"],
                    "max_participants": row["max_participants"],
                    "participants": [],
                }
                for row in connection.execute(
                    "SELECT name, description, schedule, max_participants "
                    "FROM activities ORDER BY rowid"
                )
            }
            for row in connection.execute(
                "SELECT activity_name, email FROM participants ORDER BY id"
            ):
                activities[row["activity_name"]]["participants"].append(
                    row["email"]
                )
            return activities

    def signup(self, activity_name: str, email: str) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                if not connection.execute(
                    "SELECT 1 FROM activities WHERE name = ?", (activity_name,)
                ).fetchone():
                    raise ActivityNotFound
                if connection.execute(
                    """
                    SELECT 1 FROM participants
                    WHERE activity_name = ? AND email = ?
                    """,
                    (activity_name, email),
                ).fetchone():
                    raise StudentAlreadyRegistered
                connection.execute(
                    "INSERT INTO participants (activity_name, email) VALUES (?, ?)",
                    (activity_name, email),
                )

    def unregister(self, activity_name: str, email: str) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                if not connection.execute(
                    "SELECT 1 FROM activities WHERE name = ?", (activity_name,)
                ).fetchone():
                    raise ActivityNotFound
                cursor = connection.execute(
                    """
                    DELETE FROM participants
                    WHERE activity_name = ? AND email = ?
                    """,
                    (activity_name, email),
                )
                if cursor.rowcount == 0:
                    raise StudentNotRegistered


def create_app(
    database_path: str | Path | None = None,
    import_path: str | Path | None = None,
) -> FastAPI:
    current_dir = Path(__file__).parent
    static_dir = current_dir / "static"
    if database_path is None:
        database_path = os.environ.get(
            "ACTIVITIES_DB_PATH", str(current_dir / "activities.sqlite")
        )
    if import_path is None:
        import_path = os.environ.get("ACTIVITIES_IMPORT_JSON")
    store = ActivityStore(database_path, import_path)

    application = FastAPI(
        title="Mergington High School API",
        description="API for viewing and signing up for extracurricular activities",
    )
    application.mount(
        "/static", StaticFiles(directory=static_dir), name="static"
    )

    @application.get("/")
    def root():
        return RedirectResponse(url="/static/index.html")

    @application.get("/activities")
    def get_activities():
        return store.get_activities()

    @application.post("/activities/{activity_name}/signup")
    def signup_for_activity(activity_name: str, email: str):
        try:
            store.signup(activity_name, email)
        except ActivityNotFound:
            raise HTTPException(status_code=404, detail="Activity not found")
        except StudentAlreadyRegistered:
            raise HTTPException(status_code=400, detail="Student is already signed up")
        return {"message": f"Signed up {email} for {activity_name}"}

    @application.delete("/activities/{activity_name}/unregister")
    def unregister_from_activity(activity_name: str, email: str):
        try:
            store.unregister(activity_name, email)
        except ActivityNotFound:
            raise HTTPException(status_code=404, detail="Activity not found")
        except StudentNotRegistered:
            raise HTTPException(
                status_code=400,
                detail="Student is not signed up for this activity",
            )
        return {"message": f"Unregistered {email} from {activity_name}"}

    application.state.activity_store = store
    return application


app = create_app()
