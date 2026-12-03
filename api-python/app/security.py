import hashlib


def hash_password(password: str) -> str:
    """SHA-256 em hex minúsculo, igual às APIs Rust e C#.

    Função única de propósito: para trocar o algoritmo nas três APIs
    (ex.: bcrypt) basta mudar esta linha.
    """
    return hashlib.sha256(password.encode("utf-8")).hexdigest()
