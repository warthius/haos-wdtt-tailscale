# Third-party notices

## qWDTT VK Teams credential provider

The files `wdtt_tailscale/upstream/creds_teams.go`,
`creds_teams_store.go`, and `creds_teams_test.go` are adapted from
[makriq-org/qwdtt](https://github.com/makriq-org/qwdtt), tag `v1.5.1`,
commit `d73765eb618296e345fa43dcf6a0a7934eb1deeb`.

The qWDTT project is licensed under GNU GPL version 3. A copy of that license
is provided in `LICENSE.qwdtt`. These adaptations remain under GPL-3.0.
The implementation is integrated with the separately pinned
[cWDTT/WDTT-OpenWRT](https://github.com/cWDTT/WDTT-OpenWRT) client.

No qWDTT Android application code is included. No changes are made to the
Debian `wdtt-server` VM or its server-side protocol.
