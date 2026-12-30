"""Run Monday SQL in a disposable, offline PostgreSQL instance."""
import subprocess
import sys
import time
from pathlib import Path

from feedback import compare_rows, check_filled, show

FILES = ("library.sql", "sales.sql", "README.md", "version.png", "erd.png")


def validate(files):
    for name in ("version.png", "erd.png"):
        if not files[name].startswith(b"\x89PNG\r\n\x1a\n"):
            error = ValueError(f"{name} must be a PNG screenshot (found {len(files[name])} bytes "
                               "that are not a valid PNG header).")
            error.file = name
            raise error
    check_filled("README.md", files["README.md"])
    container = subprocess.check_output([
        "docker", "run", "-d", "--rm", "--network=none", "--memory=512m",
        "--pids-limit=80", "--cpus=1", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
        "postgres:16-alpine"
    ], text=True).strip()

    def sql(query, data=None, role="student", file=None):
        try:
            return subprocess.check_output([
                "docker", "exec", "-i", "--user", "postgres", container,
                "psql", "-U", role, "-d", "postgres", "-XqAt", "-v", "ON_ERROR_STOP=1", "-c", query
            ], text=True, input=data, stderr=subprocess.STDOUT, timeout=12).strip()
        except subprocess.CalledProcessError as error:
            message = error.output.strip() or "psql exited with an error"
            problem = ValueError(f"{file + ': ' if file else ''}PostgreSQL error: {message}")
            problem.file = file
            raise problem from error

    try:
        for _ in range(60):
            if subprocess.call(["docker", "exec", container, "pg_isready", "-q",
                                "-h", "127.0.0.1", "-U", "postgres"]) == 0:
                break
            time.sleep(.5)
        else:
            raise ValueError("PostgreSQL startup failed in the test container.")
        sql("CREATE ROLE student LOGIN; GRANT CREATE ON SCHEMA public TO student", role="postgres")
        for name in ("library.sql", "sales.sql"):
            sql(files[name], file=name)
        csv = Path(__file__).resolve().parents[1] / "exercises/week12/monday/sales.csv"
        sql("COPY sale(customer_type,name,minutes) FROM STDIN WITH CSV", csv.read_text())
        books = sql("SELECT title,year,name,borrowed FROM book JOIN author ON author.id=book.author_id ORDER BY book.id")
        expected_books = ["Цагаан сар|1998|Ганбат|f", "Хөх морь|2005|Сараа|f", "Говийн зам|2012|Ганбат|f"]
        if books.splitlines() != expected_books:
            detail = compare_rows([line.split("|") for line in books.splitlines()],
                                  [line.split("|") for line in expected_books], "book row")
            problem = ValueError("book/author rows (title|year|author|borrowed) must match the "
                                 "exercise seed. " + detail)
            problem.file = "library.sql"
            raise problem
        totals = sql("SELECT count(*),sum(minutes) FROM sale")
        if totals != "4|10":
            problem = ValueError(f"Sale rows must have 4 rows and sum(minutes)=10; found "
                                 f"count|sum={show(totals)}. Check sales.sql INSERT values.")
            problem.file = "sales.sql"
            raise problem
        try:
            sql("""DO $$ BEGIN
            BEGIN INSERT INTO sale(customer_type,name,minutes) VALUES ('TeaCustomer','Test',-5);
            RAISE EXCEPTION 'Missing minutes check'; EXCEPTION WHEN check_violation THEN NULL; END;
            BEGIN INSERT INTO book(title,author_id) VALUES ('Test',999);
            RAISE EXCEPTION 'Missing author FK'; EXCEPTION WHEN foreign_key_violation THEN NULL; END;
            END $$""")
        except ValueError as error:
            if "Missing minutes check" in str(error):
                problem = ValueError("sale.minutes needs CHECK (minutes >= 0): inserting "
                                     "minutes = -5 was accepted.")
                problem.file = "sales.sql"
                raise problem from error
            if "Missing author FK" in str(error):
                problem = ValueError("book.author_id needs FOREIGN KEY REFERENCES author(id): "
                                     "inserting author_id = 999 was accepted.")
                problem.file = "library.sql"
                raise problem from error
            raise
        print("Monday PostgreSQL checks passed")
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        validate({n: (folder/n).read_bytes() if n.endswith(".png") else
                  (folder/n).read_text(encoding="utf8") for n in FILES})
    except ValueError as error:
        sys.exit(str(error))
