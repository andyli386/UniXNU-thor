# Thor v188 candidate

Isolated build derived from verified v187. This candidate includes the empty Metal completion-group release fix, Turnip queue-submit allocation cleanup and visibility replacement preservation fixes, and a terminal two-second PAS4 lost-wake wait bound. It is generated for review and real-device validation. No flash or temporary boot is performed by this build.

The PAS4 change returns `-2004` after the wait deadline. It retains the session, metadata, carveout and any late token without issuing RESUME/replaying PAS_INIT_IMAGE, and does not claim modem READY. The existing v187 IOMFB source is retained; this candidate does not add a stale-swap-ID patch.

Sources and compiled payload identities, build commands, archive checks, prelink checks and FAT readback are recorded in `release-v188.json` and adjacent logs.

The PAS4 worker now gates AUTH_AND_RESET on an owner-aware ICC baseline. With the current candidate's baseline unknown, it retains the staged session and logs `auth-gated`; no shared APSS bandwidth vote or modem authentication is issued.
