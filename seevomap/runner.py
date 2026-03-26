"""seevomap run — autoresearch loop with SeevoMap community context injection.

Mirrors the weco run CLI pattern: specify source, eval command, metric, goal,
and number of steps.  Each iteration:

  1. (Optional) inject SeevoMap community context via --additional-instructions
  2. Call an LLM agent (claude / codex) to propose a code change
  3. git commit the change
  4. Run the eval command, parse the metric from stdout
  5. Compare with current best; keep or git reset --hard HEAD~1
  6. Log to results.tsv
"""

import os
import re
import shutil
import subprocess
import sys
import textwrap
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RunConfig:
    source: str
    eval_command: str
    metric: str
    goal: str = "minimize"
    steps: int = 10
    additional_instructions: str = ""
    agent: str = "claude"  # "claude" or "codex"
    model: Optional[str] = None
    log_file: str = "results.tsv"


@dataclass
class StepResult:
    step: int
    metric_value: Optional[float]
    status: str  # "keep", "discard", "crash"
    description: str


def _parse_metric(output: str, metric_name: str) -> Optional[float]:
    """Parse a metric value from command output.

    Looks for patterns like:
        metric_name: 1.234
        metric_name=1.234
        metric_name  1.234
    """
    patterns = [
        rf"^{re.escape(metric_name)}:\s*([\d.eE+-]+)",
        rf"^{re.escape(metric_name)}=\s*([\d.eE+-]+)",
        rf"^{re.escape(metric_name)}\s+([\d.eE+-]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, output, re.MULTILINE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


def _is_better(new_val: float, best_val: float, goal: str) -> bool:
    """Check if new_val is better than best_val given the optimization goal."""
    if goal in ("minimize", "min"):
        return new_val < best_val
    else:
        return new_val > best_val


def _init_results_log(log_file: str):
    """Create results.tsv with header if it doesn't exist."""
    if not os.path.exists(log_file):
        with open(log_file, "w") as f:
            f.write("step\t{metric}\tstatus\tdescription\n")


def _append_result(log_file: str, result: StepResult, metric_name: str):
    """Append a result row to the TSV log."""
    val = f"{result.metric_value:.6f}" if result.metric_value is not None else "N/A"
    with open(log_file, "a") as f:
        f.write(f"{result.step}\t{val}\t{result.status}\t{result.description}\n")


def _git_commit_hash() -> str:
    """Get the current short git commit hash."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
        ).decode().strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def _build_agent_prompt(config: RunConfig, step: int, best_value: Optional[float]) -> str:
    """Build the prompt for the LLM agent."""
    goal_word = "lower" if config.goal in ("minimize", "min") else "higher"
    best_info = f"Current best {config.metric}: {best_value:.6f}" if best_value is not None else "No baseline yet — run as-is first."

    prompt = textwrap.dedent(f"""\
        You are an autonomous ML researcher. You can ONLY modify {config.source}.

        Goal: achieve {goal_word} {config.metric}.
        {best_info}

        This is step {step}/{config.steps}. Run ONE experiment cycle:
        1. Read {config.source} and any results log
        2. {'Establish baseline by running as-is' if best_value is None else 'Propose one targeted change, git commit it'}
        3. Run: {config.eval_command} > run.log 2>&1
        4. Parse {config.metric} from run.log (grep "^{config.metric}:" run.log)
        5. If the run crashed, check run.log tail and log as crash
        6. If {config.metric} improved ({goal_word}), keep the commit
        7. Otherwise: git reset --hard HEAD~1
        Then stop — the harness will call you again for the next step.
    """)

    if config.additional_instructions:
        prompt += f"\nAdditional context:\n{config.additional_instructions}\n"

    return prompt


def run(config: RunConfig):
    """Execute the autoresearch loop."""
    print(f"SeevoMap Autoresearch Runner")
    print(f"  source:     {config.source}")
    print(f"  eval:       {config.eval_command}")
    print(f"  metric:     {config.metric} ({config.goal})")
    print(f"  steps:      {config.steps}")
    print(f"  agent:      {config.agent}")
    if config.additional_instructions:
        preview = config.additional_instructions[:100]
        print(f"  context:    {preview}{'...' if len(config.additional_instructions) > 100 else ''}")
    print()

    # Verify source file exists
    if not os.path.exists(config.source):
        print(f"Error: source file not found: {config.source}", file=sys.stderr)
        sys.exit(1)

    # Verify agent is available
    agent_cmd = config.agent
    if not shutil.which(agent_cmd) and agent_cmd not in ("claude", "codex"):
        print(f"Error: agent '{agent_cmd}' not found in PATH", file=sys.stderr)
        sys.exit(1)

    # Initialize log
    log_file = config.log_file
    _init_results_log(log_file)

    best_value: Optional[float] = None
    results: list[StepResult] = []

    for step in range(1, config.steps + 1):
        print(f"{'='*60}")
        print(f"Step {step}/{config.steps}")
        print(f"{'='*60}")

        prompt = _build_agent_prompt(config, step, best_value)

        # Call the agent
        try:
            if config.agent == "claude":
                cmd = ["claude", "--print", "--prompt", prompt]
                if config.model:
                    cmd.extend(["--model", config.model])
            elif config.agent == "codex":
                cmd = ["codex", "exec"]
                if config.model:
                    cmd.extend(["-m", config.model])
                cmd.extend(["--dangerously-bypass-approvals-and-sandbox", prompt])
            else:
                cmd = [config.agent, prompt]

            print(f"  Running {config.agent}...")
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=1800,  # 30 min timeout per step
            )
            agent_output = proc.stdout + proc.stderr

        except subprocess.TimeoutExpired:
            print(f"  Agent timed out (30min)")
            result = StepResult(step, None, "crash", "agent timeout")
            results.append(result)
            _append_result(log_file, result, config.metric)
            continue
        except FileNotFoundError:
            print(f"  Error: {config.agent} not found. Install it first.", file=sys.stderr)
            sys.exit(1)

        # Try to parse metric from run.log (if agent created it)
        metric_value = None
        if os.path.exists("run.log"):
            with open("run.log", "r") as f:
                run_output = f.read()
            metric_value = _parse_metric(run_output, config.metric)

        # Also try parsing from agent output
        if metric_value is None:
            metric_value = _parse_metric(agent_output, config.metric)

        if metric_value is not None:
            print(f"  {config.metric}: {metric_value:.6f}")

            if best_value is None:
                # First successful run — this is the baseline
                best_value = metric_value
                status = "keep"
                desc = "baseline"
                print(f"  Baseline established: {metric_value:.6f}")
            elif _is_better(metric_value, best_value, config.goal):
                best_value = metric_value
                status = "keep"
                desc = f"improved to {metric_value:.6f}"
                print(f"  Improvement! New best: {metric_value:.6f}")
            else:
                status = "discard"
                desc = f"no improvement ({metric_value:.6f} vs best {best_value:.6f})"
                print(f"  No improvement. Discarding.")
        else:
            status = "crash"
            desc = "metric not found in output"
            print(f"  Could not parse {config.metric} from output")

        result = StepResult(step, metric_value, status, desc)
        results.append(result)
        _append_result(log_file, result, config.metric)

    # Final summary
    print(f"\n{'='*60}")
    print(f"Run complete: {config.steps} steps")
    if best_value is not None:
        print(f"Best {config.metric}: {best_value:.6f}")
    kept = sum(1 for r in results if r.status == "keep")
    crashed = sum(1 for r in results if r.status == "crash")
    print(f"Kept: {kept}, Discarded: {config.steps - kept - crashed}, Crashed: {crashed}")
    print(f"Log: {log_file}")
    print(f"{'='*60}")
