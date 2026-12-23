# Multi-Agent Smart Water Distribution with Computer Vision-Based Container Detection and AI-Driven Behavior Forecasting for Disaster Relief in Smart Cities

Research code for the IEEE ICA 2025 paper: a simulator and unit-tested agent code. **It is not validated on hardware: no trained
detector or forecaster is included, and nothing here has been run on a physical dispenser.** The design is that each dispenser is an
autonomous edge agent that verifies the container (MobileNet-SSD, TFLite), forecasts short-term demand (LSTM, TFLite), chooses
`{dispense, wait, forward_request}` with a PPO-trained policy, and coordinates with neighbours over MQTT / LoRa / NB-IoT. The agent code
does not call a cloud service; the optional dashboard feed (`gateway/firebase_bridge.py`, `Admin-Web/`) writes to Firebase.

> **Read "Status and known gaps" before citing any number from this repository.** What is implemented, what has only been
> tested against simulated peripherals, and what is *not* included is listed explicitly below.
>
> **The hardware performance figures in the ICA 2025 paper are not measurements of physical dispensers:** 94.5 % success, 1.3 s latency and a
> 32 % fairness improvement (laboratory setting); 92 % success, 1.5 s latency and 4.7 / 5 user satisfaction (field setting); over 92 %
> container-detection accuracy; an 18 % shorter delivery time and 22 % higher resource utilisation. This repository contains no logs or
> data behind them, and they must not be used or cited as results. The performance numbers in this README come from simulation, the
> software-in-the-loop harness, or software-timing runs on one Linux machine and on one Raspberry Pi 5, are labelled as such, and none comes from
> physical dispensers.

## Repository layout

| Path | What it is |
|---|---|
| `agent/` | Edge agent: `main.py` (control loop), `hardware.py` (Table I sensors + pump), `perception.py` (camera, SSD detector, volume calibration), `forecast.py` (LSTM/TFLite + EMA fallback), `policy.py` (NumPy PPO actor), `comms.py` (MQTT, SX1278 LoRa, SIM7000 NB-IoT), `spec.py` (state/action definition), `metrics.py` |
| `sim/` | Gymnasium multi-agent simulator, baselines (heuristic, centralised), experiment runner; `connectivity.py` (broker-outage environment and ablation variants), `train_variants.py`, `run_paper_experiments.py` (v2 paper experiments) |
| `train/` | `train_ppo.py` (Stable-Baselines3 PPO -> NumPy export), `train_forecaster.py` (LSTM -> TFLite) |
| `gateway/` | `lora_gateway.py` (SX1278 -> MQTT), `firebase_bridge.py` (MQTT -> Firebase for Admin-Web) |
| `dashboard/node-red-flow.json` | Node-RED dashboard flow (Fig. 9) |
| `agent/timing.py`, `tools/bench_stages.py` | Per-stage timing of the control loop and a benchmark that runs on a PC or on the Pi (see "Timing the stages") |
| `tools/calibrate_volume.py` | Bounding-box volume calibration with 200/500/600 ml reference containers |
| `config/agent.example.yaml` | Per-dispenser configuration (pins, link, model paths) |
| `tests/` | 85 tests (`python -m pytest`). How many pass or skip depends on what is installed (OpenCV, TensorFlow, PyTorch, `amqtt`, Mosquitto); see "Tested with" |
| `IOT/` | ESP32-CAM sketches used **only to collect the training images** (Edge Impulse). Not the dispenser firmware. |
| `computer-vision-...-export/` | Edge Impulse dataset export (134 images) |
| `results/`, `models/ablation/` | Output of the v2 paper simulation experiments and the PPO actors it evaluates (see "Paper v2 simulation experiments"); `results/sil/` holds the software-in-the-loop runs |
| `sim/sil/`, `sim/run_sil.py`, `deploy/` | Software-in-the-loop deployment: real agents, real Mosquitto, the real gateway scripts, simulated peripherals (see "Software-in-the-loop deployment") |
| `Admin-Web/` | Angular admin dashboard (reads Firebase) |

## Paper specification -> code

