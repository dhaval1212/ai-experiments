from collections import Counter
from pathlib import Path

from docx import Document

from image_context.schemas import QuestionBank


def write_docx(bank: QuestionBank, out_path: Path, image_count: int, link_count: int) -> None:
    doc = Document()
    doc.add_heading(bank.title, level=0)
    _add_overview(doc, bank, image_count, link_count)
    _add_questions_by_category(doc, bank)
    _add_scenarios(doc, bank)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)


def _add_overview(doc: Document, bank: QuestionBank, image_count: int, link_count: int) -> None:
    doc.add_heading("Document Overview & QA Summary", level=1)
    counts = Counter(question.difficulty for question in bank.questions)
    doc.add_paragraph(
        f"Screenshots Scanned: {image_count} | Links Detected (not auto-scraped): {link_count} | "
        f"Consolidated Questions: {len(bank.questions)} | "
        f"Important: {sum(question.is_important for question in bank.questions)} | "
        f"Scenario/Practical: {sum(question.is_scenario for question in bank.questions)} | "
        f"Beginner={counts['Beginner']}, Intermediate={counts['Intermediate']}, Advanced={counts['Advanced']}"
    )
    doc.add_heading("Table of Contents", level=1)
    doc.add_paragraph("Update TOC fields in Word/LibreOffice (F9) to refresh page numbers.")


def _add_questions_by_category(doc: Document, bank: QuestionBank) -> None:
    question_number = 1
    for category in sorted({question.category for question in bank.questions}):
        doc.add_heading(category, level=1)
        category_questions = [question for question in bank.questions if question.category == category]
        for subcategory in sorted({question.subcategory for question in category_questions}):
            doc.add_heading(subcategory, level=2)
            for question in [item for item in category_questions if item.subcategory == subcategory]:
                tags = []
                if question.is_important:
                    tags.append("IMPORTANT")
                if question.frequency_count > 1:
                    tags.append(f"REPEATED x{question.frequency_count}")
                tag_str = f" [{' | '.join(tags)}]" if tags else ""
                paragraph = doc.add_paragraph()
                run = paragraph.add_run(f"{question_number}. [{question.difficulty}]{tag_str} {question.question}")
                run.bold = question.is_important
                if question.variant_notes:
                    doc.add_paragraph(f"   Variants/Notes: {question.variant_notes}")
                question_number += 1


def _add_scenarios(doc: Document, bank: QuestionBank) -> None:
    doc.add_heading("Scenario-Based & Practical Questions", level=1)
    scenarios = [question for question in bank.questions if question.is_scenario]
    for index, question in enumerate(scenarios, start=1):
        doc.add_paragraph(f"S{index}. [{question.category} | {question.difficulty}] {question.question}")
