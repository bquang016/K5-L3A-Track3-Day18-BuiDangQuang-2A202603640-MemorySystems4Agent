"""Scoring edge cases and state isolation beyond the fixed benchmark checks."""

from dataclasses import replace
import unicodedata

import pytest

from agent_advanced import AdvancedAgent
from benchmark import heuristic_quality, recall_points, run_agent_benchmark


pytestmark = pytest.mark.cp4


def test_quality_fraction_is_distinct_from_coarse_recall():
    expected = ["Lâm Đồng", "Rust", "trà sen", "mèo"]
    answer = unicodedata.normalize("NFD", "LÂM ĐỒNG")
    assert recall_points(answer, expected) == 0.5
    assert heuristic_quality(answer, expected) == 1.25
    assert heuristic_quality("", expected) == 0
    assert heuristic_quality("anything", []) == 0


def test_empty_suite_has_zero_metrics(config):
    row = run_agent_benchmark("Advanced", AdvancedAgent(config, force_offline=True), [], config)
    assert row.agent_tokens_only == row.prompt_tokens_processed == 0
    assert row.recall_score == row.response_quality == 0
    assert row.memory_growth_bytes == row.compactions == 0


def test_multiuser_memory_growth_and_clean_replay(config):
    conversations = [
        {"user_id": "one", "turns": ["Tôi tên là Bảo Linh."],
         "recall_questions": [{"question": "Nhắc lại tên tôi.", "expected_contains": ["Bảo Linh"]}]},
        {"user_id": "two", "turns": ["Tôi tên là Gia Hân."],
         "recall_questions": [{"question": "Nhắc lại tên tôi.", "expected_contains": ["Gia Hân"]}]},
    ]
    rows = []
    for index in range(2):
        clean_config = replace(config, state_dir=config.state_dir / str(index))
        agent = AdvancedAgent(clean_config, force_offline=True)
        row = run_agent_benchmark("Advanced", agent, conversations, clean_config)
        assert row.memory_growth_bytes == agent.memory_file_size("one") + agent.memory_file_size("two")
        assert row.recall_score == 1 and row.response_quality == 5
        rows.append(row)
    assert rows[0] == rows[1]
