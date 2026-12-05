#!/usr/bin/env python3
"""Score a rewrite pass against direct drafting with a blind pairwise judge.

LLM_CMD is a command that reads a prompt on stdin and prints the reply.
JUDGE_CMD optionally sets a different command for judging. Stdlib only.
"""

import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FINAL_MARKER = "FINAL"
VERDICTS = ("A", "B", "TIE")


def run_llm(command, prompt):
    """Send a prompt to an LLM command and return its reply."""
    # An empty working directory keeps agent CLIs from reading the experiment files.
    with tempfile.TemporaryDirectory() as workdir:
        reply = subprocess.run(
            shlex.split(command),
            input=prompt,
            capture_output=True,
            text=True,
            cwd=workdir,
        )
    if reply.returncode != 0:
        raise RuntimeError(f"LLM command exited {reply.returncode}: {reply.stderr.strip()}")
    if not reply.stdout.strip():
        raise RuntimeError("LLM command returned an empty reply")
    return reply.stdout.strip()


def final_text(reply):
    """Return the text after the last FINAL line, dropping the intermediate structure."""
    lines = reply.splitlines()
    for index in range(len(lines) - 1, -1, -1):
        if lines[index].strip() == FINAL_MARKER:
            text = "\n".join(lines[index + 1:]).strip()
            if text:
                return text
            break
    raise ValueError("variant reply has no text after a FINAL line")


def parse_verdict(reply):
    verdict = reply.strip().strip(".*\"'").upper()
    if verdict not in VERDICTS:
        raise ValueError(f"judge must answer A, B or TIE, got: {reply[:200]!r}")
    return verdict


def judge_pair(instructions, request, baseline, variant, ask_judge):
    """Return the variant's score for one request, judged in both orders."""
    score = 0.0
    for variant_label, first, second in (("A", variant, baseline), ("B", baseline, variant)):
        verdict = parse_verdict(ask_judge(
            f"{instructions}\n\nRequest:\n{request}\n\nText A:\n{first}\n\nText B:\n{second}\n"
        ))
        if verdict == "TIE":
            score += 0.5
        elif verdict == variant_label:
            score += 1.0
    return score / 2


def evaluate(directory, ask_writer, ask_judge):
    """Return one variant score per request in prompts.txt."""
    baseline_prompt, variant_prompt, judge_prompt, prompts = (
        (directory / name).read_text().strip()
        for name in ("baseline.txt", "variant.txt", "judge.txt", "prompts.txt")
    )
    requests = [line.strip() for line in prompts.splitlines() if line.strip()]
    if not requests:
        raise ValueError("prompts.txt has no requests")

    scores = []
    for request in requests:
        draft = ask_writer(f"{baseline_prompt}\n\nRequest:\n{request}\n")
        rewrite = final_text(ask_writer(
            f"{variant_prompt}\n\nRequest:\n{request}\n\nDraft:\n{draft}\n"
        ))
        scores.append(judge_pair(judge_prompt, request, draft, rewrite, ask_judge))
    return scores


def main():
    writer = os.environ.get("LLM_CMD", "").strip()
    if not writer:
        print("Error: set LLM_CMD to a command that reads a prompt on stdin", file=sys.stderr)
        return 1
    judge = os.environ.get("JUDGE_CMD", "").strip() or writer

    scores = evaluate(
        HERE,
        lambda prompt: run_llm(writer, prompt),
        lambda prompt: run_llm(judge, prompt),
    )
    for number, score in enumerate(scores, 1):
        print(f"request {number}: {score:.2f}")
    print(f"METRIC variant_win_rate={sum(scores) / len(scores):.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
