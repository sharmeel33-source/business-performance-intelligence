"""Every KPI: SQL result must equal the independently computed Python value.

DAX results (if they have been produced) are checked too. Needs the pipeline to
have run once, because it downloads the UCI file and writes the forecast.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from generate_data import make_raw, simulate
from kpi_cases import CASES
from run_pipeline import DB, ROOT

DAX_FILE = ROOT / "tests" / "dax" / "dax_results.json"
DAX = json.loads(DAX_FILE.read_text(encoding="utf-8-sig")) if DAX_FILE.exists() else {}


@pytest.fixture(scope="session")
def db():
    if not DB.exists():
        pytest.fail("Run python src/run_pipeline.py first")
    return sqlite3.connect(DB)


@pytest.mark.parametrize("name,definition,expected,sql,dax", CASES, ids=[c[0] for c in CASES])
def test_sql_matches_independent_value(db, name, definition, expected, sql, dax):
    assert db.execute(sql).fetchone()[0] == pytest.approx(expected(), rel=1e-9)


@pytest.mark.skipif(not DAX, reason="DAX tests not run (needs Power BI Desktop)")
@pytest.mark.parametrize("name,definition,expected,sql,dax", CASES, ids=[c[0] for c in CASES])
def test_dax_matches_independent_value(name, definition, expected, sql, dax):
    assert DAX[name] == pytest.approx(expected(), rel=1e-9)


def test_generator_is_repeatable():
    first, errors_one = make_raw(simulate())
    second, errors_two = make_raw(simulate())
    assert errors_one == errors_two
    for name in first:
        assert first[name].equals(second[name]), name
