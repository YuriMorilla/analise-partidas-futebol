from collections import Counter
from typing import Literal
from unicodedata import normalize

from .data import DataUnavailable, match_events
from .schemas import EventKind, MatchEvent, PlayerProfile, PlayerStats, Score

CARDS: dict[str, EventKind] = {
    "Yellow Card": "amarelo",
    "Second Yellow": "segundo_amarelo",
    "Red Card": "vermelho",
}
EVENT_LABELS: dict[EventKind, str] = {
    "gol": "Gol",
    "gol_contra": "Gol contra",
    "assistencia": "Assistência",
    "amarelo": "Cartão amarelo",
    "segundo_amarelo": "Segundo amarelo",
    "vermelho": "Cartão vermelho",
    "substituicao": "Substituição",
    "penalti_convertido": "Disputa · pênalti convertido",
    "penalti_perdido": "Disputa · pênalti perdido",
}
STAT_LABELS = {
    "passes": "Passes",
    "passes_completed": "Passes certos",
    "shots": "Finalizações",
    "tackles": "Desarmes tentados",
    "goals": "Gols",
    "assists": "Assistências",
}
Metric = Literal["passes", "passes_completed", "shots", "tackles", "goals", "assists"]
Period = Literal[1, 2, 3, 4, 5]


class PlayerNotFound(LookupError):
    pass


class AmbiguousPlayer(ValueError):
    pass


def _fold(text: str) -> str:
    return "".join(c for c in normalize("NFKD", text.casefold()) if not 0x300 <= ord(c) <= 0x36F)


def _clock(event: dict) -> float:
    hours, minutes, seconds = event["timestamp"].split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _card(event: dict) -> EventKind | None:
    for field in ("foul_committed", "bad_behaviour"):
        card = event.get(field, {}).get("card", {}).get("name")
        if card in CARDS:
            return CARDS[card]
    return None


