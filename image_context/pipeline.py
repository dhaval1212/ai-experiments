import json
from pathlib import Path

from ollama import Client

from image_context.config import Config
from image_context.schemas import QuestionBank, ScreenshotExtraction

VLM_SYS = (
    "Extract every interview question from the screenshot, including partial crops. "
    "Keep code/SQL/config snippets in context_or_snippet. Do not invent answers."
)

MERGE_SYS = (
    "Consolidate interview questions: fix grammar/spelling without altering meaning, "
    "remove exact duplicates, merge repeats (increment frequency_count & sources), "
    "retain distinct concept/approach variants, assign category, subcategory, "
    "difficulty (Beginner|Intermediate|Advanced), is_important, and is_scenario."
)


def run_pipeline(cfg: Config, images: list[Path], links: list[str]) -> QuestionBank:
    client = Client(host=cfg.ollama_host)
    work_dir = cfg.output_docx.parent / ".agent_cache"
    work_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = work_dir / "extractions.jsonl"

    done_sources: set[str] = set()
    extractions: list[ScreenshotExtraction] = []

    if ckpt_path.exists():
        for line in ckpt_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = ScreenshotExtraction.model_validate_json(line)
                extractions.append(rec)
                done_sources.add(rec.source_ref)

    _extract_new_images(client, cfg, images, done_sources, extractions, ckpt_path)

    flat_items = [
        {"source": extraction.source_ref, **question.model_dump()}
        for extraction in extractions
        for question in extraction.questions
    ]
    partial_banks = _consolidate_chunks(client, cfg, flat_items, links)
    bank = _merge_banks(client, cfg, partial_banks)

    for idx, question in enumerate(bank.questions, start=1):
        question.id = idx

    (work_dir / "question_bank.json").write_text(bank.model_dump_json(indent=2), encoding="utf-8")
    return bank


def _extract_new_images(
    client: Client,
    cfg: Config,
    images: list[Path],
    done_sources: set[str],
    extractions: list[ScreenshotExtraction],
    ckpt_path: Path,
) -> None:
    with ckpt_path.open("a", encoding="utf-8") as checkpoint:
        for image in images:
            if image.name in done_sources:
                continue
            response = client.chat(
                model=cfg.vlm_model,
                messages=[
                    {"role": "system", "content": VLM_SYS},
                    {
                        "role": "user",
                        "content": f"Source: {image.name}. Extract all interview questions.",
                        "images": [str(image)],
                    },
                ],
                format=ScreenshotExtraction.model_json_schema(),
                options={"temperature": 0},
            )
            parsed = ScreenshotExtraction.model_validate_json(response.message.content)
            parsed.source_ref = image.name
            extractions.append(parsed)
            checkpoint.write(parsed.model_dump_json() + "\n")
            checkpoint.flush()


def _consolidate_chunks(
    client: Client,
    cfg: Config,
    flat_items: list[dict],
    links: list[str],
) -> list[QuestionBank]:
    partial_banks: list[QuestionBank] = []
    for index in range(0, max(1, len(flat_items)), cfg.batch_size):
        chunk = flat_items[index : index + cfg.batch_size]
        payload = {"questions": chunk, "links_not_scraped": links if index == 0 else []}
        response = client.chat(
            model=cfg.text_model,
            messages=[
                {"role": "system", "content": MERGE_SYS},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            format=QuestionBank.model_json_schema(),
            options={"temperature": 0},
        )
        partial_banks.append(QuestionBank.model_validate_json(response.message.content))
    return partial_banks


def _merge_banks(client: Client, cfg: Config, partial_banks: list[QuestionBank]) -> QuestionBank:
    merged_input = [question.model_dump() for bank in partial_banks for question in bank.questions]
    response = client.chat(
        model=cfg.text_model,
        messages=[
            {"role": "system", "content": MERGE_SYS},
            {"role": "user", "content": json.dumps({"questions": merged_input}, ensure_ascii=False)},
        ],
        format=QuestionBank.model_json_schema(),
        options={"temperature": 0},
    )
    return QuestionBank.model_validate_json(response.message.content)
