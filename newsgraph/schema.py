"""Data passed between the stages."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .ontology import ENTITY_TYPES, RELATIONS, STATUSES


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Article(BaseModel):
    id: str
    url: str
    title: str
    publisher: str = ""
    published: date
    text: str = ""


class RawEntity(BaseModel):
    name: str
    type: Literal[tuple(ENTITY_TYPES) + ("event",)]
    description: str = ""


class RawFact(Strict):
    subject: str = Field(description="Proper name as written in the article")
    subject_type: Literal[tuple(ENTITY_TYPES)]
    relation: Literal[tuple(RELATIONS)]
    object: str = Field(description="Proper name as written in the article")
    object_type: Literal[tuple(ENTITY_TYPES)]
    status: Literal[tuple(STATUSES)]
    date_text: str = Field(description="Day the fact happens, copied from the article, or empty")
    amount_text: str = Field(description="Money amount copied from the article, or empty")
    detail: str = Field(description="At most 10 words, or empty")
    evidence: list[str] = Field(description="IDs of the sentences that state the fact")


class Extraction(BaseModel):
    facts: list[RawFact]


class Product(Strict):
    product: str
    maker: str = Field(description="The company the sentences name as its maker, or empty")


class Passage(Strict):
    """What the model returns. Listing the names first makes it look at each of them."""
    names: list[str] = Field(description="Every company, organization, person, product, model and technology named in the sentences")
    products: list[Product] = Field(description="Every named product, model, chip or service in the sentences, with its maker")
    facts: list[RawFact]


class Verdict(Strict):
    fact: int
    verdict: Literal["supported", "reversed", "not_stated"]
    status: Literal[tuple(STATUSES)]


class Verdicts(Strict):
    verdicts: list[Verdict]
