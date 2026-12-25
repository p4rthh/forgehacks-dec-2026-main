"""Upload the training rows to Adaption and print its recommended settings.

    pip install adaption
    python -m warning_model.train.plan                        # uploads, then asks
    python -m warning_model.train.plan --dataset-id ID        # asks about an upload

Needs ADAPTION_API_KEY. It starts no training run: nothing here spends on training.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

from warning_model.run import load_jsonl
from warning_model.train.overlap import TRAIN_SET

MODELS = ("Qwen/Qwen3.5-2B", "Qwen/Qwen3.5-4B")
IMPORT_POLLS = 60


def upload(client) -> str:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "samedeal_warning_sft.jsonl"
        path.write_text("".join(
            json.dumps({"prompt": row["prompt"], "completion": row["completion"]}, ensure_ascii=False) + "\n"
            for row in load_jsonl(TRAIN_SET)), encoding="utf-8")
        return client.datasets.upload_file(
            path, name="samedeal-warning-signs-sft", processing_mode="raw",
            column_mapping={"prompt": "prompt", "completion": "completion"}).dataset_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-id")
    args = parser.parse_args()

    from adaption import Adaption

    client = Adaption()
    dataset_id = args.dataset_id or upload(client)
    print("dataset", dataset_id)
    for _ in range(IMPORT_POLLS):
        status = client.datasets.get_status(dataset_id)
        if status.status == "failed":
            raise SystemExit("import failed")
        if status.row_count is not None:
            break
        time.sleep(5)
    else:
        raise SystemExit("import not finished; run again with --dataset-id")
    print("rows", status.row_count)
    for model in MODELS:
        advice = client.autoscientist.recommend_hyperparams(dataset_id=dataset_id, model=model)
        print(json.dumps(advice.model_dump(mode="json")))


if __name__ == "__main__":
    main()
