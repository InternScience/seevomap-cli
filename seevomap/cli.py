"""SeevoMap CLI — command-line interface for the AI Research Knowledge Graph."""

import argparse
import json
import sys

from seevomap.client import SeevoMap, SeevoMapError
from seevomap import formatter


def main():
    parser = argparse.ArgumentParser(
        prog="seevomap",
        description="SeevoMap — AI Research Knowledge Graph (BotResearchNet)",
    )
    parser.add_argument(
        "--endpoint", default=None,
        help="Custom SeevoMap Space URL (default: HuggingFace Space)",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # search
    p_search = subparsers.add_parser("search", help="Search related research experiences")
    p_search.add_argument("query", help="Task description to search for")
    p_search.add_argument("--top-k", type=int, default=10, help="Number of results (default: 10)")

    # inject
    p_inject = subparsers.add_parser("inject", help="Get formatted prompt context for agent injection")
    p_inject.add_argument("query", help="Task description")
    p_inject.add_argument("--top-k", type=int, default=10, help="Number of results (default: 10)")

    # get
    p_get = subparsers.add_parser("get", help="Get node details or map data")
    get_sub = p_get.add_subparsers(dest="get_type")
    p_get_node = get_sub.add_parser("node", help="Get a single node by ID")
    p_get_node.add_argument("node_id", help="Node ID")
    p_get_map = get_sub.add_parser("map", help="Download map.json")
    p_get_map.add_argument("-o", "--output", default="map.json", help="Output file (default: map.json)")

    # stats
    subparsers.add_parser("stats", help="Show graph statistics")

    # submit (to public graph)
    p_submit = subparsers.add_parser("submit", help="Submit experiment results to the PUBLIC graph (requires review)")
    p_submit.add_argument("file", nargs="?", help="JSON file with node data")
    p_submit.add_argument("--dir", help="Directory of JSON files to batch submit")

    # local (private nodes)
    p_local = subparsers.add_parser("local", help="Manage local private nodes (not uploaded)")
    local_sub = p_local.add_subparsers(dest="local_action")
    p_local_add = local_sub.add_parser("add", help="Add a node locally")
    p_local_add.add_argument("file", help="JSON file with node data")
    p_local_list = local_sub.add_parser("list", help="List local nodes")
    p_local_rm = local_sub.add_parser("remove", help="Remove a local node")
    p_local_rm.add_argument("node_id", help="Node ID to remove")

    # setup
    p_setup = subparsers.add_parser("setup", help="Install SeevoMap skill into an AI coding tool")
    setup_sub = p_setup.add_subparsers(dest="setup_tool")
    setup_sub.add_parser("claude-code", help="Install skill into Claude Code (~/.claude/skills/seevomap/)")
    setup_sub.add_parser("codex", help="Install skill into Codex (~/.codex/skills/seevomap/ or $CODEX_HOME/skills/seevomap/)")

    # run
    p_run = subparsers.add_parser("run", help="Run an autoresearch loop with SeevoMap context")
    p_run.add_argument("--source", required=True, help="Source file the agent modifies (e.g. train.py)")
    p_run.add_argument("--eval-command", required=True, help="Evaluation command (e.g. 'uv run train.py')")
    p_run.add_argument("--metric", required=True, help="Metric name to optimize (e.g. val_bpb)")
    p_run.add_argument("--goal", default="minimize", choices=["minimize", "min", "maximize", "max"],
                        help="Optimization direction (default: minimize)")
    p_run.add_argument("--steps", type=int, default=10, help="Number of iterations (default: 10)")
    p_run.add_argument("--additional-instructions", default="",
                        help="Extra context for the agent (use $(seevomap inject '...') for community context)")
    p_run.add_argument("--agent", default="claude", help="Agent CLI to use: claude or codex (default: claude)")
    p_run.add_argument("--model", default=None, help="LLM model override for the agent")
    p_run.add_argument("--log-file", default="results.tsv", help="Output TSV log file (default: results.tsv)")

    # review (maintainer)
    p_review = subparsers.add_parser("review", help="Review pending nodes (maintainer)")
    p_review.add_argument("--pending", action="store_true", help="List pending nodes")
    p_review.add_argument("--approve", metavar="ID", help="Approve a node")
    p_review.add_argument("--reject", metavar="ID", help="Reject a node")
    p_review.add_argument("--secret", default="", help="REVIEW_SECRET for authentication")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    svm = SeevoMap(endpoint=args.endpoint)

    try:
        if args.command == "search":
            results = svm.search(args.query, top_k=args.top_k)
            formatter.print_search_results(results)

        elif args.command == "inject":
            text = svm.inject(args.query, top_k=args.top_k)
            formatter.print_inject(text)

        elif args.command == "get":
            if args.get_type == "node":
                node = svm.get_node(args.node_id)
                formatter.print_node(node)
            elif args.get_type == "map":
                # Download map data - for now just note it's available on HF
                print(f"Map data available at: https://huggingface.co/datasets/akiwatanabe/seevomap-graph/resolve/main/map.json")
                print(f"Download: curl -L -o {args.output} https://huggingface.co/datasets/akiwatanabe/seevomap-graph/resolve/main/map.json")
            else:
                print("Usage: seevomap get node <id> | seevomap get map [-o file]")

        elif args.command == "stats":
            stats = svm.stats()
            formatter.print_stats(stats)

        elif args.command == "submit":
            if args.dir:
                import pathlib
                files = sorted(pathlib.Path(args.dir).glob("*.json"))
                if not files:
                    print(f"No JSON files found in {args.dir}")
                    sys.exit(1)
                for f in files:
                    with open(f, "r", encoding="utf-8") as fh:
                        node = json.load(fh)
                    result = svm.submit(node)
                    print(f"{f.name}: ", end="")
                    formatter.print_submit_result(result)
            elif args.file:
                with open(args.file, "r", encoding="utf-8") as f:
                    node = json.load(f)
                result = svm.submit(node)
                formatter.print_submit_result(result)
            else:
                print("Usage: seevomap submit <file.json> | seevomap submit --dir <directory>")
                sys.exit(1)

        elif args.command == "local":
            if args.local_action == "add":
                with open(args.file, "r", encoding="utf-8") as f:
                    node = json.load(f)
                node_id = svm.local_add(node)
                print(f"Added locally: {node_id} (stored in ~/.seevomap/nodes/)")
            elif args.local_action == "list":
                nodes = svm.local_list()
                if not nodes:
                    print("No local nodes. Use 'seevomap local add <file.json>' to add one.")
                else:
                    print(f"Local nodes: {len(nodes)}\n")
                    for n in nodes:
                        print(f"  [{n['id']}] {n['domain']} | {n['metric_name']}={n['metric_value']}")
                        print(f"           {n['idea'][:80]}")
                        print()
            elif args.local_action == "remove":
                if svm.local_remove(args.node_id):
                    print(f"Removed: {args.node_id}")
                else:
                    print(f"Not found: {args.node_id}")
            else:
                print("Usage: seevomap local add <file> | list | remove <id>")

        elif args.command == "setup":
            if args.setup_tool == "claude-code":
                from seevomap.setup import setup_claude_code
                setup_claude_code()
            elif args.setup_tool == "codex":
                from seevomap.setup import setup_codex
                setup_codex()
            else:
                print("Usage: seevomap setup claude-code | codex")
                sys.exit(1)

        elif args.command == "run":
            from seevomap.runner import run, RunConfig
            cfg = RunConfig(
                source=args.source,
                eval_command=args.eval_command,
                metric=args.metric,
                goal=args.goal,
                steps=args.steps,
                additional_instructions=args.additional_instructions,
                agent=args.agent,
                model=args.model,
                log_file=args.log_file,
            )
            run(cfg)

        elif args.command == "review":
            if args.pending:
                pending = svm.list_pending(secret=args.secret)
                formatter.print_pending(pending)
            elif args.approve:
                result = svm.review(args.approve, "approve", secret=args.secret)
                formatter.print_review_result(result)
            elif args.reject:
                result = svm.review(args.reject, "reject", secret=args.secret)
                formatter.print_review_result(result)
            else:
                print("Usage: seevomap review --pending | --approve <id> | --reject <id>")

    except SeevoMapError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
