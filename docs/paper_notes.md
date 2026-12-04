# Paper notes

Working notes for the manuscript: wording decisions, the claims with the evidence behind
each, the figures and the references still to verify. Numbers come from the files in
`results/`. "Confirmatory" refers to the six hypotheses tested in S8 with Holm
correction and to the threshold criteria of H1a and H1b; "exploratory" refers to the
analyses added after the protocol was frozen. The definitions, propositions and proofs
are kept in the local `manuscript/` folder, which is not tracked until the preprint.

## Target and register (decided 2026-12-04)

- **Order.** arXiv preprint (cs.CR) first, then submission to the *International
  Journal of Information Security* (Springer); fallback *Cybersecurity* (SpringerOpen).
  LaTeX template: Springer Nature (`sn-jnl`), so that the same source serves both.
- **Register.** Scientific English in every document of the repository: precise terms,
  no colloquial phrasing, claims limited to what the evidence shows, confirmatory and
  exploratory results kept apart. The README and `RESULTS.md` use impersonal
  constructions; the journal remains a dated record of the work.
- **Verdicts.** "Supported" or "not supported", never "rejected": a test that does not
  reach its criterion is not evidence for the opposite claim.
- **IJIS requirements to check before submission:** abstract of 150–250 words, data
  availability statement, statement on the use of generative AI tools (the taxonomy
  annotation, deviation 2), competing interests, funding.

## Title (decided 2026-11-20)

Intrusion Detection in Wi-Fi Networks: What Do Evil Twin Detectors Learn from Public 802.11 Datasets – the Attack, the Capture, or the Labelling Rule?

- Spaced en dash (British usage, consistent with "Labelling"); in LaTeX: `--`.
- "Wi-Fi" rather than "IoT" in the title: AWID3 emulates an enterprise network and AWID2
  a small office network, with laptops and phones only. The audited works (Chatzoglou et
  al. 2022, Khalid et al. 2025, Ahmad et al. 2025, Solpan et al. 2026) put "Wi-Fi" or
  "802.11" in their titles and mention IoT only as context.

## Opening sentence of the abstract (decided 2026-11-20)

Wi-Fi is the access layer of most IoT deployments, which makes Evil Twin attacks a
direct threat to connected devices that reconnect automatically and have no screen to
warn their users.

## Claims and evidence

### Confirmatory

| Claim | Evidence | Figure or table |
|---|---|---|
| The AWID3 labels coincide with the published Wireshark filters (κ = 1.000 and 0.996); H1a supported | `S1_filter_agreement.json` | `fig_labels_*` |
| A depth-3 tree on the filter fields matches the best model on Rogue_AP (ratio 0.999) but not on Evil_Twin (0.91); H1b supported for Rogue_AP only | `S3_label_rule.json` | `fig_feature_sets` |
| Removing the filter fields does not reduce the PR-AUC of DT, RF and XGB on Rogue_AP; H1c not supported (1 and 3 qualifying families, p = 1) | `S8_statistics.json` | `fig_attr_vs_ablation` (a) |
| Artefacts receive most of the attribution (median ARS 0.67 and 0.69) but their removal costs at least 10% only for LR; H2a not supported (p = 1) | `S8_statistics.json`, `S4_runs.csv` | `fig_ars`, `fig_attr_vs_ablation` (b) |
| The random split raises the Evil_Twin PR-AUC (0.998 vs 0.881, p = 9.5 × 10⁻⁷) but not the Rogue_AP PR-AUC nor the ARS; H2b not supported (p = 0.903) | `S8_statistics.json` | `fig_random_vs_blocked` |
| Artefact reliance does not predict the transfer gap; H3a not supported (ρ = 0.31, 95% CI −0.03 to 0.67) | `S8_statistics.json`, `S5_transfer.json` | `fig_ars_vs_gap` |
| F-sem does not transfer significantly better than F-all; H3b not supported (p = 0.053) | `S8_statistics.json` | `fig_transfer` |
| SMOTE brings no gain over class weighting; H4 not supported (p = 0.875); H4 could not be supported with four pairs | `S8_statistics.json`, `S7_smote.json` | `hypotheses.tex` |

### Exploratory

| Claim | Evidence | Figure |
|---|---|---|
| The labels omit attack frames: 62,456 deauthentications from the attacker's position (Rogue_AP); 454 (Rogue_AP) and 772 (Evil_Twin) rogue announcements | `RV2_awid3.json` | `fig_labels_*` |
| The rogue APs announce security profiles different from the legitimate WPA2-Enterprise AP | `RV2_pcap.json` | – |
| The random-split advantage on Evil_Twin is concentrated in B3–B4 (13 of 20 configurations, up to 0.24); B0–B2 differ by less than 0.02 | `RV5_predictions.json` | `fig_random_vs_blocked` |
| An aggregate PR-AUC of 0.99 hides chance-level detection of rogue announcements by F-sem (ET-B 0.30–0.47) | `RV5_predictions.json` | – |
| Attribution depends on the evaluation sample (`frame.len` 0.4% → 53% on beacons) and on the method (TreeSHAP 0.80–0.90 vs path 0.99), not the conclusion | `S4x_field_detail.json`, `RV7_taxonomy_attribution.json` | `figA_saabas_treeshap` |
| Removing columns more than 99% empty removes `wlan.rsn.capabilities.mfpc`, which separates rogue from legitimate beacons | `S4y_beacon_fields.json`, `S2b_features.json` | – |
| Substituting the length and signal strength of legitimate beacons defeats tree models on F-chatz and F-noA | `S4p_perturbation.json` | – |
| 80% of the F-all alarms in the Evil_Twin clean period are frames of the rogue AP labelled Normal | `RV6_clean_alarms.json` | `figA_clean_alarms` |
| The transfer failure is not a prevalence effect (Gc 0.94–1.00 for F-all) | `RV4_transfer.json` | `fig_transfer` (a) |
| Announcement-level pairing of similar attacks does not restore transfer (1 of 40) | `RV8_announcement_transfer.json` | `fig_transfer` (b) |
| Four 802.11 consistency features restore in-domain detection and transfer in 3 of 4 models (seed 0; label-structure caveat on Rogue_AP) | `RV9_fsem_plus.json` | `fig_fsem_plus`, `fig_transfer` (b) |
| The untrained rule baseline exceeds the transferred models on AWID2 (0.54 vs < 0.07); H3b rule part p = 0.002 (deviation 9) | `S6_rules.json`, `S8_statistics.json` | – |

