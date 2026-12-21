# ParamSentry audit

- **[MEDIUM] SN1 Apex — WEIGHTS_RATE_LIMIT_GT_TEMPO**
  weights_rate_limit=100 > tempo=99: validators cannot update weights every epoch.
- **[MEDIUM] SN9 iota — CR_OFF**
  Commit-reveal is OFF: validator weights are public as soon as they are set, so weight-copying is possible on this subnet.
- **[MEDIUM] SN19 blockmachine — CR_OFF**
  Commit-reveal is OFF: validator weights are public as soon as they are set, so weight-copying is possible on this subnet.
- **[MEDIUM] SN64 Chutes — CR_OFF**
  Commit-reveal is OFF: validator weights are public as soon as they are set, so weight-copying is possible on this subnet.
- **[LOW] SN19 blockmachine — VERY_LONG_TEMPO**
  tempo=7200 blocks (~24.0h/epoch at 12s blocks): scores and emissions update rarely; new miners wait long for feedback.
