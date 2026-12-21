"""Build the fixed RGB descriptor used by openinspect-localize. Training host only."""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
import torch.nn.functional as F
from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights


class Dense(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = mobilenet_v3_small(
            weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1
        ).features[:12]
        self.register_buffer(
            "mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        )
        self.register_buffer(
            "std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        )

    def forward(self, x):
        x = (x / 255 - self.mean) / self.std
        scales = []
        for i, layer in enumerate(self.layers):
            x = layer(x)
            if i in (1, 3, 6, 8, 11):
                y = F.avg_pool2d(x, 3, 1, 1, count_include_pad=False)
                y = F.interpolate(
                    y, size=(40, 40), mode="bilinear", align_corners=False
                )
                scales.append(F.normalize(y, dim=1, eps=1e-6))
        return torch.cat(scales, dim=1).permute(0, 2, 3, 1)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path)
    path = cli.parse_args().path
    if path.exists():
        cli.error("Choose a new file")
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    model = Dense().eval()
    data = (
        torch.rand(1, 3, 320, 320, generator=torch.Generator().manual_seed(512)) * 255
    )
    with torch.no_grad():
        torch.onnx.export(
            model,
            data,
            path,
            opset_version=17,
            dynamo=False,
            input_names=["rgb"],
            output_names=["features"],
        )
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        session = ort.InferenceSession(
            str(path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        for frame in (data, data.flip(2), data * 0.2):
            out = session.run(None, {"rgb": frame.numpy()})[0]
            np.testing.assert_allclose(out, model(frame).numpy(), atol=3e-5, rtol=1e-4)
    print(sha256(path.read_bytes()).hexdigest(), path)


if __name__ == "__main__":
    main()
