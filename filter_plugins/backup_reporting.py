"""Pure report and retention rules, shared by Ansible and offline tests."""

import math
import re
from pathlib import PurePosixPath


def backup_report(hostvars, hosts, start_epoch, end_epoch):
    report = {"success": [], "failed": [], "unreachable": [], "sites": []}
    for host in sorted(set(hosts)):
        record = hostvars.get(host, {})
        if record.get("backup_attempted") is not True:
            continue
        status = record.get("backup_status")
        if status not in ("success", "failed", "unreachable"):
            status = "failed"
        report[status].append(host)
        report["sites"].append(str(record.get("site_name") or "Lab"))
    report["sites"] = sorted(set(report["sites"]))
    report["total"] = sum(len(report[key]) for key in ("success", "failed", "unreachable"))
    report["duration_seconds"] = max(0, int(end_epoch) - int(start_epoch))
    report["color"] = "danger" if report["failed"] or report["unreachable"] else "good"
    report["issues"] = "\n".join(
        host + " (" + status + ")" for status in ("failed", "unreachable") for host in report[status]
    ) or "None"
    return report


def backup_retention_candidates(files, folder, hostname, keep=3):
    if type(keep) is not int or keep < 1:
        raise ValueError("Retention must keep at least one backup")
    if not isinstance(hostname, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", hostname):
        raise ValueError("Invalid inventory hostname")
    root = PurePosixPath(folder)
    if not root.is_absolute() or root == PurePosixPath("/") or ".." in root.parts:
        raise ValueError("Invalid retention directory")
    eligible = []
    for entry in files:
        path = PurePosixPath(entry.get("path", ""))
        artifact_pattern = re.escape(hostname) + r'-(?:running-config|backup)-\d{8}(?:T\d{12}Z)?(?:\.unf)?'
        if (path.parent != root or ".." in path.parts or not entry.get("isreg")
                or entry.get("size", 0) <= 0
                or not re.fullmatch(artifact_pattern, path.name)):
            continue
        mtime = float(entry["mtime"])
        if not math.isfinite(mtime):
            raise ValueError("Invalid artifact timestamp")
        eligible.append((mtime, str(path)))
    eligible.sort(reverse=True)
    return [path for _, path in eligible[keep:]]


class FilterModule:
    def filters(self):
        return {"backup_report": backup_report, "backup_retention_candidates": backup_retention_candidates}
