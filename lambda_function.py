import json
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from decimal import Decimal
import boto3

REGION = os.environ.get("AWS_REGION", "ap-southeast-2")
TABLE_NAME = os.environ.get("TABLE_NAME", "PulseGuardMonitors")
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "").strip()
METRIC_NAMESPACE = os.environ.get("METRIC_NAMESPACE", "PulseGuard")

dynamodb = boto3.resource("dynamodb", region_name=REGION)
table = dynamodb.Table(TABLE_NAME)
cloudwatch = boto3.client("cloudwatch", region_name=REGION)
sns = boto3.client("sns", region_name=REGION) if SNS_TOPIC_ARN else None


def _json_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        },
        "body": json.dumps(payload, default=_json_default),
    }


def _normalize_url(raw_url):
    url = (raw_url or "").strip()
    if not url:
        return ""
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "https://" + url
    return url


def _ping_url(url, timeout_sec=8):
    start = time.perf_counter()
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "PulseGuard-Monitor/1.0 (+https://aws.amazon.com)"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            code = int(resp.getcode() or 200)
            status = "UP" if 200 <= code < 400 else "DEGRADED"
            return status, code, latency_ms, ""
    except urllib.error.HTTPError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        status = "DOWN" if exc.code >= 500 else "DEGRADED"
        return status, int(exc.code), latency_ms, f"HTTP {exc.code}"
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return "DOWN", 0, latency_ms, str(exc)[:180]


def _publish_metric(monitor_name, status, latency_ms):
    try:
        cloudwatch.put_metric_data(
            Namespace=METRIC_NAMESPACE,
            MetricData=[
                {
                    "MetricName": "LatencyMs",
                    "Dimensions": [
                        {"Name": "MonitorName", "Value": monitor_name[:64]},
                        {"Name": "Status", "Value": status},
                    ],
                    "Value": float(latency_ms),
                    "Unit": "Milliseconds",
                },
                {
                    "MetricName": "IsUp",
                    "Dimensions": [{"Name": "MonitorName", "Value": monitor_name[:64]}],
                    "Value": 1.0 if status == "UP" else 0.0,
                    "Unit": "None",
                },
            ],
        )
    except Exception:
        pass


def _maybe_alert(item, prev_status, new_status, error_msg):
    if not sns or not SNS_TOPIC_ARN:
        return
    if new_status == "DOWN" and prev_status != "DOWN":
        msg = (
            f"PulseGuard Alert: {item.get('name')} ({item.get('url')}) is DOWN.\n"
            f"Reason: {error_msg or 'Unreachable'}\n"
            f"Checked at: {item.get('lastChecked')}"
        )
        try:
            sns.publish(
                TopicArn=SNS_TOPIC_ARN,
                Subject=f"[DOWN] PulseGuard: {item.get('name')}",
                Message=msg,
            )
        except Exception:
            pass


def _list_monitors():
    resp = table.scan()
    items = resp.get("Items", [])
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    items.sort(key=lambda x: x.get("name", "").lower())
    return items


def _check_all():
    items = _list_monitors()
    updated = []
    now_iso = datetime.now(timezone.utc).isoformat()
    for item in items:
        prev_status = item.get("status", "UNKNOWN")
        status, code, latency_ms, err = _ping_url(item["url"])
        item["status"] = status
        item["statusCode"] = code
        item["latencyMs"] = Decimal(str(latency_ms))
        item["lastError"] = err
        item["lastChecked"] = now_iso
        table.put_item(Item=item)
        _publish_metric(item.get("name", item["monitorId"]), status, latency_ms)
        _maybe_alert(item, prev_status, status, err)
        updated.append(item)
    return updated


def lambda_handler(event, context):
    event = event or {}
    req_ctx = event.get("requestContext") or {}
    http_info = req_ctx.get("http") or {}
    method = (http_info.get("method") or event.get("httpMethod") or "POST").upper()

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    # Scheduled EventBridge invocation (no HTTP method)
    if "http" not in req_ctx and "httpMethod" not in event:
        monitors = _check_all()
        return {"ok": True, "checked": len(monitors)}

    query = event.get("queryStringParameters") or {}
    body = {}
    raw_body = event.get("body")
    if raw_body:
        if event.get("isBase64Encoded"):
            import base64
            raw_body = base64.b64decode(raw_body).decode("utf-8", errors="replace")
        try:
            body = json.loads(raw_body)
        except json.JSONDecodeError:
            return _response(400, {"error": "Invalid JSON body"})

    action = (query.get("action") or body.get("action") or "").lower()

    if method == "GET" and action != "check":
        return _response(200, {"monitors": _list_monitors()})

    if method == "DELETE" or action == "delete":
        monitor_id = (query.get("monitorId") or body.get("monitorId") or "").strip()
        if not monitor_id:
            return _response(400, {"error": "monitorId is required"})
        table.delete_item(Key={"monitorId": monitor_id})
        return _response(200, {"deleted": monitor_id})

    if action == "check":
        monitors = _check_all()
        return _response(200, {"monitors": monitors})

    # Default POST: add a new monitor and run first check
    url = _normalize_url(body.get("url"))
    if not url:
        return _response(400, {"error": "url is required"})

    name = (body.get("name") or url.replace("https://", "").replace("http://", "").split("/")[0]).strip()
    monitor_id = str(uuid.uuid4())[:8]
    now_iso = datetime.now(timezone.utc).isoformat()
    status, code, latency_ms, err = _ping_url(url)

    item = {
        "monitorId": monitor_id,
        "name": name,
        "url": url,
        "status": status,
        "statusCode": code,
        "latencyMs": Decimal(str(latency_ms)),
        "lastError": err,
        "createdAt": now_iso,
        "lastChecked": now_iso,
    }
    table.put_item(Item=item)
    _publish_metric(name, status, latency_ms)
    _maybe_alert(item, "NEW", status, err)

    return _response(201, {"monitor": item, "monitors": _list_monitors()})