class Match:
    def __init__(self, match_id: int, events: tuple[dict, ...]):
        self.id = match_id
        self.events = events
        teams = list(dict.fromkeys(e["team"]["name"] for e in events if e["type"]["name"] == "Starting XI"))
        if len(teams) != 2:
            raise DataUnavailable("Os dados da partida não identificam as duas equipes titulares.")
        self.teams = teams
        self.players: dict[int, tuple[str, str]] = {}
        for event in events:
            team = event["team"]["name"]
            player = event.get("player")
            if player and event["type"]["name"] not in {"Bad Behaviour", "Player On", "Player Off"}:
                self.players[player["id"]] = (player["name"], team)
            if event["type"]["name"] == "Substitution":
                replacement = event["substitution"]["replacement"]
                self.players[replacement["id"]] = (replacement["name"], team)
            for starter in event.get("tactics", {}).get("lineup", []):
                player = starter["player"]
                self.players[player["id"]] = (player["name"], team)

        goals = {
            event["id"]: event
            for event in events
            if event["period"] < 5 and event.get("shot", {}).get("outcome", {}).get("name") == "Goal"
        }
        self.assists = {
            event["id"]: goals[target]
            for event in events
            if (target := event.get("pass", {}).get("assisted_shot_id")) in goals
            and event["pass"].get("goal_assist")
        }
        self.highlights = self._highlights(goals)
        first, second = self.teams
        score = Counter(e.team for e in self.highlights if e.kind in {"gol", "gol_contra"})
        shootout = Counter(e.team for e in self.highlights if e.kind == "penalti_convertido")
        has_shootout = any(e["period"] == 5 and e["type"]["name"] == "Shot" for e in events)
        self.score = Score(
            first_team=first, second_team=second,
            first_goals=score[first], second_goals=score[second],
            first_shootout=shootout[first] if has_shootout else None,
            second_shootout=shootout[second] if has_shootout else None,
        )

    def _highlights(self, goals: dict[str, dict]) -> list[MatchEvent]:
        highlights = []
        against = [
            event for event in self.events if event["type"]["name"] == "Own Goal Against"
        ]
        mirrored = Counter(
            (event["period"], event["timestamp"], event["team"]["name"]) for event in against
        )
        for event in self.events:
            kind: EventKind | None = None
            event_type = event["type"]["name"]
            team = event["team"]["name"]
            related = None
            opponent = next((candidate for candidate in self.teams if candidate != team), None)
            if event["period"] == 5 and event_type == "Shot":
                outcome = event["shot"]["outcome"]["name"]
                kind = "penalti_convertido" if outcome == "Goal" else "penalti_perdido"
            elif event["id"] in goals:
                kind = "gol"
            elif event["id"] in self.assists:
                kind = "assistencia"
                related = self.assists[event["id"]]["player"]["name"]
            elif event_type == "Own Goal Against" and opponent:
                kind, team = "gol_contra", opponent
            elif event_type == "Own Goal For":
                mirror = (event["period"], event["timestamp"], opponent)
                if mirrored[mirror]:
                    mirrored[mirror] -= 1
                else:
                    kind = "gol_contra"
            elif event_type == "Substitution":
                kind = "substituicao"
                related = event["substitution"]["replacement"]["name"]
            else:
                kind = _card(event)
            if kind:
                highlights.append(MatchEvent(
                    kind=kind, team=team, period=event["period"], minute=event["minute"],
                    second=event["second"], player=event.get("player", {}).get("name"),
                    related_player=related,
                ))
        return highlights

    def player_id(self, name_or_id: str) -> int:
        query = _fold(name_or_id.strip())
        if query.isdecimal():
            player_id = int(query)
            if player_id in self.players:
                return player_id
        elif query:
            exact = [pid for pid, (name, _) in self.players.items() if _fold(name) == query]
            matches = exact or [pid for pid, (name, _) in self.players.items() if query in _fold(name)]
            if len(matches) == 1:
                return matches[0]
            if matches:
                options = ", ".join(f"{self.players[pid][0]} ({pid})" for pid in matches)
                raise AmbiguousPlayer(f"Nome ambíguo. Selecione um ID entre {options}.")
        raise PlayerNotFound(f"Jogador {name_or_id!r} não encontrado nesta partida.")

    def filter_events(self, kind: EventKind | None = None, period: Period | None = None) -> list[MatchEvent]:
        return [
            event for event in self.highlights
            if (kind is None or event.kind == kind) and (period is None or event.period == period)
        ]

    def statistics(self, period: Period | None = None) -> dict[int, PlayerStats]:
        counts: dict[int, Counter] = {player_id: Counter() for player_id in self.players}
        for event in self.events:
            event_period = event["period"]
            if event_period == 5 or (period is not None and event_period != period):
                continue
            player_id = event.get("player", {}).get("id")
            if player_id not in counts:
                continue
            stats = counts[player_id]
            kind = event["type"]["name"]
            if kind == "Pass":
                stats["passes"] += 1
                stats["passes_completed"] += int("outcome" not in event["pass"])
                stats["assists"] += int(event["id"] in self.assists)
            elif kind == "Shot":
                stats["shots"] += 1
                stats["goals"] += int(event["shot"]["outcome"]["name"] == "Goal")
            elif kind == "Duel" and event["duel"]["type"]["name"] == "Tackle":
                stats["tackles"] += 1
        return {pid: PlayerStats(**values) for pid, values in counts.items()}

    def _minutes(self, player_id: int) -> tuple[bool, float | None]:
        def starts(event: dict) -> bool:
            return event["type"]["name"] == "Starting XI" and any(
                entry["player"]["id"] == player_id for entry in event["tactics"]["lineup"]
            )

        started = any(starts(e) for e in self.events)
        ends = {
            e["period"]: _clock(e)
            for e in self.events if e["type"]["name"] == "Half End" and e["period"] < 5
        }

        # Somar a duração real dos períodos evita sobrepor os acréscimos.
        def elapsed(event: dict) -> float | None:
            earlier = range(1, event["period"])
            if any(period not in ends for period in earlier):
                return None
            return sum(ends[period] for period in earlier) + _clock(event)

        entered = 0.0 if started else None
        for e in self.events:
            if e["period"] == 5:
                break
            kind = e["type"]["name"]
            if kind == "Substitution" and e["substitution"]["replacement"]["id"] == player_id:
                entered = elapsed(e)
            if e.get("player", {}).get("id") == player_id and (
                kind == "Substitution" or _card(e) in {"vermelho", "segundo_amarelo"}
                or (kind == "Player Off" and e.get("player_off", {}).get("permanent"))
            ):
                if entered is None:
                    continue  # Uma expulsão no banco não encerra tempo em campo.
                exited = elapsed(e)
                return started, round(max(0, exited - entered) / 60, 1) if exited is not None else None

        last_period = max(e["period"] for e in self.events if e["period"] < 5)
        duration = sum(ends.values()) if all(p in ends for p in range(1, last_period + 1)) else None
        return started, round(max(0, duration - entered) / 60, 1) if duration is not None and entered is not None else None

    def profile(self, player_id: int) -> PlayerProfile:
        name, team = self.players[player_id]
        started, minutes = self._minutes(player_id)
        return PlayerProfile(
            match_id=self.id, player_id=player_id, name=name, team=team, started=started,
            minutes_played=minutes, stats=self.statistics()[player_id],
        )


def load_match(match_id: int) -> Match:
    return Match(match_id, match_events(match_id))
