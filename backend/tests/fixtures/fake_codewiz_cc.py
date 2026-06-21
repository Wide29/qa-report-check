from __future__ import annotations

import os
import sys
from pathlib import Path


def main() -> int:
    stdin_prompt = sys.stdin.read().strip()
    env_task_root = os.getenv("BATCH_QA_AUDIT_TASK_ROOT", "")
    env_prompt = os.getenv("BATCH_QA_AUDIT_PROMPT", "")
    prompt = stdin_prompt or env_prompt
    exit_code = int(os.getenv("BATCH_QA_AUDIT_FAKE_EXIT_CODE", "0"))

    print(f"CWD: {Path.cwd()}")
    print(f"ARGV: {sys.argv[1:]}")
    print(f"ENV_TASK_ROOT: {env_task_root}")
    print(f"STDIN_PROMPT: {stdin_prompt}")
    print(f"ENV_PROMPT: {env_prompt}")
    print(f"PROMPT: {prompt}")
    print(f"PROMPT_SOURCE: {'stdin' if stdin_prompt else 'env'}")
    print("VERDICT: approve")
    sys.stderr.write("fake stderr line\n")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
