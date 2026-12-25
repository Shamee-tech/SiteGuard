
import sqlite3

from sqlalchemy import inspect

from database.connection import Base, engine
from database import models


def migrate_database():

    print("Starting SiteGuard database migration...")

    # Check existing website table
    inspector = inspect(engine)

    website_columns = [
        column["name"]
        for column in inspector.get_columns("websites")
    ]

    # Add owner_id if it does not exist
    if "owner_id" not in website_columns:

        with engine.begin() as connection:
            connection.exec_driver_sql(
                """
                ALTER TABLE websites
                ADD COLUMN owner_id INTEGER
                REFERENCES users(id)
                """
            )

        print("Added owner_id column.")

    else:
        print("owner_id already exists.")

    # Rebuild the users table if its structure is outdated
    db = sqlite3.connect("siteguard.db")

    try:
        user_count = db.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        columns = [
            row[1]
            for row in db.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        ]

        required_columns = {
            "identity_provider",
            "external_id"
        }

        if not required_columns.issubset(set(columns)):

            if user_count != 0:
                raise RuntimeError(
                    "Users exist. Migration stopped to protect data."
                )

            print("Updating empty users table...")

            db.execute("PRAGMA foreign_keys = OFF")

            db.execute("""
                CREATE TABLE users_new (
                    id INTEGER PRIMARY KEY,
                    username VARCHAR(100) NOT NULL UNIQUE,
                    email VARCHAR(200) NOT NULL UNIQUE,
                    password_hash VARCHAR(255),
                    identity_provider VARCHAR(50)
                        NOT NULL DEFAULT 'local',
                    external_id VARCHAR(200) UNIQUE,
                    role VARCHAR(20) NOT NULL DEFAULT 'OWNER',
                    is_active BOOLEAN,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            db.execute("DROP TABLE users")

            db.execute(
                "ALTER TABLE users_new RENAME TO users"
            )

            db.execute("""
                CREATE INDEX IF NOT EXISTS ix_users_id
                ON users (id)
            """)

            db.commit()
            db.execute("PRAGMA foreign_keys = ON")

            print("Users table updated successfully.")

        else:
            print("Users table already has the required columns.")

    finally:
        db.close()

    # Create any other missing tables or indexes
    Base.metadata.create_all(bind=engine)

    print("SiteGuard database migration completed!")


if __name__ == "__main__":
    migrate_database()
