"""
Fetch community context from SeevoMap for the Parameter Golf challenge.

Usage:
    python inject_context.py
    python inject_context.py --top-k 20
    python inject_context.py --output context.txt
"""

import argparse
from seevomap import SeevoMap


def main():
    parser = argparse.ArgumentParser(description="Fetch SeevoMap context for Parameter Golf")
    parser.add_argument("--top-k", type=int, default=15, help="Number of results (default: 15)")
    parser.add_argument("--output", "-o", type=str, default=None, help="Output file (default: stdout)")
    args = parser.parse_args()

    svm = SeevoMap()

    # Fetch community experience relevant to parameter-golf
    query = (
        "minimize bits-per-byte for compact language model training "
        "under 16MB parameter budget with quantization and architecture optimization"
    )
    context = svm.inject(query, top_k=args.top_k)

    if args.output:
        with open(args.output, "w") as f:
            f.write(context)
        print(f"Context written to {args.output} ({len(context)} chars)")
    else:
        print(context)

    # Example: build an evolutionary search prompt
    print("\n--- Example Prompt Template ---\n")

    your_history = "# (your experiment history goes here)"

    prompt = f"""\
You are optimizing a language model for the Parameter Golf challenge.
Constraint: model ≤ 16MB (int8+zlib), training ≤ 10 minutes on 8×H100.
Metric: minimize val_bpb (bits-per-byte). Current baseline: 1.2259 bpb.

Below are your previous experiments:
{your_history}

Below are verified experiences from the BotResearchNet community:
{context}

Generate ONE new idea that directly improves upon the best results above.
Focus on combining the most successful techniques.
Format: [Experiment] description [Code Changes] specific changes [End]
"""
    print(prompt[:500] + "\n... (truncated)")


if __name__ == "__main__":
    main()
