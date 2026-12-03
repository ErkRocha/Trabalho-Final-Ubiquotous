import logging
import time

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

log = logging.getLogger("api-python")


class Base(DeclarativeBase):
    pass


engine = create_engine(
    URL.create(
        "postgresql+psycopg2",
        username=config.DB_USER,
        password=config.DB_PASSWORD,
        host=config.DB_HOST,
        port=int(config.DB_PORT),
        database=config.DB_NAME,
    ),

    connect_args={"options": f"-csearch_path={config.DB_SCHEMA}"},
    pool_size=config.DB_POOL_SIZE,
    max_overflow=0,  # teto fixo de conexões por processo, para comparar com as outras APIs
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session():
    """Dependência do FastAPI: uma sessão por requisição."""
    with SessionLocal() as session:
        yield session


def init_db(tentativas: int = 30, espera: float = 2.0) -> None:
    """Cria o schema e a tabela se não existirem.

    Tenta de novo em caso de erro: cobre o Postgres ainda subindo e a corrida
    de várias réplicas/workers criando a mesma tabela ao mesmo tempo.
    """
    from . import models  # noqa: F401  (registra a tabela no Base.metadata)

    for n in range(1, tentativas + 1):
        try:
            with engine.begin() as conn:
                conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{config.DB_SCHEMA}"'))
            Base.metadata.create_all(engine)
            return
        except SQLAlchemyError as e:
            log.warning("init_db tentativa %d/%d falhou: %s", n, tentativas, e.__class__.__name__)
            time.sleep(espera)
    raise RuntimeError("não foi possível inicializar o banco")
