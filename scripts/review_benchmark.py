"""Launch the standalone local pilot benchmark reviewer."""

import argparse
from pathlib import Path

from src.evaluation.review import ReviewSession, serve


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--corpus-root", type=Path, default=Path("data/research"))
    parser.add_argument("--records", type=Path, default=Path("data/research/reviews/pilot.json"))
    args = parser.parse_args()
    session = ReviewSession(
        Path("benchmarks/fastapi_pilot_v0.1.json"), args.corpus_root, args.records
    )
    serve(session, args.port)


if __name__ == "__main__":
    main()
