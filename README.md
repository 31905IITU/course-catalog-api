# Course Catalog API

A backend for a course catalog built with FastAPI, SQLAlchemy, PostgreSQL, and Strawberry GraphQL. It provides REST and GraphQL APIs for courses, students, and enrollments. Database changes are managed through Alembic migrations.

## Features

- PostgreSQL database with SQLAlchemy models and Alembic migrations.
- REST API for courses, students, and enrollments.
- GraphQL API with queries and mutations.
- Shared service functions for REST and GraphQL.
- Problem Details responses for REST errors.
- GraphQL business-rule errors returned through `userErrors`.
- SQL query counting through the `X-SQL-Queries` response header.
- DataLoaders to reduce N+1 queries.
- GraphQL protections: query depth limits, alias limits, input validation, and internal error masking.
- Password hashing with Argon2id.
- JWT authentication with token expiration and signature verification.
- Role-based and ownership-based access control.

## Requirements

- Python 3.11 or newer
- PostgreSQL

## How to Run

1. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create a `.env` file using `.env.example` as a template. Configure the database connection and a random `SECRET_KEY` containing at least 32 characters. Do not commit `.env`.

   Example:

   ```dotenv
   DATABASE_URL=postgresql+psycopg://catalog_app:your-password@localhost:5432/course_catalog
   SECRET_KEY=replace-with-a-random-secret-of-at-least-32-characters
   ACCESS_TOKEN_MINUTES=15
   SQL_ECHO=false
   GRAPHQL_INTROSPECTION=true
   ```

4. Create the database role and database as the PostgreSQL superuser:

   ```sql
   CREATE ROLE catalog_app LOGIN PASSWORD 'your-password';
   CREATE DATABASE course_catalog OWNER catalog_app;
   ```

5. Apply migrations:

   ```powershell
   alembic upgrade head
   ```

6. Insert the initial catalog data:

   ```powershell
   psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
   ```

7. Create the demo users:

   ```powershell
   python seed_users.py
   ```

### Demo Accounts

| Role | Email | Password |
|---|---|---|
| Admin | admin@example.com | admin-demo-password |
| Student | aigerim@example.com | aigerim-demo-pass |
| Student | daniyar@example.com | daniyar-demo-pass |
| Student | asel@example.com | asel-demo-password |

These accounts are intended for development and testing only.

8. Run the checks:

   ```powershell
   alembic check
   python check_db.py
   python check_models.py
   python check_users.py
   ```

9. Start the API:

   ```powershell
   uvicorn main:app --reload
   ```

REST documentation: http://127.0.0.1:8000/docs

GraphQL endpoint: http://127.0.0.1:8000/graphql

## Database and Migrations

The database contains courses, students, enrollments, and users.

| Migration | Description |
|---|---|
| `0001_create_catalog_tables.py` | Creates courses, students, and enrollments. |
| `0002_add_course_level.py` | Adds the required course level field. |
| `0003_create_users.py` | Creates the users table for authentication. |

The users table contains an email, password hash, role, and optional student ID. The allowed roles are `student` and `admin`.

Useful migration commands:

| Command | Purpose |
|---|---|
| `alembic upgrade head` | Applies all migrations. |
| `alembic downgrade -1` | Rolls back the last migration. |
| `alembic current` | Shows the current database version. |
| `alembic history` | Shows migration history. |
| `alembic check` | Checks models against the database. |

## Authentication

### Password Hashing

Passwords are hashed using Argon2id through `pwdlib`. Plain-text passwords are not stored in the database.

The authentication function also verifies a dummy password hash when an email does not exist. This helps reduce timing differences between an unknown email and an incorrect password for an existing account.

### JWT Login

`POST /auth/login` accepts an email and password through OAuth2 form fields. The email is sent in the `username` field.

When authentication succeeds, the API returns a bearer access token.

The token contains:

- `sub`: user ID
- `iss`: token issuer
- `iat`: issue time
- `exp`: expiration time

The token uses HS256 signing. The API verifies the signature, algorithm, issuer, expiration, and required claims.

The default token lifetime is 15 minutes.

### Current User

`GET /me` requires a valid bearer token and returns the current user's ID, email, role, and student ID.

Example:

```powershell
$token = (Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/auth/login `
  -ContentType "application/x-www-form-urlencoded" `
  -Body "username=aigerim@example.com&password=aigerim-demo-pass").access_token

Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/me `
  -Headers @{ Authorization = "Bearer $token" }