| Paper | Code | Status |
|---|---|---|
| Raspberry Pi 4 / Jetson Nano agent (Table I) | `agent/main.py`, `agent/hardware.py` (RPi.GPIO / Jetson.GPIO, BCM pins) | Implemented. Logic tested with simulated hardware. The agent software was run on one **Raspberry Pi 5** with simulated sensors and pump, a stub detector and a local Mosquitto broker (software timing only, see "Timing the stages"); **not run on a Pi 4 or a Jetson Nano, and never with real sensors, camera or pump** |
| Pi Camera v2 | `agent/perception.py::Camera` (picamera2, OpenCV fallback) | Implemented, not run on real camera |
| HC-SR04, DHT22, IR E18-D80NK | `agent/hardware.py` | Implemented, **not bench-tested**. See wiring warnings in the file (5 V echo / open-collector levels) |
| MobileNet-SSD + TFLite + bbox volume calibration | `agent/perception.py`, `tools/calibrate_volume.py` | Inference + calibration code unit-tested with a fake interpreter. **No trained model is included** (see gaps) |
| LSTM forecaster, 5-10 min horizon | `agent/forecast.py`, `train/train_forecaster.py` | Pipeline works end to end (Keras -> TFLite, max abs diff 1.5e-07). **Not validated on real data** (see gaps) |
| MARL with PPO, state `[sensors, CV flag, forecast, queue]`, actions `{dispense, wait, forward_request}` | `agent/spec.py`, `sim/env.py`, `train/train_ppo.py`, `agent/policy.py` | Implemented. One parameter-shared policy trained in simulation, executed independently per agent on local observations |
| MQTT / Mosquitto messaging | `agent/comms.py::MqttLink` | Tested end to end against a pure-Python broker (amqtt): passes with amqtt 0.12.2 and paho-mqtt 1.6.1 or 2.2.0 on Python 3.13 (Linux); a reviewer's run (not independent) on Python 3.11.18 and 3.14.5 (Windows) failed `tests/test_mqtt_integration.py`, cause not found (see "Tested with"). **Re-test against Mosquitto** |
| LoRaWAN / NB-IoT (SX1278, SIM7000) | `LoraLink` + `SX1278`, `NbIotLink` | Tested only against a fake SPI register file and a scripted AT modem. **Not on hardware. LoRa here is raw point-to-point, not LoRaWAN** |
| Central dashboard (Node-RED + Firebase) | `dashboard/node-red-flow.json`, `gateway/firebase_bridge.py`, `Admin-Web/` | Flow JSON is valid but was **not imported into Node-RED**; Firebase bridge not run against a live database |
| 20-40 % packet-loss robustness | `sim/run_experiment.py` | Simulated only (see results) |

## Status and known gaps

1. **SX1278 is not LoRaWAN-capable in the AS923 band.** The chip covers 137-525 MHz only (Semtech datasheet), so `LoraLink`
   is LoRa point-to-point at 433 MHz. For LoRaWAN in Thailand (AS923, ~920-925 MHz) use an SX1276-class module and a LoRaWAN
   stack/gateway; check the local rules for 433 MHz before deploying. The paper's "LoRaWAN" wording and the SX1278 in Table I
   cannot both be true.
2. **No MobileNet-SSD model is included.** The Edge Impulse export has 134 images with two classes ("able" / "not able");
   the 200/500/600 ml classes shown in Figs. 4-8 are not in the exported labels. Volume is estimated from bounding-box area
   against reference containers (`tools/calibrate_volume.py`), which needs a trained detector and a fixed camera distance.
   `agent/main.py` refuses to dispense without a working detector unless `cv.allow_without_model: true`.
3. **Forecaster.** On synthetic data (the only data available here) the LSTM did **not** clearly beat a simple EMA:
   held-out MAE 1.633 (LSTM, from an earlier run, see the correction below) vs 1.635 (EMA, past bins only) vs 1.654 (persistence),
   mean target 2.71 requests / 5 min. Synthetic data cannot
   say anything about real accuracy. Train on real logs (`python -m train.train_forecaster --csv usage.csv`) and compare against the EMA
   baseline before deploying; the agent falls back to the EMA when no model file is present. The demo model is therefore not shipped.

   > **Correction (24 Dec 2026).** An earlier version of this item gave the EMA as 1.357. That figure was wrong. The EMA in
   > `train/train_forecaster.py` (commit 482ef13 and earlier) was updated with the first bin of the window it was predicting and started
   > from 0 at the train/test split, so it was not a baseline that uses past data only. The 1.635 above is a past-only EMA (warm-up on the
   > training part, alpha 0.3, window 12, horizon 5, same synthetic 14-day set, seed 0, 4,028 test windows), computed separately from
   > the script. The LSTM value 1.633 was taken from an earlier run and has not been reproduced: a re-run on 20 Dec 2026
   > (TensorFlow 2.22.0 CPU, Python 3.13) gave 1.687, and the reason for the difference was not investigated.
   > `train_forecaster.py` is not corrected yet, so running it still prints the old EMA figure.
4. **Simulation results do not reproduce the paper's numbers and are not comparable to them.** The paper's hardware figures are not
   measurements (see the note under the simulation table), so there is nothing here to reproduce them from. See the table below.
