#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Integration Reliability Diagnostic — local health-check for third-party
service dependencies: timeouts, circuit breakers, fallbacks, idempotency.

Read-only survey. Report contains NO secret values and NO file contents.

Usage:
    python integration_diagnose.py [project_dir] [--output DIR] [--json]
    python integration_diagnose.py [project_dir] --compare OLD_REPORT.json
"""
import argparse
import json
import os
import re
import subprocess
import sys

TOOL_VERSION = "1.0.0"
SCHEMA_VERSION = 2
SEV_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3}

SELF_FIX_HOURS = {
    "IN-NO-STACK": 0, "IN-STACK-OK": 0,
    "IN-NO-TIMEOUT": 1, "IN-NO-CIRCUIT-BREAKER": 3,
    "IN-NO-FALLBACK": 3, "IN-NO-IDEMPOTENCY": 4,
    "IN-NO-RETRY-LIMIT": 2, "IN-NO-STATUS-MONITOR": 2,
}


def fix_hours(fid):
    return SELF_FIX_HOURS.get(fid.split(":", 1)[0], 0)


def finding(fid, severity, title, detail="", advice=""):
    return {"id": fid, "severity": severity, "title": title,
            "detail": detail, "advice": advice, "self_fix_hours": fix_hours(fid)}


def safe_read(path, limit=200_000):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except Exception:
        return ""


def walk_files(root, depth=2, max_files=2000):
    skip = {".git", "node_modules", "__pycache__", ".venv", "venv",
            "site-packages", "dist-info", ".cache", "data", "logs"}
    count = 0
    root_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        if dirpath.rstrip(os.sep).count(os.sep) - root_depth >= depth:
            dirnames[:] = []
        for name in filenames:
            yield os.path.join(dirpath, name)
            count += 1
            if count >= max_files:
                return


CODE_EXTS = (".py", ".js", ".ts")

HTTP_CALL_RE = re.compile(
    r"(requests\.(get|post|put|delete|patch)|httpx\.(get|post|stream)|"
    r"urllib\.request\.urlopen|axios(\.\w+)?\(|fetch\()", re.IGNORECASE)
NO_TIMEOUT_HTTP_RE = re.compile(
    r"(requests\.(get|post|put|delete|patch)\((?![^)]*timeout)|"
    r"httpx\.(get|post)\((?![^)]*timeout)|"
    r"axios\.\w+\((?![^)]*timeout)|fetch\((?![^)]*signal))", re.IGNORECASE)
CIRCUIT_RE = re.compile(
    r"(circuit[_ -]?breaker|pybreaker|aiobreaker|opossum|"
    r"backoff.*circuit|failure[_ -]?threshold)", re.IGNORECASE)
FALLBACK_RE = re.compile(
    r"(fallback|degrade|降级|backup[_ -]?(provider|service|model)|"
    r"secondary[_ -]?(provider|endpoint)|except.*default)", re.IGNORECASE)
WRITE_VERB_RE = re.compile(
    r"(requests\.(post|put|patch|delete)|httpx\.(post|put|patch|delete)|"
    r"axios\.(post|put|patch|delete)|fetch\([^)]*method.*POST)", re.IGNORECASE)
IDEMPOTENCY_RE = re.compile(
    r"(idempoten|Idempotency-Key|request[_ -]?id|dedup|"
    r"unique[_ -]?key|幂等)", re.IGNORECASE)
RETRY_UNBOUNDED_RE = re.compile(
    r"(while\s+True|while\s+not\s+\w+|for\s+attempt|for\s+i\s+in\s+range\s*\(\s*\d{3,})",
    re.IGNORECASE)
RETRY_GUARD_RE = re.compile(
    r"(max[_ ]?(retries|attempts|try)|backoff|tenacity|retrying|max_tries)",
    re.IGNORECASE)
STATUS_MONITOR_RE = re.compile(
    r"(status(?:page)?\.\w+\.com|healthcheck|uptime|pingdom|"
    r"statuspage|provider[_ -]?status)", re.IGNORECASE)


def pip_packages():
    pkgs = set()
    try:
        out = subprocess.run([sys.executable, "-m", "pip", "list", "--format=freeze"],
                             capture_output=True, text=True, timeout=60)
        for line in out.stdout.splitlines():
            if "==" in line:
                pkgs.add(line.split("==", 1)[0].strip().lower())
    except Exception:
        pass
    return pkgs


def check_stack(project_dir, pip):
    findings, facts = [], {}
    http_files = []
    for fp in walk_files(project_dir, depth=2):
        if not fp.endswith(CODE_EXTS):
            continue
        text = safe_read(fp, 100_000)
        if not text:
            continue
        if HTTP_CALL_RE.search(text):
            http_files.append(fp)
    facts["http_calling_files"] = [os.path.relpath(p, project_dir) for p in http_files[:10]]
    if not http_files:
        findings.append(finding(
            "IN-NO-STACK", "info",
            "No outbound HTTP integrations detected in this directory",
            "No third-party HTTP call patterns found in scanned files.",
            "If your agents call external services elsewhere, run this tool "
            "there too — one report per deployment."))
    else:
        findings.append(finding(
            "IN-STACK-OK", "info",
            "Outbound HTTP integrations detected",
            "%d file(s) with third-party HTTP calls." % len(http_files),
            "Every integration is a dependency — re-run this check whenever "
            "you add one."))
    return findings, facts, http_files


def check_timeouts(project_dir, http_files):
    findings, facts = [], {}
    flagged = []
    for fp in http_files:
        text = safe_read(fp, 100_000)
        if not text:
            continue
        if NO_TIMEOUT_HTTP_RE.search(text):
            flagged.append(os.path.relpath(fp, project_dir))
    facts["no_timeout_files"] = flagged
    for rel in flagged:
        findings.append(finding(
            "IN-NO-TIMEOUT:%s" % rel.replace(os.sep, "-"),
            "high",
            "HTTP calls with no timeout: %s" % rel,
            "The file makes outbound HTTP calls with no timeout parameter "
            "detected. A hung third party holds your worker indefinitely.",
            "Set an explicit timeout on every outbound call. Never trust a "
            "library default — they are usually 'wait forever'."))
    if not flagged:
        findings.append(finding(
            "IN-NO-TIMEOUT", "info",
            "All HTTP-calling files set a timeout",
            "No outbound call without a timeout was found.",
            "Review the values when SLAs change."))
    return findings, facts


def check_circuit(project_dir, http_files):
    findings, facts = [], {}
    has_breaker = any(CIRCUIT_RE.search(safe_read(fp, 100_000))
                      for fp in http_files)
    facts["circuit_breaker_found"] = has_breaker
    if has_breaker:
        findings.append(finding(
            "IN-NO-CIRCUIT-BREAKER", "info",
            "Circuit-breaker pattern detected",
            "Breaker-related code found.",
            "Verify the breaker state is shared across instances — "
            "per-instance breakers multiply the failure threshold."))
    else:
        findings.append(finding(
            "IN-NO-CIRCUIT-BREAKER", "medium",
            "No circuit breaker on third-party calls",
            "No breaker pattern found while the project calls external "
            "services. When a provider slows down, every request queues "
            "behind it until your whole service falls over.",
            "Add a circuit breaker (open after N consecutive failures, "
            "half-open to probe). It converts a provider outage into a "
            "fast, cheap failure."))
    return findings, facts


def check_fallback(project_dir, http_files):
    findings, facts = [], {}
    has_fallback = any(FALLBACK_RE.search(safe_read(fp, 100_000))
                       for fp in http_files)
    facts["fallback_found"] = has_fallback
    if has_fallback:
        findings.append(finding(
            "IN-NO-FALLBACK", "info",
            "Fallback/degradation path detected",
            "Fallback-related code found.",
            "Test the fallback path on schedule — an untested fallback is a "
            "rumor, not a plan."))
    else:
        findings.append(finding(
            "IN-NO-FALLBACK", "medium",
            "No fallback when a third party fails",
            "No degradation or backup-path code found. If a provider goes "
            "down, the business function goes down with it.",
            "Define what happens when each dependency fails: a cached "
            "answer, a degraded mode, or an honest 'temporarily "
            "unavailable'. Users forgive degradation; they do not forgive "
            "silence."))
    return findings, facts


def check_idempotency(project_dir, http_files):
    findings, facts = [], {}
    flagged = []
    for fp in http_files:
        text = safe_read(fp, 100_000)
        if not text:
            continue
        if WRITE_VERB_RE.search(text) and not IDEMPOTENCY_RE.search(text):
            flagged.append(os.path.relpath(fp, project_dir))
    facts["non_idempotent_write_files"] = flagged
    for rel in flagged:
        findings.append(finding(
            "IN-NO-IDEMPOTENCY:%s" % rel.replace(os.sep, "-"),
            "medium",
            "Outbound writes with no idempotency key: %s" % rel,
            "The file makes POST/PUT/PATCH calls with no idempotency or "
            "dedup mechanism detected. A retry after a timeout can double-"
            "charge, double-ship or double-send.",
            "Attach an idempotency key (or client-generated request ID) to "
            "every non-idempotent outbound write, so retries are safe."))
    if not flagged:
        findings.append(finding(
            "IN-NO-IDEMPOTENCY", "info",
            "Outbound writes are idempotency-safe (or none exist)",
            "No non-idempotent write path without dedup was found.",
            "Keep the convention: every write gets a key, every retry "
            "reuses it."))
    return findings, facts


def check_retry_limit(project_dir, http_files):
    findings, facts = [], {}
    flagged = []
    for fp in http_files:
        text = safe_read(fp, 100_000)
        if not text:
            continue
        if RETRY_UNBOUNDED_RE.search(text) and not RETRY_GUARD_RE.search(text):
            flagged.append(os.path.relpath(fp, project_dir))
    facts["unbounded_retry_files"] = flagged
    for rel in flagged:
        findings.append(finding(
            "IN-NO-RETRY-LIMIT:%s" % rel.replace(os.sep, "-"),
            "high",
            "Unbounded retry loop against external services: %s" % rel,
            "The file contains a retry loop with no max-retry count or "
            "backoff guard. When a provider fails, this hammers it and "
            "burns your quota.",
            "Cap retries (3-5 attempts) with exponential backoff and "
            "jitter, and stop calling entirely once the breaker opens."))
    if not flagged:
        findings.append(finding(
            "IN-NO-RETRY-LIMIT", "info",
            "All retry loops are bounded",
            "No unbounded retry loop against external services was found.",
            "Keep caps and backoff on every new integration."))
    return findings, facts


def check_status_monitor(project_dir, http_files):
    findings, facts = [], {}
    has_monitor = any(STATUS_MONITOR_RE.search(safe_read(fp, 100_000))
                      for fp in http_files)
    facts["status_monitor_found"] = has_monitor
    if has_monitor:
        findings.append(finding(
            "IN-NO-STATUS-MONITOR", "info",
            "Provider status monitoring detected",
            "Status-page or health-check references found.",
            "Subscribe to provider status feeds so you hear about their "
            "incidents before your users tell you."))
    else:
        findings.append(finding(
            "IN-NO-STATUS-MONITOR", "low",
            "No third-party status monitoring",
            "No status-page or uptime references found. Provider incidents "
            "are discovered by your users, not by you.",
            "Subscribe to the status pages/RSS of your critical providers "
            "and alert on incidents. Knowing 'it's them, not us' halves "
            "the response time."))
    return findings, facts


def compare_reports(current, old_path):
    with open(old_path, encoding="utf-8") as f:
        old = json.load(f)

    def idmap(rep):
        return {f["id"]: f for f in rep.get("findings", []) if f.get("id")}

    cur, oldm = idmap(current), idmap(old)
    new_ids = sorted(set(cur) - set(oldm))
    resolved_ids = sorted(set(oldm) - set(cur))
    persist_ids = sorted(set(cur) & set(oldm))
    sev_changed = [{"id": i, "from": oldm[i]["severity"], "to": cur[i]["severity"]}
                   for i in persist_ids if oldm[i]["severity"] != cur[i]["severity"]]
    return {
        "compared_against": os.path.abspath(old_path),
        "old_generated_at": old.get("generated_at"),
        "new": [cur[i] for i in new_ids],
        "resolved": [{"id": i, "severity": oldm[i]["severity"], "title": oldm[i]["title"]}
                     for i in resolved_ids],
        "persisting": [cur[i] for i in persist_ids],
        "severity_changed": sev_changed,
    }


def render_markdown(report):
    lines = [
        "# Integration Reliability Diagnostic Report",
        "",
        "Generated: %s  |  Project: %s  |  Tool: v%s (schema v%s)" % (
            report["generated_at"], report["facts"].get("project_dir", ""),
            report.get("tool_version", "?"), report.get("schema_version", "?")),
        "",
        "**Summary:** %d high · %d medium · %d low · %d info" % (
            report["summary"]["high"], report["summary"]["medium"],
            report["summary"]["low"], report["summary"]["info"]),
        "",
        "> %s" % report["note"],
        "",
    ]
    for f in report["findings"]:
        hours = f.get("self_fix_hours")
        hours_txt = " · self-fix ~%s h" % hours if hours else ""
        lines.append("### [%s] %s" % (f["severity"].upper(), f["title"]))
        lines.append("- Finding ID: `%s`%s" % (f.get("id", "?"), hours_txt))
        if f["detail"]:
            lines.append("- %s" % f["detail"])
        if f["advice"]:
            lines.append("- **Advice:** %s" % f["advice"])
        lines.append("")
    cmp_ = report.get("compare")
    if cmp_:
        lines += ["## Comparison with previous report", "",
                  "- Baseline: `%s` (generated %s)" % (
                      cmp_["compared_against"], cmp_.get("old_generated_at") or "unknown"), ""]
        for label, key in (("Resolved", "resolved"), ("New", "new")):
            if cmp_[key]:
                lines.append("**%s:**" % label)
                for r in cmp_[key]:
                    lines.append("- %s `%s` %s" % (label.upper(), r["id"], r["title"]))
                lines.append("")
        if cmp_["severity_changed"]:
            lines.append("**Severity changed:**")
            for s in cmp_["severity_changed"]:
                lines.append("- CHANGED `%s`: %s -> %s" % (s["id"], s["from"], s["to"]))
            lines.append("")
        if cmp_["persisting"]:
            lines.append("**Persisting** (not yet fixed, follow the advice):")
            for p in cmp_["persisting"]:
                lines.append("- `%s` %s" % (p["id"], p["title"]))
            lines.append("")
    return "\n".join(lines)


def build_report(project_dir):
    all_findings = []
    facts = {"generated_at": __import__("datetime").datetime.now().isoformat(),
             "project_dir": os.path.abspath(project_dir)}
    stack_findings, stack_facts, http_files = check_stack(project_dir, None)
    all_findings.extend(stack_findings)
    facts.update(stack_facts)
    for fn in (check_timeouts, check_circuit, check_fallback,
               check_idempotency, check_retry_limit, check_status_monitor):
        if fn is check_timeouts:
            f, fa = fn(project_dir, http_files)
        else:
            f, fa = fn(project_dir, http_files)
        all_findings.extend(f)
        facts.update(fa)
    all_findings.sort(key=lambda x: (SEV_RANK.get(x["severity"], 9), x.get("id", "")))
    summary = {s: sum(1 for f in all_findings if f["severity"] == s)
               for s in ("high", "medium", "low", "info")}
    return {
        "report_type": "integration_reliability_diagnostic",
        "tool_version": TOOL_VERSION,
        "schema_version": SCHEMA_VERSION,
        "generated_at": facts["generated_at"],
        "summary": summary,
        "findings": all_findings,
        "facts": facts,
        "note": ("This report contains NO secret values and NO file contents — "
                 "only filenames, counts, pattern names and recommendations. "
                 "It is safe to share back for a remediation proposal."),
    }


def main():
    ap = argparse.ArgumentParser(description="Integration reliability diagnostic (read-only)")
    ap.add_argument("project_dir", nargs="?", default=os.getcwd())
    ap.add_argument("--output", default=None,
                    help="Directory for reports (default: <project_dir>/integration_diag_reports)")
    ap.add_argument("--compare", metavar="OLD_REPORT.json",
                    help="Compare with a previous JSON report (new/resolved/persisting)")
    ap.add_argument("--json", action="store_true", help="Also print JSON to stdout")
    args = ap.parse_args()

    report = build_report(args.project_dir)
    if args.compare:
        if not os.path.exists(args.compare):
            print("Compare failed: old report not found: %s" % args.compare)
            sys.exit(2)
        try:
            report["compare"] = compare_reports(report, args.compare)
        except Exception:
            print("Compare failed: old report unreadable (%s)" % type(e).__name__)
            sys.exit(2)

    outdir = args.output or os.path.join(args.project_dir, "integration_diag_reports")
    os.makedirs(outdir, exist_ok=True)
    md_path = os.path.join(outdir, "integration_reliability_report.md")
    js_path = os.path.join(outdir, "integration_reliability_report.json")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_markdown(report))
    with open(js_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    s = report["summary"]
    print("Integration reliability diagnostic complete.")
    print("  high: %d | medium: %d | low: %d | info: %d" % (
        s["high"], s["medium"], s["low"], s["info"]))
    cmp_ = report.get("compare")
    if cmp_:
        print("  compare: %d new | %d resolved | %d persisting" % (
            len(cmp_["new"]), len(cmp_["resolved"]), len(cmp_["persisting"])))
    print("Report: %s" % md_path)
    print("        %s" % js_path)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
