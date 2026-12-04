import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest
import uvicorn

import main
from app.controllers.evento_controller import EventoController
from app.controllers.inscricao_controller import InscricaoController
from app.controllers.participante_controller import ParticipanteController
from app.data.repositorio_json import RepositorioJson


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _requisicao(
    base_url: str, method: str, path: str, body: dict | None = None
) -> tuple[int, object]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        return exc.code, (json.loads(raw) if raw else None)


@pytest.fixture()
def api_url(tmp_path):
    orig_participante = main.app.state.participante_controller
    orig_evento = main.app.state.evento_controller
    orig_inscricao = main.app.state.inscricao_controller

    repo_participantes = RepositorioJson(tmp_path / "participantes.json")
    repo_eventos = RepositorioJson(tmp_path / "eventos.json")
    repo_inscricoes = RepositorioJson(tmp_path / "inscricoes.json")

    main.app.state.participante_controller = ParticipanteController(
        repo_participantes, repo_inscricoes
    )
    main.app.state.evento_controller = EventoController(repo_eventos)
    main.app.state.inscricao_controller = InscricaoController(
        repo_inscricoes, repo_participantes, repo_eventos
    )

    porta = _porta_livre()
    config = uvicorn.Config(
        main.app, host="127.0.0.1", port=porta, log_level="error"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 5.0
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "Servidor uvicorn de teste não iniciou."

    try:
        yield f"http://127.0.0.1:{porta}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        main.app.state.participante_controller = orig_participante
        main.app.state.evento_controller = orig_evento
        main.app.state.inscricao_controller = orig_inscricao


def test_todos_os_endpoints_fluxo_completo_e_excecoes(api_url):
    # 1. POST /participantes (201, 422, 409)
    status, est = _requisicao(
        api_url,
        "POST",
        "/participantes",
        {
            "tipo": "estudante",
            "nome": "Ana",
            "email": "ana@fatec.sp.gov.br",
            "ra": "12345",
        },
    )
    assert status == 201
    assert est["valor_inscricao"] == 80.0

    status, prof = _requisicao(
        api_url,
        "POST",
        "/participantes",
        {"tipo": "profissional", "nome": "Carlos", "email": "carlos@empresa.com"},
    )
    assert status == 201
    assert prof["valor_inscricao"] == 200.0

    status, pal = _requisicao(
        api_url,
        "POST",
        "/participantes",
        {"tipo": "palestrante", "nome": "Bia", "email": "bia@uni.edu.br"},
    )
    assert status == 201
    assert pal["valor_inscricao"] == 0.0

    status, err = _requisicao(
        api_url,
        "POST",
        "/participantes",
        {"tipo": "estudante", "nome": "Sem RA", "email": "semra@fatec.sp.gov.br"},
    )
    assert status == 422 and "detail" in err

    status, err = _requisicao(
        api_url,
        "POST",
        "/participantes",
        {"tipo": "profissional", "nome": "Dup", "email": "ana@fatec.sp.gov.br"},
    )
    assert status == 409 and "detail" in err

    # 2. GET /participantes (200 sem filtro, 200 com filtro, 422 tipo inválido)
    status, todos = _requisicao(api_url, "GET", "/participantes")
    assert status == 200 and len(todos) == 3

    status, filtrados = _requisicao(api_url, "GET", "/participantes?tipo=estudante")
    assert status == 200 and len(filtrados) == 1 and filtrados[0]["id"] == est["id"]

    status, err = _requisicao(api_url, "GET", "/participantes?tipo=invalido")
    assert status == 422 and "detail" in err

    # 3. GET /participantes/{id} (200 e 404)
    status, encontrado = _requisicao(api_url, "GET", f"/participantes/{est['id']}")
    assert status == 200 and encontrado["email"] == "ana@fatec.sp.gov.br"

    status, err = _requisicao(api_url, "GET", "/participantes/999")
    assert status == 404 and "detail" in err

    # 4. PATCH /participantes/{id} (200, 404, 409, 422)
    status, atualizado = _requisicao(
        api_url, "PATCH", f"/participantes/{est['id']}", {"nome": "Ana Paula"}
    )
    assert status == 200 and atualizado["nome"] == "Ana Paula"

    status, err = _requisicao(api_url, "PATCH", "/participantes/999", {"nome": "X"})
    assert status == 404 and "detail" in err

    status, err = _requisicao(
        api_url,
        "PATCH",
        f"/participantes/{est['id']}",
        {"email": "carlos@empresa.com"},
    )
    assert status == 409 and "detail" in err

    status, err = _requisicao(
        api_url, "PATCH", f"/participantes/{est['id']}", {"ra": "   "}
    )
    assert status == 422 and "detail" in err

    # 5. POST /eventos (201 e 422) e 6. GET /eventos (200)
    status, err = _requisicao(
        api_url, "POST", "/eventos", {"nome": "Inválido", "data": "2026-10-10", "vagas": 0}
    )
    assert status == 422 and "detail" in err

    status, evento = _requisicao(
        api_url,
        "POST",
        "/eventos",
        {"nome": "Abertura", "data": "2026-10-15", "vagas": 3},
    )
    assert status == 201

    status, evento_lotado = _requisicao(
        api_url,
        "POST",
        "/eventos",
        {"nome": "Mini Workshop", "data": "2026-10-16", "vagas": 1},
    )
    assert status == 201

    status, eventos = _requisicao(api_url, "GET", "/eventos")
    assert status == 200 and len(eventos) == 2

    # 7. POST /inscricoes (201, 404, 409 duplicada, 409 lotado)
    for participante in (est, prof, pal):
        status, insc = _requisicao(
            api_url,
            "POST",
            "/inscricoes",
            {"participante_id": participante["id"], "evento_id": evento["id"]},
        )
        assert status == 201

    status, err = _requisicao(
        api_url, "POST", "/inscricoes", {"participante_id": 999, "evento_id": evento["id"]}
    )
    assert status == 404 and "detail" in err

    status, err = _requisicao(
        api_url, "POST", "/inscricoes", {"participante_id": est["id"], "evento_id": 999}
    )
    assert status == 404 and "detail" in err

    status, err = _requisicao(
        api_url,
        "POST",
        "/inscricoes",
        {"participante_id": est["id"], "evento_id": evento["id"]},
    )
    assert status == 409 and "detail" in err

    status, _ = _requisicao(
        api_url,
        "POST",
        "/inscricoes",
        {"participante_id": est["id"], "evento_id": evento_lotado["id"]},
    )
    assert status == 201

    status, err = _requisicao(
        api_url,
        "POST",
        "/inscricoes",
        {"participante_id": prof["id"], "evento_id": evento_lotado["id"]},
    )
    assert status == 409 and "detail" in err

    # 8. GET /eventos/{id}/arrecadacao (200 e 404)
    status, arrec = _requisicao(
        api_url, "GET", f"/eventos/{evento['id']}/arrecadacao"
    )
    assert status == 200
    assert arrec == {
        "evento_id": evento["id"],
        "evento": "Abertura",
        "total_inscritos": 3,
        "vagas_restantes": 0,
        "arrecadacao_total": 280.0,
    }

    status, err = _requisicao(api_url, "GET", "/eventos/999/arrecadacao")
    assert status == 404 and "detail" in err

    # 9. DELETE /participantes/{id} (204, 404 e arrecadação consistente após remoção)
    status, body = _requisicao(api_url, "DELETE", f"/participantes/{est['id']}")
    assert status == 204 and body is None

    status, err = _requisicao(api_url, "DELETE", f"/participantes/{est['id']}")
    assert status == 404 and "detail" in err

    status, arrec_pos = _requisicao(
        api_url, "GET", f"/eventos/{evento['id']}/arrecadacao"
    )
    assert status == 200
    assert arrec_pos["total_inscritos"] == 2
    assert arrec_pos["arrecadacao_total"] == 200.0
