"""The approved Daily Drill plan limits active time and permits resuming."""
from retype.services.drill_timer import DrillTimer


def test_approved_plan_pauses_idle_focus_and_explicit_pause():
    now = [100.0]
    timer = DrillTimer(clock=lambda: now[0])
    assert timer.tick() == 0
    assert timer.input()
    now[0] += 10
    assert timer.input()
    now[0] += 50
    assert timer.tick() == 40
    now[0] += 100
    assert timer.tick() == 40
    assert timer.input()
    now[0] += 5
    timer.focus_lost()
    now[0] += 100
    assert timer.tick() == 45
    assert timer.input()
    now[0] += 7
    timer.pause()
    now[0] += 100
    assert not timer.input()
    assert timer.tick() == 52
    timer.resume()
    assert timer.input()
    now[0] += 4
    assert timer.tick() == 56


def test_approved_plan_restores_elapsed_and_stops_at_900_seconds():
    now = [0.0]
    timer = DrillTimer(elapsed=895, clock=lambda: now[0])
    assert timer.input()
    now[0] = 6
    assert timer.tick() == 900
    assert timer.finished
    assert not timer.input()
    assert DrillTimer(elapsed=timer.elapsed, clock=lambda: now[0]).finished
