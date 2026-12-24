"""Exhaustive breadth-first exploration for finite structural state machines."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Literal

from app.phase5.state_machines import StateMachine, Transition


@dataclass(frozen=True)
class ModelCheckResult:
    initial_state: str
    reachable_states: tuple[str, ...]
    unreachable_states: tuple[str, ...]
    deadlocks: tuple[str, ...]
    explored_configurations: int
    deadlock_paths: dict[str, tuple[Transition, ...]]


@dataclass(frozen=True)
class LivenessCounterexample:
    """Finite path witnessing failure of an eventuality property.

    For cycles, ``loop_start_index`` identifies the first transition in the
    repeating loop. For deadlocks, the path ends at ``terminal_state`` and
    ``loop_start_index`` is None.
    """

    transitions: tuple[Transition, ...]
    terminal_state: str
    loop_start_index: int | None


@dataclass(frozen=True)
class LivenessCheckResult:
    property: str
    status: Literal["satisfied", "violated", "inconclusive"]
    counterexample: LivenessCounterexample | None
    explored_configurations: int
    depth_bound: int
    state_cap: int
    depth_bound_hit: bool
    state_cap_hit: bool

    @property
    def shortest_counterexample_guaranteed(self) -> bool:
        return not self.state_cap_hit


class StateSpaceExplorer:
    """Explore every state reachable from a machine's initial configuration.

    A configuration is represented by its active atomic state. Ancestor states
    are active context and are included in reachability. Composite-state
    transitions inherited from active ancestors are enabled alongside
    transitions declared on the active state.
    """

    def check(self, machine: StateMachine) -> ModelCheckResult:
        machine.validate()
        initial_leaf = machine.enter(machine.initial)
        pending: deque[str] = deque([initial_leaf])
        visited_leaf_states: set[str] = set()
        reachable: set[str] = set()
        deadlocks: set[str] = set()
        shortest_paths: dict[str, tuple[Transition, ...]] = {initial_leaf: ()}
        states_by_id = machine.states_by_id

        while pending:
            active_state = pending.popleft()
            if active_state in visited_leaf_states:
                continue
            visited_leaf_states.add(active_state)
            reachable.update(machine.ancestors(active_state))

            active_hierarchy = set(machine.ancestors(active_state))
            enabled = [
                transition
                for transition in machine.transitions
                if transition.source in active_hierarchy
            ]
            if not enabled:
                deadlocks.add(active_state)
                continue

            for transition in enabled:
                successor = machine.enter(transition.target)
                if successor not in shortest_paths:
                    shortest_paths[successor] = (
                        *shortest_paths[active_state],
                        transition,
                    )
                pending.append(successor)

        unreachable = set(states_by_id) - reachable
        return ModelCheckResult(
            initial_state=initial_leaf,
            reachable_states=tuple(sorted(reachable)),
            unreachable_states=tuple(sorted(unreachable)),
            deadlocks=tuple(sorted(deadlocks)),
            explored_configurations=len(visited_leaf_states),
            deadlock_paths={
                state_id: shortest_paths[state_id]
                for state_id in deadlocks
            },
        )

    def check_eventually(
        self,
        machine: StateMachine,
        target_state: str,
        *,
        max_depth: int = 100,
        max_states: int = 10_000,
    ) -> LivenessCheckResult:
        """Check ``eventually target_state`` with bounded state exploration.

        A deadlock that occurs before the target is reached is treated as a
        liveness violation under deadlock-stuttering semantics. Otherwise, a
        reachable cycle avoiding the target is a lasso counterexample.
        """
        if target_state not in machine.states_by_id:
            raise ValueError(f"Unknown liveness target state '{target_state}'")
        if max_depth < 0:
            raise ValueError("max_depth must be zero or greater")
        if max_states < 1:
            raise ValueError("max_states must be at least one")

        machine.validate()
        initial = machine.enter(machine.initial)
        if target_state in machine.ancestors(initial):
            return LivenessCheckResult(
                property=f"eventually {target_state}",
                status="satisfied",
                counterexample=None,
                explored_configurations=1,
                depth_bound=max_depth,
                state_cap=max_states,
                depth_bound_hit=False,
                state_cap_hit=False,
            )

        depths = {initial: 0}
        pending: deque[str] = deque([initial])
        adjacency: dict[str, list[tuple[str, Transition]]] = {}
        deadlocks: set[str] = set()
        depth_bound_hit = False
        state_cap_hit = False

        while pending:
            current = pending.popleft()
            current_depth = depths[current]
            active_hierarchy = set(machine.ancestors(current))
            enabled = [
                transition
                for transition in machine.transitions
                if transition.source in active_hierarchy
            ]
            adjacency[current] = []
            if not enabled:
                deadlocks.add(current)
                continue
            if current_depth >= max_depth:
                depth_bound_hit = True
                continue

            for transition in enabled:
                successor = machine.enter(transition.target)
                adjacency[current].append((successor, transition))
                if successor in depths:
                    continue
                if len(depths) >= max_states:
                    state_cap_hit = True
                    continue
                depths[successor] = current_depth + 1
                pending.append(successor)

        safe_states = {
            state_id
            for state_id in depths
            if target_state not in machine.ancestors(state_id)
        }
        safe_adjacency = {
            state_id: [
                (successor, transition)
                for successor, transition in adjacency.get(state_id, [])
                if successor in safe_states
            ]
            for state_id in safe_states
        }
        paths = self._shortest_paths(initial, safe_adjacency)

        candidates: list[tuple[tuple[Transition, ...], str, int | None]] = []
        for state_id in deadlocks & safe_states:
            prefix = paths.get(state_id)
            if prefix is not None:
                candidates.append((prefix, state_id, None))

        for source in safe_states:
            prefix = paths.get(source)
            if prefix is None:
                continue
            for successor, first_transition in safe_adjacency.get(source, []):
                return_path = self._shortest_path(
                    successor,
                    source,
                    safe_adjacency,
                )
                if return_path is None:
                    continue
                loop = (first_transition, *return_path)
                candidates.append(((*prefix, *loop), source, len(prefix)))

        bounded_candidates = [
            item for item in candidates if len(item[0]) <= max_depth
        ]
        if bounded_candidates:
            transitions, terminal, loop_start = min(
                bounded_candidates,
                key=lambda item: (len(item[0]), tuple(t.id for t in item[0])),
            )
            counterexample = LivenessCounterexample(
                transitions=transitions,
                terminal_state=terminal,
                loop_start_index=loop_start,
            )
            return LivenessCheckResult(
                property=f"eventually {target_state}",
                status="violated",
                counterexample=counterexample,
                explored_configurations=len(depths),
                depth_bound=max_depth,
                state_cap=max_states,
                depth_bound_hit=depth_bound_hit,
                state_cap_hit=state_cap_hit,
            )

        status = (
            "inconclusive"
            if depth_bound_hit or state_cap_hit
            else "satisfied"
        )
        return LivenessCheckResult(
            property=f"eventually {target_state}",
            status=status,
            counterexample=None,
            explored_configurations=len(depths),
            depth_bound=max_depth,
            state_cap=max_states,
            depth_bound_hit=depth_bound_hit,
            state_cap_hit=state_cap_hit,
        )

    @staticmethod
    def _shortest_paths(
        initial: str,
        adjacency: dict[str, list[tuple[str, Transition]]],
    ) -> dict[str, tuple[Transition, ...]]:
        paths: dict[str, tuple[Transition, ...]] = {initial: ()}
        pending: deque[str] = deque([initial])
        while pending:
            current = pending.popleft()
            for successor, transition in adjacency.get(current, []):
                if successor in paths:
                    continue
                paths[successor] = (*paths[current], transition)
                pending.append(successor)
        return paths

    @staticmethod
    def _shortest_path(
        start: str,
        target: str,
        adjacency: dict[str, list[tuple[str, Transition]]],
    ) -> tuple[Transition, ...] | None:
        paths: dict[str, tuple[Transition, ...]] = {start: ()}
        pending: deque[str] = deque([start])
        while pending:
            current = pending.popleft()
            if current == target:
                return paths[current]
            for successor, transition in adjacency.get(current, []):
                if successor in paths:
                    continue
                paths[successor] = (*paths[current], transition)
                pending.append(successor)
        return None
