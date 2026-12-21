# Protocol draft: forecaster evaluation on public proxy demand data

Author: Wuttachai Chumyen. Draft text of 20 December 2026; header updated 21 December 2026.

**Status: DRAFT for review by Maria. Not registered. No forecast has been scored on any FIKWater file.** Every change after Maria's review is listed with its date.

Changes since the 20 December text (21 December 2026):

- Open point 8 (registration): Maria proposed the OSF "Secondary Data Preregistration" template for the FIKWater part. OSF no longer creates new projects (from 16 November 2026), so how the registration is started is still to be agreed with her.
- Open point 9 and "What will be corrected": the corrected EMA baseline exists as a separate patch to `train/train_forecaster.py` that is not committed. Whether it goes in before this run is still open.

## Purpose and limits

This protocol fixes, before any forecast is scored, how the demand forecaster of the released code is evaluated on public time series. It can show whether the LSTM forecaster beats simple baselines on this proxy data. It cannot show any benefit for water dispensers in disaster relief: the data are water flow in restaurant kitchens, not requests at dispensers.

The forecaster is described as evaluated on “public proxy series (restaurant kitchen cold-water flow)” and in no other way.

The data were inspected descriptively on 20 December 2026 (structure, gaps, mean by hour of day). No forecast has been scored. Maria sees this protocol before the first scoring run, and it is registered on OSF before that run.

## Data

Source: FIKWater, an open dataset of flow-meter readings from three commercial kitchens (OSF DOI 10.17605/OSF.IO/7BZ2M, licence CC BY 4.0, sampling every 5 s). Only cold-water demand files of Kitchen 1 and Kitchen 2 are used. Files were downloaded by the author and their SHA-256 matches the value listed on OSF.

| Series | File | Size (bytes) | SHA-256 | Span | Rows |
| --- | --- | --- | --- | --- | --- |
| Kitchen 1 cold | Kitchen 1/demand/cold | 18,840,419 | 1b5805621ac245735f4df6f0fd6ab10487f3a95d6506a9a5dc67dad1a20f3452 | 15 Feb 2019 12:10 to 4 Mar 2019 08:45 (16.9 d) | 289,851 |
| Kitchen 2 cold | Kitchen 2/demand/cold | 25,665,568 | 8f576afb2fa8360a7c5b5104a0ce7fb1f97c6f81a011a92e400e72de092d1439 | 10 Mar 2019 23:47 to 3 Apr 2019 09:55 (23.4 d) | 393,678 |

Columns: timestamp (dd/mm/yyyy HH:MM:SS, local clock, no time zone), flow\_rate, velocity, sound\_speed, flow\_today, flow\_month. The file states no unit for flow\_rate. Only flow\_rate is used.

Kitchen 3 cold (522,107 rows, 30.3 d) is excluded. Its flow\_rate never reaches zero (minimum 0.996, median 1.516, maximum 1.984, coefficient of variation 0.10) and is higher at night than by day, so it carries almost no demand pattern. This was decided from the descriptive check on 20 December 2026, before any forecast was scored.

Known gaps in the raw data, described before scoring:

- Kitchen 2: 18 gaps longer than 60 s; the longest is 10.74 h (ending 23 Mar 09:38) and the next 2.70 h (14 Mar).
- Kitchen 1: 7 gaps longer than 60 s; the longest is 1.44 h (ending 1 Mar 11:41).
- Kitchen 1 has 81 slightly negative flow\_rate rows (minimum -0.08).
- In 60 s bins, 0.43% of Kitchen 1 bins and 2.63% of Kitchen 2 bins contain no sample.

## Preprocessing rules

The settings follow the defaults of the released script `train/train_forecaster.py`: 60 s bins, input window 12 bins, horizon 5 bins (5 min). Each rule below is applied identically to every forecaster and both kitchens.

1. Time. Timestamps are read as local clock time and converted to seconds as if they were UTC, with `tz_offset_s = 0`, so the time-of-day features equal the local clock of the kitchen.
2. Values. Negative flow\_rate values are set to 0. No other value is changed or removed, including large peaks.
3. Bin quantity. For each 60 s bin, volume = sum of flow\_rate x 5 s over the samples in the bin. The unit is unverified, so results are reported in these units and also relative to the mean target.
4. Mapping to the model inputs. The released model has channels count, volume, temperature, humidity, sin and cos of time of day. Here both the count channel and the volume channel carry the bin volume from rule 3, and the forecast target is the summed volume of the next 5 bins. Temperature and humidity are the constants 30 and 60 that the released script uses when they are absent. This tests the sequence model only, not request counting.
5. Missing bins. A bin with no sample is missing, not zero. Missing bins are not filled or interpolated. A window is dropped if any of its 12 input or 5 target bins is missing.
6. Scoring set. A test window is scored only if its 5 target bins are observed and at least 60 consecutive observed bins precede the first target bin. All forecasters are scored on exactly this set of windows. This gives the moving average a warm-up and keeps it from reading across a gap.
7. Scaling. count\_scale, vol\_scale and target\_scale are the 95th percentile over training bins or training targets only, where a training target ends before the split time.

