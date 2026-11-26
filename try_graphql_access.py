import httpx

BASE = "http://localhost:8000"
GRAPHQL = f"{BASE}/graphql"


def login(email, password):
    response = httpx.post(
        f"{BASE}/auth/login",
        data={"username": email, "password": password},
    )
    response.raise_for_status()
    return response.json()["access_token"]


def query(query_text, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    return httpx.post(
        GRAPHQL,
        json={"query": query_text},
        headers=headers,
    )


student_token = login("aigerim@example.com", "aigerim-demo-pass")
admin_token = login("admin@example.com", "admin-demo-password")

tests = []


def check(name, condition):
    tests.append(condition)
    print(f"{'ok' if condition else 'FAIL'}  {name}")


# Public query
r = query("{ courses(limit: 1) { id title } }")
check("anonymous can view courses", r.status_code == 200 and "errors" not in r.json())

# Protected me query
r = query("{ me { id email role } }")
check("anonymous cannot access me", bool(r.json().get("errors")))

r = query("{ me { id email role } }", student_token)
check(
    "student can access me",
    r.status_code == 200
    and r.json().get("data", {}).get("me", {}).get("email")
    == "aigerim@example.com",
)

r = query("{ me { id email role } }", admin_token)
check(
    "admin can access me",
    r.status_code == 200
    and r.json().get("data", {}).get("me", {}).get("role") == "admin",
)

# Admin-only students query
r = query("{ students { id name } }", student_token)
check("student cannot list students", bool(r.json().get("errors")))

r = query("{ students { id name } }", admin_token)
check(
    "admin can list students",
    r.status_code == 200
    and bool(r.json().get("data", {}).get("students")),
)

# Student email field permissions
r = query('{ student(id: "1") { id name email } }', student_token)
check(
    "student can see own email",
    r.status_code == 200
    and r.json().get("data", {}).get("student", {}).get("email")
    == "aigerim@example.com",
)

r = query('{ student(id: "2") { id name email } }', student_token)
check(
    "student cannot see another student's email",
    r.status_code == 200
    and r.json().get("data", {}).get("student", {}).get("email") is None
    and bool(r.json().get("errors")),
)

r = query('{ student(id: "2") { id name email } }', admin_token)
check(
    "admin can see another student's email",
    r.status_code == 200
    and r.json().get("data", {}).get("student", {}).get("email")
    == "daniyar@example.com",
)

print(f"\n{sum(tests)} of {len(tests)} passed")
