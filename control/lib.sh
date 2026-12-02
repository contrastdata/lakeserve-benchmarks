#!/usr/bin/env bash
# What the CI scripts on the control host share: the build host, and starting it when needed. The
# hosts are internal.env's CI_ values; the control host installs internal.env and
# internal-env.sh beside these scripts.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if [ -f "$here/internal-env.sh" ]; then source "$here/internal-env.sh"; else source "$here/../internal-env.sh"; fi
BUILD_ID=$CI_BUILD_INSTANCE
BUILD_IP=$CI_BUILD_IP
CONTROL_IP=$CI_CONTROL_IP
IDLE_MINUTES=${IDLE_MINUTES:-45}
SSH=(ssh -i "$HOME/.ssh/$CI_SSH_KEY" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10
     -o ServerAliveInterval=30 "$CI_SSH_USER@$BUILD_IP")
export AWS_REGION=$CI_REGION

log() { echo "$(date -u +%FT%TZ) $*" >> /srv/ci/runner.log; }

ensure_build_host() {
  local state
  state=$(aws ec2 describe-instances --instance-ids $BUILD_ID \
    --query "Reservations[].Instances[].State.Name" --output text)
  if [ "$state" = stopped ]; then
    log "starting the build host"
    aws ec2 start-instances --instance-ids $BUILD_ID > /dev/null
    touch /srv/ci/started-build-host
  fi
  aws ec2 wait instance-running --instance-ids $BUILD_ID
  for _ in $(seq 1 60); do "${SSH[@]}" true < /dev/null 2> /dev/null && return 0; sleep 5; done
  return 1
}
