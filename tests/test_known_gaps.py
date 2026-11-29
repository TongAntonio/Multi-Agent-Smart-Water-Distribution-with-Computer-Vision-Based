"""A documented gap (README, "Status and known gaps"), pinned so that a fix is noticed.

An NB-IoT modem error raises inside `Agent.step()` before the dispense decision, and `Agent.run()` does not catch it.
The test asserts the CURRENT behaviour; when the gap is fixed it fails and should be rewritten to expect the dispense.
"""
import pytest

from agent.comms import NbIotLink
from agent.config import load_config
from agent.hardware import SimHardware
from agent.main import Agent
from agent.policy import HeuristicPolicy

from .helpers import FakeModem
from .test_agent import Clock, Det


def test_nbiot_modem_error_currently_ends_the_step_before_dispensing(tmp_path):
    cfg = load_config(); cfg.update(agent_id=1, simulate_hardware=True, log_dir=str(tmp_path))
    hw = SimHardware(level_ml=15000.0); hw.set_present(True)
    agent = Agent(cfg, hw, NbIotLink(1, ser=FakeModem(fail_on="AT+SMPUB")), None, Det(), policy=HeuristicPolicy(), clock=Clock())
    with pytest.raises(RuntimeError):
        agent.step()
    assert hw.level == 15000.0                       # nothing was dispensed
