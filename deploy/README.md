# Invite-only collection pilot

Use a fresh database and a small group of volunteers. Test packs and manually verified screenshot awards count in real pilot collections and standings. Keep the pilot separate from prize events. See [readiness and deferred features](../docs/pilot-readiness.md).

## One Linux host

Use a dedicated DNS hostname, Caddy, systemd, Python 3.12 and persistent local disk. Route public HTTP and HTTPS to Caddy only. The app binds to 127.0.0.1:8001 and trusts the local proxy for HTTPS. Only trusted operators should have shell access. Static site assets and the health check are public. Account access requires an invited Discord ID.

1. Place a clean reviewed checkout in /opt/pvm-tcg under the deployment operator's ownership. Keep code readable and non-writable by the service user. Record the deployed commit. From that directory, run the following once.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
sudo useradd --system --user-group --home-dir /var/lib/pvm-tcg --shell /usr/sbin/nologin pvm-tcg
sudo install -d -m 0700 /etc/pvm-tcg
sudo install -m 0600 deploy/pilot.env.example /etc/pvm-tcg/pilot.env
sudoedit /etc/pvm-tcg/pilot.env
```

2. Register the exact Discord application redirect https://pilot.example.org/api/v1/discord/callback with your hostname substituted. Use the same URL in the environment file. Set client ID, secret and comma-separated numeric Discord user IDs including the organiser. Keep secrets out of Git and chat. Restart the service after invite changes. Removed IDs lose access even with remembered sessions. Demote departing admins separately.
3. Add the [Caddy site block](Caddyfile) with that hostname to the host's Caddyfile. Keep the request limit and forwarding settings. Avoid logging callback query strings or cookies. Validate before reloading. See [reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) and [request size](https://caddyserver.com/docs/caddyfile/directives/request_body).
4. Install units and check both the site and the first snapshot. Replace the hostname below.

```sh
sudo install -m 0644 deploy/pvm-tcg*.service deploy/pvm-tcg-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pvm-tcg.service pvm-tcg-backup.timer
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
curl -fsS https://pilot.example.org/healthz
sudo systemctl start pvm-tcg-backup.service
sudo systemctl list-timers pvm-tcg-backup.timer
```

Expect ready=true. Check service logs and backup failures with journalctl. Health checks cover SQLite and the 280-design catalogue. Verify the actual Discord round trip separately.

## First two users

Sign in with Discord, enter your RSN and request a code. The operator must receive the displayed site username and code in a private in-game message from that character within 15 minutes. Substitute the displayed username and exact RSN below. Enter the code at the prompt. Grant admin only to the organiser.

```sh
cd /opt/pvm-tcg
sudo -u pvm-tcg .venv/bin/python -m backend.pilot verify USERNAME "Noir"
sudo -u pvm-tcg .venv/bin/python -m backend.pilot role "Noir" admin
```

Refresh the site. Repeat verification for an invited player. Use member in place of admin to demote. Test an uninvited login too.

- Under Events, create a short competition with a future UTC signup cutoff at or before its start. Register as the player before cutoff. Check the organiser's JSON export and assign a team through Manage.
- During the event use Packs → Claim 10 packs. Reload and verify no second batch. Open one and match the copy in the personal and team binders. Check standings.
- As organiser use Events → Manage → Review event awards. Reverse one test award with a reason. Check both binders, audit and standings after restart. A reversal is permanent and does not reset the batch.
- Repeat on an actual phone and a low-end laptop. Stop onboarding if login, isolation, recovery or award consistency fails.

## Data and recovery

Systemd creates /var/lib/pvm-tcg with mode 0700. Keep pilot.sqlite, pilot.sqlite.teams, pilot.sqlite.evidence/, registrations/ and backups/ private. The SQLite backup excludes files in pilot.sqlite.evidence/. Back up this directory separately and follow the [screenshot retention and recovery guide](../docs/drop-review.md). The timer runs at 03:15 UTC and keeps 14 verified snapshots. These contain personal data and draw seeds. Copy snapshots, their matching .sqlite.teams files for [two-pack events](../docs/league-awards.md) and registration files to protected encrypted off-host storage, restrict access and test restore before inviting the clan. A disk loss takes local backups with it. Record the application revision with each backup.

Rehearse into a fresh path using a real snapshot filename. This command refuses an existing destination.

```sh
cd /opt/pvm-tcg
sudo -u pvm-tcg .venv/bin/python -m backend.local restore /var/lib/pvm-tcg/backups/SNAPSHOT.sqlite /var/lib/pvm-tcg/rehearsal.sqlite
```

For recovery, stop the timer, backup service and app. Preserve the entire old data directory including SQLite sidecars separately. Use an empty service-owned directory, restore the chosen snapshot into pilot.sqlite and reconcile registration files against the restored database. Run the following before admitting users.

```sh
sudo -u pvm-tcg .venv/bin/python -m backend.pilot check
sudo systemctl start pvm-tcg.service pvm-tcg-backup.timer
```

Users must sign in again. Reconcile activity, account changes, bans and corrections since the snapshot. For upgrades, take a fresh backup first and retain matching old code and data for rollback.
