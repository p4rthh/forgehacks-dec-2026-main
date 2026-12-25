"""Add a LoRA adapter into a copy of the base weights, one tensor at a time.

    python -I merge_lora.py BASE_DIR ADAPTER_DIR OUT_DIR

W = W + (lora_B @ lora_A) * alpha / r, the same sum PEFT's merge_and_unload does.
Each changed tensor is rewritten in place in the copied shard, so memory stays small.
"""
import json
import shutil
import struct
import sys
from pathlib import Path

import torch
from safetensors import safe_open

base, adapter, out = (Path(arg) for arg in sys.argv[1:4])
config = json.loads((adapter / "adapter_config.json").read_text(encoding="utf-8"))
assert config["peft_type"] == "LORA"
for flag in ("use_rslora", "use_dora", "fan_in_fan_out", "modules_to_save", "rank_pattern", "alpha_pattern"):
    assert not config.get(flag), flag
assert config.get("bias", "none") == "none"
scale = config["lora_alpha"] / config["r"]

index = json.loads((base / "model.safetensors.index.json").read_text(encoding="utf-8"))["weight_map"]
lora = safe_open(adapter / "adapter_model.safetensors", framework="pt")
keys = set(lora.keys())
pairs = {}
for key in keys:
    if key.endswith(".lora_A.weight"):
        stem = key[: -len(".lora_A.weight")]
        assert stem + ".lora_B.weight" in keys, stem
        target = stem.removeprefix("base_model.model.") + ".weight"
        assert target in index, f"no base weight for {key}"
        pairs[target] = stem
assert len(pairs) * 2 == len(keys), "adapter holds something other than LoRA pairs"

out.mkdir(parents=True, exist_ok=False)
for item in base.iterdir():
    if item.is_file():
        shutil.copyfile(item, out / item.name)

changed, biggest = 0, 0.0
for shard in sorted(set(index.values())):
    with (out / shard).open("r+b") as handle:
        length = struct.unpack("<Q", handle.read(8))[0]
        header = json.loads(handle.read(length))
        for name, stem in pairs.items():
            if index[name] != shard:
                continue
            info = header[name]
            assert info["dtype"] == "BF16", info["dtype"]
            start, end = info["data_offsets"]
            handle.seek(8 + length + start)
            weight = torch.frombuffer(bytearray(handle.read(end - start)), dtype=torch.bfloat16).reshape(info["shape"])
            delta = (lora.get_tensor(stem + ".lora_B.weight").float() @ lora.get_tensor(stem + ".lora_A.weight").float()) * scale
            assert delta.shape == weight.shape, name
            merged = (weight.float() + delta).to(torch.bfloat16)
            biggest = max(biggest, (delta.norm() / weight.float().norm()).item())
            handle.seek(8 + length + start)
            handle.write(merged.view(torch.int16).numpy().tobytes())
            changed += int(not torch.equal(merged, weight))
print(f"{len(pairs)} LoRA pairs, {changed} weights changed, largest relative change {biggest:.4f}")
assert changed == len(pairs), "some weights did not change"
