import json
from pathlib import Path
from typing import Literal, Union

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "shared/pattern.schema.json")
                    .read_text(encoding="utf-8"))
properties = SCHEMA["properties"]
attacks = properties["attacks"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def attack_model(spec):
    fields = {}
    for key, rule in spec["properties"].items():
        if key == "type":
            fields[key] = (Literal[rule["const"]], ...)
        else:
            fields[key] = (int, Field(ge=rule["minimum"], le=rule["maximum"]))
    return create_model(spec["properties"]["type"]["const"].title(),
                        __base__=StrictModel, **fields)


Attack = Union[tuple(attack_model(s) for s in attacks["items"]["oneOf"])]


class Pattern(StrictModel):
    version: int = Field(ge=1, le=1)
    name: str = Field(min_length=properties["name"]["minLength"],
                      max_length=properties["name"]["maxLength"])
    attacks: list[Attack] = Field(min_length=attacks["minItems"], max_length=attacks["maxItems"])

    @model_validator(mode="after")
    def check_geometry_and_time(self):
        for a in self.attacks:
            if a.type == "donut" and a.innerRadius >= a.radius:
                raise ValueError("innerRadius must be smaller than radius")
            if a.type == "tracking" and a.lockMs >= a.warningMs:
                raise ValueError("lockMs must be smaller than warningMs")
        return self
