"""vista di ricerca con salto di categoria

Revision ID: 6acc7949844d
Revises: bf064a5dbdc4
Create Date: 2026-11-30 20:51:58.728973
"""

from collections.abc import Sequence

from alembic import op

revision: str = "6acc7949844d"
down_revision: str | None = "bf064a5dbdc4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Vista di ricerca: come nella revisione bf064a5dbdc4, più la probabilità di salto di
# categoria (player_score.promotion_prob). Testo copiato: una migrazione non cambia nel tempo.
PLAYER_SEARCH = """
CREATE MATERIALIZED VIEW player_search AS
WITH current AS (
  SELECT model_version FROM player_score ORDER BY computed_at DESC LIMIT 1
),
lens AS (
  SELECT g.player_id, g.season_id, g.goal_code, g.status, g.score, g.ci_low, g.ci_high,
         g.reliability, g.components
  FROM player_goal_score g JOIN current c ON c.model_version = g.model_version
)
SELECT
  ps.player_id, ps.season_id, se.label AS season_label, se.start_date AS season_start,
  p.first_name, p.last_name, p.birth_date, p.nationalities, p.foot, p.height_cm,
  p.primary_position AS position, ps.components->>'macro' AS macro,
  (ps.components->>'age')::float AS age,
  EXISTS (SELECT 1 FROM country co WHERE co.code = ANY(p.nationalities) AND co.is_eu) AS is_eu,
  (ps.data_used->>'competition_id')::int AS competition_id, comp.name AS competition_name,
  comp.group_code, comp.level AS competition_level,
  team.id AS team_id, team.name AS team_name,
  (ps.data_used->>'minutes')::int AS minutes,
  ps.level, ps.talent_index, ps.reliability, ps.promotion_prob,
  (ps.components->>'level_pct')::float AS level_pct,
  (ps.components->>'minutes_share')::float AS minutes_share,
  gr.status AS growth_status, gr.score AS growth_score, gr.ci_low AS growth_ci_low,
  gr.ci_high AS growth_ci_high, gr.reliability AS growth_reliability,
  im.status AS impact_status, im.score AS impact_score, im.ci_low AS impact_ci_low,
  im.ci_high AS impact_ci_high, im.reliability AS impact_reliability,
  lo.status AS longevity_status, lo.score AS longevity_score, lo.ci_low AS longevity_ci_low,
  lo.ci_high AS longevity_ci_high, lo.reliability AS longevity_reliability,
  (lo.components->>'seasons_observed')::int AS seasons_observed,
  lower(p.first_name || ' ' || p.last_name) AS search_name
FROM player_score ps
JOIN current c ON c.model_version = ps.model_version
JOIN player p ON p.id = ps.player_id
JOIN season se ON se.id = ps.season_id
LEFT JOIN competition comp ON comp.id = (ps.data_used->>'competition_id')::int
LEFT JOIN LATERAL (
  SELECT st.team_id FROM player_season_stats st
  WHERE st.player_id = ps.player_id AND st.season_id = ps.season_id
  ORDER BY st.minutes DESC LIMIT 1
) pt ON true
LEFT JOIN team ON team.id = pt.team_id
LEFT JOIN lens gr ON gr.player_id = ps.player_id AND gr.season_id = ps.season_id
                 AND gr.goal_code = 'growth'
LEFT JOIN lens im ON im.player_id = ps.player_id AND im.season_id = ps.season_id
                 AND im.goal_code = 'impact'
LEFT JOIN lens lo ON lo.player_id = ps.player_id AND lo.season_id = ps.season_id
                 AND lo.goal_code = 'longevity'
"""
INDEXES = (
    "season_id, macro",
    "season_id, growth_score DESC NULLS LAST",
    "season_id, impact_score DESC NULLS LAST",
    "season_id, longevity_score DESC NULLS LAST",
    "season_id, level DESC NULLS LAST",
    "competition_id",
)


def _create(sql: str) -> None:
    op.execute("DROP MATERIALIZED VIEW IF EXISTS player_search")
    op.execute(sql)
    op.execute("CREATE UNIQUE INDEX ux_player_search ON player_search (player_id, season_id)")
    for cols in INDEXES:
        name = "ix_player_search_" + "_".join(c.split()[0] for c in cols.split(", "))
        op.execute(f"CREATE INDEX {name} ON player_search ({cols})")
    op.execute(
        "CREATE INDEX ix_player_search_season_promotion ON player_search "
        "(season_id, promotion_prob DESC NULLS LAST)"
    )


def upgrade() -> None:
    _create(PLAYER_SEARCH)


def downgrade() -> None:
    # torna alla vista senza la colonna (indice in più compreso nel DROP)
    _create(PLAYER_SEARCH.replace(" ps.promotion_prob,", ""))
