# poteto-distilled

把 Lauren Tan（[@poteto](https://x.com/poteto)，SpaceXSI / Grok Bot 核心团队，pstack 作者）2026-11-09 到 2026-12-09 的全部发言和她提到的视频整理成语料，蒸馏成一套 Claude Code skills，并附上一个可以运行的 harness，其中包括从第一性原理复现的 factory，也就是她所说的 Michelin kitchen。

## 目录

| 路径 | 内容 |
|---|---|
| `corpus/posts-2026-11-09_2026-12-09.md` | 63 条帖子原文，每条附链接、互动数据和被引用的原帖 |
| `corpus/poteto-posts-all.json` | 归档里她的全部 187 条帖子（2026-09 到 12），原始 JSON |
| `corpus/videos-and-talks.md` | 演讲、播客和长文的结构与引文。均为二手转录，已逐条标注来源 |
| `corpus/pstack-notes.md` | pstack v0.15.51（MIT）的结构笔记 |
| `distill/principles.md` | 14 条方法论，每条附原文引用，并对应到本仓库的实现 |
| `distill/factory.md` | factory 的第一性原理推导和对应的实现 |
| `skills/` | 14 个 skill，入口是 `/deep-first` |
| `agents/` | worker、verifier、comment-weeder 三个子 agent |
| `harness/` | 可运行的工具，只依赖 Python 3.10+ 标准库 |
| `evals/` | `claude plugin eval` 用例和计分卡 |

## 安装（Claude Code）

```
/plugin marketplace add Mira190/poteto
/plugin install poteto-distilled@poteto-distilled
```

也可以只复制 `skills/*` 到 `~/.claude/skills/`。如果这样做，skill 里的 `${CLAUDE_PLUGIN_ROOT}/harness/...` 要改成你本地 clone 的路径。

## Skills

| skill | 用途 | 来源 |
|---|---|---|
| `/deep-first` | 入口：复述目标，路由到合适的 skill，用证据收尾 | pstack 的 poteto-mode 思路 |
| `/kitchen` | 有验证的并行 PR 流水线（她叫它 Michelin kitchen） | AIE 演讲、9 月演讲、12-07 |
| `/ladder-audit` | 按七层 determinism ladder 审计仓库，每次往上爬一层 | 12-07 |
| `/prose-to-code` | 把 agent 文本转成代码，再用盲测消融决定留什么 | 12-03 |
| `/make-it-impossible` | 把每次纠正变成一个检查，并证明它能抓到历史上的真实错误 | AIE 演讲、11-22 |
| `/root-cause` | 不做 quick fix，修根因 | 11-14 |
| `/delusional` | 设定"妄想级"目标，用经验数据推进 | 11-28、11-29、12-09 |
| `/reframe` | 找到专家词汇，用它重写需求 | 11-24、12-02 |
| `/verify-app` | 为项目生成 verify skill 和 feature map | 9 月演讲、Pocock 直播 |
| `/garden` | 定期打理代码库（samwise） | 12-05 |
| `/formal-model` | 用 TLA+/Lean/Z3 建模，并重放历史 bug | AIE 演讲、10 月 |
| `/no-comments` | 清理注释，加 ratchet 防止回潮 | 10-13、11-20 |
| `/automate-anything` | 把工作流变成 routine | 11-18 长文 |

## Harness

```bash
python3 harness/ladder.py <repo>                 # 七层 determinism ladder 评分，只依据文件证据
python3 harness/prose_inventory.py <repo> --claims
python3 harness/ablation.py init > ablation.json # 然后依次运行 run / grade / report
python3 harness/comment_ratchet.py check <repo>
python3 harness/kitchen.py init && python3 harness/kitchen.py run -j 3
python3 harness/kitchen.py stats
python3 harness/prove_check.py --check "pytest -q" --fix <sha> --paths src/x.py   # 证明检查能抓住真实的历史 bug
python3 harness/prove_check.py --check "pytest -q" --inject 'src/x.py::print(1)'  # 或注入一条违规
python3 harness/delta.py main                                                     # 统计 prose 和注释的增减
python3 harness/evolve.py cycle --limit 2                                         # 自主进化一轮，见下文
```

`kitchen.json` 和 `ablation.json` 里的 agent 命令默认是 `claude -p`，可以换成任何 CLI agent。

本仓库自己也遵守同样的规则，CI 运行这几项：ruff、`check_skills.py`（skill 不超过 80 行、引用必须存在）、零注释 ratchet，以及用假 agent 端到端测试 kitchen、ablation、evolve 三条循环。

```bash
python3 -m unittest discover -s tests
```

## 自主进化（`harness/evolve.py`）

插件从自己的使用中学习，但只保留评测证明有用的改动。每一轮做四件事：

1. **收集信号**（`harvest`）。信号有三种来源：
   - 你在会话里的纠正。只统计追问里的纠正，比如“不对”“又错了”“don't … again”。每个会话的第一句话是需求，不算纠正。`claude -p` 的无人值守运行只有一句话，所以也不会被误收。
   - 各 eval 用例最近一次运行里，装着插件仍然失败的 grader。
   - 仓库里打了 `lesson` 标签的 issue。
   原始文字只留在本地被 git 忽略的 `.evolution/` 里。
2. **聚成教训**（`lessons`）。同一件事出现两次才动手，这是“第二次就让它不可能再发生”的原则。issue 是人亲自写下的教训，一次就算数。
3. **学习**（`learn`）。在 `evolve/<id>` 分支的独立 worktree 里，由 agent 把教训教给插件：
   - 能写成检查就不写成文字，并用 `prove_check.py` 证明检查会触发。
   - 必须新增一个 eval 用例把这条教训钉住。
   - 改完后跑完整个 eval 套件。只有同时满足下面三条才接受：新用例装插件能通过；新用例比不装插件至少高 0.1；老用例没有退步超过 0.1。
4. **修剪**（`prune`）。每轮挑最久没被检验的一个 skill 试着删掉。只要没有用例因此退步，就接受删除。新增必须赢，删除平手也赢。

```bash
python3 harness/evolve.py cycle --limit 2          # 一轮：收集、学习、修剪；接受的改动留在 evolve/* 分支等你看
python3 harness/evolve.py cycle --limit 2 --apply  # 接受的改动直接合并进当前分支
python3 harness/evolve.py report                   # 每次尝试的判决、理由、分数和花费
```

判决之前还有四道防线，都来自持续学习和 RSI 的最新文献，见 [`distill/rsi-literature.md`](distill/rsi-literature.md)：
- **留出集。** 指定的 eval 用例对改插件的 agent 不可见（sparse checkout），只在测量时恢复。账本记录可见用例和留出用例的表现差，这个差变大就是过拟合的信号。
- **防篡改。** 如果候选改动碰了已有 eval 用例、接受规则、进化循环本身或门禁脚本，直接判为篡改，不做测量。
- **边界结果先补跑。** 结果落在门槛附近时，候选和基线两边都补跑更多次，按合并后的结果判决。另外还检查所有老用例的平均变化。
- **限制文字膨胀。** 每条教训让 skill 增加的文字有上限。
- **多路探索再合并。** 每条教训同时派 K 个 agent，各自从不同角度入手：写可执行检查、设计 eval 用例、只改最小的一步。没通过检查的那一路丢掉，剩下的由整合 agent 合并，最后只测合并后的版本。
- **接近通过的存档。** 没有退步、只差一点的尝试会存成 `evolve/archive/*` 分支。下次尝试从哪个版本接着改，按各版本后续改动的成功率抽样决定。
- **防抢路由。** skill 描述和别的 skill 太像会直接拒绝；某个用例上原来会触发的 skill 不再触发，补跑确认后拒绝。
- **独立审计。** 测量之前，由只读的审计 agent 查一遍：用例是不是只查措辞、有没有针对用例特判、有没有削弱检查。它可以否决。
- **拒绝空心用例。** 新 eval 用例在测量前先离线过一遍：在原始 scaffold 上、以及把被评分的文件清空之后，各跑一次它的评分项。至少要有一项两次都不通过（或由 LLM 判 trace）才算数。只查"调用过某工具"的评分项不计入提升。评分项去读 agent 自己写出的文件（比如它写的证明文件）也不算数；skill 文字里点名新用例评分的路径，直接拒绝。审计 agent 在测量之前跑，否决不用花评测的钱；否决理由会写进下一次尝试的 brief。
- **遗忘报告。** LEDGER.md 列出每个用例加入时和现在的分数，被后来改动学坏的会标出来。
- **brief 自己也进化。** `meta` 根据历史结果写一个挑战者 brief，和现有 brief 按接受率做 Thompson 抽样对比；有九成把握更好才替换。


规则写在 [`evolution/config.json`](evolution/config.json) 里，开跑前就定好：复现次数、退步容忍度、新用例的门槛、每轮预算（默认 $15）。每次尝试，无论接受还是拒绝，都记进 `evolution/ledger.jsonl` 和 [`evolution/LEDGER.md`](evolution/LEDGER.md)，只记判决和数字，不记原话。

几点限制：
- 它只能在 eval 覆盖到的范围里证明进步。
- 合并到 main 仍由人决定，`--apply` 只合并进当前分支。
- 在云端定时会话里，读不到你本机的会话记录，只能从 eval 和 issue 学习。

## 效果评估（ablation）

用 Claude Code 官方的 `claude plugin eval`，对比装插件与不装插件的同一批任务，详见 [`evals/SCORECARD.md`](evals/SCORECARD.md)。最近一轮的结果：5 个用例平均分 0.97 对 0.69，**Δ = +0.28**；baseline 常犯的四类错误（保留找借口的注释、只修表面不留回归测试、把规则写进 prose 而不写成检查、不证明检查真的会触发）在装插件后基本消失。还有 9 个 skill 没有 eval 覆盖，在补上用例之前都算未经证明。

## 来源与可信度

- 帖子：取自 [xnews-opal](https://xnews-opal.vercel.app/#/all) 的公开归档，按作者 poteto 筛选。都是原文，可以通过链接回到 X 核对。
- 视频：
  - [AIE CODE "All Code Is Slop (Except Mine)"](https://www.youtube.com/watch?v=O_zcc6Xl12g)
  - [9 月 "How I shipped 2,000 PRs"](https://www.youtube.com/watch?v=NjoZoUm85x0)
  - [Matt Pocock 直播](https://www.youtube.com/watch?v=MN9dGgmLyso)
  - [YC Lightcone](https://www.youtube.com/watch?v=y1-9yeYLJUo)
  - [Latent Space](https://www.youtube.com/watch?v=wyM8cSv85hk)
  - [Grok Bot Q&A](https://www.youtube.com/watch?v=doLKqG8TefU)
  - [14 Best Bots](https://youtu.be/xZ5TEaleUdg)
  
  YouTube 和 X 拦截了直接抓取，所以视频内容来自第三方转录和摘要（poteto.fyi、TeamDay、textpurr、postgrok 等），引文可能有转录误差。
- pstack：[cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack)，MIT 协议。本仓库的 skill 是参照它的原则重新写的，没有复制原文。想用原版的话，直接装 pstack。
