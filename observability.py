import boto3
import json
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
import anthropic

load_dotenv()

cloudwatch = boto3.client('cloudwatch', region_name='us-east-1')
logs = boto3.client('logs', region_name='us-east-1')
lambda_client = boto3.client('lambda', region_name='us-east-1')
ses = boto3.client('ses', region_name='us-east-1')
client = anthropic.Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))

EMAIL = os.getenv('YOUR_EMAIL', 'writewithaisha@gmail.com')

# ─── SERVICES TO MONITOR ─────────────────────────────────────────────────────
MONITORED_FUNCTIONS = [
    'ai-morning-bot',
    'job-command-center',
]

def get_lambda_metrics(function_name, hours=24):
    """Fetch CloudWatch metrics for a Lambda function"""
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(hours=hours)

    metrics = {}

    # Invocations
    try:
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Invocations',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=3600,
            Statistics=['Sum']
        )
        metrics['invocations'] = sum(d['Sum'] for d in response['Datapoints'])
    except Exception:
        metrics['invocations'] = 0

    # Errors
    try:
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Errors',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=3600,
            Statistics=['Sum']
        )
        metrics['errors'] = sum(d['Sum'] for d in response['Datapoints'])
    except Exception:
        metrics['errors'] = 0

    # Duration
    try:
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Duration',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=3600,
            Statistics=['Average']
        )
        if response['Datapoints']:
            metrics['avg_duration_ms'] = round(
                sum(d['Average'] for d in response['Datapoints']) / len(response['Datapoints']), 2
            )
        else:
            metrics['avg_duration_ms'] = 0
    except Exception:
        metrics['avg_duration_ms'] = 0

    # Throttles
    try:
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Throttles',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=3600,
            Statistics=['Sum']
        )
        metrics['throttles'] = sum(d['Sum'] for d in response['Datapoints'])
    except Exception:
        metrics['throttles'] = 0

    return metrics

def calculate_health_score(metrics):
    """Calculate health score 0-100 for a service"""
    score = 100

    invocations = metrics.get('invocations', 0)
    errors = metrics.get('errors', 0)
    duration = metrics.get('avg_duration_ms', 0)
    throttles = metrics.get('throttles', 0)

    # Error rate penalty
    if invocations > 0:
        error_rate = (errors / invocations) * 100
        if error_rate > 50:
            score -= 40
        elif error_rate > 20:
            score -= 25
        elif error_rate > 5:
            score -= 15
        elif error_rate > 0:
            score -= 5

    # Duration penalty
    if duration > 10000:
        score -= 20
    elif duration > 5000:
        score -= 10
    elif duration > 3000:
        score -= 5

    # Throttle penalty
    if throttles > 10:
        score -= 15
    elif throttles > 0:
        score -= 5

    return max(0, score)

def get_health_status(score):
    if score >= 90:
        return "HEALTHY"
    elif score >= 70:
        return "WARNING"
    elif score >= 50:
        return "DEGRADED"
    else:
        return "CRITICAL"

def get_recent_log_errors(function_name, hours=24):
    """Fetch recent errors from CloudWatch Logs"""
    log_group = f'/aws/lambda/{function_name}'
    end_time = int(datetime.utcnow().timestamp() * 1000)
    start_time = int((datetime.utcnow() - timedelta(hours=hours)).timestamp() * 1000)

    errors = []
    try:
        response = logs.filter_log_events(
            logGroupName=log_group,
            startTime=start_time,
            endTime=end_time,
            filterPattern='ERROR',
            limit=5
        )
        for event in response.get('events', []):
            errors.append(event['message'][:200])
    except Exception:
        pass

    return errors

def analyze_with_claude(service_data):
    """Use Claude to analyze observability data and provide insights"""
    summary = json.dumps(service_data, indent=2)

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": f"""You are an AWS observability expert. Analyze this service health data and provide:
1. A one sentence overall assessment
2. Top 2 concerns if any
3. One specific recommendation

Keep your response under 150 words and be direct.

SERVICE DATA:
{summary}"""
        }]
    )
    return response.content[0].text

def send_report(report_data):
    """Send observability report via SES"""
    report = f"""
