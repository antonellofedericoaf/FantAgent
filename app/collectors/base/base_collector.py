from abc import ABC, abstractmethod


class BaseCollector(ABC):

    @abstractmethod
    def collect(self, team_name: str):
        pass