5. **Fairness index.** The paper does not define it. `agent/metrics.py` uses Jain's index over per-request service quality
   `1 - latency/timeout` (0 for failed requests). Change `quality()` if your definition differs.
6. **Latency of forwarded requests** is measured from the original request (the waiting time travels in the Forward message),
   but one-way radio transit time is not included because agent clocks are not synchronised.
7. **`pump relay` is required but not listed in Table I** (something must implement `dispense`). Calibrate `flow_ml_per_s`.
8. **Python versions.** The edge agent (`requirements/edge.txt`) needs Python >= 3.8. Table II lists Raspbian Buster, whose stock Python 3.7 is too old;
   use Ubuntu 20.04 or Raspberry Pi OS Bullseye+. The workstation requirements (`requirements/train.txt`) need a newer Python:
   `tensorflow>=2.15` requires Python 3.9 or newer, and TensorFlow and PyTorch publish wheels only for some Python versions. The requirements
   are not pinned; "Tested with" lists the versions that were actually run.
9. TensorFlow and PyTorch crashed when loaded in the same process in an earlier environment (the versions were not recorded, so this is not
   reproducible). A reviewer's run (not independent) on Python 3.11.18 loaded both in one pytest process (TensorFlow 2.22.0, PyTorch 2.15.0) without a crash.
   As a precaution the training scripts are still separate processes and the PPO test runs in a subprocess.
10. **Where the MQTT broker runs is not recorded in this repository.** What the code and configuration say: `agent.example.yaml`
   points the agents at a broker on a LAN address (`192.168.1.10:1883`); `gateway/lora_gateway.py` and `gateway/firebase_bridge.py`
   default to `--mqtt-host localhost`; the Node-RED flow's Mosquitto node is `localhost:1883`. No Mosquitto configuration file and
   no hardware logs are included, and the repository does not document any deployment of the agent on physical dispensers, so it does not
   show where a broker ran in the paper's laboratory or field setup.
   With the broker unreachable (nothing listening on the port), an MQTT agent still dispenses locally; `tests/test_broker_unreachable.py`
   runs the real `MqttLink` and `Agent` against a closed port and checks this. It does not tell where the broker ran in any physical deployment.
   With NB-IoT the behaviour is different: a modem error on `AT+SMPUB` makes `NbIotLink.send()` raise inside `Agent.step()`, before the
   dispense decision, and `Agent.run()` does not catch it, so the agent loop ends. `tests/test_known_gaps.py` pins this with the scripted
   modem in `tests/helpers.py`; it is not fixed yet. "Software-in-the-loop deployment" below re-creates a broker, gateway and dashboard
   path and measures what each one's loss does; it does not recover the original setup.
11. **How a request is tied to a person, and what that cannot do.** A request belongs to the visit that created it: when the presence
    sensor has read empty for `leave_after_s` (0.5 s) it is logged as `left` and dropped. A verified container that would take the tank
    below `reserve_ml` (200 ml) is forwarded to a neighbour that can pour it without breaking its own reserve, whatever the policy chose.
    An unacknowledged forward is resent every `forward_ack_timeout_s` until a copy has gone out after `max_dispense_s`, because a pouring
    neighbour reads nothing until its pump stops. Limits: there is no user identity, so the first arrival after a forward claims the
    reservation, whoever it is; two people less than `leave_after_s` apart look like one visit; a user is still told to walk before the
    acknowledgement; with a silent neighbour the origin gives up after about 24 s (before: 9 s); an agent still reads no messages while
    pouring. Tested with simulated hardware only (`tests/test_agent_coordination.py`); `leave_after_s` has not been set on a real sensor.
12. **`gateway/lora_gateway.py` and `gateway/firebase_bridge.py` do not retry their first MQTT connection.** If the broker is not
    reachable when they start, they exit (5 of 5 software-in-the-loop runs without a broker). Once connected they reconnect on their own.
    Run them under a supervisor that restarts them (for example systemd `Restart=always`). `firebase_bridge.py` gained a `--mqtt-port` option
    (it was fixed to 1883).

### Simulation results (20 agents, 100 requests, 30 evaluation seeds)

Source: `results/sim_summary.csv`, produced by `python -m sim.run_paper_experiments --eval-seeds 30 --out results/` at git commit
`caa4b19` (recorded in `results/meta.json`). Re-running that command on 9 December 2026 (Linux, Python 3.13) reproduced `sim_summary.csv`, `sim_paired_stats.csv` and `sim_episodes.csv` exactly.
Success is the mean over episodes ± the standard deviation over episodes (divides by n-1); latency and fairness are means. The PPO rows are
the mean of five independently trained policies (`models/ablation/full_seed*.npz`; 5 x 30 = 150 episodes). The last column is the range of the
five per-policy mean success rates, the spread to compare PPO differences against.

