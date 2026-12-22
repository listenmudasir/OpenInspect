"""Frozen vision backends. All tensors stay in memory. No model code downloads."""

import cv2
import numpy as np

DINO = ("facebook/dinov2-small", "ed25f3a31f01632728cabb09d1542f84ab7b0056")
SIGLIP = ("google/siglip2-base-patch16-224", "75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2")
SIZE = 128


def resize_map(field):
    result = cv2.resize(field, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite response")
    return result


def fuse(fine, coarse):
    """Require evidence at both scales without fitting a product-specific weight."""
    return np.sqrt(np.maximum(fine, 0) * np.maximum(coarse, 0))


def normalize(field):
    return field / max(float(np.median(field)), 0.02)


def tiles(im):
    yield im
    h, w = im.shape[:2]
    for y in (0, h // 4, h // 2):
        for x in (0, w // 4, w // 2):
            yield im[y : y + h // 2, x : x + w // 2]


class Frozen:
    def __init__(
        self, device="cpu", vision=True, language=False, download=False, adaptive=False
    ):
        import torch
        import transformers
        from transformers import AutoModel, AutoTokenizer

        if device not in ("cpu", "cuda") or not (vision or language):
            raise ValueError("Select cpu or cuda and at least one encoder")
        if device == "cuda" and not torch.cuda.is_available():
            raise ValueError("CUDA was requested but is unavailable")
        self.torch = torch
        self.adaptive = adaptive
        self.device = device
        self.info = dict(
            device=device,
            torch=str(torch.__version__),
            transformers=transformers.__version__,
            hardware=torch.cuda.get_device_name(0) if device == "cuda" else "CPU",
            models={},
        )
        if adaptive:
            self.info["adaptive"] = True
        self.dino = self.semantic = None
        for active, (model, rev) in [(vision, DINO), (language, SIGLIP)]:
            if not active:
                continue
            opts = dict(
                revision=rev, local_files_only=not download, trust_remote_code=False
            )
            net = (
                AutoModel.from_pretrained(
                    model, **opts, use_safetensors=True, attn_implementation="sdpa"
                )
                .to(device)
                .eval()
            )
            self.info["models"][model] = rev
            if model == DINO[0]:
                self.dino = net
            else:
                self.semantic = net
                self.tokenizer = AutoTokenizer.from_pretrained(model, **opts)
        self.banks = {}
        self.prompts = None

    def pixels(self, images, side):
        batch = np.stack(
            [
                cv2.resize(im, (side, side), interpolation=cv2.INTER_AREA)
                for im in images
            ]
        )
        return (
            self.torch.from_numpy(batch[:, :, :, ::-1].copy())
            .to(self.device)
            .float()
            .permute(0, 3, 1, 2)
            / 255
        )

    def patches(self, images, side):
        x = self.pixels(images, side)
        x = (
            x - x.new_tensor([0.485, 0.456, 0.406])[None, :, None, None]
        ) / x.new_tensor([0.229, 0.224, 0.225])[None, :, None, None]
        f = self.dino(pixel_values=x).last_hidden_state[:, 1:, :]
        if f.shape[1:] != ((side // 14) ** 2, 384):
            raise ValueError("Unexpected DINO feature grid")
        return self.torch.nn.functional.normalize(f, dim=-1)

    def prepare(self, references, normal="", defect=""):
        self.banks = {}
        self.prompts = None
        with self.torch.inference_mode():
            if self.semantic is not None:
                if (
                    not normal.strip()
                    or not defect.strip()
                    or normal.strip().lower() == defect.strip().lower()
                ):
                    raise ValueError("Provide distinct normal and defect descriptions")
                prompts = [normal.strip().lower(), defect.strip().lower()]
                tok = self.tokenizer(
                    prompts,
                    padding="max_length",
                    max_length=64,
                    truncation=False,
                    return_tensors="pt",
                )
                if tok.input_ids.shape != (2, 64):
                    raise ValueError("Use shorter inspection requirements")
                f = self.semantic.get_text_features(
                    input_ids=tok.input_ids.to(self.device)
                )
                self.prompts = self.torch.nn.functional.normalize(f, dim=-1)
            if self.dino is not None:
                if not 1 <= len(references) <= 8:
                    raise ValueError("DINO requires 1 to 8 references")
                for side in (224, 448):
                    images = [
                        view for im in references for view in (im, cv2.flip(im, -1))
                    ]
                    self.banks[side] = (
                        self.patches(images, side).flatten(0, 1).T.contiguous()
                    )
        return self

    def maps(self, image):
        output = {}
        with self.torch.inference_mode():
            if self.dino is not None:
                if not self.banks:
                    raise ValueError("No reference bank")
                for side, bank in self.banks.items():
                    query = self.patches([image], side)[0]
                    sim = query @ bank
                    grid = side // 14

                    def distance(s):
                        d = (1 - s.max(dim=1).values).clamp_min(0)
                        return resize_map(d.reshape(grid, grid).cpu().numpy())

                    if side == 448:
                        output["one"] = distance(sim[:, : 2 * grid**2])
                        output["bank"] = distance(sim)
                    else:
                        output["coarse"] = distance(sim)
                output["fusion"] = fuse(output["bank"], output["coarse"])
                if self.adaptive:
                    output["relative"] = normalize(output["bank"])
                    output["adaptive"] = np.maximum(
                        output["relative"], normalize(output["coarse"])
                    )
            if self.semantic is not None:
                if self.prompts is None:
                    raise ValueError("Missing prompt pair")
                f = self.semantic.get_image_features(
                    pixel_values=2 * self.pixels(tiles(image), 224) - 1
                )
                scores = self.torch.nn.functional.normalize(f, dim=-1) @ self.prompts.T
                diff = (scores[:, 1] - scores[:, 0]).cpu().numpy()
                # Centers of the 50% windows lie at 1/4, 1/2 and 3/4 of each axis.
                coord = (np.arange(SIZE, dtype=np.float32) + 0.5) * 4 / SIZE - 1
                xx, yy = np.meshgrid(coord, coord)
                window = cv2.remap(
                    diff[1:].reshape(3, 3),
                    xx,
                    yy,
                    cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REPLICATE,
                )
                output["text"] = (diff[0] + window) * 0.5
        if any(not np.isfinite(m).all() for m in output.values()):
            raise ValueError("Invalid visual response")
        return output
