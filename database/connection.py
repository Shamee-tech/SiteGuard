import os
from sqlalchemy.engine import URL
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


# Azure SQL configuration
azure_settings = {
    "server": os.getenv("AZURE_SQL_SERVER"),
    "database": os.getenv("AZURE_SQL_DATABASE"),
    "username": os.getenv("AZURE_SQL_USERNAME"),
    "password": os.getenv("AZURE_SQL_PASSWORD"),
}

is_azure = bool(os.getenv("WEBSITE_INSTANCE_ID"))
use_azure_sql = is_azure or any(azure_settings.values())

if use_azure_sql:
    missing = [
        key for key, value in azure_settings.items()
        if not value
    ]

    if missing:
        raise RuntimeError(
            f"Missing Azure SQL settings: {', '.join(missing)}"
        )

    database_url = URL.create(
        "mssql+mssqlpython",
        username=azure_settings["username"],
        password=azure_settings["password"],
        host=azure_settings["server"],
        port=1433,
        database=azure_settings["database"],
        query={"encrypt": "yes"},
    )

    engine = create_engine(
        database_url,
        pool_pre_ping=True
    )

else:
    # Local SQLite database
    DATABASE_URL = "sqlite:///./siteguard.db"

    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False}
    )


# Create database sessions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# Base class for database models
Base = declarative_base()
