import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def load_env() -> None:
    explicit = os.getenv("ENV_FILE", "").strip()
    if explicit:
        load_dotenv(Path(explicit).expanduser(), override=False)
        return

    candidates = [Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"]
    for path in candidates:
        if path.is_file():
            load_dotenv(path, override=False)
            return


@dataclass(frozen=True)
class Config:
    input_folder: str
    output_docx: Path
    ollama_host: str
    vlm_model: str
    text_model: str
    batch_size: int
    use_picker: bool

    @classmethod
    def from_env(cls) -> "Config":
        load_env()
        return cls(
            input_folder=os.getenv("INPUT_FOLDER", "").strip(),
            output_docx=Path(os.getenv("OUTPUT_DOCX", "./output/Interview_Question_Bank.docx")).expanduser().resolve(),
            ollama_host=os.getenv("OLLAMA_HOST", "http://localhost:11434").strip(),
            vlm_model=os.getenv("VLM_MODEL", "qwen2.5vl:7b").strip(),
            text_model=os.getenv("TEXT_MODEL", "qwen2.5:14b").strip(),
            batch_size=int(os.getenv("BATCH_SIZE", "40")),
            use_picker=os.getenv("USE_PICKER", "true").lower() in {"1", "true", "yes"},
        )
