from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from voc.settings import get_settings


@dataclass(frozen=True)
class Dimension:
    name: str
    sub_dimension: str = ""
    definition: str = ""
    keywords: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    alert_negative_share: float = 0.3
    weight: float = 0.0
    owner: str = ""

    @property
    def key(self) -> str:
        return f"{self.name} / {self.sub_dimension}" if self.sub_dimension else self.name


@dataclass
class Taxonomy:
    industry: str
    dimensions: list[Dimension]
    min_volume_for_score: int = 20
    version: int | None = None
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Taxonomy":
        dims = [Dimension(name=x["name"], sub_dimension=x.get("sub_dimension") or "",
                          definition=x.get("definition", ""),
                          keywords=tuple(str(k).lower() for k in x.get("keywords", [])),
                          examples=tuple(x.get("examples", [])),
                          alert_negative_share=float(x.get("alert_negative_share", 0.3)),
                          weight=float(x.get("weight", 0)), owner=x.get("owner", ""))
                for x in d.get("dimensions", [])]
        t = cls(industry=d.get("industry", "general"), dimensions=dims,
                min_volume_for_score=int(d.get("min_volume_for_score", 20)))
        t.validate()
        return t

    def to_dict(self) -> dict:
        return {"industry": self.industry, "min_volume_for_score": self.min_volume_for_score,
                "dimensions": [{"name": x.name, "sub_dimension": x.sub_dimension, "definition": x.definition,
                                "keywords": list(x.keywords), "examples": list(x.examples),
                                "alert_negative_share": x.alert_negative_share, "weight": x.weight,
                                "owner": x.owner} for x in self.dimensions]}

    def validate(self) -> None:
        total = sum(x.weight for x in self.dimensions)
        if self.dimensions and abs(total - 1.0) > 0.01:
            self.warnings.append(f"weights total {total:.2f}, expected 1.00")
        if len({x.key for x in self.dimensions}) != len(self.dimensions):
            self.warnings.append("duplicate dimension/sub-dimension rows")
        if len({x.name for x in self.dimensions}) > 10:
            self.warnings.append("more than 10 top-level dimensions (Risks #9)")

    @property
    def top_level(self) -> list[str]:
        return list(dict.fromkeys(x.name for x in self.dimensions))

    def weight_of(self, name: str) -> float:
        return sum(x.weight for x in self.dimensions if x.name == name)

    def alert_threshold(self, name: str) -> float:
        vals = [x.alert_negative_share for x in self.dimensions if x.name == name]
        return min(vals) if vals else 0.3


def load_taxonomy(industry_or_path: str) -> Taxonomy:
    p = Path(industry_or_path)
    if not p.exists():
        p = get_settings().dimensions_dir / f"{industry_or_path}.yaml"
    with open(p, encoding="utf-8") as f:
        return Taxonomy.from_dict(yaml.safe_load(f))
