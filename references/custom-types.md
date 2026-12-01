# 新增事项类型：字段约定与检查清单

`references/catalog.json` 里的 `types` 是一个开放字典，加一个键就等于多支持一种事项，`scripts/expiry_planner.py` 不需要改一行代码。这份文件说明字段含义和新增时要检查什么。

## 一、字段约定

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `label` | string | 是 | 中文名称，会出现在报告的类型列 |
| `process_days` | int | 是 | 默认办理周期（自然日），脚本用它推最晚启动日 |
| `renew_window_days` | int | 否 | 允许提前办理的天数，用于文档说明；脚本当前不消费，保留给后续版本 |
| `channel` | string | 是 | 办理渠道描述，写"去哪里办"而不是具体网址 |
| `materials` | string[] | 是 | 材料清单，一项一条，尽量写成可执行的动作描述 |
| `notes` | string[] | 否 | 常见风险提醒，2 至 4 条足够，多了没人看 |

写法上的几个要求：

- `process_days` 不要用工作日，脚本按自然日计算，用工作日会低估。
- `materials` 不要写成大段文字，一条一个材料项，方便生成复选框。
- `channel` 不写具体网址和 APP 全称，除非是全国统一平台（如交管 12123）。地方平台名称差异太大，写死就过期了。
- `notes` 只写"用户容易踩的坑"，不写政策科普。

## 二、新增一个类型的步骤

**第一步：确定键名。** 用小写下划线，语义完整，例如 `insurance_renewal`、`professional_cert`、`car_insurance`。

**第二步：估办理周期。** 拿不准就问用户"这项一般多久能办完"，或者填保守值（宁可把启动日提前）。纯线上即时完成的填 0 或 1。

**第三步：写进 catalog.json。** 放在 `types` 下，与现有条目同级，保持 JSON 合法（末尾不能多逗号）。

**第四步：验证。** 在清单里加一条该类型的记录，跑一遍：

```bash
python3 scripts/expiry_planner.py -i examples/docs.sample.json -f json
```

检查三点：`type_label` 显示的是新 label 而不是"未分类事项"；`process_days` 是你填的值；`materials` 完整出现在输出里。

**第五步：补示例。** 在 `examples/docs.sample.json` 里加一条该类型的示例，让别人接手时能直接看到用法。

## 三、示例：三个常见扩展

```json
"professional_cert": {
  "label": "职业资格证（继续教育）",
  "process_days": 14,
  "renew_window_days": 60,
  "channel": "发证机关官网或行业管理平台报名继续教育，部分需线下核验",
  "materials": ["证书编号", "身份证", "继续教育学时证明", "年检或注册申请表"],
  "notes": ["学时不够无法提交，先查已完成学时", "逾期未年检可能被暂停执业"]
},
"insurance_renewal": {
  "label": "商业保险续费",
  "process_days": 5,
  "renew_window_days": 30,
  "channel": "保险公司官方 APP、官方客服或经纪人",
  "materials": ["保单号", "投保人与被保人身份证", "扣款银行卡", "健康告知更新（如需加保）"],
  "notes": ["断缴后重新投保等待期会重算", "续费前先确认保额与责任是否需要调整"]
},
"vehicle_insurance": {
  "label": "车险到期",
  "process_days": 3,
  "renew_window_days": 30,
  "channel": "保险公司官方渠道或代理人，线上出单当天可生效",
  "materials": ["行驶证", "车主身份证", "上年度保单", "车辆现状照片（部分公司要求）"],
  "notes": ["交强险脱保上路会被处罚，且年检无法通过", "续保前对比报价，注意免赔额与保额变化"]
}
```

## 四、检查清单

新增类型提交前逐条确认：

- [ ] JSON 能正常解析（`python3 -m json.tool references/catalog.json`）
- [ ] `process_days` 是自然日且不为负
- [ ] `materials` 至少 2 条，每条都是一个具体材料而不是一句概括
- [ ] `channel` 没有写死地方平台的品牌名
- [ ] `notes` 在 4 条以内，每条不超过 40 字
- [ ] 在示例清单里跑过一次，`type_label` 正确
- [ ] 没有把不确定的政策数字（费用、时长上限）写死

## 五、不要做的事

- 不要为同一个事项建多个键（例如 `id_card` 和 `idcard_new`），用 `process_days` 覆盖差异即可。
- 不要把一次性事项写进 catalog（例如"某次体检"），这类用 `type: other` 加 `note` 就够了。
- 不要在 catalog 里放用户的个人信息，那是清单文件的职责。
- 不要为了凑数量而加类型，条目越多越容易写错政策细节。
