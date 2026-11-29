"""Coordination between dispensers: a short tank hands the user over, a forward survives the neighbour's pour,
and a request belongs to the person who is at the sensor."""
from agent.comms import Forward, MemoryBus, MemoryLink
from agent.hardware import SimHardware
from agent.spec import WAIT

from .test_agent import AlwaysDispense, Clock, Det, make_agent, records


class AlwaysWait:
    def act(self, obs, deterministic=True, rng=None): return WAIT


def _short_and_full(tmp_path, a_level=600.0, b_level=15000.0, **a_kw):
    """Dispenser 1 holds a_level ml, dispenser 2 holds b_level ml; 1 has heard 2's state."""
    bus, clk = MemoryBus(), Clock()
    a, ahw = make_agent(tmp_path, 1, bus, clk, level=a_level, **a_kw)
    b, bhw = make_agent(tmp_path, 2, bus, clk, level=b_level)
    b.step(); clk.advance(1); a.step()
    return bus, clk, a, ahw, b, bhw


# ------------------------------------------------------------------ 1. tank between volume and volume + reserve
def test_short_tank_hands_over_instead_of_stalling(tmp_path):
    _, clk, a, ahw, b, bhw = _short_and_full(tmp_path)                  # 600 ml, 500 ml cup, 200 ml reserve
    ahw.set_present(True)
    info = a.step()
    assert info["action"] == "forward_request" and ahw.level == 600.0
    clk.advance(0.5); b.step(); clk.advance(0.5); a.step()
    assert [r["outcome"] for r in records(tmp_path, 1)] == ["forwarded"] and len(b.queue) == 1


def test_short_tank_hands_over_even_if_the_policy_waits(tmp_path):
    _, _, a, ahw, _, _ = _short_and_full(tmp_path, policy=AlwaysWait())
    ahw.set_present(True)
    assert a.step()["action"] == "forward_request"


def test_neighbour_that_would_break_its_reserve_is_not_chosen(tmp_path):
    _, _, a, ahw, _, _ = _short_and_full(tmp_path, b_level=650.0)       # 650 - 500 < 200: useless as a target
    ahw.set_present(True)
    info = a.step()
    assert info["action"] == "wait" and len(a.queue) == 1 and not a.pending


def test_unverified_container_is_not_handed_over_by_the_reserve_rule(tmp_path):
    _, _, a, ahw, _, _ = _short_and_full(tmp_path, det=Det(valid=False), policy=AlwaysDispense())
    ahw.set_present(True)
    assert a.step()["action"] == "wait" and ahw.level == 600.0


def test_tank_between_volume_and_volume_plus_reserve_forwards_to_neighbour(tmp_path):
    """Was an expected failure in test_known_gaps.py."""
    _, _, a, hw, _, _ = _short_and_full(tmp_path, a_level=700.0, det=Det(vol=600))
    hw.set_present(True)
    assert a.step()["action"] == "forward_request" and hw.level == 700.0


# ------------------------------------------------------------------ 2. the neighbour is pouring when the forward arrives
class SlowPump(SimHardware):
    """dispense() blocks for `secs` of agent time, like the real pump loop; `meanwhile` runs the rest of the world."""

    def __init__(self, clock, secs, meanwhile, **kw):
        super().__init__(**kw)
        self.clock, self.secs, self.meanwhile = clock, secs, meanwhile

    def dispense(self, ml, keep_going):
        for _ in range(int(self.secs / 0.5)):
            self.clock.advance(0.5); self.meanwhile()
        return super().dispense(ml, keep_going)


def test_forward_to_a_pouring_neighbour_is_not_abandoned(tmp_path):
    _, clk, a, ahw, b, _ = _short_and_full(tmp_path, a_level=100.0)

    def meanwhile():
        if not ahw.present() and not a.pending and not records(tmp_path, 1):
            ahw.set_present(True)                                       # a user reaches dispenser 1 during 2's pour
        a.step()

    b.hw = SlowPump(clk, 18.0, meanwhile, level_ml=15000.0)             # long pour, below max_dispense_s (20 s)
    b.hw.set_present(True)
    b.step()                                                            # 2 pours; 1 forwards and retries meanwhile
    assert a.pending, "the sender gave up while the neighbour was pouring"
    asked_at = min(m["t_req"] for m in (p["req"] for p in a.pending.values()))
    clk.advance(0.25); b.step(); clk.advance(0.25); a.step()
    # b read the forward only after its pour, yet dates the request to within one retry interval of the real arrival
    assert 0.0 <= b.queue[0]["t_req"] - asked_at <= a.cfg["forward_ack_timeout_s"] + 1.0
    assert not a.pending and [r["outcome"] for r in records(tmp_path, 1)] == ["forwarded"]
    assert [r["forwarded"] for r in b.queue] == [True]                  # queued exactly once despite the retries


