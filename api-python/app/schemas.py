from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator


class UserIn(BaseModel):
    """Corpo do POST e do PUT. Qualquer violação vira 400."""

    name: StrictStr
    email: StrictStr
    user: StrictStr
    password: StrictStr

    @field_validator("name", "email", "user")
    @classmethod
    def _sem_espacos_e_nao_vazio(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("não pode ser vazio")
        return v

    @field_validator("email")
    @classmethod
    def _email_com_arroba(cls, v: str) -> str:
        if "@" not in v:
            raise ValueError("e-mail inválido")
        return v

    @field_validator("password")
    @classmethod
    def _senha_nao_vazia(cls, v: str) -> str:
        if not v:
            raise ValueError("não pode ser vazia")
        return v


class UserOut(BaseModel):
    """Resposta: nunca inclui password."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    user: str = Field(validation_alias="username")
