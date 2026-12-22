import json
from pathlib import Path
import tempfile
import unittest

from fastapi import HTTPException

from src.app import create_app


def endpoint(application, path: str, method: str):
    return next(
        route.endpoint
        for route in application.routes
        if getattr(route, "path", None) == path and method in route.methods
    )


class ActivityPersistenceTests(unittest.TestCase):
    def test_signup_and_unregister_survive_app_recreation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "activities.sqlite"
            first_app = create_app(database_path)
            signup = endpoint(
                first_app, "/activities/{activity_name}/signup", "POST"
            )
            get_activities = endpoint(first_app, "/activities", "GET")

            response = signup("Chess Club", "new-student@mergington.edu")

            self.assertEqual(
                response,
                {"message": "Signed up new-student@mergington.edu for Chess Club"},
            )
            self.assertIn(
                "michael@mergington.edu",
                get_activities()["Chess Club"]["participants"],
            )

            second_app = create_app(database_path)
            activities = endpoint(second_app, "/activities", "GET")()
            self.assertIn(
                "new-student@mergington.edu",
                activities["Chess Club"]["participants"],
            )
            unregister = endpoint(
                second_app, "/activities/{activity_name}/unregister", "DELETE"
            )
            unregister("Chess Club", "new-student@mergington.edu")

            third_app = create_app(database_path)
            activities = endpoint(third_app, "/activities", "GET")()
            self.assertNotIn(
                "new-student@mergington.edu",
                activities["Chess Club"]["participants"],
            )
            self.assertIn("Programming Class", activities)

    def test_existing_database_is_not_reseeded_or_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "activities.sqlite"
            export_path = Path(temporary_directory) / "activities-export.json"
            exported = {
                "Custom Activity": {
                    "description": "A migrated activity",
                    "schedule": "Mondays",
                    "max_participants": 8,
                    "participants": ["student@mergington.edu"],
                }
            }
            export_path.write_text(json.dumps(exported), encoding="utf-8")

            imported_app = create_app(database_path, export_path)
            import_endpoint = endpoint(imported_app, "/activities", "GET")
            self.assertEqual(import_endpoint(), exported)

            reopened_app = create_app(database_path)
            persisted = endpoint(reopened_app, "/activities", "GET")()
            self.assertEqual(persisted, exported)

    def test_signup_preserves_existing_validation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            application = create_app(Path(temporary_directory) / "activities.sqlite")
            signup = endpoint(
                application, "/activities/{activity_name}/signup", "POST"
            )

            with self.assertRaises(HTTPException) as missing_activity:
                signup("Unknown Activity", "student@mergington.edu")
            self.assertEqual(missing_activity.exception.status_code, 404)

            with self.assertRaises(HTTPException) as duplicate_signup:
                signup("Chess Club", "michael@mergington.edu")
            self.assertEqual(duplicate_signup.exception.status_code, 400)

    def test_invalid_import_rolls_back_initialization(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "activities.sqlite"
            import_path = Path(temporary_directory) / "invalid-export.json"
            import_path.write_text(
                '{"Chess Club": {"participants": "invalid"}}',
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                create_app(database_path, import_path)

            application = create_app(database_path)
            activities = endpoint(application, "/activities", "GET")()
            self.assertIn("Chess Club", activities)
            self.assertIn(
                "michael@mergington.edu",
                activities["Chess Club"]["participants"],
            )


if __name__ == "__main__":
    unittest.main()
