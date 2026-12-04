# Intrusion Detection in Wi-Fi Networks: What Do Evil Twin Detectors Learn from Public 802.11 Datasets – the Attack, the Capture, or the Labelling Rule?

**Kossi Tamplare**, GD Goenka University  
Advisor: Dr. Rajat Sharma, GD Goenka University

_Status (4 December 2026): all stages of the pre-registered protocol (S0–S8) and the
exploratory analyses of the pre-submission review are complete. A preprint is in
preparation. Every number below is read from a file in [`results/`](results/), which
records the git commit, the package versions and the SHA-256 of its inputs._

## Summary

Machine-learning detectors of Evil Twin and rogue access point (AP) attacks trained on
the public AWID datasets commonly report detection scores of 98–100%. This repository
contains a pre-registered audit of what such detectors learn on the AWID3 Rogue_AP and
Evil_Twin captures: the attack itself, artefacts of the capture, the published
labelling rule, or fields under the attacker's control. The labels are shown to coincide
with the published Wireshark filters (Cohen's κ = 1.000 and 0.996). Five model families
are evaluated under a temporally blocked protocol on feature sets defined by the
published filters and by a field-level taxonomy, with attribution, ablation, a random-split comparison, transfer
between AWID3 and AWID2, a rule baseline and an oversampling probe. After Holm
correction over the six confirmatory hypotheses, none is supported. The exploratory
analyses locate the sources of the reported scores: label omissions, a random-split
advantage confined to the blocks dominated by AP announcements, attribution that does
not reflect ablation cost, a transfer failure that is not a prevalence effect, and a
common data-cleaning step that removes the 802.11 field separating rogue from
legitimate beacons. The repository also provides an evaluation checklist for Wi-Fi
intrusion detection derived from these results.

## Research questions

- **RQ1 – Label provenance.** Do the published filters reproduce the AWID3 labels, and
  do detectors learn the filter?
- **RQ2 – Reliance and evaluation protocol.** How much do detectors rely on capture
  artefacts, and does a random frame-level split inflate performance and reliance?
- **RQ3 – Transfer.** Does reliance on artefacts predict the loss of performance between
  AWID3 and AWID2, and do semantic features or a rule baseline transfer better?
- **RQ4 – Imbalance.** Does SMOTE improve detection, or only the reported numbers?

## Design

- **Data.** AWID3 Rogue_AP (1,973,185 frames) and Evil_Twin (3,778,679 frames); AWID2
  reduced attack-level subsets for transfer.
- **Taxonomy.** Each of the 253 fields is assigned to one family: semantic 802.11
  evidence (S), capture artefact (A), attacker-controllable (C) or ambiguous (U).
  Annotation was performed independently by three instances of a large language model
  configured as 802.11 experts, with a majority vote, and reviewed and validated by the
  author (deviation 2).
- **Feature sets.** F-all (all usable fields), F-noFV (without the filter fields),
  F-noA (without family A), F-sem (family S only) and F-chatz (the 16 expert features of
  Chatzoglou et al., 2022).
- **Models.** Logistic regression (LR), decision tree (DT), random forest (RF), XGBoost
  (XGB) and a multilayer perceptron (MLP); seeds 0–4.
- **Evaluation.** The attack window is divided into five consecutive blocks, each held
  out in turn, with 10,000 frames purged on each side of the test block (blocked
  protocol). A stratified random 80/20 frame-level split of the same window serves as
  the comparison for H2b. The primary metric is PR-AUC.
- **Statistics (S8).** One value per configuration (mean over blocks, then over seeds;
  deviation 11); block-bootstrap confidence intervals on the seed-0 predictions; one
  p-value per hypothesis; Holm correction over {H1c, H2a, H2b, H3a, H3b, H4}, α = 0.05.
  A hypothesis is supported only if its adjusted p-value is below 0.05 and every
  registered threshold holds.

The hypotheses, thresholds and analysis plan were frozen in
[`docs/protocol_v0.3.md`](docs/protocol_v0.3.md) (git tag `prereg-v0.3`) before any
model was trained. Every later decision is dated in [`docs/journal.md`](docs/journal.md)
and marked as taken before or after the results it concerns.

## Confirmatory results

| | Hypothesis | Result | p | Holm p | Verdict |
|---|---|---|---|---|---|
| H1a | The published filters reproduce the labels (κ ≥ 0.80) | κ = 1.000 (Rogue_AP), 0.996 (Evil_Twin) | – | – | Supported (threshold criterion) |
| H1b | A depth-3 tree on the filter fields reaches ≥ 0.95 of the best model | Ratio 0.999 (Rogue_AP), 0.91 (Evil_Twin) | – | – | Supported for Rogue_AP only (threshold criterion) |
| H1c | Removing the filter fields costs ≥ 20% in ≥ 3 of 5 families | 1 family qualifies (Rogue_AP), 3 (Evil_Twin) | 1 | 1 | Not supported |
| H2a | Median ARS ≥ 0.25 and removing family A costs ≥ 10% in ≥ 3 of 5 families | Median ARS 0.67 and 0.69; 1 family qualifies per capture | 1 | 1 | Not supported |
| H2b | A random split yields higher PR-AUC and higher ARS | Evil_Twin PR-AUC 0.998 vs 0.881 (p = 9.5 × 10⁻⁷); no difference on Rogue_AP (p = 0.90) or in ARS (p = 0.50, 0.63) | 0.903 | 1 | Not supported |
| H2c | The ranking of the four families is stable across seeds (τ ≥ 0.6) | τ = 0.82–1.00 and 0.83–1.00 | – | – | Descriptive; stability to the learner's random state only |
| H3a | Source ARS correlates positively with the transfer gap G | ρ = 0.31 (95% CI −0.03 to 0.67) | 0.065 | 0.325 | Not supported |
| H3b | F-sem models and the rule baseline transfer better than F-all models | F-sem: median G 0.63 vs 0.97; rule part p = 0.002 (exploratory, deviation 9) | 0.053 | 0.316 | Not supported |
| H4 | SMOTE raises PR-AUC and ARS without reducing the transfer gap | (i) p = 0.63; (ii) holds, mean ΔG 0.007 (95% CI −0.005 to 0.027); (iii) p = 0.88 | 0.875 | 1 | Not supported |

Source: [`results/S8_statistics.json`](results/S8_statistics.json). "Not supported"
means that the registered test did not reach its criterion; it is not evidence for the
opposite claim. The composite rules (three-of-five families, intersection over
captures and parts) were fixed in the S8 plan of 22 November, after the S3 and S4 counts
were known; with fewer than three qualifying families they return p = 1 and cannot
turn a failed count into support. With four pairs, the smallest attainable one-sided
p-value for H4 (i) and (iii) is 0.0625, so H4 could not be supported under this design.
Excluding the ambiguous family U from the ARS changes no verdict (median ARS 0.74 and
0.82).

## Exploratory results

These analyses were added after the protocol was frozen; each was described in the
journal before it was run. They are reported as exploratory and are not part of the
Holm family.

**Label provenance and label quality**

- In Rogue_AP, all 1,310 attack frames are 263-byte beacons of an AP that clones the
  SSID and BSSID of the legitimate AP, whose beacons are 342–343 bytes. Beacon length
  alone recovers the label.
- The labels omit part of the attack: 62,456 unprotected deauthentication frames
  transmitted from the attacker's position in Rogue_AP, 454 rogue announcements in
  Rogue_AP, and 772 rogue announcements in Evil_Twin (564 probe responses and 208
  beacons) ([`results/RV2_awid3.json`](results/RV2_awid3.json), [`results/S1c_label_diagnostics.json`](results/S1c_label_diagnostics.json)).
- The Evil_Twin class consists mainly of the victims' post-association data traffic
  (95.9% QoS data frames).
- The rogue APs announce security profiles that differ from the legitimate
  WPA2-Enterprise AP: WPA2-Personal in Rogue_AP; an open network, then WPA2-Enterprise
  with TKIP as group cipher, in Evil_Twin ([`results/RV2_pcap.json`](results/RV2_pcap.json)).

**Evaluation protocol**

- The random-split advantage on Evil_Twin is confined to blocks 3–4. On blocks 0–2,
  which hold 98% of the attack frames (mostly the victims' data frames), random and
  blocked PR-AUC differ by less than 0.02 in all 20 configurations; in 13 of them the
  advantage is concentrated in blocks 3–4, where attack frames are mainly announcements,
  and reaches 0.24
  ([`results/RV5_predictions.json`](results/RV5_predictions.json)).
- In the clean pre-attack period used to count false alarms, the Evil_Twin rogue AP
  already transmits 72 frames labelled Normal. They account for 1,277 of the 1,592
  alarms of the F-all models (80%); without them, the false-alarm rate of RF and XGB is
  close to zero ([`results/RV6_clean_alarms.json`](results/RV6_clean_alarms.json)).
- The AWID3 CSV files use two formats (timestamps in whole seconds or to six decimals;
  integers written `1` or `1.0`). Within the attack windows, timestamps are in whole
  seconds, so the one-second conditions of rules R3 and R5 cannot be evaluated on AWID3
  ([`results/RV3_file_format.json`](results/RV3_file_format.json); deviation 12).

**Attribution and reliance**

- Attribution assigns most of the decision to capture artefacts, while removing them
  costs little. The share depends on the evaluation sample: on the usual sample,
  dominated by normal frames, beacon length receives 0.4% of the attribution of the
  decision tree; restricted to beacons, it receives 53%
  ([`results/S4x_field_detail.json`](results/S4x_field_detail.json)).
- The artefact share depends on the attribution method but not the conclusion: on the
  same decision trees, TreeSHAP assigns 0.80–0.90 to family A where path contributions
  assign 0.99. Under both methods and three alternative taxonomies, family A remains the
  largest family of every F-all model ([`results/RV7_taxonomy_attribution.json`](results/RV7_taxonomy_attribution.json)).
- On the semantic fields retained by the cleaning step, rogue and legitimate beacons
  are not separable: F-sem reaches PR-AUC 0.32–0.48 per block on Rogue_AP, and on
  Evil_Twin announcements a PR-AUC (0.30–0.47) close to the share of rogue frames
  (0.30–0.44).
- Removing columns that are more than 99% empty, a common cleaning step also applied
  here, removes the fields that exist only in management frames, among them the
  management-frame-protection capability bit (`wlan.rsn.capabilities.mfpc`), which
  separates rogue from legitimate beacons in both captures
  ([`results/S4y_beacon_fields.json`](results/S4y_beacon_fields.json)).

**Robustness to the attacker**

- Replacing the length and received signal strength of the recorded rogue beacons by
  values of legitimate beacons, without retraining, reduces the share of rogue beacons
  flagged by tree models on F-chatz and F-noA from 97–100% (Rogue_AP) and 39–99%
  (Evil_Twin) to 0%. On F-all, DT and XGB still flag 81% and 73% of the Evil_Twin rogue
  beacons through the rogue BSSID, which the Rogue_AP attacker shows can be cloned
  ([`results/S4p_perturbation.json`](results/S4p_perturbation.json)).

**Transfer between AWID3 and AWID2**

- On F-all, F-noA and F-chatz, models with an in-domain PR-AUC above 0.5 lose 91–100%
  of it in transfer (G = 0.91–1.00). Corrected for chance, every F-all configuration retained has Gc =
  0.94–1.00: the failure is not a prevalence effect
  ([`results/RV4_transfer.json`](results/RV4_transfer.json)).
- The signal-strength field is encoded in lexicographic order (`-10`, `-100`, …, `-99`)
  rather than in order of signal strength (Spearman ρ = 0.37 between the two), so a
  split on it is not a threshold on signal strength.
- Restricting transfer to the announcements of two attacks of the same kind (AWID3
  Rogue_AP and AWID2 evil_twin, both cloning the legitimate BSSID) does not restore
  transfer: 1 of 40 detectors transfers, and 23 assign almost a single score to all
  target frames ([`results/RV8_announcement_transfer.json`](results/RV8_announcement_transfer.json)).
- Four 802.11 consistency features (change of security profile for the same SSID,
  TSF clock regression and sequence-number gap for the same BSSID, MFPC bit) added to
  the semantic fields (F-sem+) raise the in-domain PR-AUC from 0.32–0.48 to 1.00 on
  Rogue_AP and from 0.41–0.53 to 0.78–0.99 on the last two Evil_Twin blocks; 3 of 4
  models transfer between Rogue_AP and AWID2 (PR-AUC up to 0.92). These results come from
  seed 0 only, and on Rogue_AP the models also learn that only beacons carry the attack
  label ([`results/RV9_fsem_plus.json`](results/RV9_fsem_plus.json)).
- The untrained rule baseline, calibrated on one minute of normal traffic of the
  target, reaches PR-AUC 0.54 on AWID2, where F-all models trained on AWID3 remain
  below 0.07; rule R2 (security-profile mismatch) flags every rogue announcement in
  AWID3 ([`results/S6_rules.json`](results/S6_rules.json)).

**Oversampling**

- Under strong imbalance (AWID2), SMOTE lowers the in-domain PR-AUC of RF from 0.997
  (no treatment) to 0.910; descriptive ([`results/S7_smote.json`](results/S7_smote.json)).

## Prior knowledge and contribution of this study

| Topic | Prior knowledge | This study |
|---|---|---|
| Shortcut learning and spurious correlations | Documented in machine learning (Geirhos et al., 2020) and in machine learning for security (Arp et al., 2022) | Measured at the 802.11 frame level for Evil Twin and rogue AP detection, with a pre-registered protocol |
| Label provenance of AWID3 | Labels and Wireshark filters published with the dataset (Chatzoglou et al., 2021); agreement not reported, to the author's knowledge | Agreement quantified (κ = 1.000, 0.996); label reducible to beacon length in Rogue_AP; label omissions identified |
| Random versus temporal splits | Known source of leakage and optimistic estimates (Arp et al., 2022; Kapoor and Narayanan, 2023) | Effect quantified on AWID3 and located in the announcement-dominated blocks; not supported as a general effect after Holm |
| Attribution as evidence of reliance | Feature attribution widely used to explain intrusion detectors | High artefact attribution (median ARS 0.67–0.69) with small ablation cost; dependence on the evaluation sample and on the attribution method |
| Transfer between AWID versions | Loss of performance reported in earlier transferability studies (references in the protocol, Section 4) | Shown not to be a prevalence effect; not predicted by artefact reliance; not restored at the announcement level; partly restored by consistency features (exploratory) |
| Data cleaning | Removal of nearly empty columns is a common preprocessing step | Shown to remove the management-frame-protection field that separates rogue from legitimate beacons |
| Oversampling | SMOTE is used in published intrusion-detection pipelines; its effect on transfer and artefact reliance not evaluated for this setting (protocol, Section 3) | No gain over class weighting on these captures; loss of PR-AUC under strong imbalance |

## Recommendations for evaluating Wi-Fi intrusion detectors

Derived from the results above (contribution C3 of the protocol). The status of the
supporting evidence is given in brackets.

1. **Audit label provenance before training.** Compare the labels with any published
   labelling rule, and report the score of a shallow model restricted to the rule's
   fields as a baseline [H1a, H1b; confirmatory].
2. **Use temporally blocked evaluation with a purge gap, and report results per block.**
   Aggregate random-split scores can hide where an advantage comes from [H2b; RV5,
   exploratory].
3. **Report results per frame type or sub-task.** An aggregate PR-AUC of 0.99 can hide
   chance-level detection of rogue announcements [RV5, exploratory].
4. **Confirm attribution by ablation, and state the evaluation sample.** Attribution
   indicates where a model looks, not what it requires [H2a; S4x, RV7].
5. **Check columns removed by missingness thresholds against the protocol
   specification.** Fields that exist only in management frames are nearly empty over a
   whole capture [S4y, exploratory].
6. **Verify the clean reference period.** Unlabelled attack traffic in the period used
   to count false alarms inflates the false-alarm rate [RV6, exploratory].
7. **Report transfer with a chance-corrected gap, and exclude configurations that fail
   in-domain** [RV4, exploratory].
8. **Test robustness to attacker-controlled fields** by substituting the values of
   legitimate frames [perturbation test, exploratory].
9. **Include an 802.11 rule baseline** based on consistency between announcements of
   the same network [S6; H3b rule part, exploratory].
10. **Apply oversampling within the training folds only, and compare it with class
    weighting** [H4; S7].

## Limitations

- **One attack run per class**, recorded in one laboratory per dataset; no IoT device
  traffic is present in AWID.
- **Taxonomy.** The S/A/C/U assignment is a judgement; some fields are both a capture
  artefact and an attacker's choice (for example the BSSID). The blind human
  re-annotation of a 76-field sample could not be carried out (deviation 13).
- **Attribution.** Path contributions for DT and RF are not exact Shapley values
  (deviation 6); RV7 shows that the conclusion holds under TreeSHAP.
- **Perturbation in feature space.** The rogue beacons are recorded frames whose field
  values are replaced, not a new capture of a modified attack.
- **Statistical power.** Several confirmatory tests rest on few units (10 pairs for
  H3b, 4 pairs for H4), and the seeds change only the learner's random state.
- **Imbalance probe.** The cap of 100,000 normal rows per training set (deviation 4)
  already balances most AWID3 Evil_Twin training sets; oversampling before the split,
  as in some published work, was not tested.
- **Published pipelines** were not reproduced on their own code; this is planned after
  the preprint.

## Deviations from the protocol

Thirteen deviations are recorded in [`docs/journal.md`](docs/journal.md), each dated and
marked as decided before or after the results it concerns. Those that bear on the
confirmatory tests are: deviation 8 (ARS part of H2b extended to F-chatz), deviation 9
(rule part of H3b tested on transfer PR-AUC and treated as exploratory), deviation 10
(F-sem built from the raw semantic fields only, without the derived per-BSSID features
specified in the protocol), deviation 11 (one unit per configuration instead of
per seed) and deviation 12 (correction of rule R2 for integers written `1.0`).

## Quick start

The results were produced on Windows 11 with Python 3.11.5. The code uses no
Windows-specific path, and the unit tests run on Linux and Windows with GitHub
Actions at every push ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)).
macOS has not been tested; XGBoost needs OpenMP there (`brew install libomp`).

