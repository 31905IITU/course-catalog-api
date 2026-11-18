# Course Catalog API

A backend for a course catalog built with FastAPI, SQLAlchemy, PostgreSQL, and Alembic. It provides both REST and GraphQL APIs for courses, students, and enrollments. Database changes are managed through migrations.

## How to Run

Requirements: Python 3.11 or newer and PostgreSQL.

1. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create a `.env` file in the project root using `.env.example` as a template. Set the correct PostgreSQL connection details and `GRAPHQL_INTROSPECTION` setting. Do not commit `.env`.

4. As the PostgreSQL `postgres` superuser, create the database:

   ```sql
   CREATE ROLE catalog_app LOGIN PASSWORD 'your-password';
   CREATE DATABASE course_catalog OWNER catalog_app;
   ```

   If the role already exists, only create the database if it does not exist.

5. From the project folder, create the database tables using migrations:

   ```powershell
   alembic upgrade head
   ```

6. Insert the initial data:

   ```powershell
   psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
   ```

7. Check the database and models:

   ```powershell
   alembic check
   python check_db.py
   python check_models.py
   ```

8. Start the API:

   ```powershell
   fastapi dev main.py
   ```

REST API documentation: http://127.0.0.1:8000/docs

GraphQL endpoint and GraphiQL interface: http://127.0.0.1:8000/graphql

## What Changed in the API

- Course data is stored in PostgreSQL instead of a Python list.
- `POST /students` creates a student and returns the generated student ID.
- `POST /enrollments` creates an enrollment using `studentId`.
- `GET /enrollments` returns enrollment information together with course and student names.
- `GET /students/{student_id}` returns student information.
- `GET /students/{student_id}/enrollments` returns a student's enrollments.
- `GET /stats/courses` returns the number of enrollments for each course.
- `GET /courses` supports elective and level filters, sorting, and pagination.
- `Course` includes a required `level` field.
- Database constraint violations are converted into appropriate HTTP responses.
- REST errors use Problem Details responses.
- A GraphQL endpoint was added using Strawberry.
- GraphQL supports course, student, and enrollment queries, along with `enroll` and `likeCourse` mutations.
- GraphQL business-rule errors are returned through `userErrors`.
- The `X-SQL-Queries` response header reports the number of SQL queries executed during a request.
- DataLoaders batch related database queries to reduce N+1 queries.
- GraphQL protections include operation depth limits, alias limits, input validation, and internal error masking. Introspection can be controlled using `GRAPHQL_INTROSPECTION`.

## GraphQL Examples

### Query a student's courses

```graphql
query MyCourses($id: ID!) {
  student(id: $id) {
    name
    enrollments {
      id
      course {
        title
        credits
        level
      }
    }
  }
}
```

Variables:

```json
{
  "id": "2"
}
```

The query returns the student and their enrolled courses, including the selected course fields.

### Enroll a student

```graphql
mutation {
  enroll(input: {
    courseId: "modern-frontend"
    studentId: "2"
  }) {
    enrollment {
      id
      course {
        title
      }
    }
    userErrors {
      code
      message
    }
  }
}
```

A successful enrollment returns the enrollment details. Trying to enroll the same student in the same course again returns a `userErrors` entry with the code `ALREADY_ENROLLED`.

## REST vs GraphQL Comparison

The measurements below were collected using `measure.py` for student ID 2.

| Measurement | REST | GraphQL |
|---|---:|---:|
| HTTP requests | 5 | 1 |
| Request rounds | 2 | 1 |
| Response bytes | 1069 | 339 |
| SQL queries | 5 | 3 |

REST needs two rounds because the application first retrieves the student and enrollment IDs, then requests each course separately. GraphQL retrieves the required information in one request.

GraphQL also transfers fewer bytes because the query asks only for the fields needed by the page.

### N+1 query comparison

The `try_n_plus_1.py` script was used with 3 and then 20 students.

| Query | Before DataLoaders (3 students) | Before DataLoaders (20 students) | After DataLoaders (3 students) | After DataLoaders (20 students) |
|---|---:|---:|---:|---:|
| Students → enrollments → course | 7 | 27 | 3 | 3 |
| Enrollments → course and student | 7 | 24 | 3 | 3 |

DataLoaders group related records into batch queries instead of loading each relationship separately. This prevents the number of SQL queries from increasing with the number of returned students or enrollments in these examples.

### Error handling

- REST uses HTTP status codes and Problem Details responses for errors.
- GraphQL can return validation errors in its `errors` field.
- Expected business-rule errors, such as duplicate enrollment, are returned through `data.enroll.userErrors`.

### Caching

REST GET requests can be cached according to normal HTTP caching rules, depending on response headers. GraphQL POST requests are not generally cached by ordinary HTTP caches in the same way. Both frontend helpers use `cache: "no-store"` so the pages request fresh data.

### Query protection

REST uses route parameters and validation for its endpoints. GraphQL additionally checks operation depth, alias count, IDs, and limits to reduce the risk of expensive or invalid queries.

### Conclusion

For the My Courses page, GraphQL was more efficient in the measurements: it used one request instead of five and returned fewer bytes. DataLoaders also reduced the SQL queries from 27 and 24 to 3 in the 20-student tests. REST is still useful for straightforward resource-based endpoints, while GraphQL is convenient when a page needs related data from several resources.

## Experiment Log

### Database and REST experiments

