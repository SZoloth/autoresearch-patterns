#!/usr/bin/env python3
"""Score prompt.txt + model.txt on the fixed held-out set. Stdlib only.

MODEL_CMD names the command that calls your model. It receives the full prompt
on stdin, must print the answer on stdout, and has {model} replaced with the
contents of model.txt. It runs without a shell.
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

CALL_TIMEOUT = 120


def normalize(text):
    return " ".join(text.lower().split())


def clean_label(text):
    return text.strip().strip(".`'\"*").lower()


def load_examples(path):
    lines = path.read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def ask(argv, prompt):
    try:
        result = subprocess.run(
            argv, input=prompt, capture_output=True, text=True, timeout=CALL_TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Error: model command failed: {error}")
    # A failed call is a crashed run, not a wrong answer.
    if result.returncode != 0:
        sys.exit(f"Error: model command exited {result.returncode}: {result.stderr.strip()}")
    return result.stdout


def main():
    command = os.environ.get("MODEL_CMD", "").strip()
    if not command:
        sys.exit("Error: set MODEL_CMD, e.g. export MODEL_CMD='claude -p --model {model}'")

    instructions = Path("prompt.txt").read_text().strip()
    model = Path("model.txt").read_text().strip()
    if len(model.split()) != 1 or model.startswith("-"):
        sys.exit("Error: model.txt must contain exactly one model name")

    examples = load_examples(Path("heldout.jsonl"))
    if not examples:
        sys.exit("Error: heldout.jsonl is empty")
    if any(normalize(e["input"]) in normalize(instructions) for e in examples):
        sys.exit("Error: prompt.txt contains a held-out example")

    argv = [part.replace("{model}", model) for part in shlex.split(command)]
    labels = sorted({e["label"] for e in examples})
    correct = dict.fromkeys(labels, 0)
    for example in examples:
        prompt = f"{instructions}\n\nTicket: {example['input']}\nLabel:"
        answer = clean_label(ask(argv, prompt))
        if answer == clean_label(example["label"]):
            correct[example["label"]] += 1

    # Only aggregates are printed, so individual held-out answers don't leak
    # into the logs the agent reads.
    print(f"model: {model}")
    for label in labels:
        total = sum(1 for e in examples if e["label"] == label)
        print(f"{label}: {correct[label]}/{total}")
    print(f"METRIC accuracy={100 * sum(correct.values()) / len(examples):.2f}")


if __name__ == "__main__":
    main()
