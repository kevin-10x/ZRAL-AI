"""Validated finite state-machine data structures with hierarchical states."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class State:
    id: str
    parent_id: str | None = None
    initial: bool = False


@dataclass(frozen=True)
class Transition:
    id: str
    source: str
    target: str


@dataclass(frozen=True)
class StateMachine:
    states: tuple[State, ...]
    transitions: tuple[Transition, ...]
    initial: str

    def __post_init__(self) -> None:
        self.validate()

    @property
    def states_by_id(self) -> dict[str, State]:
        return {state.id: state for state in self.states}

    def validate(self) -> None:
        states_by_id = {state.id: state for state in self.states}
        if len(states_by_id) != len(self.states):
            raise ValueError("State identifiers must be unique")
        if not states_by_id:
            raise ValueError("A state machine must contain at least one state")
        if self.initial not in states_by_id:
            raise ValueError(f"Unknown initial state '{self.initial}'")

        children: dict[str, list[State]] = {state_id: [] for state_id in states_by_id}
        for state in self.states:
            if not state.id:
                raise ValueError("State identifiers must not be empty")
            if state.parent_id is not None:
                if state.parent_id not in states_by_id:
                    raise ValueError(
                        f"State '{state.id}' has unknown parent '{state.parent_id}'"
                    )
                if state.parent_id == state.id:
                    raise ValueError(f"State '{state.id}' cannot be its own parent")
                children[state.parent_id].append(state)

        self._validate_hierarchy(states_by_id)
        for parent_id, child_states in children.items():
            if child_states:
                initial_children = [state for state in child_states if state.initial]
                if len(initial_children) != 1:
                    raise ValueError(
                        f"Composite state '{parent_id}' must have exactly one "
                        "initial child"
                    )

        transition_ids: set[str] = set()
        for transition in self.transitions:
            if not transition.id:
                raise ValueError("Transition identifiers must not be empty")
            if transition.id in transition_ids:
                raise ValueError("Transition identifiers must be unique")
            transition_ids.add(transition.id)
            if transition.source not in states_by_id:
                raise ValueError(
                    f"Transition '{transition.id}' has unknown source "
                    f"'{transition.source}'"
                )
            if transition.target not in states_by_id:
                raise ValueError(
                    f"Transition '{transition.id}' has unknown target "
                    f"'{transition.target}'"
                )

    @staticmethod
    def _validate_hierarchy(states_by_id: dict[str, State]) -> None:
        for state in states_by_id.values():
            visited: set[str] = set()
            current: State | None = state
            while current is not None:
                if current.id in visited:
                    raise ValueError(
                        f"State hierarchy contains a cycle involving '{current.id}'"
                    )
                visited.add(current.id)
                current = (
                    states_by_id[current.parent_id]
                    if current.parent_id is not None
                    else None
                )

    def ancestors(self, state_id: str) -> tuple[str, ...]:
        """Return active hierarchy context from the state to its root."""
        states_by_id = self.states_by_id
        if state_id not in states_by_id:
            raise ValueError(f"Unknown state '{state_id}'")
        result: list[str] = []
        current: State | None = states_by_id[state_id]
        while current is not None:
            result.append(current.id)
            current = (
                states_by_id[current.parent_id]
                if current.parent_id is not None
                else None
            )
        return tuple(result)

    def enter(self, state_id: str) -> str:
        """Enter a state, recursively following composite initial children."""
        states_by_id = self.states_by_id
        children: dict[str, list[State]] = {item: [] for item in states_by_id}
        for state in self.states:
            if state.parent_id is not None:
                children[state.parent_id].append(state)

        current_id = state_id
        while children[current_id]:
            initial_children = [
                child for child in children[current_id] if child.initial
            ]
            if len(initial_children) != 1:
                raise ValueError(
                    f"Composite state '{current_id}' must have exactly one "
                    "initial child"
                )
            current_id = initial_children[0].id
        return current_id
