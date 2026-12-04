# Results

*Status: 4 December 2026. All stages of the pre-registered protocol
([`docs/protocol_v0.3.md`](docs/protocol_v0.3.md), tag `prereg-v0.3`) are complete,
including the S8 statistics. Section 1 reports the confirmatory tests of the registered
hypotheses; Section 2 reports the exploratory analyses, which were added after the
protocol was frozen and described in [`docs/journal.md`](docs/journal.md) before they
were run. Every value is read from the result file cited with it.*

**Conventions.** PR-AUC is the primary metric. Under the blocked protocol, the attack
window is divided into five consecutive blocks B0–B4, each held out in turn with 10,000
frames purged on each side; the validation block is used for tuning and then included
in the final fit. A configuration is one capture (or transfer direction) × feature set ×
model family; its value is the mean over blocks within a seed, then over seeds 0–4
(deviation 11). Feature sets: F-all (all usable fields), F-noFV (without the filter
fields), F-noA (without the artefact family A), F-sem (semantic family S only) and
F-chatz (the 16 expert features of Chatzoglou et al., 2022). ARS (artefact reliance
score) is the share of mean absolute attribution assigned to family A.

---

## 1. Confirmatory results

### 1.1 Summary of the S8 tests

| | p | Holm p | Thresholds met | Verdict | Effect |
|---|---|---|---|---|---|
| H1c | 1 | 1 | no | not supported | qualifying families: 1 (Rogue_AP), 3 (Evil_Twin); 3 required in each capture |
| H2a | 1 | 1 | no | not supported | median ARS 0.67 and 0.69; qualifying families: 1 and 1 |
| H2b | 0.903 | 1 | no threshold | not supported | Evil_Twin PR-AUC 0.998 vs 0.881, median difference 0.089 (95% CI 0.043–0.211), rank-biserial 1.0, p = 9.5 × 10⁻⁷; Rogue_AP and ARS: no difference |
| H3a | 0.065 | 0.325 | no | not supported | Spearman ρ = 0.31 (95% CI −0.03 to 0.67), 32 configurations |
| H3b | 0.053 | 0.316 | no threshold | not supported | F-sem part: median G 0.63 vs 0.97, rank-biserial 0.6; rule part: p = 0.002 (exploratory) |
| H4 | 0.875 | 1 | (ii) holds | not supported | (i) p = 0.63; (ii) mean ΔG 0.007 (95% CI −0.005 to 0.027); (iii) p = 0.88 |

Source: [`results/S8_statistics.json`](results/S8_statistics.json).

**Procedure** (S8 plan, journal, 22 November). One unit per configuration (deviation 11).
For H1c and H2a, the unit is the model family; the relative PR-AUC drop of each family
has a block-bootstrap 95% CI (contiguous chunks of 1,000 frames within each test block,
2,000 replicates, seed-0 predictions). A family qualifies if its point drop reaches the
registered threshold and its CI excludes 0; the hypothesis p-value is min(1, 3 p₍₃₎),
where p₍₃₎ is the third smallest family p-value (valid under any dependence, by
Markov's inequality; this rule was set after the S3 and S4 counts were known and
returns p = 1 when fewer than three families qualify). Hypotheses with several parts or
captures take the largest p-value of their parts (intersection–union test). Holm
correction over {H1c, H2a, H2b, H3a, H3b, H4}, m = 6, α = 0.05. A hypothesis is
supported only if its adjusted p-value is below 0.05 and every registered threshold
holds. "Not supported" is not evidence for the opposite claim.

**Sensitivity.** Excluding the ambiguous family U from the ARS gives median ARS 0.74
(Rogue_AP) and 0.82 (Evil_Twin), and p = 0.42 and 0.73 for the ARS part of H2b; no
verdict changes.

### 1.2 RQ1 – Label provenance (S1, S3)

**H1a: the published filters reproduce the labels** (threshold criterion κ ≥ 0.80;
not part of the Holm family).

| | Rogue_AP | Evil_Twin |
|---|---|---|
| Frames in the capture | 1,973,185 | 3,778,679 (27 malformed rows excluded) |
| Frames labelled as attack | 1,310 | 104,827 |
| Cohen's κ, filter vs labels | **1.000** | **0.996** |
| Filter precision / recall | 1.000 / 1.000 | 0.998 / 0.994 |
| Labelled attack frames outside the filter's `frame.number` window | 0 | 0 |

