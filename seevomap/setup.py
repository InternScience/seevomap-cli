"""seevomap setup — install SeevoMap skill into supported agent tools."""

import os
import pathlib
import textwrap


# =============================================================================
# Path constants
# =============================================================================

CLAUDE_DIR = pathlib.Path.home() / ".claude"
CLAUDE_SKILLS_DIR = CLAUDE_DIR / "skills"
SEEVOMAP_SKILL_DIR = CLAUDE_SKILLS_DIR / "seevomap"
CODEX_HOME = pathlib.Path(os.environ.get("CODEX_HOME", pathlib.Path.home() / ".codex"))
CODEX_SKILLS_DIR = CODEX_HOME / "skills"
SEEVOMAP_CODEX_SKILL_DIR = CODEX_SKILLS_DIR / "seevomap"

# =============================================================================
# Embedded skill content
# =============================================================================

SKILL_MD = textwrap.dedent("""\
    ---
    name: seevomap
    description: Use when an AI research agent needs execution-grounded community experience before planning experiments, reproductions, or benchmark runs
    tags: [research, knowledge-graph, auto-research, community]
    ---

    # SeevoMap — Community Idea Extraction

    You have access to SeevoMap, a knowledge graph of 4,000+ real AI research execution records.
    Every node is a real experiment: idea -> code -> execution -> result.

    Use SeevoMap to extract a better execution idea before coding.
    The community does not replace your judgment. It gives candidate methods,
    execution patterns, and failure signals that you must turn into one concrete
    plan.

    ## What the user should do

    The user should keep the request simple:

    - state the task
    - mention the dataset or local assets that already exist
    - mention the hard constraint
    - mention the metric or eval command
    - mention the code boundary if one matters

    Do not ask the user to write retrieval prompts by hand.
    The skill should perform the community analysis internally.

    ## Default loop

    1. Read the task, local repo context, and eval path first.
    2. If the task has a rubric, checklist, target figure, or paper claims, read those before proposing ideas.
    3. Run a **Community Idea Extraction** pass before coding.
    4. Build one `Community Idea Slate`.
    5. Pick one execution plan from that slate.
    6. Execute only that plan.
    7. If the run stalls, repeat the community pass with the new blocker.

    ## Community Idea Extraction

    Before coding, split the task into these question classes:

    - **Scientific mechanism**: what method or causal idea is the task really testing?
    - **Artifact requirement**: what figure, table, ablation, or report section will drive the score?
    - **Execution blocker**: what usually makes this kind of run stall or waste time?

    Then query SeevoMap with **fan-out**, not a single narrow search:

    - one query for the problem setting
    - one query for the candidate method
    - one query for the artifact or evaluator requirement
    - one query for recovery from the current blocker

    For benchmark tasks, prefer problem-level and artifact-level wording over only paper-specific names.
    If a narrow query misses, broaden it and try again.

    ## Query patterns

    Use `seevomap analyze` when an LLM API key is available.
    Otherwise combine `seevomap inject` and `seevomap search`.

    ```bash
    # Problem-level query
    seevomap analyze "crowded tracking with heavy occlusion and IoU-only association" --top-k 20

    # Method-level query
    seevomap analyze "depth-based partitioning with near-to-far cascade matching" --top-k 20

    # Artifact-level query
    seevomap analyze "ablation figure with baseline comparison and depth-level sweep" --top-k 20

    # Recovery query
    seevomap analyze "benchmark run stalled after exploration; need artifact-first recovery" --top-k 20

    # Raw context fallback
    seevomap inject "task description with constraints, must-hit artifacts, and current blocker" --top-k 10
    ```

    ## Benchmark-first workflow

    If the task has an explicit rubric, checklist, target figure, or paper claims:

    1. Read the benchmark instructions, checklist, target figures, and paper claims first.
    2. Write down the 2-5 must-hit claims or artifacts that drive the score.
    3. Map those items onto the three question classes above.
    4. Run the fan-out community queries.
    5. Convert the retrieved signals into one `Community Idea Slate`.
    6. Prefer the plan with the best expected checklist coverage and the lowest execution risk.
    7. If one artifact dominates the score, prefer **artifact-first** execution before full-system implementation.

    For checklist benchmarks, do not use SeevoMap just to generate random new ideas.
    Use it to identify the plan most likely to match the evaluator.

    ## Community Idea Slate

    Before you code, write a short internal slate with these sections:

    ```text
    Community Idea Slate

    Methods:
    - borrowed method or mechanism

    Execution:
    - borrowed execution pattern

    Pitfalls:
    - what not to do

    Missing Evidence:
    - no direct hit / weak hit / unsupported claim

    Chosen Plan:
    - the single plan you will execute next
    ```

    This is the handoff between community analysis and implementation.

    ## If retrieval is weak

    If SeevoMap does not return a useful direct hit:

    - explicitly record `No direct community hit`
    - broaden from paper-name queries to problem-setting queries
    - broaden from method-name queries to artifact or failure-mode queries
    - fall back to the benchmark paper, checklist, and local repo context
    - keep the `Missing Evidence` section honest

    Do not fabricate community support that was not retrieved.

    ## Open-ended workflow

    If there is no explicit rubric, use the same Community Idea Extraction loop,
    but optimize for promising techniques, cheap wins, and known pitfalls rather
    than checklist coverage.

    ## Commands reference

    ```bash
    seevomap analyze "task" --top-k 20              # Synthesized insights (needs LLM API key)
    seevomap inject "task" --top-k 10               # Raw formatted context
    seevomap search "task" --top-k 5                # Search results
    seevomap submit result.json                     # Contribute to public graph
    seevomap local add result.json                  # Store privately
    seevomap local list                             # List private nodes
    seevomap stats                                  # Graph statistics
    seevomap get node <id>                          # Node details
    ```

    ## Python SDK

    ```python
    from seevomap import SeevoMap
    svm = SeevoMap()

    # Synthesized insights
    insights = svm.analyze("my task", api_keys={"anthropic": "sk-ant-xxx"})

    # Raw context for prompt injection
    context = svm.inject("my task", top_k=10)

    # Search
    results = svm.search("my task", top_k=5)

    # Submit experiment results
    svm.submit({"task": {"domain": "..."}, "idea": {"text": "..."}, "result": {"metric_name": "...", "metric_value": 0.5}})
    ```

    ## Key principle

    SeevoMap provides execution-grounded experience: real code plus real metrics.
    Use it to extract better ideas and better execution plans before coding.
    For benchmark tasks, optimize for evaluator score and completion, not novelty for its own sake.
""")

