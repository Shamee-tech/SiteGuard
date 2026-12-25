import os

# Only explicitly enable development mode on your local computer.
APP_ENV = os.getenv("SITEGUARD_ENV", "development").strip().lower()

IS_DEVELOPMENT = APP_ENV == "development"
IS_PRODUCTION = APP_ENV == "production"

# Localhost exceptions must never be enabled in production.
ALLOW_LOCAL_TARGETS = IS_DEVELOPMENT and not IS_PRODUCTION

if APP_ENV not in {"development", "production"}:
    raise RuntimeError(
        "SITEGUARD_ENV must be either 'development' or 'production'."
    )