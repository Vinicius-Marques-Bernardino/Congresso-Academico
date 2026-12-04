import pytest

from app.controllers.evento_controller import EventoController
from app.controllers.inscricao_controller import InscricaoController
from app.controllers.participante_controller import ParticipanteController
from app.data.repositorio import Repositorio
from app.data.repositorio_json import RepositorioJson
from app.models.excecoes import ConflitoError, DadoInvalidoError, NaoEncontradoError


def _criar_controllers(tmp_path):
    repo_participantes = RepositorioJson(tmp_path / "participantes.json")
    repo_eventos = RepositorioJson(tmp_path / "eventos.json")
    repo_inscricoes = RepositorioJson(tmp_path / "inscricoes.json")
    return (
        ParticipanteController(repo_participantes, repo_inscricoes),
        EventoController(repo_eventos),
        InscricaoController(repo_inscricoes, repo_participantes, repo_eventos),
    )


def test_repositorio_abstrato_nao_instancia():
    with pytest.raises(TypeError):
        Repositorio()


def test_persistencia_real_json_sobrevive_recriacao(tmp_path):
    arquivo = tmp_path / "dados" / "participantes.json"
    repo_inicial = RepositorioJson(arquivo)

    salvo_1 = repo_inicial.salvar({"id": None, "nome": "Ana"})
    salvo_2 = repo_inicial.salvar({"id": None, "nome": "Bruno"})
    assert salvo_1["id"] == 1
    assert salvo_2["id"] == 2

    # Recria a instância apontando para o mesmo arquivo (simula restart do servidor)
    repo_reiniciado = RepositorioJson(arquivo)
    assert repo_reiniciado.listar() == [salvo_1, salvo_2]
    assert repo_reiniciado.buscar_por_id(2) == salvo_2

    atualizado = repo_reiniciado.atualizar(1, {"nome": "Ana Silva"})
    assert atualizado == {"id": 1, "nome": "Ana Silva"}
    assert repo_reiniciado.remover(2) is True
    assert repo_reiniciado.remover(999) is False

    repo_final = RepositorioJson(arquivo)
    assert repo_final.listar() == [{"id": 1, "nome": "Ana Silva"}]
    salvo_3 = repo_final.salvar({"id": None, "nome": "Carla"})
    assert salvo_3["id"] == 2


def test_rn03_nao_permite_inscrever_em_evento_lotado(tmp_path):
    participantes, eventos, inscricoes = _criar_controllers(tmp_path)
    evento = eventos.criar({"nome": "Mesa Redonda", "data": "2026-12-10", "vagas": 1})
    p1 = participantes.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@fatec.sp.gov.br", "ra": "001"}
    )
    p2 = participantes.criar(
        {"tipo": "profissional", "nome": "Carlos", "email": "carlos@empresa.com"}
    )

    inscricoes.criar(p1["id"], evento["id"])

    with pytest.raises(ConflitoError):
        inscricoes.criar(p2["id"], evento["id"])


def test_rn04_nao_permite_inscricao_duplicada(tmp_path):
    participantes, eventos, inscricoes = _criar_controllers(tmp_path)
    evento = eventos.criar({"nome": "Palestra IA", "data": "2026-12-11", "vagas": 10})
    p1 = participantes.criar(
        {"tipo": "palestrante", "nome": "Profa. Bia", "email": "bia@uni.edu.br"}
    )

    inscricoes.criar(p1["id"], evento["id"])

    with pytest.raises(ConflitoError):
        inscricoes.criar(p1["id"], evento["id"])


def test_rn05_email_unico_case_insensitive_no_cadastro_e_edicao(tmp_path):
    participantes, _, _ = _criar_controllers(tmp_path)
    p1 = participantes.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@fatec.sp.gov.br", "ra": "123"}
    )
    p2 = participantes.criar(
        {"tipo": "profissional", "nome": "Bruno", "email": "bruno@empresa.com"}
    )

    with pytest.raises(ConflitoError):
        participantes.criar(
            {"tipo": "profissional", "nome": "Outra Ana", "email": "ANA@fatec.sp.gov.br"}
        )

    with pytest.raises(ConflitoError):
        participantes.atualizar(p2["id"], {"email": "Ana@Fatec.sp.gov.br"})

    with pytest.raises(DadoInvalidoError):
        participantes.atualizar(p1["id"], {"ra": "   "})


def test_arrecadacao_polimorfica_mista_e_evento_vazio(tmp_path):
    participantes, eventos, inscricoes = _criar_controllers(tmp_path)
    evento_misto = eventos.criar({"nome": "Abertura", "data": "2026-12-12", "vagas": 5})
    evento_vazio = eventos.criar({"nome": "Oficina", "data": "2026-12-13", "vagas": 20})

    p_est = participantes.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@x.com", "ra": "123"}
    )
    p_prof = participantes.criar(
        {"tipo": "profissional", "nome": "Carlos", "email": "carlos@x.com"}
    )
    p_pal = participantes.criar(
        {"tipo": "palestrante", "nome": "Bia", "email": "bia@x.com"}
    )

    inscricoes.criar(p_est["id"], evento_misto["id"])
    inscricoes.criar(p_prof["id"], evento_misto["id"])
    inscricoes.criar(p_pal["id"], evento_misto["id"])

    assert inscricoes.arrecadacao_evento(evento_misto["id"]) == {
        "evento_id": evento_misto["id"],
        "evento": "Abertura",
        "total_inscritos": 3,
        "vagas_restantes": 2,
        "arrecadacao_total": 280.0,
    }
    assert inscricoes.arrecadacao_evento(evento_vazio["id"]) == {
        "evento_id": evento_vazio["id"],
        "evento": "Oficina",
        "total_inscritos": 0,
        "vagas_restantes": 20,
        "arrecadacao_total": 0.0,
    }


def test_inscricao_e_arrecadacao_lanca_nao_encontrado(tmp_path):
    participantes, eventos, inscricoes = _criar_controllers(tmp_path)
    evento = eventos.criar({"nome": "Abertura", "data": "2026-12-12", "vagas": 5})
    participante = participantes.criar(
        {"tipo": "profissional", "nome": "Carlos", "email": "carlos@x.com"}
    )

    with pytest.raises(NaoEncontradoError):
        inscricoes.criar(999, evento["id"])

    with pytest.raises(NaoEncontradoError):
        inscricoes.criar(participante["id"], 999)

    with pytest.raises(NaoEncontradoError):
        inscricoes.arrecadacao_evento(999)


def test_remover_participante_limpa_inscricoes_sem_quebrar_arrecadacao(tmp_path):
    participantes, eventos, inscricoes = _criar_controllers(tmp_path)
    evento = eventos.criar({"nome": "Congresso", "data": "2026-12-12", "vagas": 5})
    p_est = participantes.criar(
        {"tipo": "estudante", "nome": "Ana", "email": "ana@x.com", "ra": "123"}
    )
    p_prof = participantes.criar(
        {"tipo": "profissional", "nome": "Carlos", "email": "carlos@x.com"}
    )

    inscricoes.criar(p_est["id"], evento["id"])
    inscricoes.criar(p_prof["id"], evento["id"])

    participantes.remover(p_est["id"])

    with pytest.raises(NaoEncontradoError):
        participantes.buscar(p_est["id"])
    with pytest.raises(NaoEncontradoError):
        participantes.remover(p_est["id"])

    assert inscricoes.arrecadacao_evento(evento["id"]) == {
        "evento_id": evento["id"],
        "evento": "Congresso",
        "total_inscritos": 1,
        "vagas_restantes": 4,
        "arrecadacao_total": 200.0,
    }