Source: [`results/S1_filter_agreement.json`](results/S1_filter_agreement.json). H1a is
supported for both attacks. Whether the labels were produced by the filters, or the
filters written to match the labels, cannot be determined from the data; labelling by
filter is a legitimate design choice, and the finding concerns its consequences for
evaluation.

**H1b and H1c: do detectors learn the filter?** (S3, blocked protocol.)

| | Rogue_AP | Evil_Twin |
|---|---|---|
| Depth-3 tree on the filter fields (PR-AUC) | 0.999 | 0.874 |
| Best model on F-all (PR-AUC) | 1.000 (RF) | 0.959 (RF) |
| H1b: ratio ≥ 0.95 (threshold criterion) | supported (0.999) | not supported (0.91) |
| H1c: families with drop ≥ 20% and CI excluding 0 (S8) | 1 (LR, 0.76, CI 0.74–0.77) | 3 (LR 0.46, DT 0.34, MLP 0.21, CI 0.19–0.23) |

- H1c is not supported (p = 1): on Rogue_AP, DT, RF and XGB lose nothing when the
  filter fields are removed (drops between −0.002 and 0.0001). The information of the
  filter is also present in other fields.
- On Evil_Twin, removing the filter fields multiplies the false-positive rate on the
  clean period: XGB 0.018% → 0.81%, RF 0.014% → 0.31%, DT 0.022% → 20%.
- The seed-mean count of S3 was 2 families for Evil_Twin (MLP drop 0.17); on the seed-0
  predictions used by S8, MLP reaches 0.21.
- The filter fields include `frame.number` but not the other fields that encode the
  position in the capture (relative and absolute times, capture timestamps), which
  remain in F-noFV.
- The first S3 run, before the fold corrections (purge around the clean period,
  validation purged from the test block), gave the same conclusions
  (`results/S3_label_rule_v1.json`).

Sources: [`results/S3_label_rule.json`](results/S3_label_rule.json),
[`results/S3_runs.csv`](results/S3_runs.csv).

### 1.3 RQ2 – Reliance on artefacts and evaluation protocol (S4)

Mean PR-AUC, blocked protocol:

| | Rogue_AP | Evil_Twin |
|---|---|---|
| F-all (RF / XGB) | 1.000 / 1.000 | 0.958 / 0.955 |
| F-noA (RF / XGB) | 1.000 / 1.000 | 0.969 / 0.960 |
| F-chatz (RF / XGB) | 1.000 / 1.000 | 0.918 / 0.984 |
| F-sem (RF / XGB) | 0.436 / 0.436 | 0.786 / 0.785 |

- **H2a** is not supported. The median ARS exceeds the registered threshold of 0.25
  (0.67 on Rogue_AP, 0.69 on Evil_Twin), but only LR loses at least 10% when family A is
  removed (drop 0.24 and 0.15); RF and XGB reach the same PR-AUC without family A.
- **H2b** is not supported. On Evil_Twin, the random split gives a higher PR-AUC in 20 of
  20 configurations (0.998 vs 0.881). On Rogue_AP, both protocols give 0.803 (p = 0.90),
  and the ARS does not differ in either capture (p = 0.50 and 0.63). The seed-level
  analysis of S4 (84 runs, 0.998 vs 0.898, p = 8.5 × 10⁻¹⁶) is superseded by the
  configuration-level test of S8 (deviation 11). The ARS part covers F-all and F-chatz
  (deviation 8).
- **H2c** (descriptive): the ranking of the four families is stable across seeds,
  Kendall τ = 0.82–1.00 (Rogue_AP) and 0.83–1.00 (Evil_Twin). Since the seeds change only
  the learner's random state, and XGB is deterministic for a given training set, this
  measures stability to the learner's random state only.
- F-sem raises the false-alarm rate on the clean period: 0.08–0.22% (Evil_Twin) and
  0.15–0.20% (Rogue_AP), against at most 0.03% and 0% with F-all.
- Permutation importance was computed for seed 0 only and is descriptive (deviation 7).

Sources: [`results/S4_reliance.json`](results/S4_reliance.json),
[`results/S4_runs.csv`](results/S4_runs.csv).

### 1.4 RQ3 – Transfer between AWID3 and AWID2 (S5, S6)

