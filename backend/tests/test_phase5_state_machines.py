import pytest

from app.phase5.model_checker import StateSpaceExplorer
from app.phase5.state_machines import State, StateMachine, Transition


def test_bfs_reports_unreachable_states_and_deadlocks() -> None:
    machine = StateMachine(
        states=(
            State("start"),
            State("active"),
            State("done"),
            State("orphan"),
        ),
        transitions=(
            Transition("begin", "start", "active"),
            Transition("finish", "active", "done"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check(machine)

    assert result.initial_state == "start"
    assert result.reachable_states == ("active", "done", "start")
    assert result.unreachable_states == ("orphan",)
    assert result.deadlocks == ("done",)
    assert [transition.id for transition in result.deadlock_paths["done"]] == [
        "begin",
        "finish",
    ]
    assert result.explored_configurations == 3


def test_hierarchical_entry_and_ancestor_transition_are_explored() -> None:
    machine = StateMachine(
        states=(
            State("workflow"),
            State("processing", parent_id="workflow", initial=True),
            State("queued", parent_id="processing", initial=True),
            State("running", parent_id="processing"),
            State("completed"),
            State("aborted"),
            State("unused"),
        ),
        transitions=(
            Transition("start-job", "queued", "running"),
            Transition("finish-job", "running", "completed"),
            Transition("abort", "processing", "aborted"),
        ),
        initial="workflow",
    )

    result = StateSpaceExplorer().check(machine)

    assert result.initial_state == "queued"
    assert result.reachable_states == (
        "aborted",
        "completed",
        "processing",
        "queued",
        "running",
        "workflow",
    )
    assert result.unreachable_states == ("unused",)
    assert result.deadlocks == ("aborted", "completed")


def test_hierarchy_requires_one_initial_child_for_composite_state() -> None:
    with pytest.raises(ValueError, match="exactly one initial child"):
        StateMachine(
            states=(
                State("parent"),
                State("first", parent_id="parent"),
                State("second", parent_id="parent"),
            ),
            transitions=(),
            initial="parent",
        )


def test_hierarchy_rejects_parent_cycles() -> None:
    with pytest.raises(ValueError, match="cycle"):
        StateMachine(
            states=(
                State("first", parent_id="second"),
                State("second", parent_id="first"),
            ),
            transitions=(),
            initial="first",
        )


def test_multiple_outgoing_transitions_are_explored_as_nondeterminism() -> None:
    machine = StateMachine(
        states=(State("start"), State("left"), State("right")),
        transitions=(
            Transition("choose-left", "start", "left"),
            Transition("choose-right", "start", "right"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check(machine)

    assert result.reachable_states == ("left", "right", "start")
    assert result.deadlocks == ("left", "right")


def test_eventually_finds_shortest_deadlock_counterexample() -> None:
    machine = StateMachine(
        states=(
            State("start"),
            State("direct_deadlock"),
            State("intermediate"),
            State("later_deadlock"),
            State("goal"),
        ),
        transitions=(
            Transition("short-failure", "start", "direct_deadlock"),
            Transition("long-failure-step-1", "start", "intermediate"),
            Transition("long-failure-step-2", "intermediate", "later_deadlock"),
            Transition("reach-goal", "intermediate", "goal"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check_eventually(machine, "goal")

    assert result.status == "violated"
    assert result.counterexample is not None
    assert [transition.id for transition in result.counterexample.transitions] == [
        "short-failure"
    ]
    assert result.counterexample.terminal_state == "direct_deadlock"
    assert result.counterexample.loop_start_index is None


def test_eventually_returns_lasso_for_shortest_goal_avoiding_cycle() -> None:
    machine = StateMachine(
        states=(State("start"), State("waiting"), State("goal")),
        transitions=(
            Transition("enter-wait", "start", "waiting"),
            Transition("wait-again", "waiting", "waiting"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check_eventually(machine, "goal")

    assert result.status == "violated"
    assert result.counterexample is not None
    assert [transition.id for transition in result.counterexample.transitions] == [
        "enter-wait",
        "wait-again",
    ]
    assert result.counterexample.loop_start_index == 1
    assert result.counterexample.terminal_state == "waiting"


def test_eventually_reports_state_cap_without_unbounded_search() -> None:
    machine = StateMachine(
        states=(State("start"), State("middle"), State("goal")),
        transitions=(
            Transition("advance-1", "start", "middle"),
            Transition("advance-2", "middle", "goal"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check_eventually(
        machine,
        "goal",
        max_states=2,
    )

    assert result.status == "inconclusive"
    assert result.state_cap_hit is True
    assert result.explored_configurations == 2
    assert result.counterexample is None


def test_eventually_reports_depth_bound_without_claiming_success() -> None:
    machine = StateMachine(
        states=(State("start"), State("middle"), State("goal")),
        transitions=(
            Transition("advance-1", "start", "middle"),
            Transition("advance-2", "middle", "goal"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check_eventually(
        machine,
        "goal",
        max_depth=1,
    )

    assert result.status == "inconclusive"
    assert result.depth_bound_hit is True
    assert result.counterexample is None


def test_eventually_is_satisfied_when_every_path_reaches_target() -> None:
    machine = StateMachine(
        states=(State("start"), State("left"), State("right"), State("done")),
        transitions=(
            Transition("choose-left", "start", "left"),
            Transition("choose-right", "start", "right"),
            Transition("left-done", "left", "done"),
            Transition("right-done", "right", "done"),
        ),
        initial="start",
    )

    result = StateSpaceExplorer().check_eventually(machine, "done")

    assert result.status == "satisfied"
    assert result.counterexample is None
    assert result.state_cap_hit is False
    assert result.depth_bound_hit is False