Simulator assumptions (see `sim/env.py`): forecast = noisy oracle of true arrivals, CV = Bernoulli flag with an **assumed** 92 % accuracy
(an assumption, not a measurement: the value equals the detection accuracy quoted in the paper, which is one of the figures listed at the top
that are not measurements, so it gives that figure no support), latency in *simulated* seconds, centralised baseline loses a decision cycle
(3 s timeout) when either the telemetry or the command packet is lost. PPO trained for 300k steps with packet loss sampled in [0, 40 %].

| Policy | Loss | Success % | Mean latency (s) | Jain fairness | PPO: range of the 5 policy means (success %) |
|---|---|---|---|---|---|
| heuristic (decentralised) | 0 % | 94.8 ± 4.8 | 11.9 | 0.894 | |
| centralised | 0 % | 95.1 ± 4.1 | 13.1 | 0.887 | |
| PPO (decentralised) | 0 % | 95.7 ± 4.0 | 13.7 | 0.893 | 95.3 - 96.1 |
| heuristic (decentralised) | 20 % | 95.0 ± 4.4 | 13.9 | 0.887 | |
| centralised | 20 % | 96.3 ± 3.6 | 21.4 | 0.916 | |
| PPO (decentralised) | 20 % | 95.7 ± 4.0 | 14.1 | 0.895 | 95.1 - 96.1 |
| heuristic (decentralised) | 30 % | 95.2 ± 4.2 | 13.0 | 0.897 | |
| centralised | 30 % | 94.8 ± 3.9 | 37.4 | 0.821 | |
| PPO (decentralised) | 30 % | 95.4 ± 3.9 | 13.7 | 0.898 | 95.3 - 95.6 |
| heuristic (decentralised) | 40 % | 94.8 ± 4.7 | 13.7 | 0.891 | |
| centralised | 40 % | 83.4 ± 5.7 | 51.7 | 0.617 | |
| PPO (decentralised) | 40 % | 95.5 ± 4.0 | 14.7 | 0.895 | 95.3 - 95.7 |

Reading: from 0 to 40 % packet loss the decentralised policies stay at about 95 % success. The centralised baseline is on par with the
heuristic in success up to 30 % loss, but its latency is already 21.4 s at 20 % loss and 37.4 s at 30 % (heuristic: 13.9 s and 13.0 s), and at
40 % its success falls to 83.4 %. That follows from the baseline's assumed 3 s timeout: it is consistent with the paper's resilience argument
but does not test it. PPO against the heuristic: PPO's success is 0.2 - 0.9 points higher in these four rows, and the paired 95 % intervals in
`results/sim_paired_stats.csv` contain zero in every one (at 0 % loss only just: -0.003 to 1.76 points); fairness differs by at most 0.01.
In the broker-outage window (next section) PPO is worse than the heuristic on latency and fairness. The paper's "32 % fairness improvement
over a heuristic baseline" is not reproduced by this simulator.

An earlier version of this table came from `python -m sim.run_experiment --seeds 30`, which evaluates the single demo policy
`models/policy.npz` and divides the standard deviation by n; it gave PPO 95.6 ± 3.8 % success, 13.2 s and 0.898 at 0 % loss. That script is
unchanged and still reproduces those numbers; they differ from the table above because it evaluates one policy, not the mean of five.

**The paper's hardware figures are not measurements.** The values reported there for the laboratory and field settings (all of them are
listed in the note at the top of this README) were not obtained by running the system on
physical dispensers. This repository contains no logs, data or code that produced them, they cannot be reproduced from it, and they
should not be used or cited as results. A software-timing run on one Raspberry Pi 5 exists (see "Timing the stages"); it does not measure dispensers and does not support these
figures. Measurements of physical dispensers, if and when they are made, will be added together with the protocol and the raw logs. To compute success rate, latency and fairness from your own deployment, run `agent/metrics.py` on
`logs/agent-*.jsonl`.

### Paper v2 simulation experiments

