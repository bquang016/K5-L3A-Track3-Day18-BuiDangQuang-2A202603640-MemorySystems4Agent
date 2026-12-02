"""Behavior and accounting checks for the offline CP2/CP3 agents."""

from dataclasses import replace

import pytest

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from memory_store import estimate_tokens


@pytest.mark.cp2
def test_baseline_prompt_counts_history_once_per_turn(config):
    agent = BaselineAgent(config, force_offline=True)
    first_message = "Mình tên là Bảo Linh."
    first = agent.reply("person", "one", first_message)
    second_message = "Mình tên gì?"
    second = agent.reply("person", "one", second_message)
    assert first["prompt_tokens"] == estimate_tokens(first_message)
    assert second["prompt_tokens"] == sum(map(estimate_tokens, [
        first_message, first["response"], second_message,
    ]))
    assert agent.prompt_token_usage("one") == first["prompt_tokens"] + second["prompt_tokens"]
    assert agent.token_usage("one") == sum(map(estimate_tokens, [
        first_message, first["response"], second_message, second["response"],
    ]))
    restarted = BaselineAgent(config, force_offline=True)
    assert "Bảo Linh" not in restarted.reply("person", "one", second_message)["response"]
    assert not list(config.state_dir.rglob("User.md"))


@pytest.mark.cp3
def test_advanced_prompt_counts_profile_and_current_message_once(config):
    config = replace(config, compact_threshold_tokens=10000)
    agent = AdvancedAgent(config, force_offline=True)
    message = "Mình tên là Bảo Linh."
    first = agent.reply("person", "one", message)
    profile_tokens = estimate_tokens(agent.profile_store.read_text("person"))
    assert first["prompt_tokens"] == profile_tokens + estimate_tokens(message)
    question = "Mình tên gì?"
    second = agent.reply("person", "one", question)
    assert second["prompt_tokens"] == profile_tokens + sum(map(estimate_tokens, [
        message, first["response"], question,
    ]))
    assert agent.prompt_token_usage("one") == first["prompt_tokens"] + second["prompt_tokens"]
    assert agent.token_usage("one") == sum(map(estimate_tokens, [
        message, first["response"], question, second["response"],
    ]))


@pytest.mark.cp3
@pytest.mark.parametrize("agent_type", [BaselineAgent, AdvancedAgent])
def test_same_thread_label_is_isolated_between_users(config, agent_type):
    agent = agent_type(config, force_offline=True)
    agent.reply("first", "shared", "Mình tên là Bảo Linh.")
    agent.reply("second", "shared", "Mình tên là Gia Hân.")
    first = agent.reply("first", "shared", "Mình tên gì?")["response"]
    second = agent.reply("second", "shared", "Mình tên gì?")["response"]
    assert "Bảo Linh" in first and "Gia Hân" not in first
    assert "Gia Hân" in second and "Bảo Linh" not in second
    assert agent.token_usage("unused") == agent.prompt_token_usage("unused") == 0
    assert agent.compaction_count("unused") == 0


@pytest.mark.cp3
def test_new_profile_correction_overrides_stale_old_thread(config):
    agent = AdvancedAgent(config, force_offline=True)
    agent.reply("person", "old", "Mình đang sống ở Bến Tre. Mình làm giáo viên.")
    agent.reply("person", "new", "Mình không còn ở Bến Tre, giờ mình chuyển sang sống ở Lâm Đồng.")
    agent.reply("person", "new", "Mình không còn làm giáo viên nữa, giờ chuyển sang kỹ sư dữ liệu.")
    profile_before_question = agent.profile_store.read_text("person")
    answer = agent.reply("person", "old", "Mình có sống ở Bến Tre và làm giáo viên không?")["response"]
    assert "Lâm Đồng" in answer
    # Ask explicitly for the profession too; never repeat an expired assertion.
    answer = agent.reply("person", "old", "Mình đang ở đâu và làm nghề gì?")["response"]
    assert "Lâm Đồng" in answer and "kỹ sư dữ liệu" in answer
    assert "Bến Tre" not in answer and "giáo viên" not in answer
    assert agent.profile_store.read_text("person") == profile_before_question
    restarted = AdvancedAgent(config, force_offline=True)
    assert restarted.reply("person", "fresh", "Mình đang ở đâu và làm nghề gì?")["response"] == answer


@pytest.mark.cp3
def test_recall_uses_compact_summary_when_profile_is_unavailable(config):
    agent = AdvancedAgent(config, force_offline=True)
    agent.reply("person", "one", "Mình tên là Bảo Linh.")
    for index in range(8):
        agent.reply("person", "one", (f"Bối cảnh kỹ thuật {index}. " * 30))
    context = agent.compact_memory.context(agent._thread_key("person", "one"))
    assert "Bảo Linh" in context["summary"]
    assert all("Bảo Linh" not in item["content"] for item in context["messages"])
    # Simulate a missing profile: the thread summary must still be usable.
    agent.profile_store.write_text("person", "")
    assert "Bảo Linh" in agent.reply("person", "one", "Mình tên gì?")["response"]


@pytest.mark.cp3
def test_compacted_prompt_accounts_for_summary(config):
    config = replace(config, compact_keep_messages=0)
    agent = AdvancedAgent(config, force_offline=True)
    message = "Một chủ đề dài về việc retry kết nối. " * 40
    result = agent.reply("person", "one", message)
    # Recreate the context present BEFORE the assistant was appended.
    from memory_store import CompactMemoryManager
    expected_memory = CompactMemoryManager(config.compact_threshold_tokens, 0)
    key = agent._thread_key("person", "one")
    expected_memory.append(key, "user", message)
    expected = expected_memory.context(key)
    assert expected["messages"] == []
    assert result["prompt_tokens"] == estimate_tokens(expected["summary"])
    assert agent.compaction_count("one") > 0


@pytest.mark.cp3
@pytest.mark.parametrize("agent_type", [BaselineAgent, AdvancedAgent])
def test_offline_replay_is_deterministic(config, agent_type):
    outputs = []
    for run in range(2):
        run_config = replace(config, state_dir=config.state_dir / str(run))
        # Even configured credentials/live mode must not override force_offline.
        run_config.live_mode = True
        agent = agent_type(run_config, force_offline=True)
        replies = [agent.reply("person", "one", message) for message in [
            "Mình tên là Bảo Linh.", "Mình tên gì?", "Mình ở Lâm Đồng.", "Mình đang ở đâu?",
        ]]
        outputs.append((replies, agent.token_usage("one"), agent.prompt_token_usage("one")))
    assert outputs[0] == outputs[1]
    assert all(reply["mode"] == "offline" for reply in outputs[0][0])
