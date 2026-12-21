from image_context.build_docx import write_docx
from image_context.config import Config
from image_context.ingest import discover_inputs, resolve_folder
from image_context.pipeline import run_pipeline


def main() -> None:
    cfg = Config.from_env()
    folder = resolve_folder(cfg.input_folder, cfg.use_picker)
    found = discover_inputs(folder)
    images = found["images"]
    links = found["links"]

    print(f"Folder: {folder} | Images: {len(images)} | Links: {len(links)}")
    bank = run_pipeline(cfg, images, links)
    write_docx(bank, cfg.output_docx, len(images), len(links))
    print(f"Saved DOCX: {cfg.output_docx}")


if __name__ == "__main__":
    main()
