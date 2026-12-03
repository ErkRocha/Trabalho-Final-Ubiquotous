import os


def env(name: str, default: str) -> str:
    return os.environ.get(name, default)


DB_HOST = env("DB_HOST", "localhost")
DB_PORT = env("DB_PORT", "5432")
DB_NAME = env("DB_NAME", "usersdb")
DB_USER = env("DB_USER", "postgres")
DB_PASSWORD = env("DB_PASSWORD", "")
DB_SCHEMA = env("DB_SCHEMA", "api_py")
DB_POOL_SIZE = int(env("DB_POOL_SIZE", "20"))
