# 从第一性原理复现 poteto 的 "factory"（她叫它 Michelin kitchen）

她反对用 "software factory" 这个词，理由是它太空泛，而且中心化的工厂像计划经济。她给的替代方案不是某个产品，而是一组可以拥有的具体技术，加上一个外层循环。这里先把它拆成最小的公理，再推出每个组件，最后对应到本仓库里可运行的代码。

## 公理

| # | 公理 | 来源 |
|---|---|---|
| A1 | 人是瓶颈："I am the bottleneck"。要扩展，必须把人的知识搬进环境里 | 9 月演讲 |
| A2 | Agent 会复制已有模式，也爱走捷径："agents love taking shortcuts"、"agents love to copy what exists" | 9 月演讲，10-16 |
| A3 | 信任是并行的前提："you can really trust your agents more, parallelize your work" | 9 月演讲 |
| A4 | 确定性检查比 prose 更可靠也更省 token | 12-03，12-07 |
| A5 | 规模上去后不可能每盘菜都尝："you cannot be tasting every single dish" | Pocock 直播 |
| A6 | 内循环产出 slop，自动化之后只会产出更多 slop | AIE 演讲 |

## 推导

1. 由 A1 和 A5 可知，人不能审每个 PR，所以每个 PR 必须**自证**：
   - gate 由 harness 自己运行，不问 agent "测试过了吗"
   - 每个 PR 配一个全新的 verifier，它没写这段代码、不能改代码，要靠实际运行来证明，最后给出 PASS / PASS+NOTES / FAIL
   - 人只**抽样**，先看证据（截图、视频、日志），再看代码
2. 由 A2 可知，坏模式会传染，所以：
   - 禁 quick fix，修根因（`/root-cause`）
   - 禁注释，用 ratchet 只降不升（`/no-comments`）
   - 删死代码和旧 API（`/garden`）
   - 每个 worker 用全新上下文和独立 worktree，避免互相污染。这对应她的 "separate before serializing"
3. 由 A2 和 A4 可知，**每一次纠正都要落成检查**。纠正先进台账，再按 架构 > 类型 > lint > 测试 的顺序编码，并且要证明这个检查能抓到历史上真实发生过的那个错误（`/make-it-impossible`）。
4. 由 A4 可知，prose 只留"不可约的判断"，而且要用盲测消融来证明它有用（`/prose-to-code` 和 `ablation.py`）。
5. 由 A6 可知，**先内循环，后外循环**。kitchen 开工前先跑 `ladder.py`，确认有测试、lint、CI，并且 agent 能驱动真实的 app（`/verify-app`）。
6. 由 A3 可知，并行度跟着信任走。信任可以量化成首轮通过率、verifier FAIL 的原因、revert 率、还没编码的纠正数，`kitchen.py stats` 会输出这些。如果一个 ticket 卡住（STUCK），说明环境缺了东西，要修的是环境，而不是 agent 的 prompt。
7. 角色分工按 High Output Management 的思路来：
   - chief of staff：收意图和路由
   - lead：不写代码，只拆任务
   - worker：一个 ticket 一个 owner
   - verifier
   - gardener
   
   bot 要少而精，按信任阶梯逐步放权：只读 → 需要批准才能动手 → 独立负责一个结果（`/agent-team`）。
8. 闭环靠两个机制：
   - 发版后用 fuzz swarm 像用户一样去用，发现的 bug 回到 ticket 队列（她的 sandcastle）
   - gardener 定期运行（她的 samwise）

## 对应到本仓库

```
意图/bug/告警 ──> kitchen/tickets/<id>.md   (Done when + Evidence)
                        │
        kitchen.py run -j N（每个 ticket 并行，每个一个 owner）
                        │
   ┌────────────────────▼─────────────────────┐
   │ 新 worktree + 分支 kitchen/<id>           │
   │ worker（agents/worker.md 简报）            │ ← 失败原因作为反馈
   │   修根因 · 无注释 · 跑起来证明 · EVIDENCE │   交给全新 worker 重试
   │ gates（harness 运行：lint/type/test/e2e）  │── FAIL ──┘
   │ verifier（全新，只读，实际运行）           │── FAIL ──┘
   │   VERDICT: PASS | PASS+NOTES | FAIL        │
   └────────────────────┬─────────────────────┘
                        │ READY（可选 push）       超过 max_attempts → STUCK → 修环境
              kitchen.py sample N   人只尝几盘
                        │
   纠正 → kitchen.py correct → /make-it-impossible → kitchen.py encoded
   每天 /garden；定期 /ladder-audit；prose 增长时跑 /prose-to-code + ablation.py
```

| 她的概念 | 这里的实现 |
|---|---|
| 七层 determinism ladder | `harness/ladder.py` 和 `/ladder-audit` |
| corrections → deterministic checks | `kitchen.py correct/encoded`、`/make-it-impossible` |
| ban 99% comments | `harness/comment_ratchet.py`、`/no-comments`、`agents/comment-weeder.md` |
| AGENTS.md 消融 | `harness/prose_inventory.py`、`harness/ablation.py`、`/prose-to-code` |
| 每个 PR 一个 verifier（autopilot） | `kitchen.py` verifier 阶段、`agents/verifier.md` |
| feature map + CDP 驱动 | `/verify-app` 生成项目内的 verify skill |
| TLA+/Lean/statechart | `/formal-model` |
| gardener / samwise | `/garden`（配合 `/loop 1d /garden` 或定时任务） |
| chief of staff / Matcha / eng bots | `/agent-team`；在会话内运行时，`/kitchen` 的 lead 就是主会话 |
| outer loop（Grok Bot）/ inner loop（Projects） | 外循环 = tickets 队列 + 定时任务，内循环 = worker + gates + verifier |

## 和她原版的差异（如实说明）

- 她的外循环跑在 Grok Bot 上（Slack/Datadog/Sentry 连接器，事件触发），内循环跑在 Cursor/Grok Build 的 cloud agents 和 multiplayer Projects 上。这里用 `claude -p` 和本地 worktree 替代。`kitchen.json` 里的 `worker_cmd` 和 `verifier_cmd` 可以换成任何 harness。
- 她团队的 Dune 框架和定制 lint（例如禁用 `useEffect`、Electron 主进程/渲染进程的导入边界）是针对她们代码库的，这里只给方法，不提供这些规则。
- 11,000 PR/月、0.5% revert 是她公开说的数字。这个仓库不声称能达到这个数字；`kitchen.py stats` 让你测量自己的数据。
