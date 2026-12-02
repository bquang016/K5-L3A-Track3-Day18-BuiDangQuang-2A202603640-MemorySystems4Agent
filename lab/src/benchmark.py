from __future__ import annotations

from dataclasses import dataclass, replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import unicodedata

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    """Load the provided UTF-8 JSON without changing its content or order."""
    conversations = path.read_text(encoding="utf-8-sig")
    data = json.loads(conversations)
    if not isinstance(data, list):
        raise ValueError("Expected a list of conversations")
    return data


def _matched_count(answer: str, expected: list[str]) -> int:
    answer = unicodedata.normalize("NFC", answer).casefold()
    return sum(unicodedata.normalize("NFC", item).casefold() in answer for item in expected)


def recall_points(answer: str, expected: list[str]) -> float:
    """All expected strings: 1; some: .5; none or no expectations: 0."""
    if not expected:
        return 0.0
    matched = _matched_count(answer, expected)
    return 1.0 if matched == len(expected) else 0.5 if matched else 0.0


def heuristic_quality(answer: str, expected: list[str]) -> float:
    """Quality proxy = 5 * fraction of expected strings present, not semantics."""
    return 5.0 * _matched_count(answer, expected) / len(expected) if expected else 0.0


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    """Train in order, recall immediately, and count every distinct thread.

    The caller supplies a fresh agent and suite state. Profiles remain available
    between conversations of this suite; expected strings stay in the scorer.
    """
    users = {conversation["user_id"] for conversation in conversations}
    initial_bytes = sum(agent.memory_file_size(user) for user in users)
    threads = []
    recall_scores = []
    quality_scores = []
    for index, conversation in enumerate(conversations):
        user_id = conversation["user_id"]
        training_thread = f"train:{index}"
        threads.append(training_thread)
        for message in conversation["turns"]:
            agent.reply(user_id, training_thread, message)
        for question_index, question in enumerate(conversation.get("recall_questions", [])):
            recall_thread = f"recall:{index}:{question_index}"
            threads.append(recall_thread)
            answer = agent.reply(user_id, recall_thread, question["question"])["response"]
            recall_scores.append(recall_points(answer, question["expected_contains"]))
            quality_scores.append(heuristic_quality(answer, question["expected_contains"]))
    return BenchmarkRow(
        agent_name=agent_name,
        agent_tokens_only=sum(agent.token_usage(thread) for thread in threads),
        prompt_tokens_processed=sum(agent.prompt_token_usage(thread) for thread in threads),
        recall_score=sum(recall_scores) / len(recall_scores) if recall_scores else 0.0,
        response_quality=sum(quality_scores) / len(quality_scores) if quality_scores else 0.0,
        memory_growth_bytes=sum(agent.memory_file_size(user) for user in users) - initial_bytes,
        compactions=sum(agent.compaction_count(thread) for thread in threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    """Format all six required metrics as a reusable Markdown table."""
    header = ["Agent", "Agent tokens only", "Prompt tokens processed",
              "Cross-session recall", "Response quality", "Memory growth (bytes)", "Compactions"]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for row in rows:
        cells = [row.agent_name, str(row.agent_tokens_only), str(row.prompt_tokens_processed),
                 f"{row.recall_score:.4f}", f"{row.response_quality:.4f}",
                 str(row.memory_growth_bytes), str(row.compactions)]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    """Run both agents on clean, isolated state for each offline suite."""
    config = load_config(Path(__file__).resolve().parents[2])
    for title, filename in [
        ("Standard benchmark", "conversations.json"),
        ("Long-context stress benchmark", "advanced_long_context.json"),
    ]:
        conversations = load_conversations(config.data_dir / filename)
        # Only remove our own generated temporary directory, never runtime state.
        with TemporaryDirectory(prefix="benchmark-", dir=config.state_dir) as temporary:
            rows = []
            for name, agent_class in [("Baseline", BaselineAgent), ("Advanced", AdvancedAgent)]:
                suite_config = replace(config, state_dir=Path(temporary) / name, live_mode=False)
                agent = agent_class(suite_config, force_offline=True)
                rows.append(run_agent_benchmark(name, agent, conversations, suite_config))
            turns = sum(len(conversation["turns"]) for conversation in conversations)
            recalls = sum(len(conversation.get("recall_questions", [])) for conversation in conversations)
            print(f"\n## {title}")
            print(f"Conversations: {len(conversations)}; training turns: {turns}; recall questions: {recalls}\n")
            print(format_rows(rows))


if __name__ == "__main__":
    main()
