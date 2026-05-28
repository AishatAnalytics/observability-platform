# Observability Platform

Cloud observability platform that monitors AWS Lambda functions using CloudWatch metrics, calculates health scores and provides AI-powered diagnostics using Claude.

## What it does
- Collects CloudWatch metrics: invocations, errors, duration, throttles
- Calculates health score 0-100 for each service
- Fetches recent error logs from CloudWatch Logs
- Uses Claude AI to analyse health data and provide insights
- Sends full observability report via AWS SES

## Health Scoring
- 90-100: HEALTHY
- 70-89: WARNING
- 50-69: DEGRADED
- 0-49: CRITICAL

## AWS Services Used
- CloudWatch for metrics and logs
- Lambda functions monitored
- SES for report delivery
- Claude API for AI diagnostics
- boto3

## Real findings on my production systems
- ai-morning-bot: 100% error rate detected — OAuth issue identified
- job-command-center: 100% error rate — missing dependency identified

## Part of my 30 cloud projects series
Follow along: https://www.linkedin.com/in/aishatolatunji/