Models are trained on all of one dataset and tested on all of the other, on the 37
fields shared by both (4–5 of them semantic), and compared with the in-domain score of
the same model and feature set. Transfer gap G = 1 − PR-AUC(transfer) / PR-AUC(in-domain).
AWID3 Evil_Twin is paired with AWID2 evil_twin frames.

| Feature set | AWID2 → AWID3: in-domain / transfer | AWID3 → AWID2: in-domain / transfer |
|---|---|---|
| F-all | 0.94–0.96 / 0.03–0.09 | 0.00–1.00 / 0.002–0.017 |
| F-noA | 0.83–0.96 / 0.02–0.08 | 0.24–1.00 / 0.002–0.063 |
| F-chatz | 0.79–0.98 / 0.03–0.04 | 0.17–1.00 / 0.002–0.043 |
| F-sem | 0.73–0.79 / 0.03–0.12 | 0.01 / 0.007–0.013 |

Ranges over the five model families. Chance level (prevalence of attack frames) is
0.028 in AWID3 and 0.002 in AWID2.

- On F-all, F-noA and F-chatz, every model with an in-domain PR-AUC above 0.5 loses
  91–100% of it in transfer (G = 0.91–1.00).
- **H3a** is not supported: Spearman ρ between source ARS and G is 0.31 (95% CI −0.03 to
  0.67, clustered bootstrap over model families), p = 0.065, Holm p = 0.325. Nearly
  every model fails to transfer, whatever its artefact share. Of the 32 configurations,
  8 have an in-domain PR-AUC below 0.5 (all AWID3 → AWID2), including the point at ARS
  1.00 and G = −0.30 (F-all DT, in-domain PR-AUC 0.0011) and the F-sem points with G
  between 0 and 0.42 (in-domain PR-AUC ≈ 0.01); for these configurations G carries
  little information. 16 of the 32 configurations have an ARS of 0 by construction
  (F-noA and F-sem contain no artefact field).
- **H3b** is not supported (p = 0.053, Holm p = 0.316). F-sem part: median G 0.63 against
  0.97 for F-all, one-sided Wilcoxon over 10 model × direction pairs, p = 0.053; the
  lower median G of F-sem arises mainly from AWID3 → AWID2 configurations that are
  near chance in-domain. Rule part (deviation 9, exploratory): rule PR-AUC on each
  target against the transfer PR-AUC of the F-all models, p = 0.002.
- The beacon-length shortcut does not carry over: rogue beacons are 263, 241 or 150
  bytes in AWID3 and 99 bytes in AWID2.
- One semantic rule transfers: XGB trained on AWID2 with F-sem detects the Evil_Twin data
  frames of AWID3 (PR-AUC 0.995 on data frames, all seeds). In both datasets the normal
  traffic is encrypted and the attack frames are not (`wlan.fc.protected`).
- Time fields break even the in-domain AWID2 score: a decision tree on F-all trained on
  the AWID2 training file detects nothing in its test file (PR-AUC 0.001), whose
  timestamps lie outside the training range.

Sources: [`results/S5_transfer.json`](results/S5_transfer.json),
[`results/S5_runs.csv`](results/S5_runs.csv),
[`results/S5a_prepare.json`](results/S5a_prepare.json).

**Rule baseline (S6).** Five rules fixed in protocol Section 9.6 are calibrated on the
first minute of normal traffic of each dataset (APs present, network names and the
security profile each announces) and applied to the raw fields. The score is the number
of rules fired (0–5).

| Dataset | Chance | Rules, all frames | Rules, beacons and probe responses |
|---|---|---|---|
| AWID3 Rogue_AP | 0.0007 | 0.30 | 0.75 |
| AWID3 Evil_Twin | 0.028 | 0.08 | 0.84 |
| AWID2 | 0.0015 | 0.54 | 0.65 |

Firings per rule (on attack frames / in total):

| Rule | Rogue_AP | Evil_Twin | AWID2 |
|---|---|---|---|
| R1 known SSID, unknown BSSID | 0 / 0 | 3,594 / 4,366 | 0 / 5 |
| R2 security profile differs | 1,310 / 1,764 | 3,594 / 4,366 | 1,761 / 7,775 |
| R3 sequence-number jump | 258 / 7,363 | 3,523 / 3,643 | 2,629 / 16,752 |
| R4 TSF clock regression | 1,180 / 1,408 | 2 / 5 | 2,514 / 4,813 |
| R5 deauthentication burst | 0 / 62,428 | 0 / 0 | 0 / 180,999 |

