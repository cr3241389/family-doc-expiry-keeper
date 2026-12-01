#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""家庭证件与事务到期管家 —— 离线规划脚本

读取一份证件/事务清单（JSON 或 CSV），按剩余天数分档，输出：
1. 紧急度排序总览
2. 每项的最晚启动日与时间窗状态
3. 续办材料清单模板（可勾选）
4. 办理渠道与风险提醒

完全离线运行，只用 Python 标准库，不联网、不写入任何外部数据。
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG = SCRIPT_DIR.parent / "references" / "catalog.json"

# 分档规则：左闭右闭的剩余天数区间
BUCKETS = [
    ("P0", "已过期或今日到期", float("-inf"), 0),
    ("P1", "极紧急", 1, 7),
    ("P2", "抓紧办", 8, 30),
    ("P3", "可规划", 31, 90),
    ("P4", "长期观察", 91, float("inf")),
]

WINDOW_LABEL = {
    "window_passed": "启动窗口已过，需加急",
    "start_now": "本周内必须启动",
    "planned": "可排计划启动",
    "expired": "已过期，按加急或补办处理",
}

DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d")


def parse_date(text: str) -> date | None:
    """宽松解析日期，支持 2027-05-01 / 2027/5/1 / 2027年5月1日 / 20270501。"""
    if text is None:
        return None
    raw = str(text).strip()
    if not raw:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            pass
    normalized = (
        raw.replace("年", "-").replace("月", "-").replace("日", "")
        .replace("／", "-").replace("/", "-").replace(".", "-").strip("-")
    )
    parts = [p.strip() for p in normalized.split("-") if p.strip()]
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        try:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        except ValueError:
            return None
    return None


def load_catalog(path: Path, warnings: list[str]) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        types = data.get("types", {})
        if not isinstance(types, dict) or not types:
            raise ValueError("catalog 中 types 为空")
        return types
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        warnings.append(f"[catalog] 无法读取 {path}，改用最小内置规则：{exc}")
        return {
            "other": {
                "label": "未分类事项",
                "process_days": 7,
                "renew_window_days": 30,
                "channel": "按事项性质联系对应主管部门确认",
                "materials": ["本人身份证或主体资格证明", "相关原始凭证"],
                "notes": ["办理周期请按实际情况用 process_days 覆盖"],
            }
        }


def bucket_of(days_left: int) -> tuple[str, str]:
    for code, label, low, high in BUCKETS:
        if low <= days_left <= high:
            return code, label
    return "P4", "长期观察"


def read_items(path: Path, warnings: list[str]) -> tuple[list[dict], date | None]:
    """读取清单，返回 (条目列表, 文件内声明的 today)。"""
    suffix = path.suffix.lower()
    raw_items: list[dict] = []
    today_hint: date | None = None

    if suffix == ".json":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"读取 JSON 失败：{exc}")
        if isinstance(payload, dict):
            raw_items = payload.get("items") or payload.get("docs") or []
            today_hint = parse_date(payload.get("today", ""))
        elif isinstance(payload, list):
            raw_items = payload
        else:
            raise SystemExit("JSON 结构需为数组，或含 items 数组的对象")
    elif suffix in (".csv", ".tsv", ".txt"):
        delimiter = "\t" if suffix in (".tsv", ".txt") else ","
        try:
            with path.open(encoding="utf-8-sig", newline="") as fh:
                raw_items = list(csv.DictReader(fh, delimiter=delimiter))
        except OSError as exc:
            raise SystemExit(f"读取 CSV 失败：{exc}")
    else:
        raise SystemExit(f"暂不支持的文件类型：{suffix}，请提供 .json 或 .csv")

    items: list[dict] = []
    for idx, row in enumerate(raw_items, start=1):
        if not isinstance(row, dict):
            warnings.append(f"[第 {idx} 条] 不是对象，已跳过")
            continue
        row = {(k or "").strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
        status = str(row.get("status", "") or "").strip().lower()
        if status in ("done", "skip", "已办理", "不跟踪"):
            continue
        expire = parse_date(str(row.get("expire_date", "") or ""))
        if expire is None:
            warnings.append(f"[第 {idx} 条] expire_date 无法解析为日期，已跳过：{row.get('expire_date')!r}")
            continue
        items.append({
            "name": str(row.get("name", "") or "").strip(),
            "type": str(row.get("type", "") or row.get("key", "") or "other").strip().lower(),
            "expire_date": expire,
            "note": str(row.get("note", "") or "").strip(),
            "process_days": row.get("process_days"),
            "materials_extra": str(row.get("materials_extra", "") or "").strip(),
            "channel": str(row.get("channel", "") or "").strip(),
        })
    return items, today_hint


def to_int(value, default: int) -> int:
    try:
        if value is None or str(value).strip() == "":
            return default
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def build_plan(items: list[dict], catalog: dict, today: date) -> list[dict]:
    plan: list[dict] = []
    for item in items:
        spec = catalog.get(item["type"]) or catalog.get("other", {})
        days_left = (item["expire_date"] - today).days
        process_days = max(0, to_int(item["process_days"], to_int(spec.get("process_days"), 7)))
        start_by = item["expire_date"] - timedelta(days=process_days)
        days_to_start = (start_by - today).days

        if days_left < 0:
            window = "expired"
        elif days_to_start < 0:
            window = "window_passed"
        elif days_to_start <= 7:
            window = "start_now"
        else:
            window = "planned"

        code, label = bucket_of(days_left)
        materials = list(spec.get("materials", []))
        if item["materials_extra"]:
            materials.extend(m.strip() for m in item["materials_extra"].replace("；", ";").split(";") if m.strip())

        plan.append({
            "name": item["name"] or spec.get("label", "未命名事项"),
            "type": item["type"],
            "type_label": spec.get("label", "未分类事项"),
            "expire_date": item["expire_date"].isoformat(),
            "days_left": days_left,
            "priority": code,
            "priority_label": label,
            "process_days": process_days,
            "start_by": start_by.isoformat(),
            "days_to_start": days_to_start,
            "window": window,
            "window_label": WINDOW_LABEL[window],
            "channel": item["channel"] or spec.get("channel", ""),
            "materials": materials,
            "notes": list(spec.get("notes", [])),
            "user_note": item["note"],
        })

    order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}
    plan.sort(key=lambda r: (order.get(r["priority"], 9), r["days_left"], r["name"]))
    return plan


