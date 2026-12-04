import pytest

from app.controllers.evento_controller import EventoController
from app.controllers.inscricao_controller import InscricaoController
from app.controllers.participante_controller import ParticipanteController
from app.data.repositorio_json import RepositorioJson
from app.models.excecoes import ConflitoError, DadoInvalidoError, NaoEncontradoError


def _repositorios(tmp_path):
    return (
        RepositorioJson(tmp_path / "participantes.json"),
        RepositorioJson(tmp_path / "eventos.json"),
        RepositorioJson(tmp_path / "inscricoes.json"),
    )


def test_participante_controller_valida_email_unico_e_atualiza(tmp_path):
    repo_participantes, _, _ = _repositorios(tmp_path)
    controller = ParticipanteController(repo_participantes)
    participante = controller.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@example.com", "ra": "123"}
    )

    assert participante["id"] == 1
    assert controller.listar("estudante") == [participante]
    assert controller.atualizar(1, {"nome": "Ana Maria"})["nome"] == "Ana Maria"

    with pytest.raises(ConflitoError):
        controller.criar(
            {
                "tipo": "profissional",
                "nome": "Bia",
                "email": "ana@example.com",
            }
        )
    with pytest.raises(DadoInvalidoError):
        controller.listar("visitante")
    with pytest.raises(NaoEncontradoError):
        controller.buscar(99)


def test_participante_controller_rejeita_email_duplicado_ao_atualizar(tmp_path):
    repo_participantes, _, _ = _repositorios(tmp_path)
    controller = ParticipanteController(repo_participantes)
    controller.criar(
        {"tipo": "profissional", "nome": "Ana", "email": "ana@example.com"}
    )
    controller.criar(
        {"tipo": "profissional", "nome": "Bia", "email": "bia@example.com"}
    )

    with pytest.raises(ConflitoError):
        controller.atualizar(2, {"email": "ana@example.com"})


def test_evento_controller_cria_lista_e_busca(tmp_path):
    _, repo_eventos, _ = _repositorios(tmp_path)
    controller = EventoController(repo_eventos)
    evento = controller.criar(
        {"nome": "Congresso", "data": "2026-12-10", "vagas": 10}
    )

    assert evento == {
        "id": 1,
        "nome": "Congresso",
        "data": "2026-12-10",
        "vagas": 10,
    }
    assert controller.listar() == [evento]
    assert controller.buscar(1) == evento
    with pytest.raises(NaoEncontradoError):
        controller.buscar(99)


def test_inscricao_controller_rejeita_duplicada_e_evento_lotado(tmp_path):
    repo_participantes, repo_eventos, repo_inscricoes = _repositorios(tmp_path)
    participantes = ParticipanteController(repo_participantes)
    evento = EventoController(repo_eventos).criar(
        {"nome": "Congresso", "data": "2026-12-10", "vagas": 1}
    )
    primeiro = participantes.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@example.com", "ra": "123"}
    )
    segundo = participantes.criar(
        {
            "tipo": "profissional",
            "nome": "Bia",
            "email": "bia@example.com",
        }
    )
    inscricoes = InscricaoController(
        repo_inscricoes, repo_participantes, repo_eventos
    )

    assert inscricoes.criar(primeiro["id"], evento["id"])["id"] == 1
    with pytest.raises(ConflitoError):
        inscricoes.criar(primeiro["id"], evento["id"])
    with pytest.raises(ConflitoError):
        inscricoes.criar(segundo["id"], evento["id"])


def test_arrecadacao_evento_soma_valores_por_polimorfismo(tmp_path):
    repo_participantes, repo_eventos, repo_inscricoes = _repositorios(tmp_path)
    participantes = ParticipanteController(repo_participantes)
    evento = EventoController(repo_eventos).criar(
        {"nome": "Congresso", "data": "2026-12-10", "vagas": 3}
    )
    tipos = [
        {"tipo": "estudante", "nome": "Ana", "email": "ana@example.com", "ra": "123"},
        {"tipo": "profissional", "nome": "Bia", "email": "bia@example.com"},
        {"tipo": "palestrante", "nome": "Caio", "email": "caio@example.com"},
    ]
    inscricoes = InscricaoController(
        repo_inscricoes, repo_participantes, repo_eventos
    )
    for dados in tipos:
        participante = participantes.criar(dados)
        inscricoes.criar(participante["id"], evento["id"])

    assert inscricoes.arrecadacao_evento(evento["id"]) == {
        "evento_id": evento["id"],
        "evento": "Congresso",
        "total_inscritos": 3,
        "vagas_restantes": 0,
        "arrecadacao_total": 280.0,
    }


def test_remover_participante_remove_inscricoes_associadas(tmp_path):
    repo_participantes, repo_eventos, repo_inscricoes = _repositorios(tmp_path)
    participantes = ParticipanteController(repo_participantes, repo_inscricoes)
    evento = EventoController(repo_eventos).criar(
        {"nome": "Congresso", "data": "2026-12-10", "vagas": 5}
    )
    estudante = participantes.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@example.com", "ra": "123"}
    )
    profissional = participantes.criar(
        {"tipo": "profissional", "nome": "Bia", "email": "bia@example.com"}
    )
    inscricoes = InscricaoController(
        repo_inscricoes, repo_participantes, repo_eventos
    )
    inscricoes.criar(estudante["id"], evento["id"])
    inscricoes.criar(profissional["id"], evento["id"])

    participantes.remover(estudante["id"])

    assert inscricoes.arrecadacao_evento(evento["id"]) == {
        "evento_id": evento["id"],
        "evento": "Congresso",
        "total_inscritos": 1,
        "vagas_restantes": 4,
        "arrecadacao_total": 200.0,
    }


def test_participante_controller_atualizar_inexistente_mesmo_email_e_listar_todos(
    tmp_path,
):
    repo_participantes, _, _ = _repositorios(tmp_path)
    controller = ParticipanteController(repo_participantes)

    estudante = controller.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@example.com", "ra": "123"}
    )
    profissional = controller.criar(
        {"tipo": "profissional", "nome": "Bia", "email": "bia@example.com"}
    )

    assert controller.listar() == [estudante, profissional]

    atualizado = controller.atualizar(
        estudante["id"], {"nome": "Ana Paula", "email": "ANA@example.com"}
    )
    assert atualizado["nome"] == "Ana Paula"
    assert atualizado["email"] == "ANA@example.com"

    with pytest.raises(NaoEncontradoError):
        controller.atualizar(999, {"nome": "Fantasma"})
