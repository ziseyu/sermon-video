# -*- coding: utf-8 -*-
"""Kaggle SDXL kernel for clean editorial illustrations.

The local studio writes job.json before pushing this kernel. The file contains
prompts, a negative prompt and output settings.
"""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

MODEL = "stabilityai/stable-diffusion-xl-base-1.0"
DEFAULT_WIDTH, DEFAULT_HEIGHT = 1216, 704
DEFAULT_STEPS = 30
DEFAULT_GUIDANCE = 6.2
DEFAULT_SEED = 20261202

DEFAULT_NEGATIVE = (
    "text, typography, letters, watermark, logo, signature, frame, border, "
    "blurry, low quality, jpeg artifacts, oversaturated, photorealistic, "
    "3d render, cluttered, deformed"
)

DEFAULT_PROMPTS = [
    "clean contemporary editorial illustration of a quiet hillside path at dawn",
    "clean contemporary editorial illustration of a small house and two trees",
]


def pip_install(*packages: str) -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-q",
            "--no-warn-script-location",
            *packages,
        ],
        check=True,
    )


def load_job() -> dict:
    here = Path(__file__).with_name("job.json")
    if not here.is_file():
        return {"prompts": DEFAULT_PROMPTS}
    try:
        data = json.loads(here.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"prompts": DEFAULT_PROMPTS}
    except Exception:
        return {"prompts": DEFAULT_PROMPTS}


def main() -> None:
    try:
        import accelerate  # noqa: F401
        import diffusers  # noqa: F401
        import transformers  # noqa: F401
        print(f"dependencies ready: diffusers={diffusers.__version__}", flush=True)
    except ImportError:
        print("installing dependencies", flush=True)
        pip_install("diffusers", "transformers", "accelerate", "safetensors")

    import torch
    from diffusers import StableDiffusionXLPipeline

    job = load_job()
    prompts = [str(item) for item in job.get("prompts", []) if str(item).strip()]
    if not prompts:
        prompts = DEFAULT_PROMPTS
    negative = str(job.get("negative") or DEFAULT_NEGATIVE)
    width = int(job.get("width") or DEFAULT_WIDTH)
    height = int(job.get("height") or DEFAULT_HEIGHT)
    steps = int(job.get("steps") or DEFAULT_STEPS)
    guidance = float(job.get("guidance") or DEFAULT_GUIDANCE)
    seed = int(job.get("seed") or DEFAULT_SEED)

    torch.backends.cuda.matmul.allow_tf32 = True
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    print(f"device={device} gpus={torch.cuda.device_count()}", flush=True)

    kwargs = dict(torch_dtype=dtype, use_safetensors=True)
    try:
        pipe = StableDiffusionXLPipeline.from_pretrained(
            MODEL, variant="fp16", **kwargs
        )
    except Exception:
        pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, **kwargs)

    if hasattr(pipe, "enable_vae_slicing"):
        pipe.enable_vae_slicing()
    if (
        device == "cuda"
        and torch.cuda.get_device_properties(0).total_memory < 12e9
        and hasattr(pipe, "enable_model_cpu_offload")
    ):
        pipe.enable_model_cpu_offload()
    else:
        pipe = pipe.to(device)

    out_dir = Path("/kaggle/working/images")
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"generating {len(prompts)} illustrations", flush=True)

    for index, prompt in enumerate(prompts):
        generator = torch.Generator(device=device).manual_seed(seed + index)
        print(f"[{index + 1}/{len(prompts)}] {prompt[:72]}…", flush=True)
        image = pipe(
            prompt=prompt,
            negative_prompt=negative,
            num_inference_steps=steps,
            guidance_scale=guidance,
            width=width,
            height=height,
            generator=generator,
        ).images[0]
        name = f"illustration_{index:03d}.png"
        image.save(out_dir / name)
        (out_dir / f"illustration_{index:03d}.txt").write_text(
            prompt, encoding="utf-8"
        )

    zip_path = Path("/kaggle/working/illustrations.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in out_dir.iterdir():
            archive.write(path, path.name)
    print(
        f"done: {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)",
        flush=True,
    )


if __name__ == "__main__":
    main()