Everything below is **simulation**, not a measurement of the physical dispensers. It uses the same abstract model as above
(noisy-oracle forecast, Bernoulli CV flag, simulated seconds, the centralised baseline's assumed 3 s timeout).

```bash
pip install -r requirements/train.txt
# 4 PPO variants x 5 training seeds (300k steps each); one process per run, see the docstring of sim/train_variants.py
python -m sim.train_variants --variant full --seeds 0 1 2 3 4        # also: no_forecast, no_volume, no_fairness
python -m sim.run_paper_experiments --eval-seeds 30 --out results/
python -m pytest tests/test_connectivity.py
```

* Scenarios: packet loss 0 / 20 / 30 / 40 %; the broker unreachable for 100-200 s (covers the demand surge); unreachable for the whole run.
  `sim/connectivity.py::OutageEnv` forces the drop probability to 1.0 inside the outage window.
* Ablations (no forecast, no volume estimate, no fairness term) are retrained PPO policies; the trained actors are in `models/ablation/`.
* Outputs: `results/sim_episodes.csv` (one row per episode), `sim_summary.csv`, `sim_paired_stats.csv` (paired differences with 95 % intervals),
  `sim_tables.tex`, `meta.json` (software versions, parameters, git commit `caa4b19`). In `sim_paired_stats.csv` every row compares PPO (full) with
  the heuristic, including the rows labelled `ablation`, which repeat the PPO-versus-heuristic numbers of the same episodes: the file has no
  comparison of an ablated variant with the full policy.
* Reading the results, per metric (PPO minus heuristic, mean over 30 paired evaluation seeds, 95 % interval):
  * Success rate: the interval contains zero in every scenario.
  * Latency and fairness: with no outage and under packet loss the intervals contain zero. In the 100-200 s outage window PPO is **slower
    by 1.8 s [0.6, 3.0]** and **less fair by 0.019 [-0.033, -0.005]**; its success there differs by -0.4 points [-1.3, 0.5].
  * Ablations (point estimates from `sim_summary.csv`, 5 training seeds each, **no interval computed**): removing the volume estimate lowers
    success by 1.1, 1.5 and 1.3 points (0 % loss, 40 % loss, outage window) and raises latency by 1.6, 2.9 and 2.1 s; the standard deviation
    of that variant's per-seed means is 1.15, 1.01 and 0.29 points. The other two ablations are within 0.6 points of the full policy in success.
    These data do not show that no component has an effect, nor that one does; a paired full-versus-ablated analysis has not been done.
  * The centralised baseline's loss under packet loss follows from its assumed timeout.

### Software-in-the-loop deployment

**What this is.** The paper describes a laboratory and a field setup, but this repository holds no record of where the MQTT broker, the
gateway and the dashboard ran, and nothing here recovers it. This is a *re-created reference deployment* on one Linux machine, used to
measure what the loss of each part does to service. It is not a measurement of physical dispensers.

| Real | Simulated |
|---|---|
| `agent.main.Agent` with the real `MqttLink` or `LoraLink`, 10 agents | pump, tank, sensors and camera (`SimHardware`); the detector always says "valid, 500 ml" |
| Mosquitto 2.0.18 as an operating-system process, configuration in `deploy/mosquitto.sil.conf` | the SX1278 radio (`sim/sil/radio.py`, UDP on localhost, 5 % independent loss, no collisions or range) |
| `gateway/firebase_bridge.py` and `gateway/lora_gateway.py` as separate processes | the Firebase database (`sim/sil/firebase_stub.py` records the PUT requests); `RPi.GPIO` |
| paho-mqtt reconnect behaviour | the users (Poisson arrivals, one person at the sensor at a time, 120 s patience, 5 s walk when redirected) and the clock |

**The tables below were measured at git commit `84b88ae` (`results/sil/meta.json`), before the coordination change in gap 11, and have not been re-run.**

Not covered: Node-RED and the Angular Admin-Web (not run), the NB-IoT modem (see gap 10), the SX1278 driver (tested separately), real radio
propagation, and any field condition. Agents 1-5 have a 15 L tank; agents 6-10 hold 700 ml, enough for one 500 ml request, so their later
users need a neighbour. Each run has 300 simulated seconds and an outage window of 90-180 s; about 100 users per run, 5 seeds per scenario.

```bash
sudo apt-get install mosquitto            # the broker is started and stopped by the scripts
python -m sim.run_sil --seeds 5 --k 5     # 8 scenarios x 5 seeds, k = simulated seconds per real second; about 20 minutes
python -m sim.run_sil --seeds 5 --realtime        # MQTT broker-window scenario at k = 1 (about 15 minutes)
python -m sim.sil.reconnect_test          # real-time reconnect measurement (about four minutes)
python -m pytest tests/test_sil_smoke.py  # 40-second smoke test of the harness
```

Outputs: `results/sil/summary.md|csv` (k = 5), `summary_realtime.md|csv` (k = 1), `reconnect.json`, `meta.json`, and per-run folders in
`results/sil/runs*/` with every user's outcome (`users.csv`), the agents' own logs and the broker configuration used.

Success rate of users, by when they arrived (before / during / after the 90-180 s outage window), mean over 5 runs:

| Link | What is switched off | Before | During | After | Dashboard feed during |
|---|---|---|---|---|---|
| LoRa | nothing | 100 % | 100 % | 100 % | running (about 49 PUT/min) |
| LoRa | broker, 90 s | 100 % | 100 % | 100 % | stops |
| LoRa | broker, whole run | 100 % | 100 % | 100 % | none; gateway and bridge exit at start |
| LoRa | gateway, 90 s | 100 % | 100 % | 100 % | stops |
| MQTT | nothing | 100 % | 100 % | 100 % | running (about 52 PUT/min) |
| MQTT | Firebase bridge, 90 s | 100 % | 100 % | 100 % | stops |
| MQTT | broker, 90 s (k = 1) | 100 % | 95.9 % | 100 % | stops |
| MQTT | broker, whole run | 65.2 % | 50.6 % | 48.8 % | none; bridge exits at start |

Reading it:

* With the **LoRa link the agents never touch the broker**: neighbours talk over the radio and the gateway is a one-way bridge to MQTT.
  Losing the broker, the gateway or the dashboard path costs service nothing, only the monitoring feed.
* With the **MQTT link the broker is on the coordination path**. A dispenser with water serves its users whatever happens (high-tank users:
  100 % in every scenario). A dispenser that must pass a user to a neighbour can do so only while its neighbour information is fresh
  (30 s without a state message and it is stale; states are sent every 15 s). With no broker at all, users of the low-tank dispensers
  succeed 29 % / 2 % / 0 % (before / during / after): only each dispenser's first request is served.
* In the 90 s broker outage at real-time speed, 92 % of low-tank users were served in the window and 6 of about 508 users gave up after 120 s.
  Users who arrived in the first 15 s of the outage were redirected normally (about 5 s); those who arrived later waited for the broker, and
  across all users who arrived in the window the mean time to service was 36 s (95th percentile 116 s). Agents received their first neighbour message 37-47 s after the broker came
  back. The reconnect test measured 4.5 s, 0.5 s and 36.5 s after outages of 10 s, 30 s and 90 s (one run each; paho-mqtt's default back-off
  doubles from 1 s up to 120 s, so the delay depends on when the next attempt falls). The same scenario at k = 5 gives 88.3 % in the
  window, because that back-off runs in real seconds; quote the k = 1 run.
* A redirected user is told to walk to the neighbour when the forward is *sent*, before the acknowledgement. If the message is lost, the
  neighbour treats the arrival as a new request. In these runs the origin then returned the request to its own queue (log: "request returned
  to local queue") and kept it until it timed out; the agent now does that only if the same person is still at its sensor (gap 11).

## Timing the stages

`agent/timing.py` times every stage of the control loop (sensor read, camera frame, detector, forecaster, policy, link send/poll and
the whole tick) without editing the agent. `tools/bench_stages.py` drives an agent through scripted user cycles (arrival, decision,
a tank too low so the forward path runs) and writes a JSON file with the timings and a description of the machine. The same command
runs on a PC and on the Raspberry Pi; **a laptop number is not a Pi number**, so never put them in one table without naming the machine.

```bash
python -m tools.bench_stages                                   # simulated hardware, in-memory link, stub detector
python -m tools.bench_stages --detector fake                   # real resize/colour/normalise + output decoding, instant fake model
python -m tools.bench_stages --detector tflite --model models/container_ssd.tflite --labels models/labels.txt --images frames/
python -m tools.bench_stages --link mqtt --mqtt-host <broker> --tcp-nodelay   # through a running Mosquitto, adds the link round trip
python -m tools.bench_stages --hardware real --config config/agent.yaml       # on the Pi: real sensor reads, the pump never runs
python -m pytest -m timing                                     # wall-clock budget checks (TIMING_BUDGET_SCALE=10 on a Pi)
```

Times are inclusive (`agent.step` contains `hw.read`, `policy.act`, ...) and in milliseconds; results go to `results/timing/`.
`--detector tflite` is the only mode that times real model inference and needs a model (none is included). The sensor read
(`--hardware real`) matters on the Pi: the DHT22 read is slow. The test suite checks the stopwatch with an injected clock; the
`timing` tests only compare wall-clock times with loose budgets and are not performance claims.

**Finding (one Linux machine, Mosquitto 2.0.18, paho-mqtt 2.2.0, loopback, 100-200 round trips each):** a Forward/ACK round trip
through the broker took about 90 ms with default settings and about 0.9 ms with `--tcp-nodelay` on the clients *and*
`set_tcp_nodelay true` in `mosquitto.conf` (only the clients: about 45 ms; only the broker: still about 90 ms). The agent code does not set
TCP_NODELAY today. This was not measured on Wi-Fi. Run by Claude (an AI model) on a machine that is not the author's; the
raw data is not in this repository. A separate run on one Raspberry Pi 5 is described next; it used a different commit and a
different machine and software setup, so the two runs are not compared here.

### Raspberry Pi 5 run, 12 December 2026 (software timing only)

One Raspberry Pi 5 Model B Rev 1.1 (1 GB), Debian 13 (trixie), kernel 6.18.65+rpt-rpi-2712, Python 3.13.5, this repository at commit `edd533e`.
Sensors and pump are simulated, the detector is a stub, and Mosquitto ran on the same Pi (localhost). The protocol was committed before the
run and no round was repeated or dropped. 15 of 15 rounds finished (3 cases, 5 rounds each, 2000 steps per round); `get_throttled` was `0x0`
before and after every round. The test suite gave 82 passed, 3 skipped (the reasons were not recorded). Means over the 5 rounds, in ms:

| Case | `agent.step` mean / p99 | `agent.decide` mean / p99 | link round trip, mean |
|---|---|---|---|
| in-memory link | 0.012 / 0.088 | 0.065 / 0.099 | 0.26 |
| MQTT, default clients | 0.045 / 0.476 | 0.269 / 0.741 | 88.0 |
| MQTT, `TCP_NODELAY` on the clients | 0.040 / 0.437 | 0.235 / 0.625 | 44.1 |

No ping was lost (0 of 1000 per case, 200 per round) and no step went without its ACK. In every MQTT round the median round trip is almost
exactly 88.00 ms (default) or 44.00 ms (clients with `TCP_NODELAY`). That is the pattern a TCP delayed-ACK stall of about 40 ms would give,
but the cause was not investigated on the Pi, and the broker-side setting was not tried there: read these as properties of this client and
broker configuration, not as the cost of MQTT in general. All values cover only the agent's own code and a loopback link. Not measured:
dispensing success, fairness, users, detector speed or accuracy, real sensors, camera, pump. These measurements neither support nor reproduce
any figure of the ICA 2025 paper. The raw archive (with its SHA-256) and the protocol are in the companion repository
[edge-deployed-multi-agent-smart-water-distribution](https://github.com/TongAntonio/edge-deployed-multi-agent-smart-water-distribution),
`results/pi_20261212T140448Z.tar.gz`.

## Quick start

```bash
pip install -r requirements/train.txt            # workstation
python -m pytest                                 # 85 tests collected; how many pass depends on the installed packages (see "Tested with")
python -m train.train_ppo --timesteps 300000     # -> models/policy.npz (PyTorch process)
python -m train.train_forecaster --csv usage.csv # -> models/forecaster.tflite (TensorFlow process); --synthetic = smoke test only
python -m sim.run_experiment --seeds 30          # single demo policy models/policy.npz, population std (the table's earlier version)
python -m sim.run_paper_experiments --eval-seeds 30 --out results/   # the simulation results above (about 30 s on one core)

# one simulated dispenser (no GPIO/camera; needs an MQTT broker on localhost)
python -m agent.main --simulate

# real dispenser (Raspberry Pi 4 / Jetson Nano)
pip install -r requirements/edge.txt
cp config/agent.example.yaml config/agent.yaml   # edit pins, link, agent_id, neighbours
python -m tools.calibrate_volume --config config/agent.yaml
python -m agent.main --config config/agent.yaml
```

`models/policy.npz` is a demo policy trained **in the simulator**; retrain after changing `sim/env.py` or `agent/spec.py`
(the observation layout must match between training and deployment).

### Tested with

| Environment | Packages | `python -m pytest` |
|---|---|---|
| Linux, Python 3.13.18 (run by Claude, not on the author's machine) | numpy 2.5.5, gymnasium 1.4.0, opencv-python-headless 5.1.0.95, paho-mqtt 2.2.0 (full suite) and 1.6.1 (`tests/test_mqtt_integration.py` only, passed), amqtt 0.12.2, pandas, PyYAML; **no** TensorFlow, PyTorch, Stable-Baselines3 or Mosquitto | 85 collected: 81 passed, 4 skipped |
| the same without OpenCV (paho-mqtt 1.6.1) | | 6 failed (`tests/test_perception.py`, `import cv2`), 74 passed, 5 skipped |
| Windows, Python 3.14.5 and 3.11.18 (reviewer run, not independent; commit `75b6c1c`) | `requirements/train.txt` plus OpenCV; TensorFlow 2.22.0 and PyTorch 2.15.0 on 3.11.18; MQTT test with amqtt 0.12.2 on 3.14.5, and with amqtt 0.12.2 + paho-mqtt 2.2.0 or amqtt 0.11.4 + paho-mqtt 1.6.1 on 3.11.18; no Mosquitto; full package list not recorded | 82 passed, 2 skipped (Mosquitto missing), 1 failed: `tests/test_mqtt_integration.py` (on both Pythons, with each package combination listed) |
| Raspberry Pi 5 Model B, Debian 13, Python 3.13.5, commit `edd533e` (12 December 2026) | numpy 2.5.5, gymnasium 1.4.0, opencv-python-headless 5.1.0.95, paho-mqtt 2.2.0, PyYAML 6.0.4, pytest 9.2.0; Mosquitto (Debian package) on localhost; **no** amqtt, TensorFlow, PyTorch or Stable-Baselines3 | 85 collected: 82 passed, 3 skipped (reasons not recorded) |

Not run: Mosquitto-dependent tests in the Linux 3.13 environment above, TensorFlow or PyTorch on Linux, any Raspberry Pi other than the one Pi 5 above, and anything with real sensors, camera or pump. The reviewer's MQTT test failure is not reproduced on
Linux with Python 3.13 and its cause is not known. `requirements/train.txt` now lists OpenCV, which the perception tests need.

## AI assistance

Parts of this repository were developed with Claude (Anthropic), an AI model, at the author's request. Claude wrote the
experiment scripts for the simulation results, the software-in-the-loop harness and the timing benchmark, fixed three
coordination bugs in the edge agent, and wrote or revised much of this README. Claude ran the simulation and
software-in-the-loop experiments and the Linux checks noted above. The author ran the PC timing benchmark and the
Raspberry Pi 5 test.

The author wrote the web dashboard (`Admin-Web/`) and the Arduino image-collection sketches (`IOT/`). The code first added
in commit `caa4b19` (edge agent, gateway, simulator, training scripts, tools and tests) may have been written with AI
assistance; the author does not recall the details.

## License

The code written for this project is released under the [MIT License](LICENSE); the image dataset under CC BY 4.0 (below). Third-party files keep their own licenses: the
Angular admin dashboard in `Admin-Web/` bundles the SB Admin 2 template and the Bootstrap, jQuery, Flot, Morris.js, DataTables,
Font Awesome and related libraries under `Admin-Web/Angular-WebApp/dist/assets/` (headers and license files in those folders apply).
The dataset folder `computer-vision-based-container-detection-for-disaster-relief-in-smart-cities-export/` (134 images and labels)
is licensed separately under [CC BY 4.0](computer-vision-based-container-detection-for-disaster-relief-in-smart-cities-export/LICENSE.md).

## How to cite

`CITATION.cff` (GitHub's "Cite this repository" button) and `.zenodo.json` hold the citation metadata. Cite the paper for the
system and this repository for the code and simulation results. Do not cite the paper's hardware performance figures as results
(see "Simulation results"):

> W. Chumyen, "Multi-Agent Smart Water Distribution with Computer Vision-Based Container Detection and AI-Driven Behavior
> Forecasting for Disaster Relief in Smart Cities," 2025 IEEE International Conference on Agentic AI (ICA), Wuhan, China,
> 2025, pp. 7-11, doi: 10.1109/ICA67499.2025.00011.

A versioned archive of this repository is deposited on Zenodo for each release; the DOI will be added here and to `CITATION.cff`
once the first release has been archived.

## Security notes

* `IOT/*.ino` no longer contain Wi-Fi credentials: copy `secrets.h.example` to `secrets.h` (git-ignored) in each sketch folder.
  Earlier commits still contain the old SSID/password in the public history - **change that Wi-Fi password**.
* `Admin-Web/Angular-WebApp/src/environments/environment.ts` now holds placeholders (`YOUR_...`) instead of a real Firebase
  config; fill in your own project's values to run the dashboard. The prebuilt `dist/main.bundle.js` was edited the same way,
  so it will not connect to anything until you rebuild it (`ng build`) with real values. Earlier commits still contain the
  old Firebase web config in the public history: a web API key is not a secret by itself, but the old project's Realtime
  Database rules must not allow public read/write, and the key should be restricted (or rotated) in the Google Cloud console.

## Suggested wording for the paper's Appendix A

"Code for the edge agent, simulator, training scripts and gateway is available at <repo>. The repository contains no hardware logs or
real usage logs, and the trained container-detection model is not included; it provides the dataset export, training/export scripts and a
simulator-trained demonstration policy. None of the performance numbers it reports comes from physical dispensers; they come from simulation, software-in-the-loop runs, or software-timing runs on one Linux machine and on one Raspberry Pi 5 with simulated sensors and pump."