def render_markdown(plan: list[dict], today: date, source: str) -> str:
    lines: list[str] = []
    lines.append("# 家庭证件与事务到期规划")
    lines.append("")
    lines.append(f"- 生成日期：{today.isoformat()}")
    lines.append(f"- 数据来源：{source}")
    lines.append(f"- 跟踪事项：{len(plan)} 条")
    lines.append("")

    lines.append("## 一、紧急度总览")
    lines.append("")
    if not plan:
        lines.append("清单为空，没有可规划的条目。请先按 examples 目录的模板登记事项。")
        lines.append("")
        return "\n".join(lines)

    lines.append("| 序号 | 优先级 | 事项 | 类型 | 到期日 | 剩余天数 | 最晚启动日 | 时间窗状态 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for i, row in enumerate(plan, start=1):
        lines.append(
            f"| {i} | {row['priority']} {row['priority_label']} | {row['name']} | {row['type_label']} | "
            f"{row['expire_date']} | {row['days_left']} | {row['start_by']} | {row['window_label']} |"
        )
    lines.append("")

    lines.append("## 二、逐项办理建议")
    lines.append("")
    for i, row in enumerate(plan, start=1):
        lines.append(f"### {i}. {row['name']}（{row['priority']} {row['priority_label']}，剩余 {row['days_left']} 天）")
        lines.append("")
        lines.append(f"- 类型：{row['type_label']}")
        lines.append(f"- 到期日：{row['expire_date']}")
        lines.append(f"- 预估办理周期：{row['process_days']} 天")
        lines.append(f"- 最晚启动日：{row['start_by']}（距今 {row['days_to_start']} 天）")
        lines.append(f"- 时间窗判断：{row['window_label']}")
        lines.append(f"- 办理渠道：{row['channel'] or '待补充'}")
        lines.append("")
        lines.append("材料清单（办理前逐项打勾）：")
        if row["materials"]:
            for m in row["materials"]:
                lines.append(f"- [ ] {m}")
        else:
            lines.append("- [ ] 材料清单待补充，请在清单文件里填写 materials_extra")
        lines.append("")
        if row["user_note"]:
            lines.append(f"备注（来自你的清单）：{row['user_note']}")
            lines.append("")
        if row["notes"]:
            lines.append("容易踩的坑：")
            for n in row["notes"]:
                lines.append(f"- {n}")
            lines.append("")

    lines.append("## 三、分档统计")
    lines.append("")
    counts: dict[str, int] = {}
    for row in plan:
        counts[row["priority"]] = counts.get(row["priority"], 0) + 1
    for code, label, _, _ in BUCKETS:
        lines.append(f"- {code} {label}：{counts.get(code, 0)} 条")
    lines.append("")

    lines.append("## 四、说明")
    lines.append("")
    lines.append("- 分档口径：P0 已过期/今日到期，P1 剩余 1-7 天，P2 剩余 8-30 天，P3 剩余 31-90 天，P4 剩余 90 天以上。")
    lines.append("- 最晚启动日 = 到期日 - 预估办理周期，用于判断现在该不该动手。")
    lines.append("- 材料与政策以主管部门当年公告为准，本报告只做排序与提醒，不替代官方口径。")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="家庭证件与事务到期管家：按剩余天数分档，输出优先级、材料清单与办理时间窗。",
        epilog="示例：python3 scripts/expiry_planner.py --input examples/docs.sample.json",
    )
    parser.add_argument("--input", "-i", required=True, help="证件清单文件，支持 .json / .csv")
    parser.add_argument("--today", "-t", default="", help="基准日期 YYYY-MM-DD，默认取系统当天")
    parser.add_argument("--format", "-f", default="markdown", choices=("markdown", "json"), help="输出格式")
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG), help="事项知识库 JSON 路径")
    parser.add_argument("--output", "-o", default="", help="结果写入文件，默认打印到终端")
    parser.add_argument("--strict", action="store_true", help="存在无法解析的条目时以非零码退出")
    args = parser.parse_args(argv)

    warnings: list[str] = []
    path = Path(args.input).expanduser()
    if not path.is_file():
        print(f"找不到输入文件：{path}", file=sys.stderr)
        return 2

    today = parse_date(args.today) if args.today else date.today()
    if today is None:
        print(f"--today 参数无法解析：{args.today}", file=sys.stderr)
        return 2

    catalog = load_catalog(Path(args.catalog).expanduser(), warnings)
    items, today_hint = read_items(path, warnings)
    if today_hint and not args.today:
        today = today_hint

    plan = build_plan(items, catalog, today)

    if args.format == "json":
        text = json.dumps(
            {"today": today.isoformat(), "source": str(path), "count": len(plan), "items": plan},
            ensure_ascii=False, indent=2,
        )
    else:
        text = render_markdown(plan, today, str(path))

    if args.output:
        out = Path(args.output).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"已写入 {out}（{len(plan)} 条事项）")
    else:
        print(text)

    for w in warnings:
        print(f"[警告] {w}", file=sys.stderr)
    if warnings and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
