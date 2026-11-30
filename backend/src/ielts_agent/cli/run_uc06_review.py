"""Interactive PostgreSQL-backed UC-06 review session.

Usage: python run_uc06_review.py <learner_id> [--limit 10] [--mode recall]
"""
from __future__ import annotations

import argparse

import psycopg

from ielts_agent.modules.srs.agent import SRSAgent
from ielts_agent.infrastructure.llm.config import Settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("learner_id")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--mode", choices=("recall", "flashcard", "multiple_choice"), default="recall")
    parser.add_argument("--thread-id", help="resume a paused session after restarting the process")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")

    settings = Settings.from_env()
    if not settings.database_url:
        parser.error("DATABASE_URL is required")
    with psycopg.connect(settings.database_url) as connection:
        learner_row = connection.execute(
            "SELECT id::text FROM learner WHERE id::text = %s OR external_ref = %s",
            (args.learner_id, args.learner_id),
        ).fetchone()
    if learner_row is None:
        parser.error("Learner not found (pass UUID or ielts_synth external_ref such as L-0035)")
    learner_id = learner_row[0]
    agent = SRSAgent(settings)
    if args.thread_id:
        snapshot = agent._graph.get_state(agent._config(args.thread_id))
        if not snapshot.values or snapshot.values.get("learner_id") != learner_id:
            parser.error("Unknown session or session belongs to another learner")
        turn = agent._turn(args.thread_id)
        if turn["status"] != "awaiting_answer":
            parser.error("Thread does not have a pending answer")
        print(f"Resuming PostgreSQL checkpoint thread_id={args.thread_id}")
    else:
        due = agent.tools.get_due_cards(learner_id)
        cards = due["cards"][:args.limit]
        print(f"Due cards: {due['due_count']}; selected for this session: {len(cards)}")
        if not cards:
            print("No due cards. Try the prepared learner ending in 009, or check the due-date query.")
            return 0
        turn = agent.start_session(learner_id, card_ids=[c["id"] for c in cards], mode=args.mode)
        print(f"thread_id={turn['thread_id']}  (ghi lại để resume sau khi restart)")
    while turn["status"] == "awaiting_answer":
        card = turn.get("flashcard")
        if card:
            print(f"\n{card['word']} — {card['meaning']}\n{card.get('collocation', '')}\n{card.get('example', '')}")
            print("Self-rate with 0, 3, 4, or 5.")
        else:
            print(f"\nCard {turn['progress']['current']}/{turn['progress']['total']}: {turn['question']}")
            for i, choice in enumerate(turn.get("choices", []), 1):
                print(f"  {i}. {choice}")
        answer = input("Your answer (or 'skip'): ")
        if args.mode == "flashcard" and answer in {"0", "3", "4", "5"}:
            answer = "rating:" + answer
        elif args.mode == "multiple_choice" and answer.isdigit():
            answer = "choice:" + str(int(answer) - 1)
        turn = agent.submit_answer(turn["thread_id"], learner_id, answer)
        if turn.get("feedback"):
            feedback = turn["feedback"]
            print(f"Grade {feedback.get('quality')}/5 — {feedback.get('feedback')} — next due {feedback.get('next_due')}")

    print("\nSession summary:", turn.get("summary", {}))
    print("Progress and due dates are saved in PostgreSQL.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