```bash
git clone https://github.com/MarcelKossi/evil-twin-rogue-ap-shortcut-audit.git
cd evil-twin-rogue-ap-shortcut-audit
python -m venv .venv
source .venv/bin/activate          # Linux, macOS
# .venv\Scripts\activate.bat     # Windows (cmd)
python -m pip install -r requirements.txt pytest==8.3.3
python -m pytest -q                # unit tests on synthetic data, no dataset needed
```

To reproduce the results, place the datasets as in
[`configs/paths.yaml`](configs/paths.yaml) (see [Data](#data)):

| Path | Content | Needed by |
|---|---|---|
| `data/AWID3_Dataset_CSV.zip` | AWID3, CSV release | every stage |
| `data/DATASET/DATASET/AWID-ATK-R-Trn.tar.gz`, `AWID-ATK-R-Tst.tar.gz` | AWID2, reduced attack-level subsets | S5-S7 and the 802.11 checks |
| `data/AWID3_Dataset.zip` | AWID3, pcap release | 802.11 checks (pcap part) only |

Then run the scripts in order, from the repository root:

```bash
python scripts/00_inventory.py
python scripts/01_to_parquet.py
python scripts/02_filter_agreement.py
python scripts/03_label_diagnostics.py
python scripts/04_figures_labels.py
python scripts/05_taxonomy_agreement.py
python scripts/06_build_features.py
python scripts/07_s3_label_rule.py
python scripts/08_s4_reliance.py
python scripts/09_s4x_field_detail.py
python scripts/09_s4x_field_detail.py --beacons
python scripts/10_perturbation.py
python scripts/11_beacon_fields.py
python scripts/12_s5_prepare.py
python scripts/13_s5_transfer.py
python scripts/14_s6_rules.py
python scripts/15_s7_smote.py
python scripts/16_rv2_80211_checks.py
python scripts/17_rv3_file_format.py
python scripts/18_rv4_transfer_checks.py
python scripts/19_rv5_prediction_dump.py
python scripts/20_rv6_clean_alarms.py
python scripts/21_rv7_taxonomy_attribution.py
python scripts/22_rv8_announcement_transfer.py
python scripts/23_rv9_fsem_plus.py
python scripts/24_s8_statistics.py
python scripts/25_figures.py
python scripts/26_label_figures.py
```

The whole pipeline takes more than a day on a laptop CPU. The long stages can be
stopped and restarted: finished runs are kept. [`RUNBOOK.md`](RUNBOOK.md) gives the
output and the run time of every command as run for this study.

## Repository guide

| Path | Content |
|---|---|
| `docs/` | Protocol, research journal (every decision and deviation), feature taxonomy |
| `scripts/` | One script per stage |
| `src/` | Shared code |
| `configs/paths.yaml` | Data locations, relative to the repository root |
| `results/` | Machine-generated results behind every number (git commit, package versions, input SHA-256) |
| `figures/` | Label-structure figures of stage S1d (the paper's figures are produced by `scripts/25_figures.py` and `scripts/26_label_figures.py`) |
| `tests/` | Unit tests on synthetic data (folds, frame-field helpers) |
| [`RESULTS.md`](RESULTS.md) | Results by stage, confirmatory and exploratory |
| [`RUNBOOK.md`](RUNBOOK.md) | Every command, in order |

Everything runs on a laptop CPU (8 GB of RAM).

## Data

The datasets are not redistributed. They can be requested from the AWID project
(University of the Aegean): AWID3 (CSV release) and AWID2 (reduced attack-level
subsets AWID-ATK-R-Trn / AWID-ATK-R-Tst). Place them under `data/` as listed in
`configs/paths.yaml`.

## License

Code and documents: MIT ([`LICENSE`](LICENSE)). The AWID datasets are not included
and remain under the terms of their providers.

## References

- Chatzoglou, E., Kambourakis, G., Kolias, C. (2021). Empirical evaluation of attacks against IEEE 802.11 enterprise networks: The AWID3 dataset. *IEEE Access*, 9, 34188-34205.
- Kolias, C., Kambourakis, G., Stavrou, A., Gritzalis, S. (2016). Intrusion detection in 802.11 networks: Empirical evaluation of threats and a public dataset. *IEEE Communications Surveys & Tutorials*, 18(1), 184-208.
- Chatzoglou, E., Kambourakis, G., Kolias, C., Smiliotopoulos, C. (2022). Pick quality over quantity: Expert feature selection and data preprocessing for 802.11 intrusion detection systems. *IEEE Access*, 10, 64761.
- Arp, D., et al. (2022). Dos and don'ts of machine learning in computer security. *USENIX Security Symposium*.
- Geirhos, R., et al. (2020). Shortcut learning in deep neural networks. *Nature Machine Intelligence*, 2, 665-673.
- Kapoor, S., Narayanan, A. (2023). Leakage and the reproducibility crisis in machine-learning-based science. *Patterns*, 4(9).

Full list: Section 16 of the protocol.
