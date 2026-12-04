from abc import ABC, abstractmethod


class Repositorio(ABC):
    @abstractmethod
    def listar(self) -> list[dict]:
        pass

    @abstractmethod
    def buscar_por_id(self, id: int) -> dict | None:
        pass

    @abstractmethod
    def salvar(self, registro: dict) -> dict:
        pass

    @abstractmethod
    def atualizar(self, id: int, registro: dict) -> dict | None:
        pass

    @abstractmethod
    def remover(self, id: int) -> bool:
        pass
