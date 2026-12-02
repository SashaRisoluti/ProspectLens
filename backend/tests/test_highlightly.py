"""Provider Highlightly con risposte finte nella forma reale vista nel passo 0."""

from datetime import date, timedelta
from typing import Any

from prospectlens.providers.highlightly import HighlightlyProvider, HlTarget


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get(
        self, endpoint: str, params: dict[str, Any] | None = None, ttl: timedelta | None = None
    ) -> Any:
        self.calls.append(endpoint)
        if endpoint == "leagues":
            return {
                "data": [
                    {"id": 115669, "name": "Serie A"},
                    {"id": 831360, "name": "Serie C - Promotion - Play-offs"},
                ]
            }
        if endpoint == "matches":
            team = lambda i, n: {"id": i, "name": n}  # noqa: E731
            return {
                "data": [
                    {
                        "id": 1,
                        "round": "Regular Season - 3",
                        "date": "2026-09-14T18:45:00.000Z",
                        "homeTeam": team(10, "Pisa"),
                        "awayTeam": team(20, "AC Milan"),
                        "state": {"description": "Finished", "score": {"current": "1 - 2"}},
                    },
                    {
                        "id": 2,
                        "round": "Regular Season - 20",
                        "date": "2027-01-10T18:45:00.000Z",
                        "homeTeam": team(20, "AC Milan"),
                        "awayTeam": team(10, "Pisa"),
                        "state": {"description": "Not started", "score": {"current": None}},
                    },
                ],
                "pagination": {"totalCount": 2},
            }
        if endpoint == "box-score/1":

            def pl(pid: int, minutes: int, sub: bool, **st: float) -> dict[str, Any]:
                return {
                    "id": pid,
                    "position": "Defender",
                    "minutesPlayed": minutes,
                    "isSubstitute": sub,
                    "statistics": st,
                }

            return [
                {
                    "team": {"id": 10},
                    "players": [
                        pl(
                            100,
                            90,
                            False,
                            goalsScored=1,
                            passesKey=2,
                            tacklesTotal=3,
                            interceptionsTotal=1,
                        ),
                        pl(101, 0, True),
                    ],
                },
                {
                    "team": {"id": 20},
                    "players": [pl(200, 75, False, cardsYellow=1, expectedGoalsPrevented=0.3)],
                },
            ]
        if endpoint.startswith("players/"):
            return [
                {
                    "fullName": "Mario Rossi",
                    "profile": {
                        "fullName": "Mario Rossi",
                        "birthDate": "17/06/2003",
                        "foot": "left",
                        "height": "1,85\xa0m",
                        "position": {"main": "Centre-Back", "secondary": "Right-Back, Left-Back"},
                    },
                    "transfers": [
                        {
                            "to": "Pisa SC",
                            "from": "Ascoli",
                            "type": "loan",
                            "transferDate": "Aug 1, 2026",
                        }
                    ],
                }
            ]
        raise AssertionError(endpoint)


def test_highlightly_bundle() -> None:
    client = FakeClient()
    (b,) = HighlightlyProvider(client, [HlTarget(115669, 2026)], today=date(2026, 12, 2)).bundles()  # type: ignore[arg-type]
    assert (b.competition.name, b.competition.level, b.season.label) == ("Serie A", 1, "2026-27")
    assert [(x.matchday, x.home_goals, x.away_goals) for x in b.matches] == [
        (3, 1, 2),
        (20, None, None),
    ]
    assert "box-score/2" not in client.calls  # partita non giocata
    stats = {s.player_ext: s for s in b.stats}
    assert set(stats) == {"100", "200"}  # chi non è entrato non c'è
    assert stats["100"].stats["tackles_interceptions"] == 4 and stats["100"].starts == 1
    assert stats["200"].stats["goals_prevented"] == 0.3
    p = b.players[0]
    assert (p.birth_date, p.height_cm, p.primary_position, p.secondary_positions) == (
        date(2003, 6, 17),
        185,
        "CB",
        ("FB",),
    )
    assert b.transfers[0].type == "loan" and b.transfers[0].on == date(2026, 8, 1)
    assert b.data_types == {"results", "player_stats_basic", "player_stats_advanced"}
