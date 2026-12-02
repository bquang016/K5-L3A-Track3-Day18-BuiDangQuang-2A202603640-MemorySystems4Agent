from __future__ import annotations

from pathlib import Path
from dataclasses import replace

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import CompactMemoryManager, UserProfileStore


def make_config(tmp_path: Path):
    """Use isolated state and a small threshold to exercise compaction."""
    return replace(load_config(tmp_path), state_dir=tmp_path / "state",
                   compact_threshold_tokens=80, compact_keep_messages=2, live_mode=False)


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    """Read the same profile through a new store, with first-only replacement."""
    store = UserProfileStore(tmp_path / "profiles")
    assert store.read_text("person") == ""
    store.write_text("person", "Bến Tre và Bến Tre")
    store.write_text("other", "Lâm Đồng")
    assert store.edit_text("person", "Bến Tre", "Bắc Giang") is True
    assert UserProfileStore(store.root_dir).read_text("person") == "Bắc Giang và Bến Tre"
    assert store.edit_text("person", "không tồn tại", "x") is False
    assert store.read_text("other") == "Lâm Đồng"


def test_compact_trigger(tmp_path: Path) -> None:
    """Keep exact recent messages and an earlier fact after repeated compaction."""
    config = make_config(tmp_path)
    memory = CompactMemoryManager(config.compact_threshold_tokens, config.compact_keep_messages)
    messages = ["Mình tên là Bảo Linh."] + [f"Ngữ cảnh {index}. " * 50 for index in range(8)]
    for message in messages:
        memory.append("long", "user", message)
    context = memory.context("long")
    assert context["messages"] == [{"role": "user", "content": text} for text in messages[-2:]]
    assert "Bảo Linh" in context["summary"]
    assert context["compactions"] >= 2
    assert memory.compaction_count("other") == 0


def test_cross_session_recall(tmp_path: Path) -> None:
    """A new Advanced instance remembers; a fresh Baseline thread does not."""
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    for agent in (baseline, advanced):
        agent.reply("person", "old", "Mình tên là Bảo Linh. Mình ở Bến Tre.")
    assert "Bảo Linh" in baseline.reply("person", "old", "Mình tên gì?")["response"]
    assert "Bảo Linh" not in baseline.reply("person", "new", "Mình tên gì?")["response"]
    restarted = AdvancedAgent(config, force_offline=True)
    answer = restarted.reply("person", "new", "Mình tên gì và đang ở đâu?")["response"]
    assert "Bảo Linh" in answer and "Bến Tre" in answer
    assert "Bảo Linh" not in restarted.reply("other", "new", "Mình tên gì?")["response"]


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    """Compare identical input while verifying that Advanced retained a fact."""
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    messages = ["Mình tên là Bảo Linh."] + [f"Bối cảnh hệ thống {index}. " * 40 for index in range(24)]
    for agent in (baseline, advanced):
        for message in messages:
            agent.reply("person", "long", message)
        assert "Bảo Linh" in agent.reply("person", "long", "Mình tên gì?")["response"]
    assert advanced.compaction_count("long") > 0
    assert 0 < advanced.prompt_token_usage("long") < baseline.prompt_token_usage("long")
