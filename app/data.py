import warnings
from functools import lru_cache

from requests import RequestException
from statsbombpy import sb
from statsbombpy.api_client import NoAuthWarning


class MatchNotFound(LookupError):
    pass


class DataUnavailable(RuntimeError):
    pass


def get_raw_match(match_id: int) -> list[dict]:
    """Retorna os eventos StatsBombPy no formato aninhado, em ordem cronológica."""
    if match_id < 1:
        raise ValueError("O ID da partida deve ser positivo.")
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=NoAuthWarning)
            events = sb.events(match_id=match_id, fmt="dict", creds={})
    except RequestException as exc:
        if exc.response is not None and exc.response.status_code == 404:
            raise MatchNotFound(f"Partida {match_id} indisponível no StatsBomb Open Data.") from exc
        raise DataUnavailable("Falha ao consultar o StatsBomb Open Data.") from exc
    if not events:
        raise MatchNotFound(f"Partida {match_id} sem eventos no StatsBomb Open Data.")
    return sorted(events.values(), key=lambda event: event["index"])


@lru_cache(maxsize=8)
def match_events(match_id: int) -> tuple[dict, ...]:
    """Mantém os eventos em memória. Consumidores tratam os registros como somente leitura."""
    return tuple(get_raw_match(match_id))