```

## REST Access Control

The API uses authentication dependencies to protect routes. Some routes require any authenticated user, while others require an administrator.

Enrollment creation also checks ownership. Students can enroll themselves but cannot create enrollments for other students.

| Endpoint | Anonymous | Student | Admin |
|---|---|---|---|
| `GET /courses` | Allowed | Allowed | Allowed |
| `GET /me` | 401 | Allowed | Allowed |
| `GET /enrollments` | 401 | 403 | Allowed |
| `POST /enrollments` for own student ID | 401 | Allowed | Allowed |
| `POST /enrollments` for another student ID | 401 | 403 | Allowed |

The student profile and student enrollment-history endpoints remain public in this implementation.

## GraphQL Access Control

GraphQL uses the authenticated user stored in the request context.

The permission checks include:

- `me` requires authentication.
- `students` requires the admin role.
- The `StudentType.email` field uses `IsSelfOrAdmin`.
- Students can see their own email but cannot see another student's email.
- Admins can see other students' emails.

The email field is nullable. This prevents a denied field from causing the entire parent object or response to become null.

Field-level permissions are important because the same field can be accessed through different GraphQL query paths. Protecting only a root query would not protect the field when it is reached through nested relationships.

## GraphQL Examples

### Query a Student's Courses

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

### Enroll a Student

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

A successful enrollment returns enrollment details. Trying to enroll the same student in the same course again returns `ALREADY_ENROLLED`.

## REST vs GraphQL Comparison

The measurements below were collected using `measure.py` for student ID 2.

| Measurement | REST | GraphQL |
|---|---:|---:|
| HTTP requests | 5 | 1 |
| Request rounds | 2 | 1 |
| Response bytes | 1069 | 339 |
| SQL queries | 5 | 3 |

For this example, GraphQL retrieved the required related information in one request and transferred fewer bytes than REST.

### N+1 Query Comparison

| Query | Before DataLoaders (3 students) | Before DataLoaders (20 students) | After DataLoaders (3 students) | After DataLoaders (20 students) |
|---|---:|---:|---:|---:|
| Students → enrollments → course | 7 | 27 | 3 | 3 |
| Enrollments → course and student | 7 | 24 | 3 | 3 |

DataLoaders batch related database queries instead of loading every relationship separately. The number of SQL queries stayed constant in the tested examples.

In the Lab 9 authenticated tests, the same queries used 4 SQL statements. The additional query loads the authenticated user. The query count remained constant for the tested result sizes.

## Security Experiments

### Login Timing Experiment

The timing script compared login attempts using an unknown email and a known email with an incorrect password.

| Implementation | Unknown email median | Known email, wrong password median |
|---|---:|---:|
| Early return for unknown email | 5.2 ms | 63.4 ms |
| Dummy hash verification | 57.1 ms | 57.0 ms |

The early return produced a large timing difference. Dummy hash verification made the measured times much closer, reducing this particular way of discovering whether an email exists.

### JWT Verification Experiment

The token tests covered valid tokens and invalid cases such as expired tokens, wrong signing keys, wrong issuers, missing claims, and forged tokens.

With normal verification enabled, the test script reported **9 of 9 expected results**.

When signature verification was temporarily disabled, invalid tokens were accepted, including forged claims. Restoring signature verification returned the tests to 9 of 9 expected results.

### GraphQL Field Permission Experiment

Two experiments demonstrated why field-level permissions and nullable protected fields are important.

1. Removing the email field permission allowed student emails to be exposed through other query paths, even though the root `students` query remained admin-only.
2. Changing the protected email field to non-null caused permission denial to propagate to the parent object or response.

The final implementation restores the field-level permission and keeps the email field nullable.

## Error Handling

- REST uses HTTP status codes and Problem Details responses.
- Duplicate email and duplicate enrollment errors return `409`.
- Unknown courses and students return `404`.
- Invalid input returns `422`.
- GraphQL validation errors appear in the `errors` field.
- Expected business-rule errors are returned through `userErrors`.
- Unexpected GraphQL errors are masked to avoid exposing internal exception details.

## Known Open Security Issues and Further Work

The following areas still need review. Some endpoints were intentionally left public for earlier catalog functionality. These items should be reconsidered before deploying the application with real users or private data.

| Area | Current behavior or concern | Possible improvement |
|---|---|---|
| Public student profiles | Student profiles are publicly accessible. | Review which profile fields should be public. |
| Public enrollment history | Student enrollment-history endpoints are public. | Restrict access to the student and admins if the data is private. |
| Student creation | `POST /students` is not restricted to admins. | Define a protected registration or admin-only flow. |
| Course modification | Review write endpoints for admin-only access. | Add admin dependencies where required. |
| Course liking | `POST /courses/{id}/like` needs a clear access policy. | Define authentication and abuse-prevention rules. |
| GraphQL enrollment visibility | The `enrollments` query can expose information across students. | Restrict it to admins or filter by current student. |
| GraphQL enrollment mutation | The mutation accepts a student ID. | Enforce self-or-admin ownership. |
| GraphQL like mutation | `likeCourse` needs an explicit access and abuse policy. | Decide whether authentication or rate limiting is needed. |
| Public GraphQL student lookup | `student(id)` remains public. | Review the fields reachable through this query. |
| Nested GraphQL fields | Sensitive fields need protection on every query path. | Review nested fields for personal and enrollment information. |
| Login rate limiting | No login rate limit is documented in this implementation. | Add rate limiting for repeated failed attempts. |
| Token revocation | Deleting a frontend cookie does not revoke a copied JWT. | Consider short token lifetimes or a revocation strategy. |
| Secret management | The signing secret is stored in `.env`. | Use a strong secret and a secure secret manager in deployment. |
| HTTPS | Secure cookies require HTTPS in production. | Configure TLS for deployment. |
| CORS and deployment | Development settings may be broader than production needs. | Restrict allowed origins and review deployment settings. |
| Security scanners | Scanner findings need to be reviewed and recorded. | Run the required scanners and document actual results. |

## Experiment Log

| Experiment | Observation | Result |
|---|---|---|
| Password storage | Seeded users had Argon2id hashes. | Passwords are stored as hashes, not plain text. |
| Login tests | Correct credentials succeeded; incorrect credentials returned 401. | Login uses a general error for failed authentication. |
| Dummy hash timing | Early return caused different response times. | Dummy hash verification made the medians close. |
| JWT verification | Disabling signature verification allowed invalid tokens. | Token signature and claims must be verified. |
| REST permissions | Access tests returned the expected 401, 403, and success responses. | Authentication, roles, and ownership checks worked for tested routes. |
| GraphQL root-query experiment | Protecting only the root query did not protect email through other paths. | Sensitive fields need field-level permissions. |
| GraphQL nullability | A denied non-null field caused null propagation. | Nullable protected fields preserve other permitted data. |
| DataLoader after authentication | Tested queries used 4 SQL statements. | One extra query loads the authenticated user; no N+1 growth appeared in these tests. |

## Previous Database and API Experiments

### Error Handling Tests

The REST error test script reported **5 of 5 expected results**:

- Duplicate email: `409`
- Duplicate enrollment: `409`
- Unknown course: `404`
- Unknown student: `404`
- Invalid short name: `422`

### Migration 0002 Self-Check

| Check | Result |
|---|---|
| Goal | Added the required course `level` field. |
| Migration steps | Added a nullable column, populated existing rows, then made it NOT NULL. |
| Existing data | Elective courses received `beginner`; other courses received `intermediate`. |
| Rollback | The migration was rolled back successfully during testing. |
| Verification | `alembic upgrade head` succeeded and `alembic check` reported no new operations. |

### Design Decisions

**Why map database errors by constraint name instead of SQLSTATE?**

Different constraints can represent different API rules even when they share an SQLSTATE. The constraint name helps identify the exact rule and return the appropriate response.

**Why catch a database error after `commit()` instead of checking with SELECT first?**

A SELECT check can become outdated if another request inserts the same value before the current request commits. Letting the database enforce the constraint avoids this race condition.

**Why use shared service functions?**

REST and GraphQL use the same service functions for operations such as enrollment and liking a course. This avoids duplicating business logic.

**Why create DataLoaders for each GraphQL request?**

Each loader uses the database session belonging to that request. Creating loaders per request prevents cached data from being shared between unrelated requests and allows related records to be loaded in batches.

## Final Checks

The following checks passed during development:

- `python check_db.py` connected to `course_catalog` as `catalog_app`.
- `python check_models.py` found no model/database mismatches.
- `python check_users.py` reported 4 of 4 expected results.
- `try_auth.py` reported 6 of 6 expected results.
- `try_tokens.py` reported 9 of 9 expected results with normal verification enabled.
- `try_access.py` reported 14 of 14 expected results.
- `try_graphql.py` reported 8 of 8 expected results.
- `try_graphql_access.py` reported 9 of 9 expected results.
- `try_errors.py` reported 5 of 5 expected results.
- The timing experiment showed close median login times after dummy hash verification.
- GraphQL relationship tests after DataLoaders used a constant query count for the tested result sizes.

These are development test results. They do not mean every item in the open-security-issues table has been fixed or that the application is production-ready.