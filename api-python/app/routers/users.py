from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import User
from ..schemas import UserIn, UserOut
from ..security import hash_password

router = APIRouter(prefix="/users")

INT4_MAX = 2**31 - 1 


def exigir_json(request: Request) -> None:
    """POST/PUT sem Content-Type: application/json -> 400 (contrato do projeto)."""
    tipo = request.headers.get("content-type", "")
    if not tipo.lower().startswith("application/json"):
        raise HTTPException(status_code=400, detail="Content-Type deve ser application/json")


def buscar(session: Session, id: str) -> User:
    """Id não numérico (ou fora do int4) é tratado como inexistente: 404."""
    if not id.isascii() or not id.isdigit() or not 0 < int(id) <= INT4_MAX:
        raise HTTPException(status_code=404, detail="usuário não encontrado")
    user = session.get(User, int(id))
    if user is None:
        raise HTTPException(status_code=404, detail="usuário não encontrado")
    return user

@router.post("", status_code=201, response_model=UserOut, dependencies=[Depends(exigir_json)])
def criar(dados: UserIn, session: Session = Depends(get_session)):
    user = User(
        name=dados.name,
        email=dados.email,
        username=dados.user,
        password=hash_password(dados.password),
    )
    session.add(user)
    session.commit()
    return user


@router.get("", response_model=list[UserOut])
def listar(session: Session = Depends(get_session)):
    return session.scalars(select(User).order_by(User.id)).all()


@router.get("/{id}", response_model=UserOut)
def obter(id: str, session: Session = Depends(get_session)):
    return buscar(session, id)


@router.put("/{id}", response_model=UserOut, dependencies=[Depends(exigir_json)])
def atualizar(id: str, dados: UserIn, session: Session = Depends(get_session)):
    user = buscar(session, id)
    user.name = dados.name
    user.email = dados.email
    user.username = dados.user
    user.password = hash_password(dados.password)
    session.commit()
    return user


@router.delete("/{id}", status_code=204)
def remover(id: str, session: Session = Depends(get_session)):
    session.delete(buscar(session, id))
    session.commit()
    return Response(status_code=204)
