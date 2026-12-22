# Mergington High School Activities API

A super simple FastAPI application that allows students to view and sign up for extracurricular activities.

## Features

- View all available extracurricular activities
- Sign up for and unregister from activities
- Keep activity and signup data in SQLite across application restarts

## Getting Started

1. Install the dependencies from the repository root:

   ```
   pip install -r requirements.txt
   ```

2. Run the application from the repository root:

   ```
   uvicorn src.app:app --reload
   ```

   By default, SQLite creates `src/activities.sqlite` on the first start and
   seeds it with the sample activities. Later starts reuse the database and do
   not replace its contents. Set `ACTIVITIES_DB_PATH` to choose another
   database path:

   ```
   ACTIVITIES_DB_PATH=/path/to/activities.sqlite uvicorn src.app:app --reload
   ```

3. Open your browser and go to:
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

### Migrating current in-memory data

The previous version had no durable data file, so registrations that existed
only in its memory cannot be recovered after that process stops. To preserve
the current data during an upgrade, while the old app is still running, save
the JSON response from `GET /activities` to a file. Then start the new version
with a new database path and point `ACTIVITIES_IMPORT_JSON` at that file:

```
ACTIVITIES_DB_PATH=/path/to/activities.sqlite \
ACTIVITIES_IMPORT_JSON=/path/to/activities-export.json \
uvicorn src.app:app --reload
```

The import is validated and written in one transaction only when initializing
an empty database. Existing database contents are never overwritten. After
the import, unset `ACTIVITIES_IMPORT_JSON`; future starts use the persisted
database. If no export is supplied, the app initializes from the built-in
sample activities instead.

## API Endpoints

| Method | Endpoint                                                          | Description                                                         |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| GET    | `/activities`                                                     | Get all activities with their details and current participant count |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Sign up for an activity                                             |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Unregister from an activity                                          |

## Data Model

The application uses a simple data model with meaningful identifiers:

1. **Activities** - Uses activity name as identifier:

   - Description
   - Schedule
   - Maximum number of participants allowed
   - List of student emails who are signed up

2. **Students** - Uses email as identifier:
   - Name
   - Grade level

Activity and participant records are stored in SQLite. The database schema is
versioned using SQLite's `user_version` and initialized transactionally.
