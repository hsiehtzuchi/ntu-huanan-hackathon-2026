#!/usr/bin/env bash
# 把人生模擬器部署到 us-west-2 的一台 EC2。可以重複跑：缺的資源會建，已經有的就只更新映像檔並重開容器。
# 需要：docker、aws 指令、有效的 AWS 憑證（Workshop Studio 那組 export 進來就好）。
# EC2 用 IAM role 叫 Bedrock，機器上不放任何金鑰。
set -euo pipefail

NAME=life-sim
export AWS_REGION=us-west-2 AWS_DEFAULT_REGION=us-west-2
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY=$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com
IMAGE=$REGISTRY/$NAME:latest

# 機器開機和每次重新部署都跑這段：拉最新映像檔、換掉舊容器，對外開 80 埠
RUN_SCRIPT="aws ecr get-login-password --region $AWS_REGION | docker login -u AWS --password-stdin $REGISTRY
docker pull $IMAGE
docker rm -f $NAME 2>/dev/null || true
docker run -d --name $NAME --restart always -p 80:8790 $IMAGE"

echo "== ECR 和映像檔"
aws ecr describe-repositories --repository-names $NAME >/dev/null 2>&1 ||
  aws ecr create-repository --repository-name $NAME >/dev/null
aws ecr get-login-password | docker login -u AWS --password-stdin "$REGISTRY"
docker build --platform linux/amd64 -t "$IMAGE" "$(dirname "$0")/.."
docker push "$IMAGE"

INSTANCE=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=$NAME" "Name=instance-state-name,Values=pending,running,stopped" \
  --query 'Reservations[].Instances[0].InstanceId' --output text)

if [[ -n "$INSTANCE" && "$INSTANCE" != None ]]; then
  echo "== 已有機器 $INSTANCE，用 SSM 重開容器"
  CMD_ID=$(aws ssm send-command --instance-ids "$INSTANCE" --document-name AWS-RunShellScript \
    --parameters "$(python3 -c 'import json,sys; print(json.dumps({"commands": sys.argv[1].splitlines()}))' "$RUN_SCRIPT")" \
    --query Command.CommandId --output text)
  aws ssm wait command-executed --command-id "$CMD_ID" --instance-id "$INSTANCE"
else
  echo "== IAM role（Bedrock、拉 ECR 映像檔、SSM）"
  if ! aws iam get-role --role-name $NAME-ec2 >/dev/null 2>&1; then
    aws iam create-role --role-name $NAME-ec2 >/dev/null --assume-role-policy-document \
      '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
    aws iam attach-role-policy --role-name $NAME-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly
    aws iam attach-role-policy --role-name $NAME-ec2 --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
    aws iam put-role-policy --role-name $NAME-ec2 --policy-name bedrock --policy-document \
      '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["bedrock:InvokeModel","bedrock:InvokeModelWithResponseStream"],"Resource":"*"}]}'
    aws iam create-instance-profile --instance-profile-name $NAME-ec2 >/dev/null
    aws iam add-role-to-instance-profile --instance-profile-name $NAME-ec2 --role-name $NAME-ec2
    sleep 15  # 新的 instance profile 要等一下 EC2 才看得到
  fi

  echo "== Security group（只開 80）"
  VPC=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId' --output text)
  SG=$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$NAME" "Name=vpc-id,Values=$VPC" \
    --query 'SecurityGroups[0].GroupId' --output text)
  if [[ "$SG" == None ]]; then
    SG=$(aws ec2 create-security-group --group-name $NAME --description "$NAME web" --vpc-id "$VPC" \
      --query GroupId --output text)
    aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 80 --cidr 0.0.0.0/0 >/dev/null
  fi

  echo "== 開機器"
  AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --query Parameter.Value --output text)
  USER_DATA="#!/bin/bash
dnf install -y docker
systemctl enable --now docker
$RUN_SCRIPT"
  # HttpPutResponseHopLimit=2：容器裡多隔一層網路，才拿得到 IAM role 的憑證
  INSTANCE=$(aws ec2 run-instances --image-id "$AMI" --instance-type t3.small \
    --iam-instance-profile Name=$NAME-ec2 --security-group-ids "$SG" --user-data "$USER_DATA" \
    --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" \
    --query 'Instances[0].InstanceId' --output text)
  aws ec2 wait instance-running --instance-ids "$INSTANCE"
fi

IP=$(aws ec2 describe-instances --instance-ids "$INSTANCE" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
echo "完成：http://$IP/ （剛開的機器要再等一兩分鐘裝好 docker）"
