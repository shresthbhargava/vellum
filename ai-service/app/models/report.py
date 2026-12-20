"""What a generated report must contain. Used by the BRD step and by the evaluation suite."""

from pydantic import BaseModel, Field, ValidationError, field_validator


class _ProblemStatement(BaseModel):
    current_situation: str = Field(min_length=1)
    pain_points: list[str] = Field(min_length=1)
    impact: str = Field(min_length=1)


class _Scope(BaseModel):
    in_scope: list[str] = Field(min_length=1)
    out_of_scope: list[str] = Field(min_length=1)


class _Stakeholder(BaseModel):
    role: str
    responsibility: str


class _UserStory(BaseModel):
    id: str
    as_a: str
    i_want: str
    so_that: str
    acceptance_criteria: list[str] = Field(min_length=1)


class _Architecture(BaseModel):
    overview: str = Field(min_length=1)
    components: list[str] = Field(min_length=1)
    data_flow: str = Field(min_length=1)
    tech_stack: list[str] = Field(min_length=1)


class _Metric(BaseModel):
    metric: str
    target: str
    measurement: str


class _Competitor(BaseModel):
    name: str
    advantages: str
    disadvantages: str
    risk_level: str

    @field_validator("risk_level")
    @classmethod
    def known_level(cls, value: str) -> str:
        if value not in ("High", "Medium", "Low"):
            raise ValueError("risk_level must be High, Medium or Low")
        return value


class _Swot(BaseModel):
    strengths: list[str] = Field(min_length=1)
    weaknesses: list[str] = Field(min_length=1)
    opportunities: list[str] = Field(min_length=1)
    threats: list[str] = Field(min_length=1)


class _Risk(BaseModel):
    risk: str
    probability: str
    impact: str
    mitigation: str


class _Phase(BaseModel):
    phase: str
    duration: str
    deliverables: list[str] = Field(min_length=1)


class ReportContract(BaseModel):
    """What the report page needs the BRD step to return."""

    executive_summary: str = Field(min_length=1)
    problem_statement: _ProblemStatement
    objectives: list[str] = Field(min_length=1)
    scope: _Scope
    stakeholders: list[_Stakeholder] = Field(min_length=1)
    target_users_summary: str = Field(min_length=1)
    proposed_solution: str = Field(min_length=1)
    feature_list: list[str] = Field(min_length=1)
    non_functional_requirements: list = Field(min_length=1)
    user_stories: list[_UserStory] = Field(min_length=1)
    technical_architecture: _Architecture
    success_metrics: list[_Metric] = Field(min_length=1)
    competitors: list[_Competitor] = Field(min_length=1)
    swot: _Swot
    risks: list[_Risk] = Field(min_length=1)
    timeline: list[_Phase] = Field(min_length=1)


def contract_errors(brd: dict) -> list[str]:
    """Every way the BRD breaks the contract, as 'path: problem'."""
    try:
        ReportContract.model_validate(brd)
    except ValidationError as error:
        return [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors()]
    return []
