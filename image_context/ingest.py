import re
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
LINK_EXTS = {".txt", ".url", ".webloc"}
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def resolve_folder(input_folder: str, use_picker: bool) -> Path:
    if input_folder:
        folder = Path(input_folder).expanduser().resolve()
        if not folder.is_dir():
            raise FileNotFoundError(f"INPUT_FOLDER does not exist: {folder}")
        return folder

    if not use_picker:
        raise RuntimeError("INPUT_FOLDER is empty and USE_PICKER=false.")

    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    selected = filedialog.askdirectory(title="Select Images and Links Folder")
    root.destroy()
    if not selected:
        raise RuntimeError("No folder selected.")
    return Path(selected).resolve()


def discover_inputs(folder: Path) -> dict[str, list]:
    images: list[Path] = []
    links: list[str] = []

    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext in IMAGE_EXTS:
            images.append(path)
        elif ext in LINK_EXTS:
            content = path.read_text(encoding="utf-8", errors="ignore")
            links.extend(URL_RE.findall(content))

    return {
        "images": images,
        "links": list(dict.fromkeys(links)),
    }
