import json
from pathlib import Path

from ollama import Client
from pydantic import BaseModel, ValidationError

from image_context.config import Config
from image_context.schemas import ConsolidatedQuestion, QuestionBank, RawQuestion, ScreenshotExtraction

GENERATE_OPTIONS = {"temperature": 0, "num_ctx": 16384, "num_predict": -1}

VLM_SYS = (
    "Extract every interview question from the screenshot, including partial crops. "
    "Keep code/SQL/config snippets in context_or_snippet. Do not invent answers."
)

MERGE_SYS = (
    "You consolidate technical interview questions into a clean, deduplicated QuestionBank JSON.\n"
    "Rules:\n"
    "1. Clean & preserve: Fix OCR/spelling/grammar errors into concise, clear questions without altering technical meaning or inventing answers. "
    "If a raw item has essential code/SQL/config in context_or_snippet, fold it concisely into question or variant_notes.\n"
    "2. Deduplicate vs. retain: Merge exact duplicates and same-intent phrasings (e.g., 'Explain X' and 'How does X work?') into one canonical question. "
    "Retain distinct concept comparisons, coding tasks, or scenario-based variants as separate questions (note subtle differences in variant_notes).\n"
    "3. Counts & sources: Combine all unique source filenames into sources, and set frequency_count to the total occurrences merged (at least len(sources)).\n"
    "4. Consistent taxonomy: Use concise, consistent Title Case category and subcategory names "
    "(e.g., 'Core Java & OOP', 'Java 8 & Streams', 'Multithreading & Concurrency', 'JVM & Memory', "
    "'Spring & Spring Boot', 'Microservices & Architecture', 'SQL & Databases', 'System Design & Cloud', 'Testing & DevOps', 'DSA & Coding').\n"
    "5. Metadata: Set difficulty to 'Beginner', 'Intermediate', or 'Advanced'; "
    "set is_important=true for core/high-frequency topics; "
    "set is_scenario=true for practical, debugging, optimization, or 'how would you handle' questions."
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
    print(f"Loaded {len(flat_items)} raw question(s) from {len(extractions)} image(s)")
    partial_banks = _consolidate_chunks(client, cfg, flat_items, links)
    bank = _merge_banks(client, cfg, partial_banks)

    for idx, question in enumerate(bank.questions, start=1):
        question.id = idx

    bank_path = work_dir / "question_bank.json"
    bank_path.write_text(bank.model_dump_json(indent=2), encoding="utf-8")
    print(f"Consolidated into {len(bank.questions)} question(s) (saved {bank_path.name})")
    return bank


def _extract_new_images(
    client: Client,
    cfg: Config,
    images: list[Path],
    done_sources: set[str],
    extractions: list[ScreenshotExtraction],
    ckpt_path: Path,
) -> None:
    skipped = [image for image in images if image.name in done_sources]
    for image in skipped:
        print(f"Skipping (already processed): {image.name}")
    if skipped:
        print(f"Skipped {len(skipped)} already-processed image(s)")

    pending = [image for image in images if image.name not in done_sources]
    if not pending:
        return

    with ckpt_path.open("a", encoding="utf-8") as checkpoint:
        for index, image in enumerate(pending, start=1):
            print(f"Extracting {index}/{len(pending)}: {image.name}")
            parsed = _extract_image(client, cfg, image)
            extractions.append(parsed)
            checkpoint.write(parsed.model_dump_json() + "\n")
            checkpoint.flush()
            print(f"  kept {len(parsed.questions)} questions")


def _extract_image(client: Client, cfg: Config, image: Path) -> ScreenshotExtraction:
    prompts = (
        f"Source: {image.name}. Extract all interview questions.",
        (
            f"Source: {image.name}. Extract all interview questions again as one complete JSON object. "
            "Keep each context_or_snippet under 240 characters."
        ),
    )
    last_error: ValidationError | None = None
    last_text = ""
    for attempt, prompt in enumerate(prompts, start=1):
        response = client.chat(
            model=cfg.vlm_model,
            messages=[
                {"role": "system", "content": VLM_SYS},
                {"role": "user", "content": prompt, "images": [str(image)]},
            ],
            format=ScreenshotExtraction.model_json_schema(),
            options=GENERATE_OPTIONS,
        )
        last_text = response.message.content or ""
        try:
            parsed = ScreenshotExtraction.model_validate_json(last_text)
        except ValidationError as exc:
            last_error = exc
            print(f"  incomplete JSON on attempt {attempt} (done_reason={response.done_reason})")
            continue
        parsed.source_ref = image.name
        return parsed

    salvaged = _salvage_model(last_text, ScreenshotExtraction, RawQuestion, {"source_ref": image.name})
    if salvaged is not None:
        salvaged.source_ref = image.name
        print(f"  reply was cut off; kept {len(salvaged.questions)} complete questions from {image.name}")
        return salvaged
    assert last_error is not None
    raise last_error


def _consolidate_chunks(
    client: Client,
    cfg: Config,
    flat_items: list[dict],
    links: list[str],
) -> list[QuestionBank]:
    partial_banks: list[QuestionBank] = []
    step = max(1, cfg.batch_size)
    total_chunks = max(1, (len(flat_items) + step - 1) // step)
    for chunk_num, index in enumerate(range(0, max(1, len(flat_items)), step), start=1):
        chunk = flat_items[index : index + step]
        print(f"Consolidating chunk {chunk_num}/{total_chunks} ({len(chunk)} questions) using {cfg.text_model}...")
        payload = {"questions": chunk, "links_not_scraped": links if index == 0 else []}
        response = client.chat(
            model=cfg.text_model,
            messages=[
                {"role": "system", "content": MERGE_SYS},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            format=QuestionBank.model_json_schema(),
            options=GENERATE_OPTIONS,
        )
        parsed_bank = _parse_question_bank(response.message.content or "")
        print(f"  kept {len(parsed_bank.questions)} question(s)")
        partial_banks.append(parsed_bank)
    return partial_banks


def _merge_banks(client: Client, cfg: Config, partial_banks: list[QuestionBank]) -> QuestionBank:
    all_questions = [question for bank in partial_banks for question in bank.questions]
    if not all_questions:
        return QuestionBank(questions=[])

    by_category: dict[str, list[ConsolidatedQuestion]] = {}
    for question in all_questions:
        key = question.category.strip().lower() or "general"
        by_category.setdefault(key, []).append(question)

    print(
        f"Merging {len(partial_banks)} chunk(s) ({len(all_questions)} questions across "
        f"{len(by_category)} categories) using {cfg.text_model}..."
    )
    step = max(1, cfg.batch_size)
    final_questions: list[ConsolidatedQuestion] = []
    for cat_index, (_, group) in enumerate(by_category.items(), start=1):
        cat_name = group[0].category or "General"
        if len(group) <= 1:
            final_questions.extend(group)
            continue
        for start in range(0, len(group), step):
            batch = group[start : start + step]
            print(f"  merging [{cat_index}/{len(by_category)}] {cat_name} ({len(batch)} questions)...")
            merged_batch = _merge_batch(client, cfg, batch)
            final_questions.extend(merged_batch)

    return QuestionBank(questions=final_questions)


def _merge_batch(
    client: Client,
    cfg: Config,
    batch: list[ConsolidatedQuestion],
) -> list[ConsolidatedQuestion]:
    payload = {"questions": [question.model_dump() for question in batch]}
    response = client.chat(
        model=cfg.text_model,
        messages=[
            {"role": "system", "content": MERGE_SYS},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        format=QuestionBank.model_json_schema(),
        options=GENERATE_OPTIONS,
    )
    parsed = _parse_question_bank(response.message.content or "")
    if not parsed.questions:
        print("  warning: merge returned 0 questions; keeping unmerged batch")
        return batch
    return parsed.questions


def _parse_question_bank(text: str) -> QuestionBank:
    try:
        return QuestionBank.model_validate_json(text)
    except ValidationError:
        salvaged = _salvage_model(text, QuestionBank, ConsolidatedQuestion, {})
        if salvaged is not None:
            print(f"Consolidation reply was cut off; kept {len(salvaged.questions)} complete questions")
            return salvaged
        raise


def _salvage_model(
    text: str,
    model: type[BaseModel],
    item_model: type[BaseModel],
    defaults: dict,
) -> BaseModel | None:
    items = []
    for obj in _complete_objects(text):
        try:
            items.append(item_model.model_validate(obj))
        except ValidationError:
            continue
    if not items:
        return None
    payload = {**defaults, "questions": [item.model_dump() for item in items]}
    return model.model_validate(payload)


def _complete_objects(text: str) -> list[dict]:
    marker = text.find('"questions"')
    start = text.find("[", marker if marker >= 0 else 0)
    if start < 0:
        return []

    decoder = json.JSONDecoder()
    items: list[dict] = []
    index = start + 1
    length = len(text)
    while index < length:
        while index < length and text[index] in " \n\r\t,":
            index += 1
        if index >= length or text[index] in "]}":
            break
        try:
            obj, end = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            break
        if isinstance(obj, dict):
            items.append(obj)
        index = end
    return items