- R2 flags every rogue announcement in AWID3 (1,310 of 1,310 and 3,594 of 3,594).
- R1 cannot fire on Rogue_AP and AWID2, where the rogue AP clones the BSSID; there R4
  (one address, two clocks) detects the rogue AP.
- On a new network, the rules exceed the transferred models: 0.54 on AWID2 against
  0.002–0.06 for F-all models trained on AWID3. They do not see the victims' data
  frames, which make up 96% of the Evil_Twin attack frames, hence 0.08 over all frames.
- R3 and R5 cannot be evaluated as defined on AWID3: within the attack windows,
  `frame.time_epoch` is recorded in whole seconds, so their one-second condition is not
  measured ([`results/RV3_file_format.json`](results/RV3_file_format.json)). The AWID3
  scores above include them.
- Deviation 12 (27 November, after the results): R2 reads an integer written `1.0` as
  `1`. The first version compared the text as written and also fired on 2,884
  legitimate announcements in Rogue_AP and 508 in Evil_Twin
  ([`results/S6_rules_v1.json`](results/S6_rules_v1.json)).

Source: [`results/S6_rules.json`](results/S6_rules.json).

### 1.5 RQ4 – Oversampling (S7)

RF and XGB on F-all, with three treatments of the minority class: none, class weighting
(as in S4 and S5) and SMOTE applied to the training rows only. Transfer is evaluated on
Evil_Twin (AWID3 ↔ AWID2).

| | No treatment | Weighting | SMOTE |
|---|---|---|---|
| In-domain PR-AUC, mean of RF and XGB over both captures | 0.9785 | 0.9784 | 0.9785 |
| ARS, same | 0.684 | 0.681 | 0.674 |
| Transfer gap G, mean of RF and XGB over both directions | 0.962 | 0.965 | 0.972 |

- **H4** is not supported (p = 0.875, Holm p = 1). SMOTE against weighting: (i) higher
  in-domain PR-AUC, p = 0.63; (ii) transfer gap not reduced, holds (mean ΔG = 0.007,
  95% CI −0.005 to 0.027); (iii) higher ARS, p = 0.88. With four pairs (2 models × 2
  captures), the smallest attainable one-sided p-value is 0.0625, so (i) and (iii)
  could not reach 0.05 under this design. The scores are at 1.000 on Rogue_AP and differ
  by at most 0.001 between arms on Evil_Twin, leaving no room for improvement.
- The seed-level analysis of S7 (p = 0.994) is superseded by the configuration-level
  test of S8 (deviation 11).
- The cap of 100,000 normal rows per training set (deviation 4) brings the AWID3
  Evil_Twin training sets close to balance: SMOTE added no sample in 20 of the 50
  in-domain Evil_Twin runs.
- Under strong imbalance (AWID2: 2,633 attack rows for 100,000 normal rows), RF reaches
  PR-AUC 0.997 with no treatment, 0.956 with weighting and 0.910 with SMOTE; trained on
  AWID2 and tested on AWID3, SMOTE lowers its transfer PR-AUC from 0.093 to 0.050.
  Descriptive.

Source: [`results/S7_smote.json`](results/S7_smote.json).

---

## 2. Exploratory results

### 2.1 Content of the labels (S1c, S1d, RV2, RV3)

**Rogue_AP** (figure: `scripts/26_label_figures.py`; data: [`results/S1d_figure_data.json`](results/S1d_figure_data.json)).

- The rogue AP clones the legitimate AP: same SSID (`ASUS_5G`), same BSSID
  (`0c:9d:92:54:fe:34`).
- All 1,310 attack frames are beacons of exactly 263 bytes; legitimate beacons are
  342–343 bytes (2 beacons of 1,618 bytes). No 263-byte beacon occurs outside the attack
  window, so beacon length alone recovers the label. Beacon length is set by the
  attacker's software configuration and characterises this attack run, not rogue APs
  in general.
- 62,458 unprotected deauthentication frames occur in the capture, 62,457 of them inside
  the attack window, none before the rogue beacons; all are labelled Normal. Of these,
  62,456 carry the cloned address (`...:34`), reason code 7, and a received signal
  strength equal to that of the rogue beacons (median −40 dBm, against −36 dBm for the
  legitimate beacons): they are transmitted from the attacker's position and are attack
  frames omitted from the label ([`results/RV2_awid3.json`](results/RV2_awid3.json)).