Sizes in 60 s bins, before window rules: Kitchen 1 has 24,276 bins (105 missing, 0.43%) and Kitchen 2 has 33,729 bins (888 missing, 2.63%). The 80% / 20% split (see Split and procedure) leaves 3.37 days of test time for Kitchen 1 and 4.68 days for Kitchen 2. Kitchen 2 has three very short stretches between gaps (1, 44 and 206 bins); windows there are dropped by rules 5 and 6.

## Forecasters compared

Four forecasters predict the summed bin volume of the next 5 bins from information available before the first of those bins.

| Forecaster | Definition |
| --- | --- |
| Persistence | Sum of the 5 bins immediately before the target. Same as `last` in the released script. |
| Moving average (EMA) | Exponential moving average of the bin value with alpha 0.3, times 5. Updated only with bins before the first target bin, carried over consecutive observed bins. This is how `DemandForecaster` in `agent/forecast.py` works. |
| Hour-of-day profile | Mean volume per bin for each hour of the day, from training bins only, summed over the 5 target bins. Added to test whether the LSTM gains more than a clock-time profile gives. |
| LSTM | The released model: LSTM(32), Dense(16, relu), Dense(1); Adam 1e-3, MSE, batch 128, at most 30 epochs, early stopping with patience 5 on the last 15% of training windows in time order. No hyperparameter is tuned. Five seeds (0 to 4), all reported. |

The LSTM is trained on the training part of one kitchen and scored on the test part of the same kitchen. It is evaluated as the Keras model; the TFLite export is not part of this protocol.

Baseline check in the released script. In `train_forecaster.py` the EMA baseline is updated with the bin at the start of the target window and starts from zero at the split. On the synthetic data of the README (14 days, seed 0, 4,028 test windows) I recomputed only the baselines: persistence 1.654, EMA as coded 1.357, EMA updated with past bins only 1.635, mean target 2.711. The LSTM value of 1.633 is taken from the README. Re-running the script with TensorFlow 2.22.0 (Python 3.13, two identical runs) gives LSTM 1.687, with the same persistence and past-only EMA values. So the README LSTM figure depends on the software version; the cause is not checked. With a past-only EMA, the README statement that the LSTM did not beat the EMA holds in both cases, but the gap of 1.633 vs 1.357 does not: the three README values are within 0.03 of each other, and the re-run LSTM is 0.05 above the EMA. The same check on seeds 1 and 2 and on 28 days gives the same pattern (past-only EMA 1.522, 1.445 and 1.544 against as-coded 1.254, 1.197 and 1.274).

Code. The evaluation uses a new script `tools/eval_proxy_forecaster.py` that imports `make_features` and `N_FEATURES` from `agent/forecast.py` and rebuilds the model as above. The script is committed, together with this protocol, before the first scored run. `train_forecaster.py` is not changed by this protocol.

## Split and procedure

Primary analysis, per kitchen. The split is chronological, with no shuffling across the split: the first 80% of bins in time form the training part and the last 20% the test part, as in the released script. The split times are 28 Feb 2019 23:50 for Kitchen 1 and 29 Mar 2019 17:30 for Kitchen 2. A training window must have its last target bin before the split time. A test window must have its first target bin at or after it, and may use earlier bins as input. This closes the overlap at the boundary that the released script leaves (its last training windows reach about 4 bins into the test part).

Secondary analysis, reported whatever the result. A model trained on the training part of one kitchen is scored on the test part of the other kitchen, in both directions, with scales taken from the training kitchen. This shows whether the LSTM carries over to another site.

Procedure:

