import json
from pathlib import Path

from app.data.repositorio import Repositorio


class RepositorioJson(Repositorio):
    def __init__(self, caminho: str | Path) -> None:
        self._caminho = Path(caminho)
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        if not self._caminho.exists():
            self._gravar([])

    @property
    def caminho(self) -> Path:
        return self._caminho

    def _ler(self) -> list[dict]:
        with self._caminho.open("r", encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def _gravar(self, registros: list[dict]) -> None:
        with self._caminho.open("w", encoding="utf-8") as arquivo:
            json.dump(registros, arquivo, ensure_ascii=False, indent=2)

    def listar(self) -> list[dict]:
        return self._ler()

    def buscar_por_id(self, id: int) -> dict | None:
        for registro in self._ler():
            if registro.get("id") == id:
                return registro
        return None

    def salvar(self, registro: dict) -> dict:
        registros = self._ler()
        novo = dict(registro)
        if novo.get("id") is None:
            ids = [r["id"] for r in registros if r.get("id") is not None]
            novo["id"] = max(ids, default=0) + 1
        registros.append(novo)
        self._gravar(registros)
        return novo

    def atualizar(self, id: int, registro: dict) -> dict | None:
        registros = self._ler()
        for indice, atual in enumerate(registros):
            if atual.get("id") == id:
                atualizado = dict(registro)
                atualizado["id"] = id
                registros[indice] = atualizado
                self._gravar(registros)
                return atualizado
        return None

    def remover(self, id: int) -> bool:
        registros = self._ler()
        restantes = [r for r in registros if r.get("id") != id]
        if len(restantes) == len(registros):
            return False
        self._gravar(restantes)
        return True
