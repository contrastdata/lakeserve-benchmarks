"""Signed requests to AWS (S3 objects, the Glue Iceberg REST catalog) without boto3.

Credentials come from the AWS CLI's credential chain (`aws configure export-credentials`).
"""

import datetime
import hashlib
import hmac
import json
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request

REGION = "us-west-2"
_lock = threading.Lock()
_credentials = {}


def credentials():
    """The current credentials, refreshed five minutes before they expire."""
    with _lock:
        expiry = _credentials.get("Expiration")
        now = datetime.datetime.now(datetime.timezone.utc)
        if not _credentials or (expiry and datetime.datetime.fromisoformat(
                expiry.replace("Z", "+00:00")) - now < datetime.timedelta(minutes=5)):
            out = subprocess.run(["aws", "configure", "export-credentials", "--format", "process"],
                                 check=True, capture_output=True, text=True).stdout
            _credentials.clear()
            _credentials.update(json.loads(out))
        return dict(_credentials)


def account():
    """The AWS account of the current credentials."""
    return subprocess.run(["aws", "sts", "get-caller-identity", "--query", "Account", "--output", "text"],
                          check=True, capture_output=True, text=True).stdout.strip()


def _sign(key, message):
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


def request(method, url, service, body=b"", headers=None, region=REGION):
    """Sends a SigV4-signed request; returns (status, headers, body bytes)."""
    creds = credentials()
    parts = urllib.parse.urlsplit(url)
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    payload = hashlib.sha256(body).hexdigest()
    headers = {k.lower(): v for k, v in (headers or {}).items()}
    headers.update({"host": parts.netloc, "x-amz-date": stamp, "x-amz-content-sha256": payload})
    if creds.get("SessionToken"):
        headers["x-amz-security-token"] = creds["SessionToken"]
    query = "&".join(f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
                     for k, v in sorted(urllib.parse.parse_qsl(parts.query, keep_blank_values=True)))
    path = urllib.parse.quote(urllib.parse.unquote(parts.path) or "/", safe="/-_.~")
    signed = ";".join(sorted(headers))
    canonical = "\n".join([method, path, query,
                           "".join(f"{k}:{headers[k].strip()}\n" for k in sorted(headers)),
                           signed, payload])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = _sign(_sign(_sign(_sign(("AWS4" + creds["SecretAccessKey"]).encode(), day), region), service),
                "aws4_request")
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (f"AWS4-HMAC-SHA256 Credential={creds['AccessKeyId']}/{scope}, "
                                f"SignedHeaders={signed}, Signature={signature}")
    req = urllib.request.Request(url, data=body or None, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def s3_get(uri, byte_range=None):
    """The bytes of an s3:// object, or of `byte_range` = (start, end inclusive) of it."""
    bucket, key = uri.removeprefix("s3://").removeprefix("s3a://").split("/", 1)
    headers = {"range": f"bytes={byte_range[0]}-{byte_range[1]}"} if byte_range else {}
    status, _, body = request("GET", f"https://{bucket}.s3.{REGION}.amazonaws.com/"
                              f"{urllib.parse.quote(key)}", "s3", headers=headers)
    if status not in (200, 206):
        raise RuntimeError(f"GET {uri}: {status} {body[:200]!r}")
    return body


class GlueRest:
    """The Glue Iceberg REST catalog of an account."""

    def __init__(self, account, region=REGION):
        self.base = f"https://glue.{region}.amazonaws.com/iceberg/v1/catalogs/{account}"
        self.region = region

    def _call(self, method, path, document=None):
        body = json.dumps(document).encode() if document is not None else b""
        status, _, out = request(method, self.base + path, "glue", body,
                                 {"content-type": "application/json"} if body else None, self.region)
        if status >= 300:
            raise RuntimeError(f"{method} {path}: {status} {out[:300]!r}")
        return json.loads(out) if out else {}

    def load_table(self, namespace, table):
        """The table's LoadTableResult: `metadata-location` and `metadata`."""
        return self._call("GET", f"/namespaces/{namespace}/tables/{table}")

    def create_table(self, namespace, document):
        return self._call("POST", f"/namespaces/{namespace}/tables", document)

    def commit_table(self, namespace, table, document):
        """Commits `requirements` and `updates` to a table; returns the new LoadTableResult."""
        return self._call("POST", f"/namespaces/{namespace}/tables/{table}", document)