- 454 announcements labelled Normal are rogue announcements: 263 bytes long, inside the
  attack window, without the MFPC bit, with the signal strength of the labelled rogue
  beacons (median −40 dBm).

**Evil_Twin**

- The rogue AP uses the legitimate SSID with BSSID `0c:9d:92:54:fe:35`. Every labelled
  attack frame involves this address; 95% also involve the IP address `192.168.30.1`.
- The class consists mainly of the victims' post-association data traffic: QoS data
  95.9%, beacons 3.4%, deauthentication and disassociation 27 frames in total
  (deviation 1). A rule using only the time window, the rogue MAC address and the frame
  class reproduces the labels with κ = 0.994.
- The rogue AP uses two beacon configurations in sequence (241 bytes, then 150 bytes).
  208 rogue beacons (5.5%) are labelled Normal, in two contiguous groups: 65 just before
  the labelled attack period and 143 around frames 2.85–2.95 million. With 564 probe
  responses, they form 772 announcements from the rogue BSSID labelled Normal (701 inside
  the attack window), with the signal strength of the labelled rogue frames
  ([`results/RV2_awid3.json`](results/RV2_awid3.json)).

**Security profiles** ([`results/RV2_pcap.json`](results/RV2_pcap.json)). The legitimate
AP announces WPA2-Enterprise. The Rogue_AP rogue AP clones its BSSID but announces
WPA2-Personal. The Evil_Twin rogue AP first announces an open network (241-byte
beacons), then WPA2-Enterprise with TKIP as group cipher (150-byte beacons).

**File format** ([`results/RV3_file_format.json`](results/RV3_file_format.json)). The
AWID3 CSV files use two formats: `frame.time_epoch` in whole seconds or with six
decimals, and integers written `1` or `1.0`. Every file of the attack windows uses
whole seconds.

Sources: [`results/S1c_label_diagnostics.json`](results/S1c_label_diagnostics.json),
[`results/S1d_figure_data.json`](results/S1d_figure_data.json).

### 2.2 Field-level attribution (S4x) and robustness of the attribution (RV7)

S4x refits DT and XGB (seed 0, S4 settings) and keeps the attribution of every field,
first on the usual evaluation sample, then on beacons only.

| Field (family) | Rogue_AP: rogue / legitimate beacons | Separates them |
|---|---|---|
| `wlan.fc.type` (S) | management / management | no |
| `wlan.duration` (U) | 0 / 0 | no |
| `frame.len` (C) | 263 / 342–343 bytes | yes |
| received signal strength (C) | weaker / stronger | almost |

- On the usual evaluation sample, dominated by normal frames, `frame.len` receives 0.4%
  of the attribution of the decision tree and `wlan.fc.type` 84%. Restricted to beacons,
  `frame.len` receives 53%. Attribution favours the fields that sort the bulk of the
  traffic, not the field that separates two similar frames; a high artefact share
  (H2a) therefore does not imply dependence on artefacts.
- On Evil_Twin data frames, models without artefacts rely on `wlan.fc.protected` and on
  the presence of an IP header (`ip.ttl`): the rogue AP is open, so the victims' traffic
  is not encrypted. This evidence would not exist for a WPA2-protected Evil Twin.
- On Evil_Twin beacons, every model scores 1.000 in every block except B3 (0.805). B3
  contains 590 rogue beacons labelled as attack and the 143 rogue beacons labelled
  Normal: 590 / (590 + 143) = 0.805. The models rank the mislabelled beacons with the
  attack frames; the drop reflects the labels.
- RV7: on the same decision trees, TreeSHAP assigns 0.80–0.90 to family A where path
  contributions assign 0.99, mainly because TreeSHAP credits frame length more. Under
  both methods and under three alternative taxonomies (signal strength as its own
  family, airtime grouped with length, non-unanimous fields reassigned), family A
  remains the largest family of every F-all model, above the 0.25 threshold.

Sources: [`results/S4x_field_detail.json`](results/S4x_field_detail.json),
[`results/RV7_taxonomy_attribution.json`](results/RV7_taxonomy_attribution.json).

