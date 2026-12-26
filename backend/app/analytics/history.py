"""Import boundary only. This demo has no live connector and rejects raw records."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApprovedCell(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    version: Literal["aggregate/1"]
    governance_ref: str = Field(pattern=r"^GOV-[A-Z0-9]{8,32}$")
    month: date
    expiry: date
    grid_1km: str = Field(pattern=r"^[0-9]{1,5}:[0-9]{1,5}$")
    reports: int = Field(ge=20)
    ambiguous: int = Field(ge=0)
    deidentified: Literal[True]

    @model_validator(mode="after")
    def validate_cell(self):
        if (
            self.ambiguous > self.reports
            or self.month.day != 1
            or self.expiry <= self.month
        ):
            raise ValueError("Invalid aggregation period, count or retention")
        return self


def validate_import(
    records: list[ApprovedCell], *, approvals: frozenset[str] = frozenset()
):
    """Return validated cells to an isolated reviewer. No production/demo writes."""
    if not approvals:
        raise PermissionError("Historical data disabled")
    if not 1 <= len(records) <= 10000:
        raise ValueError("Batch size outside approved bounds")
    for row in records:
        if (
            row.governance_ref not in approvals
            or not row.month <= date.today() < row.expiry
        ):
            raise PermissionError("Unapproved or expired aggregate")
    return tuple(records)
