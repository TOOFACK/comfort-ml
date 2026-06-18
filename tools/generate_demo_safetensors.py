from __future__ import annotations

import json
import struct
from pathlib import Path


def pack_f32(values: list[float]) -> bytes:
    return struct.pack(f"<{len(values)}f", *values)


def main() -> None:
    output_path = Path("artifacts/comfortnet_lite_demo.safetensors")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tensors = {
        "input_norm.mean": {
            "dtype": "F32",
            "shape": [8],
            "data": pack_f32([22.0, 45.0, 1.0, 0.0, 0.0, 600.0, 400.0, 0.0]),
        },
        "input_norm.scale": {
            "dtype": "F32",
            "shape": [8],
            "data": pack_f32([8.0, 20.0, 1.0, 1.0, 1.0, 1200.0, 1000.0, 60.0]),
        },
        "classifier.weight": {
            "dtype": "F32",
            "shape": [7, 8],
            "data": pack_f32(
                [
                    -0.8,
                    -0.2,
                    0.1,
                    0.0,
                    0.0,
                    -0.1,
                    0.0,
                    -0.05,
                    -0.4,
                    -0.1,
                    0.1,
                    0.0,
                    0.0,
                    -0.05,
                    0.0,
                    -0.02,
                    0.0,
                    0.0,
                    0.3,
                    0.0,
                    0.0,
                    0.0,
                    0.1,
                    0.0,
                    0.4,
                    0.1,
                    0.1,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    0.02,
                    0.8,
                    0.2,
                    0.1,
                    0.0,
                    0.0,
                    0.05,
                    0.0,
                    0.05,
                    0.1,
                    0.7,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    0.03,
                    0.0,
                    -0.6,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    -0.01,
                ]
            ),
        },
        "classifier.bias": {
            "dtype": "F32",
            "shape": [7],
            "data": pack_f32([-0.2, -0.1, 0.5, 0.1, -0.2, -0.15, -0.1]),
        },
    }

    header: dict[str, object] = {
        "__metadata__": {
            "model_name": "ComfortNet-Lite",
            "format_role": "demo_checkpoint",
            "status": "prototype",
            "note": "Synthetic weights for repository structure demo. Not a trained production model.",
        }
    }

    offset = 0
    raw_parts: list[bytes] = []
    for name, tensor in tensors.items():
        data = tensor["data"]
        start = offset
        end = start + len(data)
        header[name] = {
            "dtype": tensor["dtype"],
            "shape": tensor["shape"],
            "data_offsets": [start, end],
        }
        raw_parts.append(data)
        offset = end

    header_bytes = json.dumps(header, separators=(",", ":")).encode("utf-8")
    with output_path.open("wb") as f:
        f.write(struct.pack("<Q", len(header_bytes)))
        f.write(header_bytes)
        for part in raw_parts:
            f.write(part)

    print(output_path)


if __name__ == "__main__":
    main()
