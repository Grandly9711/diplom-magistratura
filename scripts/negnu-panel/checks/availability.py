"""Small, serial availability sample on the lab's local Service proxy only."""
import json
import math
import re
import selectors
import socket
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPSConnection
import ssl
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 18767
COUNT = 24
INTERVAL = 0.5


def request(path, post=False, timeout=10):
    """Use only the fixed loopback address, without proxy or redirect handling."""
    headers = {}
    if path == '/health':
        connection = HTTPConnection(HOST, PORT, timeout=timeout)
    else:
        context = ssl.create_default_context(cafile=str(ROOT/'private/panel.crt'))
        connection = HTTPSConnection('localhost', 18768, context=context, timeout=timeout)
        headers = {"Origin": "https://localhost:18768",
                   "Authorization": "Bearer "+(ROOT/'private/probe.token').read_text().strip()}
    try:
        connection.request("POST" if post else "GET", path, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{path} HTTP {response.status}")
        return response.read()
    finally:
        connection.close()


def verified(state):
    result = state["result"]
    if (state["error"] or state["pending"] or result.get("name") != "A"
            or result.get("phase") != "Verified" or result.get("health") != "Healthy"
            or result.get("sync") != "Synced" or not result.get("ready")
            or not state["audit"]["valid"]):
        raise RuntimeError("Нужен готовый A, Synced / Healthy, с действующим аудитом и без ожидающего отката.")


def control(label):
    """Ask the panel for a fresh observation and match the signed report to the running Pod."""
    verified(json.loads(request("/state")))
    state = json.loads(request("/run/sample", True, 45))
    verified(state)
    result = state["result"]
    report = json.loads(subprocess.check_output([ROOT / "verify.sh"], cwd=ROOT, timeout=15))
    pod = report["Pods"][0]
    if (pod["UID"] != result["podUID"] or pod["ImageID"] != result["imageID"]
            or state["detail"]["code"] != 0):
        raise RuntimeError("Расхождение между свидетельством и наблюдением панели")
    print(f"{label} · Verified / Healthy · Pod {result['pod']} · проверка подписи 0", flush=True)
    return {"pod_uid": pod["UID"], "image": pod["ImageID"], "revision": result["revision"],
            "observed_at": report["ObservedAt"], "audit_seq": state["events"][0]["audit_seq"]}


def check_idle_connection():
    """Observe the first-header deadline on one idle TCP stream to the owned Pod."""
    command = [ROOT / "k", "-n", "negnu-demo", "port-forward", "--address=127.0.0.1",
               "service/app", ":80"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, cwd=ROOT) as forward:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(forward.stdout, selectors.EVENT_READ)
                if not selector.select(12):
                    raise RuntimeError("Истекло время запуска port-forward")
                line = forward.stdout.readline()
            match = re.fullmatch(r"Forwarding from 127[.]0[.]0[.]1:([0-9]+) -> 8080", line.strip())
            if not match:
                raise RuntimeError("Нет перенаправления на порт 8080 учебного приложения")
            port = int(match[1])
            # Keep just one idle connection. A concurrent ordinary GET checks
            # that the same forwarded service can still answer a valid client.
            with socket.create_connection((HOST, port), timeout=7) as idle:
                start = time.monotonic()
                client = HTTPConnection(HOST, port, timeout=2)
                try:
                    client.request("GET", "/health")
                    response = client.getresponse()
                    ok = response.status == 200 and json.loads(response.read()) == {"service": "status", "ok": True}
                finally:
                    client.close()
                closed = idle.recv(1) == b""
                elapsed = round(time.monotonic() - start, 3)
            print(f"Один TCP-клиент без данных · закрытие {elapsed} с · параллельный GET /health: {ok}", flush=True)
            if not (ok and closed and 2.5 <= elapsed <= 4.5):
                raise RuntimeError("Проверьте ReadHeaderTimeout приложения и состояние port-forward")
            return {"idle_close_seconds": elapsed, "concurrent_health_ok": ok}
        finally:
            if forward.poll() is None:
                forward.terminate()
                try:
                    forward.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    forward.kill()


def main():
    output = Path(sys.argv[1])
    before = control("До серии")
    header_timeout = check_idle_connection()
    samples = []
    print("24 запроса /health через панель и Kubernetes Service, до двух в секунду", flush=True)
    for i in range(COUNT):
        start = time.monotonic()
        event = {"number": i+1, "utc": datetime.now(timezone.utc).isoformat()}
        try:
            body = json.loads(request("/health", timeout=3))
            if body != {"service": "status", "ok": True}:
                raise RuntimeError("Неверный ответ /health")
            event["ok"] = True
        except (ValueError, OSError, RuntimeError) as error:
            event.update(ok=False, error=str(error))
        event["ms"] = round((time.monotonic()-start)*1000, 2)
        samples.append(event)
        if (i+1) % 6 == 0:
            print(f"  {i+1}/{COUNT} · успешно {sum(e['ok'] for e in samples)}", flush=True)
        if i+1 != COUNT:
            time.sleep(max(0, INTERVAL-(time.monotonic()-start)))
    times = sorted(e["ms"] for e in samples if e["ok"])
    metrics = {"requests": COUNT, "success": len(times), "errors": COUNT-len(times)}
    if times:
        metrics.update(median_ms=round(statistics.median(times),2),
                       p95_ms=times[math.ceil(.95*len(times))-1], max_ms=max(times))
    print(json.dumps(metrics), flush=True)
    data = dict(before=before, header_timeout=header_timeout, metrics=metrics, samples=samples, passed=False)
    try:
        after = control("После серии")
        data["after"] = after
        stable = all(before[k] == after[k] for k in ("pod_uid", "image", "revision"))
        data["passed"] = (stable and before["observed_at"] != after["observed_at"]
                          and before["audit_seq"] < after["audit_seq"] and len(times) == COUNT)
    finally:
        output.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
    if not data["passed"]:
        raise RuntimeError("Проверка доступности или сверка свидетельств не прошла")
    print("PASS · UID, образ и Git совпали. Новое свидетельство и запись аудита подтверждены.")


if __name__ == "__main__":
    main()
