from typing import Annotated, Literal

from pydantic import Field

from app.schemas.flows import StrictModel


FormalIdentifier = Annotated[
    str,
    Field(min_length=1, max_length=100, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$"),
]
ContractExpression = Annotated[str, Field(min_length=1, max_length=2000)]
VariableTypeName = Literal["int", "real", "bool"]
FindingStatus = Literal["passed", "failed", "inconclusive"]
FindingKind = Literal[
    "invariant_preservation",
    "eventually",
    "state_reachability",
    "deadlock",
]


class VerificationStateVariable(StrictModel):
    name: FormalIdentifier
    type: VariableTypeName


class VerificationOperation(StrictModel):
    name: FormalIdentifier
    parameters: dict[FormalIdentifier, VariableTypeName] = Field(
        default_factory=dict,
        max_length=100,
    )
    preconditions: list[ContractExpression] = Field(default_factory=list, max_length=100)
    postconditions: list[ContractExpression] = Field(default_factory=list, max_length=100)


class VerificationState(StrictModel):
    id: FormalIdentifier
    parent_id: FormalIdentifier | None = None
    initial: bool = False


class VerificationTransition(StrictModel):
    id: FormalIdentifier
    source: FormalIdentifier
    target: FormalIdentifier


class EventuallyProperty(StrictModel):
    id: FormalIdentifier
    eventually_state: FormalIdentifier


class FormalVerificationSpec(StrictModel):
    state_variables: list[VerificationStateVariable] = Field(
        default_factory=list,
        max_length=100,
    )
    operations: list[VerificationOperation] = Field(default_factory=list, max_length=100)
    invariants: list[ContractExpression] = Field(default_factory=list, max_length=100)
    states: list[VerificationState] = Field(min_length=1, max_length=1000)
    transitions: list[VerificationTransition] = Field(default_factory=list, max_length=5000)
    initial: FormalIdentifier
    eventually_properties: list[EventuallyProperty] = Field(
        default_factory=list,
        max_length=100,
    )


class FormalVerificationRequest(StrictModel):
    spec: FormalVerificationSpec
    max_depth: int = Field(default=100, ge=0, le=10000)
    max_states: int = Field(default=10000, ge=1, le=100000)


class VerificationCounterexample(StrictModel):
    explanation: str | None = None
    before: dict[str, str | int | float | bool | None] | None = None
    after: dict[str, str | int | float | bool | None] | None = None
    transitions: list[VerificationTransition] = Field(default_factory=list)
    terminal_state: str | None = None
    loop_start_index: int | None = Field(default=None, ge=0)


class VerificationFinding(StrictModel):
    property_id: str
    kind: FindingKind
    status: FindingStatus
    message: str
    counterexample: VerificationCounterexample | None = None


class FormalVerificationResponse(StrictModel):
    status: FindingStatus
    findings: list[VerificationFinding]
    explored_configurations: int
    max_depth: int
    max_states: int
    state_cap_hit: bool
    depth_bound_hit: bool
    human_approval_required: bool = True
    markdown_report: str
