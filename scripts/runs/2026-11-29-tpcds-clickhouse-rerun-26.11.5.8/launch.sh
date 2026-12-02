#!/bin/bash
# launch.sh ROLE TYPE USERDATA : one on-demand instance for the ClickHouse rerun
set -euo pipefail
export AWS_REGION=us-west-2
W=$(cd "$(dirname "$0")" && pwd)
AMI=$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id --query Parameter.Value --output text)
id=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$2" --subnet-id "$SUBNET" \
  --security-group-ids "$CLUSTER_SG" "$EXTRA_SG" --key-name tpcds-bench --iam-instance-profile Name=lakeserve-node \
  --user-data file://$W/$3 --metadata-options HttpTokens=required \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3,DeleteOnTermination=true}' \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=bench-clickhouse-$1},{Key=purpose,Value=tpcds-bench}]" \
  --query 'Instances[0].InstanceId' --output text)
echo "$id bench-clickhouse-$1 $2 on-demand launched $(date -u +%FT%TZ)" >> $W/instances.txt
echo $id