### 2.3 Fields removed by the missingness threshold (S4y)

Stage S2b removed every column more than 99% empty (protocol Section 9.3). Fields that
exist only in management frames are 99.6% empty over a capture and were removed,
although the protocol counts RSN and capability information as semantic evidence. S4y
compares every field, retained or removed, between rogue and legitimate beacons of the
attack window (total variation distance: 0 for identical distributions, 1 for disjoint
supports); timestamps and counters are excluded.

| Field (family) | Retained by S2b | Rogue_AP: rogue / legitimate |
|---|---|---|
| `frame.len` (C) | yes | 263 / 342–343 |
| `wlan_radio.duration` (A, airtime) | yes | 300 / 408 |
| `wlan.country_info.code` (C) | no | GR / DE |
| `wlan.tag.length` (C), `wlan.tag` (U): information elements | no | 13 elements / 17 |
| `wlan.rsn.capabilities.mfpc` (S): management frame protection capable | no | 0 / 1 |

All five fields separate rogue from legitimate beacons completely (distance 1.00) in both
captures. Signal strength separates them almost completely on Rogue_AP (0.89–0.93) and
completely on Evil_Twin. On Evil_Twin, the 241-byte rogue beacons carry no RSN element
(open network) and the 150-byte rogue beacons announce WPA2-Enterprise without MFPC; the
earlier reading that the 150-byte beacons carry no RSN element was corrected from the pcap
files (RV2, journal, 27 November). The capture therefore contains 802.11 evidence against the rogue
AP (it does not advertise management frame protection, unlike the legitimate AP), which
the cleaning step removed; the S3–S4 conclusions on semantic fields apply to the fields
retained by S2b. This evidence, like the country code and the element list, results
from the attacker's configuration and could be copied. S3 and S4 were not re-run with
these fields.

Source: [`results/S4y_beacon_fields.json`](results/S4y_beacon_fields.json).

### 2.4 Perturbation test

The S4 blocked models (same settings, training rows and alert threshold; seeds 0–4)
receive the recorded rogue beacons of each held-out block with one of three changes,
using values of legitimate beacons, without retraining: **L**, the legitimate length
(and the resulting airtime); **P**, the legitimate received signal strength; **L+P**,
both. The design was recorded in the journal before any result.

Share of rogue beacons flagged, RF / XGB / DT:

| | Unmodified | L | P | L+P |
|---|---|---|---|---|
| Rogue_AP, F-noA | 99 / 97 / 100% | 0 / 0 / 0% | 48 / 57 / 100% | 0 / 0 / 0% |
| Rogue_AP, F-chatz | 99 / 97 / 100% | 0 / 0 / 0% | 55 / 33 / 100% | 0 / 0 / 0% |
| Evil_Twin, F-noA | 99 / 96 / 96% | 29 / 85 / 79% | 0 / 18 / 0% | 0 / 0 / 0% |
| Evil_Twin, F-chatz | 98 / 71 / 39% | 19 / 69 / 39% | 0 / 18 / 0% | 0 / 0 / 0% |

- Under L+P, beacon-level PR-AUC falls from 1.00 to 0.44–0.51; 0.44 is the value of a
  detector that cannot separate the two classes.
- On Evil_Twin with F-all, DT and XGB still flag 81% and 73% of the rogue beacons in
  every variant, through the rogue BSSID, which the test does not modify and which the
  Rogue_AP attacker shows can be cloned.
- The test covers the impersonation only: on Evil_Twin, 96% of the attack frames are
  the victims' data frames, which remain detected.
- The 143 rogue beacons labelled Normal are flagged at 100% by 11 of the 15 model and
  feature-set pairs.
- LR is excluded: on Rogue_AP beacons it flags 50–100% of the legitimate beacons. DT and
  XGB results are identical across seeds; the standard deviation of RF is at most 0.09.

Sources: [`results/S4p_perturbation.json`](results/S4p_perturbation.json),
[`results/S4p_perturbation_runs.csv`](results/S4p_perturbation_runs.csv).

### 2.5 Random versus blocked split, per block and per sub-task (RV5)

The seed-0 models were refitted with the stored hyperparameters and their scores saved,
to compare both protocols on the same frames.

