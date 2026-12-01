# -*- coding: utf-8 -*-
"""
Kaggle GPU 出图 kernel —— 给讲道视频补「拍不到的画面」。

跑法（本地）：
    kaggle kernels push -p kaggle/imagegen
    kaggle kernels status iaserutymister/sermon-imagegen
    kaggle kernels output iaserutymister/sermon-imagegen -p ./kaggle_out

产物：/kaggle/working/images/*.png + images.zip
本地拉下来后解压到 public/assets/ai/，episode JSON 里用
  {"kind":"image","src":"assets/ai/xxx.png"}
"""

import json
import subprocess
import sys
from pathlib import Path

MODEL = "stabilityai/stable-diffusion-xl-base-1.0"
WIDTH, HEIGHT = 1216, 704  # SDXL 原生 16:9 桶
STEPS = 28
GUIDANCE = 6.0
SEED = 20261201

NEGATIVE = (
    "text, watermark, logo, signature, people, human, face, hands, "
    "deformed, blurry, low quality, jpeg artifacts, oversaturated, cartoon"
)

DEFAULT_PROMPTS = [
    "olive grove at dawn, warm golden sunlight through leaves, cinematic, no people",
    "ancient jerusalem hills at sunrise, soft mist in valleys, epic landscape",
    "desert wilderness at dusk, dramatic long shadows, sand dunes",
    "single candle burning in a dark stone chapel, warm glow, shallow depth of field",
    "light rays streaming through cathedral windows, dust motes in air",
    "calm sea of galilee at golden hour, gentle ripples, distant shoreline",
    "wheat field under a dramatic cloudy sky, wind, golden light",
    "shepherd's field at night, milky way, distant small fire",
    "ancient stone path through ruins, warm late afternoon light",
    "storm clouds parting with god rays over mountains",
]


def pip_install(*pkgs: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--no-warn-script-location", *pkgs],
        check=True,
    )


def load_prompts() -> list[str]:
    # 1) 挂在 /kaggle/input 下的 prompts.json（推荐：做成 Dataset 传进来）
    for p in sorted(Path("/kaggle/input").glob("**/prompts.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, list) and data:
                print(f"使用提示词：{p}")
                return [str(x) for x in data]
        except Exception as e:  # noqa: BLE001
            print(f"读取 {p} 失败：{e}")
    # 2) kernel 目录自带的 prompts.json
    here = Path(__file__).with_name("prompts.json")
    if here.exists():
        data = json.loads(here.read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            print(f"使用提示词：{here}")
            return [str(x) for x in data]
    # 3) 内置默认
    print("使用内置默认提示词")
    return DEFAULT_PROMPTS


def main() -> None:
    # Kaggle 的 Python 3.13 上，钉旧版 transformers 会让 tokenizers 走源码编译而失败。
    # 所以：能 import 就直接用，缺了才装。
    try:
        import accelerate  # noqa: F401
        import diffusers  # noqa: F401
        import transformers  # noqa: F401
        print(f"依赖已就绪：diffusers={diffusers.__version__}", flush=True)
    except ImportError:
        print("缺少依赖，安装中 …", flush=True)
        pip_install("diffusers", "transformers", "accelerate", "safetensors")

    import torch
    from diffusers import StableDiffusionXLPipeline

    torch.backends.cuda.matmul.allow_tf32 = True
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    print(f"device={device} gpus={torch.cuda.device_count()}", flush=True)

    kw = dict(torch_dtype=dtype, use_safetensors=True)
    try:
        pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, variant="fp16", **kw)
    except Exception as e:  # noqa: BLE001 部分仓库没有 fp16 变体
        print(f"fp16 变体不可用（{e}），改用默认权重")
        pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, **kw)

    # 这些是可选优化，不同 diffusers 版本方法名/可用性不一，别让它们把任务搞挂
    if hasattr(pipe, "enable_vae_slicing"):
        pipe.enable_vae_slicing()

    if (
        device == "cuda"
        and torch.cuda.get_device_properties(0).total_memory < 12e9
        and hasattr(pipe, "enable_model_cpu_offload")
    ):
        # 小显存卡走 CPU offload（此时不能再 .to("cuda")）
        pipe.enable_model_cpu_offload()
    else:
        pipe = pipe.to(device)

    out_dir = Path("/kaggle/working/images")
    out_dir.mkdir(parents=True, exist_ok=True)

    prompts = load_prompts()
    print(f"共 {len(prompts)} 条提示词", flush=True)

    for i, prompt in enumerate(prompts):
        gen = torch.Generator(device=device).manual_seed(SEED + i)
        print(f"[{i + 1}/{len(prompts)}] {prompt[:60]}…", flush=True)
        image = pipe(
            prompt=prompt,
            negative_prompt=NEGATIVE,
            num_inference_steps=STEPS,
            guidance_scale=GUIDANCE,
            width=WIDTH,
            height=HEIGHT,
            generator=gen,
        ).images[0]
        name = f"ai_{i:03d}.png"
        image.save(out_dir / name)
        (out_dir / f"ai_{i:03d}.txt").write_text(prompt, encoding="utf-8")

    # 打包，方便 kaggle kernels output 一次性拉走
    import zipfile

    zip_path = Path("/kaggle/working/images.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in out_dir.iterdir():
            z.write(f, f.name)
    print(f"完成：{zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()