| Experiment | What I saw | Cause | How I fixed it |
|---|---|---|---|
| 1. Naming convention | Constraint names in the models did not match the database names. | The unique constraint naming template used only one column name. | Restored the template using `column_0_N_name`. |
| 2. Database validation | A short student name resulted in HTTP 500. | The Pydantic minimum-length validation had been removed, so the database constraint rejected the request. | Restored `Field(min_length=2)` in the schema. |
| 3. Constraint name typo | A duplicate email resulted in HTTP 500 instead of 409. | The error handler used a constraint name that did not match PostgreSQL's actual name. | Corrected the name in the error mapping. |
| 4. Model and database mismatch | `alembic check` detected changes to nullability and column type. | The database schema had been changed manually and no longer matched the models. | Restored `NOT NULL` and the original `text` type. |
| 5. Required column migration | Adding `level` as NOT NULL failed because existing courses had no value for it. | Existing rows need a value before a column can become required. | Added the column as nullable, filled existing rows, and then made it NOT NULL. |
| 6. Missing model import | Alembic proposed dropping the existing tables. | Without importing `models`, Alembic had empty metadata and could not see the tables. | Restored `import models` in `alembic/env.py`. |
| 7. Missing migration | `alembic check` detected an added `students.phone` column. | The model had changed but the database had no corresponding migration. | Removed the temporary model field and checked again. |
| 8. Multiple migration heads | `alembic upgrade head` reported multiple heads. | Two migrations had been created from the same parent revision. | Tested a merge migration, then removed the experimental files and restored the single `0002` head. |

### GraphQL and REST comparison experiments

| Experiment | Observation |
|---|---|
| SQL query counter | REST responses included the `X-SQL-Queries` header with the number of SQL queries executed. |
| N+1 queries | Before DataLoaders, query counts increased as more students and enrollments were loaded. |
| DataLoader batching | After DataLoaders, both tested queries used 3 SQL queries with 3 and 20 students. |
| GraphQL protections | Depth, alias count, invalid limits, and invalid IDs were rejected. Unexpected errors were masked. |
| REST and GraphQL measurement | REST used 5 requests and 2 rounds; GraphQL used 1 request and 1 round. The measured response sizes were 1069 and 339 bytes. |
| DataLoader result ordering | The batch loader groups returned records by key and reconstructs results in the original key order. This is necessary because DataLoader expects one result for every requested key in that same order. |
| Introspection setting | The `GRAPHQL_INTROSPECTION` setting controls whether GraphQL schema introspection is available. |
| GraphQL error handling | The frontend GraphQL helper throws `GraphQLRequestError` when the response contains GraphQL errors, so the original error messages are not silently hidden. |

## Decisions

**Why are database errors mapped by constraint name instead of SQLSTATE?**

Different constraints can have different meanings for the API even if they share an SQLSTATE. The constraint name lets the application identify the exact rule that was violated and return the appropriate HTTP response.

**Why catch the error after `commit()` instead of checking with SELECT first?**

A SELECT check can become outdated if another request inserts the same value before the current request commits. Letting the database enforce the constraint avoids this race condition.

**Why does migration 0002 use three steps?**

Existing courses need values before `level` can be required. The migration first adds a nullable column, fills existing rows, and then changes it to NOT NULL.

**Why put business logic in `services.py`?**

Both REST and GraphQL use the same service functions for operations such as enrollment and liking a course. This avoids duplicating validation and business rules in separate API layers.

**Why create DataLoaders for each GraphQL request?**

The loaders use the database session belonging to that request. Creating them per request prevents cached data from being shared between unrelated requests and allows related records to be loaded in batches.

**Why validate GraphQL inputs and mask unexpected errors?**

Input validation rejects invalid values before they reach the database. Error masking prevents unexpected internal exceptions from exposing implementation details to API clients, while expected GraphQL and business-rule errors remain available.

## Migrations

| Command | What it does |
|---|---|
| `alembic upgrade head` | Applies all missing migrations |
| `alembic downgrade -1` | Rolls back the last migration |
| `alembic current` | Shows the current database version |
| `alembic history` | Shows the migration history |
| `alembic revision --autogenerate -m "text"` | Generates a migration draft |
| `alembic check` | Checks for differences between models and database |
| `alembic upgrade 0001:0002 --sql` | Prints migration SQL without executing it |
| `alembic stamp head` | Marks the database as up to date without running migrations |

The project has two migrations:

- `0001_create_catalog_tables.py` creates the courses, students, and enrollments tables.
- `0002_add_course_level.py` adds the required course level column.

## Migration 0002 Self-Check

| What to check | Result |
|---|---|
| Goal and steps | Added the required `level` field using three steps: add nullable column, update existing rows, make it NOT NULL. |
| Data | Elective courses received `beginner`; other courses received `intermediate`. |
| Renames and drops | No renames or unrelated columns were removed. |
| Rollback | `alembic downgrade -1` successfully removed the `level` column. |
| Verification | `alembic upgrade head` succeeded and `alembic check` reported no new upgrade operations. |
| History | Migration 0002 follows 0001, and there is one head. |
| Application | The course response includes `level`, and the optional `level` filter works. |

## Final Checks

The following checks passed:

- `python check_db.py` connected to `course_catalog` as `catalog_app`.
- `python check_models.py` found no mismatches between the models and database.
- The database contained 6 courses, 3 students, and 6 enrollments after restoring the seed data.
- `alembic current` showed `0002 (head)`.
- `alembic check` reported `No new upgrade operations detected`.
- `python try_errors.py` printed `5 of 5 as expected`.
- `python try_graphql.py` printed `8 of 8 as expected`.
- The N+1 query tests showed 3 SQL queries for both tested queries after DataLoader batching.
- The REST and GraphQL measurement script returned 5 requests for REST and 1 for GraphQL.
- Both frontend My Courses pages displayed the student's courses.
