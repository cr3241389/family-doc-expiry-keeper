# 输出模板与字段说明

`scripts/expiry_planner.py` 有两种输出：Markdown 报告（默认）和 JSON 结构（`-f json`）。这份文件说明两者的结构，方便你改模板或接自己的流程。

## 一、Markdown 报告结构

固定四段，顺序不要变：

```
# 家庭证件与事务到期规划

- 生成日期：YYYY-MM-DD
- 数据来源：<输入文件路径>
- 跟踪事项：N 条

## 一、紧急度总览
| 序号 | 优先级 | 事项 | 类型 | 到期日 | 剩余天数 | 最晚启动日 | 时间窗状态 |

## 二、逐项办理建议
### 1. <事项名>（<P?> <档位名>，剩余 N 天）
- 类型 / 到期日 / 预估办理周期 / 最晚启动日 / 时间窗判断 / 办理渠道
材料清单（办理前逐项打勾）：
- [ ] ...
备注（来自你的清单）：...
容易踩的坑：...

## 三、分档统计
## 四、说明
```

设计取舍说明：

- **总览表放最前面**，因为多数人只看这一张。列宽控制在 8 列以内，避免在手机上看不清。
- **材料清单用 `- [ ]` 复选框**，可以直接复制到笔记软件里当待办勾选。
- **"容易踩的坑"独立成段**，不混在材料清单里，因为前者是事前提醒，后者是当天要带的东西。
- **分档统计单独给**，用于判断"我这个月到底要跑几趟"。

## 二、JSON 结构

```json
{
  "today": "2026-11-26",
  "source": "examples/docs.sample.json",
  "count": 8,
  "items": [
    {
      "name": "我的驾驶证",
      "type": "driver_license",
      "type_label": "机动车驾驶证",
      "expire_date": "2026-11-30",
      "days_left": 4,
      "priority": "P1",
      "priority_label": "极紧急",
      "process_days": 3,
      "start_by": "2026-11-27",
      "days_to_start": 1,
      "window": "start_now",
      "window_label": "本周内必须启动",
      "channel": "交管 12123 APP 线上换证……",
      "materials": ["本人身份证", "原驾驶证", "……"],
      "notes": ["有效期满前 90 天内可申请换证", "……"],
      "user_note": "还有一条违章没处理，换证前要先处理掉"
    }
  ]
}
```

字段含义：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `today` | string | 本次计算用的基准日期 |
| `count` | int | 参与规划的事项数（已排除 done/skip） |
| `items[].days_left` | int | 剩余天数，已过期为负数 |
| `items[].priority` | string | `P0` 至 `P4` |
| `items[].process_days` | int | 实际采用的办理周期（用户覆盖值优先） |
| `items[].start_by` | string | 最晚启动日 |
| `items[].days_to_start` | int | 距最晚启动日还有几天，负数表示已过 |
| `items[].window` | string | `expired` / `window_passed` / `start_now` / `planned` |
| `items[].materials` | array | 材料清单，已合并 `materials_extra` |
| `items[].notes` | array | 该类型的常见风险提醒 |
| `items[].user_note` | string | 用户自己填的备注，可能为空 |

`items` 已按优先级、剩余天数、名称排序，拿到后不需要再排。

## 三、二次开发提示

- **换成表格产出**：`-f json` 的输出可以直接灌进 pandas 或 openpyxl，列已经是扁平的。
- **改成 HTML 卡片**：读 Markdown 的四段结构，或直接用 JSON 自己渲染，比解析 Markdown 更稳。
- **接入日历**：用 `start_by` 生成提醒事件，比用 `expire_date` 更有意义——真正该提醒的是启动日，不是到期日。
- **批量扫描目录**：`--strict` 配合 `for` 循环，任何一份清单有坏数据都能及时暴露。
- **模板改动风险**：改 Markdown 模板时，注意保持"总览表在前、明细在后"的顺序，否则用户第一眼看不到最急的事。

## 四、失败与告警行为

| 情况 | 行为 | 退出码 |
| --- | --- | --- |
| 输入文件不存在 | stderr 报错，不输出报告 | 2 |
| `--today` 无法解析 | stderr 报错，不输出报告 | 2 |
| 某条 `expire_date` 无法解析 | 跳过该条，stderr 打警告，其余正常输出 | 0（加 `--strict` 为 1） |
| `catalog.json` 缺失或损坏 | 退回最小内置规则，stderr 打警告，继续输出 | 0 |
| 清单为空 | 输出提示语，提示按模板登记 | 0 |

告警只写 stderr，不污染报告正文，方便把 stdout 直接重定向成文件。
