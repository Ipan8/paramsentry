# ParamSentry governance-change alert

- **[CRITICAL] SN8 Vanta — `commit_reveal_weights_enabled`: `True` → `False`**
  Commit-reveal turned OFF: validator weights become public immediately and copyable. This is the single most operator-relevant governance change a subnet can make.
- **[HIGH] SN1 Apex — `tempo`: `99` → `360`**
  Epoch length changed (blocks). Weight-setting cadence, reveal timing and emission timing all move with it.
- **[HIGH] SN64 Chutes — `immunity_period`: `5000` → `800`**
  Immunity period shortened 5000 -> 800 blocks: new miners lose deregistration protection sooner.