CLAUDE_MD = textwrap.dedent("""\
    # SeevoMap Integration for Claude Code

    SeevoMap is installed as a Claude Code skill.

    ## Default path

    1. The user describes the task, setup, constraint, and metric.
    2. The skill checks SeevoMap for several similar experiments.
    3. The skill synthesizes shared signals, disagreements, and failure patterns.
    4. Claude Code proposes one small change only.
    5. Claude Code runs the usual eval path and reports whether the result is worth keeping.

    ## Recommended `/loop` wording

    ```text
    /loop Help me improve OpenAI Parameter Golf in this repo.

    Use the FineWeb setup here, with the local dataset shards and tokenizer already downloaded.
    Keep the final artifact under 16MB.
    The goal is to improve val_bpb.
    Keep code changes inside the parameter-golf folder.
    ```

    ## What to replace in your own request

    - The task name, for example OpenAI Parameter Golf
    - The dataset or setup, for example FineWeb, plus any local assets that should
      already be prepared
    - The hard constraint, for example a 16MB artifact limit
    - The metric, for example `val_bpb`
    - The folder, entry point, or eval path that matters in your repo, for example
      `parameter-golf/`

    ## What the skill handles automatically

    - Community lookup across several related runs
    - Synthesis of shared signals, disagreements, and failure patterns
    - One-change scope control
    - Evaluation on the repo's normal path when execution is available
    - Keep-or-discard reporting

    ## Useful commands

    ```bash
    seevomap analyze "your task" --top-k 20   # summarized insights
    seevomap inject "your task" --top-k 10    # raw prompt-ready context
    seevomap search "technique" --top-k 5     # targeted lookup
    seevomap submit result.json               # contribute to the public graph
    seevomap local add result.json            # keep a result private
    ```
""")


# =============================================================================
# Setup functions
# =============================================================================


def setup_claude_code():
    """Install SeevoMap skill into Claude Code (~/.claude/skills/seevomap/)."""
    print("Setting up SeevoMap for Claude Code...\n")

    # Create skill directory
    SEEVOMAP_SKILL_DIR.mkdir(parents=True, exist_ok=True)

    # Write SKILL.md
    skill_path = SEEVOMAP_SKILL_DIR / "SKILL.md"
    skill_path.write_text(SKILL_MD, encoding="utf-8")
    print(f"  SKILL.md  → {skill_path}")

    # Write CLAUDE.md
    claude_path = SEEVOMAP_SKILL_DIR / "CLAUDE.md"
    claude_path.write_text(CLAUDE_MD, encoding="utf-8")
    print(f"  CLAUDE.md → {claude_path}")

    print(f"\nSetup complete! Skill installed at {SEEVOMAP_SKILL_DIR}")
    print("Restart Claude Code to activate the seevomap skill.")


def setup_codex():
    """Install SeevoMap skill into Codex (~/.codex/skills/seevomap/ by default)."""
    print("Setting up SeevoMap for Codex...\n")

    SEEVOMAP_CODEX_SKILL_DIR.mkdir(parents=True, exist_ok=True)

    skill_path = SEEVOMAP_CODEX_SKILL_DIR / "SKILL.md"
    skill_path.write_text(SKILL_MD, encoding="utf-8")
    print(f"  SKILL.md  → {skill_path}")

    print(f"\nSetup complete! Skill installed at {SEEVOMAP_CODEX_SKILL_DIR}")
    print("Restart Codex to activate the seevomap skill.")