OBSERVABILITY PLATFORM REPORT
================================
Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Services Monitored: {len(report_data['services'])}
Overall Platform Health: {report_data['overall_health']}

SERVICE HEALTH SUMMARY:
"""
    for service in report_data['services']:
        report += f"""
Service: {service['name']}
  Health Score: {service['health_score']}/100
  Status:       {service['status']}
  Invocations:  {service['metrics']['invocations']}
  Errors:       {service['metrics']['errors']}
  Avg Duration: {service['metrics']['avg_duration_ms']}ms
  Throttles:    {service['metrics']['throttles']}
  AI Analysis:  {service['analysis']}
"""

    report += f"""
PLATFORM INSIGHTS:
{report_data['platform_insights']}

Observability Platform — Powered by CloudWatch + Claude AI
"""

    ses.send_email(
        Source=EMAIL,
        Destination={'ToAddresses': [EMAIL]},
        Message={
            'Subject': {'Data': f'Observability Report — {datetime.now().strftime("%Y-%m-%d")}'},
            'Body': {'Text': {'Data': report}}
        }
    )
    print(f"Report sent to {EMAIL}")

def run():
    print("=" * 60)
    print("OBSERVABILITY PLATFORM")
    print("=" * 60)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    # Step 1 — Collect metrics
    print("Step 1: Collecting CloudWatch metrics...")
    print()

    services_data = []
    total_score = 0

    for function_name in MONITORED_FUNCTIONS:
        print(f"Monitoring: {function_name}")
        metrics = get_lambda_metrics(function_name)
        health_score = calculate_health_score(metrics)
        status = get_health_status(health_score)
        errors = get_recent_log_errors(function_name)
        total_score += health_score

        print(f"  Invocations:  {metrics['invocations']}")
        print(f"  Errors:       {metrics['errors']}")
        print(f"  Avg Duration: {metrics['avg_duration_ms']}ms")
        print(f"  Throttles:    {metrics['throttles']}")
        print(f"  Health Score: {health_score}/100 — {status}")
        if errors:
            print(f"  Recent Errors: {len(errors)} found")
        print()

        services_data.append({
            'name': function_name,
            'metrics': metrics,
            'health_score': health_score,
            'status': status,
            'recent_errors': errors
        })

    # Step 2 — AI analysis
    print("Step 2: Running AI analysis with Claude...")
    print()

    for service in services_data:
        print(f"Analysing: {service['name']}...")
        analysis = analyze_with_claude({
            'function': service['name'],
            'metrics': service['metrics'],
            'health_score': service['health_score'],
            'status': service['status'],
            'recent_errors': service['recent_errors']
        })
        service['analysis'] = analysis
        print(f"Analysis: {analysis[:150]}...")
        print()

    # Step 3 — Platform insights
    print("Step 3: Generating platform insights...")
    avg_score = total_score / len(services_data) if services_data else 0
    overall_health = get_health_status(avg_score)

    platform_insights = analyze_with_claude({
        'total_services': len(services_data),
        'average_health_score': round(avg_score, 1),
        'overall_status': overall_health,
        'services': [{'name': s['name'], 'score': s['health_score'], 'status': s['status']} for s in services_data]
    })

    print(f"Overall Platform Health: {overall_health} ({round(avg_score, 1)}/100)")
    print(f"Platform Insights: {platform_insights[:200]}...")
    print()

    # Step 4 — Send report
    print("Step 4: Sending observability report...")
    report_data = {
        'services': services_data,
        'overall_health': overall_health,
        'average_score': round(avg_score, 1),
        'platform_insights': platform_insights
    }
    send_report(report_data)

    # Final summary
    print()
    print("=" * 60)
    print("OBSERVABILITY REPORT SUMMARY")
    print("=" * 60)
    print(f"Services monitored: {len(services_data)}")
    print(f"Overall health: {overall_health} ({round(avg_score, 1)}/100)")
    print()
    for s in services_data:
        status_icon = "✅" if s['status'] == 'HEALTHY' else "⚠️" if s['status'] == 'WARNING' else "❌"
        print(f"{status_icon} {s['name']} — {s['health_score']}/100 — {s['status']}")
    print()
    print("Observability Platform complete!")

if __name__ == "__main__":
    run()