import argparse
from pathlib import Path
import sys

import cv2

from .search import run


def main():
    if sys.argv[1:2] == ["studio"]:
        from .workbench import main as studio_main
        return studio_main(sys.argv[2:])

    parser = argparse.ArgumentParser(
        description="Compare inspection recipes and export a qualified CPU runner"
    )
    parser.add_argument(
        "dataset", type=Path, help="Folder containing fit, validation and test"
    )
    parser.add_argument(
        "--out", required=True, type=Path, help="Fresh directory for evidence"
    )
    parser.add_argument("--min-recall", default=0.90, type=float)
    parser.add_argument("--max-false", default=0.05, type=float)
    parser.add_argument(
        "--max-ms", default=25, type=float, help="Read, decode and score p95 limit"
    )
    parser.add_argument(
        "--binary-cutoff",
        default=127,
        type=int,
        help="Binary core intensity split (0–254)",
    )
    parser.add_argument(
        "--roi", nargs=4, type=int, metavar=("X", "Y", "WIDTH", "HEIGHT")
    )
    parser.add_argument(
        "--fiducial",
        action="append",
        type=int,
        nargs=4,
        metavar=("X", "Y", "W", "H"),
        help="Repeat for at least two fixed marks on the first good fit frame",
    )
    parser.add_argument(
        "--max-shift",
        type=int,
        default=8,
        help="Maximum translation in pixels per axis",
    )
    parser.add_argument(
        "--min-quality", type=float, default=0.85, help="Minimum correlation per mark"
    )
    parser.add_argument(
        "--encoder",
        type=Path,
        help="Trusted ONNX patch encoder from tools/export_encoder.py",
    )
    parser.add_argument(
        "--learned-only",
        action="store_true",
        help="Evaluate the learned baseline alone",
    )
    args = parser.parse_args()
    if args.learned_only and not args.encoder:
        parser.error("--learned-only requires --encoder")
    if args.fiducial is None and (args.max_shift != 8 or args.min_quality != 0.85):
        parser.error("Registration settings require --fiducial")
    limits = {key: getattr(args, key) for key in ("min_recall", "max_false", "max_ms")}
    try:
        report = run(
            args.dataset,
            args.out,
            limits,
            args.roi,
            args.binary_cutoff,
            fiducials=args.fiducial,
            max_shift=args.max_shift,
            min_quality=args.min_quality,
            encoder=args.encoder,
            learned_only=args.learned_only,
        )
    except (OSError, ValueError, KeyError, cv2.error) as error:
        parser.exit(1, f"Cannot complete evaluation: {error}\n")
    print(
        "Validation             Recall  False calls   Score p95 ms   Read + score p95 ms"
    )
    for row in report["trials"]:
        v = row["validation"]
        print(
            f"{row['name']:<22} {v['recall']:6.1%}  {v['false_call']:10.1%}  {v['p95_ms']:12.2f} {v['read_and_score_p95_ms']:20.2f}"
        )
    m = report["test"]
    print(
        f"{report['status']} · {report['method']} · test recall {m['recall']:.1%} · "
        f"false calls {m['false_call']:.1%} · score p95 {m['p95_ms']:.2f} ms · read + score p95 {m['read_and_score_p95_ms']:.2f} ms"
    )
    print(args.out / "index.html")
    if report["status"] != "QUALIFIED":
        print(
            "No export. Failed validation:",
            report["trials"][0]["failed"],
            "Failed test:",
            report["failed_test"],
        )
        return 2
    print(args.out / "runner.zip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
