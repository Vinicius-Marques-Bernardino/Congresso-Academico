from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.controllers.evento_controller import EventoController
from app.controllers.inscricao_controller import InscricaoController
from app.controllers.participante_controller import ParticipanteController
from app.data.repositorio_json import RepositorioJson
from app.models.excecoes import (
    ConflitoError,
    DadoInvalidoError,
    NaoEncontradoError,
)
from app.routes.evento_routes import router as evento_router
from app.routes.inscricao_routes import router as inscricao_router
from app.routes.participante_routes import router as participante_router

app = FastAPI(
    title="API Congresso Acadêmico",
    description="Sistema Orientado a Objetos para gerenciamento de Congresso Acadêmico.",
    version="1.0.0",
)

diretorio_dados = Path(__file__).resolve().parent / "app" / "data"
repo_participantes = RepositorioJson(diretorio_dados / "participantes.json")
repo_eventos = RepositorioJson(diretorio_dados / "eventos.json")
repo_inscricoes = RepositorioJson(diretorio_dados / "inscricoes.json")

app.state.participante_controller = ParticipanteController(
    repo_participantes,
    repo_inscricoes,
)
app.state.evento_controller = EventoController(repo_eventos)
app.state.inscricao_controller = InscricaoController(
    repo_inscricoes,
    repo_participantes,
    repo_eventos,
)


@app.exception_handler(NaoEncontradoError)
async def nao_encontrado_handler(
    request: Request, exc: NaoEncontradoError
) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ConflitoError)
async def conflito_handler(request: Request, exc: ConflitoError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(DadoInvalidoError)
async def dado_invalido_handler(
    request: Request, exc: DadoInvalidoError
) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


app.include_router(participante_router)
app.include_router(evento_router)
app.include_router(inscricao_router)
