# poteto 方法论蒸馏 · 2026-11 → 2026-12

原文全集见 [`corpus/posts-2026-11-09_2026-12-09.md`](../corpus/posts-2026-11-09_2026-12-09.md)。视频与长文见 [`corpus/videos-and-talks.md`](../corpus/videos-and-talks.md)（二手转录，已标注来源）。每条原则后面写了它落在本仓库的哪个 skill 或 harness 上。

## 0. 一句话

**吞吐量 = 并行度 × 信任。信任来自环境，不是来自人去读 diff。** 环境就是你自己的代码：类型、lint、测试、形式化模型、CI。能确定的判断都交给代码，只把极少一部分留给 prompt 和 skill，而且这部分也要用 eval 证明有用。

## 1. 把判断推向确定性（determinism ladder）

> "most of these techniques push agent judgment into determinism, leading to more predictable results, and much more token efficiency as your codebase governs itself." — [2026-12-07](https://x.com/poteto/status/2130046873268334977)

七层，越往上越省 token、越可靠（她称之为 inverse pyramid：上层投入最多，prose 最少）：

1. 代码形状：类型系统、非法状态不可表示、深模块、AST codemod、删死代码和旧 API
2. 静态分析：类型检查、自定义 lint、架构/导入边界、死代码检测
3. 测试：集成/e2e 优先，snapshot/golden、property-based、fuzz、差分、契约、mutation
4. 形式化：TLA+、Lean/Coq、Z3、design by contract
5. 运行时：断言/不变量、确定性仿真、record/replay、可观测性、feature flag、canary
6. 反馈回路：CI gate、hermetic 构建、沙箱、快速测试、evals
7. Agent 判断：rules、skills、prompt、code review，只用于上面都判定不了的事

→ `/ladder-audit`、`harness/ladder.py`

## 2. 每一次纠正都变成确定性检查

> "So whenever you're correcting your agent, think about how you can make that a deterministic check instead of adding…" — AIE 演讲 03:08（二手转录）

Ray Fernando 的 pstack prompt（她转发并说 "a good day to do some gardening"）给出的顺序是：先架构，再类型，再“错误信息里写明修法的 lint”，再测试；还要证明每个检查能抓到一个真实的历史错误。

→ `/make-it-impossible`、`harness/kitchen.py correct|encoded`

## 3. 非结构化文本是负债

> "increasingly feel like most if not all of the unstructured text you have in your codebase is a liability … you should run evals. you may be surprised to see that it can hurt model performance" — [2026-12-03](https://x.com/poteto/status/2128593148456898836)

她给的 prompt 分四步（[原文](https://x.com/poteto/status/2128595523787431957)）：清点并分类（复述代码的删掉 / 能机械执行的转成检查 / 不可约的判断）；先执行再删 prose；对剩下的做盲测消融（A 完整、B 仅领域、C 最小根指令，各 3 次，预先登记删减规则，审计 transcript 实际打开了哪些文件，用独立 judge 只看去标识的 diff）；最后出报告并删除没过规则的文本。

→ `/prose-to-code`、`harness/prose_inventory.py`、`harness/ablation.py`

## 4. 不要 quick fix

> "quick fixes considered harmful … what seems like a harmless bandaid may lead to that pattern being copied by the next agent … agents change this calculus." — [2026-11-14](https://x.com/poteto/status/2121646643124809848)

→ `/root-cause`

## 5. 禁注释

Agent 会把注释当成走捷径的理由（"agents were just using the comments around the code as justification"），她的团队 "ban 99% of comments"。11-20 她转发 Matt Pocock 的注释分类 prompt（tautology / excuse / stale / decision record，用 ratchet 逐步收紧），并说更好的做法是让 agent 把它变成 lint rule。

→ `/no-comments`、`agents/comment-weeder.md`、`harness/comment_ratchet.py`

## 6. 验证是第一技能

> "the single most important skill that should be in your toolkit is verification." — Matt Pocock 直播（二手转录）

做法是让 agent 通过 CDP 等协议驱动真实的 app，并维护一份 feature map（"a form of materialized memory"）。人审的是证据（截图、视频、日志），不是 diff。她还说自己大部分 token 都花在验证上；对抗式 review 被她认为 "mostly a waste of tokens"（11-03），不如经验性验证加形式化验证。

→ `/verify-app`、`agents/verifier.md`

## 7. 形式化方法用在真正出 bug 的地方

用 TLA+ 建模跨设备通知，用 Lean 证明虚拟列表不闪烁，用 `/statechart` 把状态机画出来。她的说法是 "certainly not a silver bullet"。

→ `/formal-model`

## 8. 野心与经验主义

> "your prompts should feel a little delusional" — [2026-11-28](https://x.com/poteto/status/2126754224843473374)
> "it's kind of a cheat code to sprinkle in 'empirical(ly)' into your prompts" — [2026-11-29](https://x.com/poteto/status/2127183911050690606)
> "we need to go way faster … impress me" — [2026-12-09](https://x.com/poteto/status/2130563337302004007)

→ `/delusional`

## 9. 词汇决定上限

> "learn new words. you can only ask for what you can imagine" — [2026-12-02](https://x.com/poteto/status/2128224903812006072)

她举的词有 coyote time、hitstop、perceived latency、optimistic UI、information scent、liveness、linearizability、vacuously true 等，配合 pstack 的 `/reframe` 和 `/sharpen` 使用。

→ `/reframe`

## 10. 管理 agent 就是管理

> "you can learn a lot about managing agents by reading High Output Management" — [2026-11-30](https://x.com/poteto/status/2127525487660683349)

组织结构是：chief of staff 负责路由；lead（她的 Matcha）不写代码，只拆任务；工程 bot 各自跑 cloud agent；Dr Eggbot 设计并审计其他 bot。她的建议是 "a few good bots can be more useful … than a large team"。另外，多人协作的 multiplayer project 可以消除人月神话里的沟通开销：Cursor 重写成 Grok Build 用了 28 人、一个 project、69 天，性能快了 3–10 倍。

→ `/agent-team`

## 11. Factory 是个空词，Michelin kitchen 才对

> "here's the last thing i'll say about 'software factory' - a term that has been so semantically diffused to become a meaningless weasel word … the best 'factories' are the ones you build and design yourself with your own code!" — [2026-12-07](https://x.com/poteto/status/2130046873268334977)
> "centralized software factories are planned economies. bet on individual excellence instead" — [2026-12-06](https://x.com/poteto/status/2129382835240710394)
> "if your inner coding loop produces slop, then automating that loop just produces more slop." — AIE 演讲 15:40（二手转录）

从第一性原理的完整复现见 [`factory.md`](factory.md)。

## 12. 园丁

> "every team really needs a role that I'm calling a gardener"

12-05 她发布了 samwise bot，作用是定期例行打理代码库，让它更确定、更可验证、更省 token。

→ `/garden`

## 13. 自动化任何事

出自她 11-18 的长文 "Automate Anything with Grok Bot"，步骤是：先写目标终态而不是步骤；口述 10 分钟，像给新员工做 onboarding；让 agent 复述确认；把流程存成 skill；用 routine（优先事件触发）自动运行；给它反馈源。

→ `/automate-anything`

## 14. 先做出来再问

> "don't ask if you should do the thing. do it, then come back with a demo or something tangible" — [2026-11-14](https://x.com/poteto/status/2121417335055831368)

pstack 里没有 planning skill（"the best spec is code"），有分歧时用原型来定。

→ `/deep-first`
