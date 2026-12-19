"""Export and verify the optional CPU patch encoder with public ResNet-18 weights."""

import argparse
from pathlib import Path
from hashlib import sha256
import json

import numpy as np
import onnxruntime as ort
import torch
import torch.nn.functional as F
from torchvision.models import resnet18, ResNet18_Weights


class PatchEncoder(torch.nn.Module):
    def __init__(self):
        super().__init__()
        base = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
        self.low = torch.nn.Sequential(*list(base.children())[:6])
        self.high = base.layer3
        self.register_buffer(
            "mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        )
        self.register_buffer(
            "std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        )

    def forward(self, x):
        low = self.low((x / 255 - self.mean) / self.std)
        high = self.high(low)
        coarse = F.interpolate(
            F.avg_pool2d(high, 3, 1, 1),
            scale_factor=2,
            mode="bilinear",
            align_corners=False,
        )
        fine = F.avg_pool2d(low, 3, 1, 1)
        return torch.cat([F.normalize(fine), F.normalize(coarse)], dim=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.path.exists():
        parser.error("Choose a new file")
    torch.set_num_threads(1)
    net = PatchEncoder().eval()
    x = torch.rand((1, 1, 160, 160), generator=torch.Generator().manual_seed(512)) * 255
    args.path.parent.mkdir(parents=True, exist_ok=True)
    with torch.no_grad():
        torch.onnx.export(
            net,
            x,
            args.path,
            opset_version=17,
            input_names=["gray"],
            output_names=["patches"],
            dynamo=False,
        )
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        session = ort.InferenceSession(
            str(args.path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        diff = 0.0
        for image in (x, x.flip(2), x * 0.5):
            expected = net(image).numpy()
            actual = session.run(None, {"gray": image.numpy()})[0]
            np.testing.assert_allclose(expected, actual, atol=2e-5, rtol=1e-4)
            diff = max(diff, float(np.abs(expected - actual).max()))
    print(
        json.dumps(
            dict(
                sha256=sha256(args.path.read_bytes()).hexdigest(),
                max_abs_error=diff,
                torch=torch.__version__,
                onnxruntime=ort.__version__,
            )
        )
    )


if __name__ == "__main__":
    main()