def test_dead_neighbour_is_still_given_up_on_after_the_longest_pour(tmp_path):
    bus, clk, a, ahw, _, _ = _short_and_full(tmp_path, a_level=100.0)
    bus.drop = 1.0
    ahw.set_present(True); a.step()
    pour, ack = a.cfg["hardware"]["max_dispense_s"], a.cfg["forward_ack_timeout_s"]
    t = 0.0
    while a.pending:
        clk.advance(0.25); t += 0.25; a.step()
        assert t <= pour + 2 * ack
    assert t >= pour + ack and 2 not in a.nbr


def test_one_copy_goes_out_after_the_longest_pour(tmp_path):
    """A radio that keeps nothing while the agent is busy pouring (a one-packet buffer, say) still gets the forward."""
    _, clk, a, ahw, b, _ = _short_and_full(tmp_path, a_level=100.0)

    def meanwhile():
        if not ahw.present() and not a.pending and not records(tmp_path, 1):
            ahw.set_present(True)
        a.step()
        b.link.inbox.clear()                                            # nothing sent during the pour survives

    b.hw = SlowPump(clk, 20.0, meanwhile, level_ml=15000.0)
    b.hw.set_present(True)
    b.step()
    for _ in range(40):
        clk.advance(0.25); a.step(); b.step()
    assert [r["outcome"] for r in records(tmp_path, 1)] == ["forwarded"] and len(b.queue) == 1


# ------------------------------------------------------------------ 3. requests belong to the person at the sensor
def _visit(agent, hw, clk, present, seconds):
    hw.set_present(present)
    for _ in range(int(seconds / 0.25)):
        agent.step(); clk.advance(0.25)


def test_request_is_dropped_when_its_user_leaves(tmp_path):
    clk, det = Clock(), Det(valid=False)
    a, hw = make_agent(tmp_path, 1, MemoryBus(), clk, det=det)
    _visit(a, hw, clk, True, 5)                                         # first person cannot be served
    first = a.queue[0]["id"]
    _visit(a, hw, clk, False, 3)
    assert not a.queue and [(r["request_id"], r["outcome"]) for r in records(tmp_path, 1)] == [(first, "left")]
    det.valid = True
    _visit(a, hw, clk, True, 1)                                         # second person is served under their own request
    last = records(tmp_path, 1)[-1]
    assert last["outcome"] == "served" and last["request_id"] != first and last["latency_s"] < 1.0


def test_sensor_flicker_does_not_create_a_second_request(tmp_path):
    clk = Clock()
    a, hw = make_agent(tmp_path, 1, MemoryBus(), clk, det=Det(valid=False))
    _visit(a, hw, clk, True, 2)
    first = a.queue[0]["id"]
    _visit(a, hw, clk, False, 0.25)
    _visit(a, hw, clk, True, 2)
    assert [r["id"] for r in a.queue] == [first] and records(tmp_path, 1) == []


def test_reservation_is_not_poured_for_someone_already_at_the_sensor(tmp_path):
    bus, clk = MemoryBus(), Clock()
    b, hw = make_agent(tmp_path, 2, bus, clk)
    _visit(b, hw, clk, True, 1)                                         # served, then stays at the sensor
    MemoryLink(1, bus).send(Forward(1, 2, 5, 123, 500, 1, 3))
    _visit(b, hw, clk, True, 3)
    assert hw.level == 14500.0 and [r["id"] for r in b.queue] == [123]
    _visit(b, hw, clk, False, 1); _visit(b, hw, clk, True, 1)           # the redirected user arrives
    assert hw.level == 14000.0 and records(tmp_path, 2)[-1]["request_id"] == 123 and not b.queue


def test_failed_forward_is_dropped_if_the_user_has_walked_away(tmp_path):
    bus, clk, a, ahw, _, _ = _short_and_full(tmp_path, a_level=100.0)
    bus.drop = 1.0
    ahw.set_present(True); a.step()
    _visit(a, ahw, clk, False, 30)
    assert not a.pending and not a.queue and [r["outcome"] for r in records(tmp_path, 1)] == ["left"]


def test_failed_forward_comes_back_to_a_user_who_stayed(tmp_path):
    bus, clk, a, ahw, _, _ = _short_and_full(tmp_path, a_level=100.0)
    bus.drop = 1.0
    ahw.set_present(True); a.step()
    _visit(a, ahw, clk, True, 30)
    assert not a.pending and len(a.queue) == 1 and a.active is a.queue[0]
