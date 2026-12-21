from typing import Literal

from pydantic import BaseModel, Field

Difficulty = Literal["Beginner", "Intermediate", "Advanced"]


class RawQuestion(BaseModel):
    question: str
    context_or_snippet: str = ""
    is_scenario: bool = False
    partially_visible: bool = False


class ScreenshotExtraction(BaseModel):
    source_ref: str
    questions: list[RawQuestion] = Field(default_factory=list)


class ConsolidatedQuestion(BaseModel):
    id: int
    question: str
    category: str
    subcategory: str
    difficulty: Difficulty
    is_important: bool
    is_scenario: bool
    frequency_count: int = 1
    sources: list[str] = Field(default_factory=list)
    variant_notes: str = ""


class QuestionBank(BaseModel):
    title: str = "Technical Interview Question Bank"
    questions: list[ConsolidatedQuestion] = Field(default_factory=list)