### Statements that need care in the text

- **H3a and H3b.** 8 of the 32 configurations have an in-domain PR-AUC below 0.5 (all
  AWID3 → AWID2), including the point at ARS 1.00 and G = −0.30 (F-all DT, in-domain
  PR-AUC 0.0011); they weigh on ρ and produce most of the lower median G of F-sem.
  16 of the 32 configurations have an ARS of 0 by construction (F-noA, F-sem).
- **H1c on Evil_Twin.** S3 counted 2 qualifying families with seed means; S8 counts 3
  on the seed-0 predictions (MLP 0.21). Report both.
- **Three-of-five rule.** Set after the S3 and S4 counts were known; justified by
  Markov's inequality (journal, 4 December), not by the union bound.
- **H2c.** Measures stability to the learner's random state only.
- **R3 and R5** cannot be evaluated on AWID3 (timestamps in whole seconds).

## Figures and caption notes

Produced by `scripts/25_figures.py` and `scripts/26_label_figures.py` in
`manuscript/figures/`; include at natural size (no `width=`), PDF for arXiv.

| Figure | Content | Caption notes |
|---|---|---|
| `fig_protocol` | Blocked and random protocols | Schematic, not to scale; random test frames drawn individually |
| `fig_labels_rogue_ap`, `fig_labels_evil_twin` | Label structure of the two captures | SSID `ASUS_5G`, BSSID `...:34` (cloned in Rogue_AP); Evil_Twin rogue BSSID `...:35`; 241-byte then 150-byte beacons (open network, then WPA2-Enterprise) |
| `fig_feature_sets` | PR-AUC of every feature set | F-filter = depth-3 tree on the 12 filter fields |
| `fig_ars` | Attribution shares per family | ARS of DT ≈ 1.00 under path contributions (see RV7) |
| `fig_attr_vs_ablation` | H1c and H2a drops with block-bootstrap CIs | Thresholds 0.20 and 0.10; ARS threshold 0.25 |
| `fig_random_vs_blocked` | Random minus blocked PR-AUC per block | H2b pools model families and feature sets |
| `fig_transfer` | Gc on all frames and on announcements | "n.d." = in-domain PR-AUC below 0.5, no Gc (10 configurations on all frames) |
| `fig_ars_vs_gap` | Source ARS against G (H3a) | All 32 registered configurations; crosses = in-domain PR-AUC below 0.5 |
| `fig_fsem_plus` | F-sem vs F-sem+ per block | F-sem values are the seed-0 values stored by RV9; F-sem+ = 1.00 on Rogue_AP reflects beacon-only labels as well |
| `figA_clean_alarms` | Clean-period alarm rates (appendix) | Evil_Twin; rates per 10,000 frames |
| `figA_saabas_treeshap` | Artefact share, path contributions vs TreeSHAP (appendix) | 60 fold models; F-all and F-chatz clusters |
| `hypotheses.tex` | Hypothesis table | "none" = no effect-size threshold registered |

## References to verify before the preprint

- Chatzoglou et al. 2022 (full reading pending); Yonbawi et al. 2025; Khalid et al. 2025;
  Bhandari et al. 2020; Ibrahim et al. 2026; Roy and Minu 2026 (abstract only).
- Berger 1982 (intersection–union tests), Holm 1979, Kerby 2014 (rank-biserial
  correlation), cited in the formalisation.
- A reference for the use of feature attribution to explain intrusion detectors, and
  one for the use of SMOTE in AWID pipelines, for the "prior knowledge" table.

## Limitations

- One attack run per class, one laboratory per dataset; no IoT device traffic in AWID.
- The S/A/C/U taxonomy is a judgement; the blind human re-annotation of a 76-field sample
  was not carried out (deviation 13).
- Path contributions are not exact Shapley values (deviation 6); RV7 shows that the
  conclusion holds under TreeSHAP.
- The perturbation is applied in feature space to recorded frames, not to a new capture.
- Few units in several confirmatory tests (10 pairs for H3b, 4 for H4); the seeds vary
  only the learner's random state.
- SMOTE was applied within the training folds only; oversampling before the split, as in
  some published work, was not tested. The cap on normal rows already balances most
  AWID3 Evil_Twin training sets.
- The published pipelines were not reproduced on their own code (planned after the
  preprint).
