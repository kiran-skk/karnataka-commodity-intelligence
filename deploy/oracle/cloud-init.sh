#!/bin/bash
# Karnataka Commodity Intelligence - India ingestion server (Oracle Cloud Always Free, Mumbai).
# Paste this whole file into "Cloud-init script" when creating the VM (Ubuntu 24.04 image).
# Fill in the two values below first. They are stored only on this VM, readable by root only.
DATABASE_URL="PASTE_NEON_CONNECTION_STRING_HERE"
DATA_GOV_IN_API_KEY="PASTE_DATA_GOV_IN_API_KEY_HERE"
REPO_URL="https://github.com/kiran-skk/karnataka-commodity-intelligence.git"
BRANCH="main"
# ---------------------------------------------------------------------------------------------
set -euxo pipefail
exec > >(tee -a /var/log/kci-setup.log) 2>&1

timedatectl set-timezone Asia/Kolkata
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y git python3-venv python3-pip

id kci >/dev/null 2>&1 || useradd --system --create-home --home-dir /opt/kci kci
install -m 600 -o kci -g kci /dev/null /etc/kci.env
printf 'DATABASE_URL=%s\nDATA_GOV_IN_API_KEY=%s\n' "$DATABASE_URL" "$DATA_GOV_IN_API_KEY" > /etc/kci.env

cat > /opt/kci/run.sh <<'RUN'
#!/bin/bash
# Usage: run.sh daily | run.sh backfill
set -euo pipefail
exec 9>/opt/kci/.lock
flock 9   # daily and backfill never run at the same time
cd /opt/kci
if [ ! -d repo ]; then git clone --depth 1 -b "${BRANCH:-main}" "$REPO_URL" repo; fi
git -C repo fetch --depth 1 origin "${BRANCH:-main}" && git -C repo reset --hard FETCH_HEAD
[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q -r repo/backend/requirements-ingest.txt
cd repo/backend
../../venv/bin/alembic upgrade head
case "$1" in
  daily)    ../../venv/bin/python -m kci.ingestion.run daily --only arecanut cocoa ;;
  backfill) ../../venv/bin/python -m kci.ingestion.run backfill --commodity arecanut --max-pages 200 ;;
esac
RUN
chmod 755 /opt/kci/run.sh
chown -R kci:kci /opt/kci

for job in daily backfill; do
cat > /etc/systemd/system/kci-$job.service <<UNIT
[Unit]
Description=KCI $job ingestion
Wants=network-online.target
After=network-online.target
[Service]
Type=oneshot
User=kci
EnvironmentFile=/etc/kci.env
Environment=REPO_URL=$REPO_URL BRANCH=$BRANCH
ExecStart=/opt/kci/run.sh $job
TimeoutStartSec=3h
UNIT
done

cat > /etc/systemd/system/kci-daily.timer <<'UNIT'
[Unit]
Description=KCI daily ingestion at 10:00 and 19:00 IST
[Timer]
OnCalendar=*-*-* 10:00:00
OnCalendar=*-*-* 19:00:00
Persistent=true
[Install]
WantedBy=timers.target
UNIT

cat > /etc/systemd/system/kci-backfill.timer <<'UNIT'
[Unit]
Description=KCI historical backfill, nightly until complete (resumes from checkpoint)
[Timer]
OnCalendar=*-*-* 02:30:00
OnBootSec=10min
Persistent=true
[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now kci-daily.timer kci-backfill.timer
# First run right away so the dashboard fills without waiting.
systemctl start --no-block kci-daily.service
echo "KCI setup finished"
