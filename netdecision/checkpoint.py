import os
from pathlib import Path

MODEL_ID = "convaiinnovations/laya"
REVISION = "fe2b7719c095b82cdb2bfeedefc1fee30e506c21"
MODEL_DIR = Path(__file__).resolve().parents[1] / ".models" / f"laya-{REVISION[:7]}"
MODEL_FILES = (
    "encoder/config.json",
    "model.safetensors",
    "rl_agent_config.json",
    "tokenizer/tokenizer.json",
    "tokenizer/tokenizer_config.json",
)


def download_checkpoint():
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import snapshot_download

    return snapshot_download(
        MODEL_ID,
        revision=REVISION,
        local_dir=MODEL_DIR,
        allow_patterns=MODEL_FILES,
        token=False,
    )


def load_checkpoint(device):
    if any(not (MODEL_DIR / name).is_file() for name in MODEL_FILES):
        raise FileNotFoundError("Laya checkpoint missing. Run `python -m netdecision setup` first.")

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    import laya

    return laya.load(str(MODEL_DIR), device=device)