- On Evil_Twin blocks B0–B2, which hold 98% of the attack frames (mostly data frames),
  random and blocked PR-AUC differ by less than 0.02 in all 20 configurations. In 13 of
  the 20 configurations, the random-split advantage is concentrated in B3–B4, where the
  attack frames are mainly announcements, and reaches 0.24 (F-noA DT, B3); 5 show no
  gap and 2 a mixed pattern. Four of the five F-sem configurations show no gap.
- Per sub-task, F-sem models reach an announcement-level (ET-B) PR-AUC of 0.30–0.47 on
  Evil_Twin, close to the share of rogue frames among the announcements of each block
  (0.30–0.44), while their all-frames PR-AUC is 0.99–1.00 on B0–B2.

Source: [`results/RV5_predictions.json`](results/RV5_predictions.json);
block-bootstrap intervals in [`results/S8_bootstrap.csv`](results/S8_bootstrap.csv).

### 2.6 False alarms in the clean period (RV6)

In the clean pre-attack period of Evil_Twin, used to count false alarms, the rogue AP
already transmits 72 frames labelled Normal. They account for 1,277 of the 1,592 alarms
of the F-all models (80%). Without them, the false-alarm rate of RF and XGB is close to
zero.

Source: [`results/RV6_clean_alarms.json`](results/RV6_clean_alarms.json).

### 2.7 Transfer: chance correction, announcements and consistency features (RV4, RV8, RV9)

- **Chance-corrected gap** (RV4). Gc = 1 − k(T) / k(I), with k = (PR-AUC − p) / (1 − p)
  and p the prevalence of the set on which each PR-AUC is measured. Configurations with
  an in-domain PR-AUC below 0.5 are excluded (10 of 40, all AWID3 → AWID2). Every F-all
  configuration retained has Gc = 0.94–1.00: the transfer failure is not a prevalence
  effect. F-sem against F-all on Gc: 5 pairs, one-sided Wilcoxon p = 0.22.
- **Signal strength encoding** (RV4). The codes of the signal-strength field (`dbm_antsignal`) follow the
  lexicographic order of the values (`-10`, `-100`, …, `-99`), not the order of signal
  strength (Spearman ρ = 0.37), so a split on this field is not a threshold on signal
  strength.
- **The one transfer on announcements** in S5 (LR on F-chatz, AWID3 → AWID2, PR-AUC 0.88
  against a chance level of 0.016) rests on several fields, frame length carrying most of
  it: fixing `frame.len` at its training median lowers the PR-AUC to 0.56, and no other
  field changes it by more than 0.008 (RV4).
- **Announcement-level transfer** (RV8). AWID3 Rogue_AP and AWID2 evil_twin are both
  rogue APs that clone the legitimate BSSID and are labelled on their announcements.
  Trained on the announcements of one dataset, 1 of 40 detectors detects the rogue
  announcements of the other; 23 assign almost a single score to all target frames, so
  their PR-AUC equals the prevalence.
- **Consistency features** (RV9, seed 0). Four features compare each announcement with
  the earlier announcements of the same network: change of security profile for the
  same SSID, TSF clock regression and sequence-number gap for the same BSSID, and the
  MFPC bit. Added to F-sem (F-sem+), RF and XGB reach an in-domain PR-AUC of 1.00 on
  Rogue_AP (F-sem: 0.32–0.48) and 0.78–0.99 on Evil_Twin blocks B3–B4 (F-sem: 0.41–0.53).
  Between Rogue_AP and AWID2, 3 of 4 models transfer (Gc below 0.5; PR-AUC up to 0.92).
  On Rogue_AP, where only beacons carry the attack label, the models also learn that
  only beacons can be attacks.

Sources: [`results/RV4_transfer.json`](results/RV4_transfer.json),
[`results/RV8_announcement_transfer.json`](results/RV8_announcement_transfer.json),
[`results/RV9_fsem_plus.json`](results/RV9_fsem_plus.json).

---

## 3. Reproduction

Data: AWID3 CSV and pcap releases and the AWID2 reduced attack-level subsets
(University of the Aegean). Commands, outputs and run times: [`RUNBOOK.md`](RUNBOOK.md).
Every result file records the git commit, the package versions and the SHA-256 of its
inputs. The figures and the hypothesis table of the paper are produced from the result
files by `scripts/25_figures.py` and `scripts/26_label_figures.py`
([`results/FIG_figures.json`](results/FIG_figures.json),
[`results/FIG_labels.json`](results/FIG_labels.json)).