1. This protocol, the script `tools/eval_proxy_forecaster.py`, and the two file hashes are committed in the repository; the commit hash and time are recorded here.
2. Maria reviews them. Every change after her review is listed with its date.
3. The protocol is registered on OSF, with Maria’s help, before the first scored run.
4. Code check on a small synthetic series, with no FIKWater value scored: window counts, and a test that changing any target bin does not change any forecast made before it.
5. One scored run: 2 kitchens x 5 seeds for the primary analysis and 2 directions x 5 seeds for the secondary one. Python, TensorFlow and NumPy versions, hardware, git commit and file hashes are saved with the output.
6. If a run fails or a bug is found, it is fixed and the whole run repeated. All runs are kept and listed, and none is dropped because of its score.

No forecast error has been computed on any FIKWater file before this protocol is fixed. Only descriptive statistics (counts, gaps, hourly means, autocorrelation, bin structure) were looked at.

## Metrics and decision rule

The primary metric is the mean absolute error (MAE) of the summed volume over the next 5 bins, in the units of rule 3 (flow\_rate x s). Each MAE is also given as a share of the mean target of the same test set. This is the metric printed by the released script, so results can be compared with its output.

Paired comparison. For each seed and each baseline, the difference in absolute error (LSTM minus baseline) is taken on the same test windows. Its 95% interval comes from a block bootstrap with blocks of 60 consecutive bins (1 hour) and 2,000 resamples, which keeps the correlation between neighbouring windows.

Decision rule, fixed before scoring. The LSTM “shows a benefit on the proxy data” for a kitchen only if both of these hold against each of the three baselines, persistence, moving average and hour-of-day profile:

- its MAE is at least 5% lower, in at least 4 of the 5 seeds;
- the 95% interval of the paired difference lies below zero in those same seeds.

The benefit is stated overall only if it holds in both kitchens. In every other case the result is reported as “no benefit shown on the proxy data”, including when the LSTM is worse. The 5% margin and the 4-of-5 seed rule are proposals for Maria to confirm or change before registration.

Secondary, with no weight in the decision. MAE on the test windows whose true target is above the 90th percentile of the training targets (high-demand windows), and the results of the cross-kitchen analysis. Both are reported even if unfavourable.

## Reporting and labels

Every result is reported, whether it helps the forecaster or not. The report gives, for each kitchen: the four MAE values with the 5 LSTM seeds shown separately, the paired intervals, the high-demand MAE, and the cross-kitchen results.

Every number carries one label: measured on proxy data, simulated (synthetic data), or not measured. The data are always called “public proxy series: restaurant kitchen cold-water flow”. The words “deployed”, “field” and “dispenser demand” are not used for them.

What is not claimed:

- any benefit for water dispensers or disaster relief;
- any result on request counting, since the proxy input is flow volume (rule 4);
- any support for the title’s words “behavior forecasting” beyond what the decision rule shows.

What will be corrected:

- The README figure “EMA 1.357” and the matching sentence in the paper draft are replaced by the past-only value (1.635 for the README run) once the corrected baseline is rerun and committed.
- The paper text states that the forecaster was tested on public proxy data, with the dataset cited by its DOI and its data paper, and credited under CC BY 4.0.

Publication of materials. The protocol, the evaluation script, the file hashes, all run outputs and the registration link go in the repository (code under MIT) and on OSF. The FIKWater files are not copied into the repository; the link and hashes are given instead.

## Open points for Maria

Each point has a proposal in this draft. Please confirm or change it before the OSF registration.

1. Split. Is a chronological 80% / 20% split per kitchen right when Kitchen 1 has only 3.37 test days and no weekday or weekend contrast? Proposal: yes, with the cross-kitchen analysis as a check.
2. Input mapping. Rule 4 copies the bin volume into both the count and volume channels. Proposal: keep it. Alternative: define request events from a flow threshold chosen on training data only.
3. Missing bins. Rules 5 and 6 drop any window with a missing bin and require 60 observed bins before a scored window. Proposal: keep it.
4. Decision rule. A 5% margin, 4 of 5 seeds, paired 95% block-bootstrap interval with 1-hour blocks. Proposal: keep it; the margin is a judgment and you may prefer another.
5. Fourth baseline. Is the hour-of-day profile a fair addition, or should the comparison use only persistence and the moving average?
6. Units. The file gives no unit for flow\_rate. I will read the FIKWater data paper and add the unit here before registration.
7. Who runs. The evaluation needs TensorFlow and about 20,000 training windows per kitchen. Do you prefer to run it yourself, or to check the run log and hashes of mine?
8. Registration. Which OSF registration template should be used for a protocol of this kind?
9. Baseline correction. Should the corrected moving-average baseline in `train_forecaster.py` and the README be committed before this run, or together with its results?
