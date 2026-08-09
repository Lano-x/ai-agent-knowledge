# 浅谈 Loop Engineering 和 RDD

最近，有两个词还挺时髦的，一个叫 Loop Engineering，一个叫 RDD（Reset-Driven Development），下面就跟大家聊聊我的理解。

## 1. Loop Engineering

### 1.1 重新理解 AI

不要把 AI 当成一个**函数（Function）**，而要把它当成一个持续运行的**循环（Loop）**。

函数的思维模型是线性的：

```
Input → Output
```

调用一次，拿到结果，结束。

你输入一个问题，AI 输出一个答案，这仍然是过去的思维模式。但在 Agent 时代，AI 的本质是一个**持续运行的循环**：

```python
while True:
    Think()
    Act()
    Observe()
    Decide()
```

AI 不再是一次性回答问题，而是持续地观察环境、采取行动、评估结果、做出决策，周而复始，直到目标达成。

### 1.2 真正困难的问题

很多人以为 Agent 开发的核心瓶颈在 Prompt 调优。但实际上，真正困难的问题是**如何设计整个循环**：

| 问题 | 为什么难 |
|------|---------|
| 什么时候结束？ | 过早停止导致任务未完成，过晚停止造成资源浪费和死循环。 |
| 什么时候继续？ | 如何让 Agent 判断当前结果"还不够好"，需要再迭代一轮？ |
| 什么时候调用 Tool？ | 选错工具或时机会导致错误累积，选对则能高效推进。 |
| 什么时候 Reset？ | 上下文污染后，如何判断"重新开始"比"继续修补"更好？ |
| 什么时候询问用户？ | 过度询问打断流程、降低体验；过度自主则可能偏离用户意图。 |
| 什么时候 Rollback？ | 发现策略失败后，是修复当前路径还是回退到上一个 checkpoint？ |

这些问题**不**能通过优化 Prompt 来解决，它们是循环结构本身的工程决策。

### 1.3 一个循环包含哪些模块

```
Loop
├── Goal         —— 「所有 pytest 用例通过」
├── Planner      —— ① 查看日志 → ② 定位失败用例 → ③ 修复 → ④ 重新运行
├── Memory       —— 记住刚刚发生了什么，下一轮不需要重新分析
├── Tools        —— Read · File · Run · Shell · Git · Browser · SQL · HTTP
├── Reflection   —— 「修了吗？」→ 没修好 → 「为什么？」→ 重新规划
├── Retry        —— 失败后的重试策略：退避时间、最大次数、重试条件
├── Termination  —— 达到目标的判断标准：所有用例通过？覆盖率达标？
└── Evaluation   —— 事后评估整体质量，同时反馈给 Memory 和 Planner
```

每个模块都是独立的设计维度，都会直接影响 Agent 的任务完成能力。

### 1.4 两种工程范式的对比

| | 传统软件工程 | Loop Engineering |
|---|---|---|
| 核心关注点 | 函数设计 | 循环设计 |
| 执行模型 | Input → Output | Observe → Think → Act → Evaluate → Repeat |
| 生命周期 | 一次调用结束 | 多轮迭代直到目标达成 |
| 控制流 | 主要由程序员编写 | 由程序和 LLM 共同驱动 |
| 错误处理 | 异常捕获、try-catch | 重试、重规划、反思、Rollback |
| 状态管理 | 变量、数据库 | Memory + 对话上下文 |
| 设计核心 | 算法与数据结构 | 目标分解与决策流 |

传统工程里，你写 `calculate_tax(price)`，它返回一个数字，事情就结束了。Loop Engineering 里，你说"让所有测试通过"，Agent 自己去阅读日志、定位失败、修改代码、运行测试，重复这个过程直到绿色。

> **Prompt Engineering 关注"如何让 AI 回答一个问题"，而 Loop Engineering 关注"如何让 AI 持续完成一个任务"。**

---

## 2. RDD（Reset-Driven Development）

### 2.1 核心理念

RDD（Reset-Driven Development）的本质不是「重写代码」，而是**「重建 AI 的理解」**。当对话历史开始成为负担而不是帮助时，与其不断修补 Prompt，不如清晰地重新定义目标，让 AI 从一个干净的上下文重新开始。这不是逃避问题，这是一项经过验证的工程策略。

> **十分钟修 Prompt，不如三十秒 Reset。**

### 2.2 对 AI 来说，长上下文是双刃剑

对话历史越长，AI 的认知负担越重：

- 早期对话中的错误信息被反复引用、不断放大；
- 已废弃的设计方案仍然残留，干扰新决策；
- 注意力衰减导致模型忽略最近的关键指令；
- Token 成本线性增长，但信息质量指数衰减。

当你发现自己在 Prompt 里写「忽略之前的……」时，就是该 Reset 的信号。

### 2.3 RDD 五原则

**原则一：一个会话只聚焦一个目标**

不要在同一个上下文中同时开发认证、支付、日志三个模块。上下文切换也会发生在 AI 身上，而且代价比人类更严重——它不会自己清理掉上一段对话的残留。

**原则二：当需求发生重大变化时，优先 Reset**

与其不断追加修补指令（"刚才的不对，重新来"、"再改一下"、"还有一处忘记说了"），不如重新描述完整目标。这不是重来，这是用清晰替代混乱。

**原则三：把稳定的约束写成固定 Prompt**

技术栈、代码规范、目录结构、命名规则、架构要求——这些在项目中长期稳定的知识，应该整理成可复用的 Prompt 模板（或写入 CLAUDE.md、.cursorrules），每次 Reset 时直接加载，而不是每次重新口述。

**原则四：把代码作为事实，把聊天当作草稿**

AI 不应该依赖几十轮历史对话来理解当前的项目状态，而应该从当下的代码文件和清晰的需求重新推导。代码是唯一的真相来源（single source of truth），聊天记录只是达成目标的过程产物。

**原则五：频繁提交到 Git**

Reset 的对象是 AI 的上下文，不是你的代码仓库。每次 Reset 前，将已验证的代码提交到 Git。这样你随时可以回退，更重要的是——你可以用不同的思路重新尝试同一个任务。Git 是 RDD 的安全网。

### 2.4 RDD 实战示例

**糟糕的做法**：在一个长对话里不断追加修补。

```
第 1 轮：帮我写一个登录系统
第 5 轮：不对，数据库改成 PostgreSQL
第 12 轮：刚才那个没改全，Refresh Token 还存在内存里，改成 Redis
第 20 轮：Service Layer 太薄了，加上 Repository Pattern
第 35 轮：前面很多代码有问题，你全部改一下
```

到第 35 轮时，AI 已经在混乱的上下文里挣扎，用户也在挫败感中消耗了时间。

**正确的 RDD 做法**：Reset 后提交一个清晰的完整 Prompt。

```
请从零设计一个 JWT 登录系统。

要求：
- FastAPI
- Access Token + Refresh Token
- Redis 存储 Refresh Token
- PostgreSQL 数据库
- SQLAlchemy 2.0 ORM
- Repository Pattern
- Service Layer

请重新设计，不参考之前的任何代码。
```

同样的思路适用于更复杂的场景：

```
设计一个企业级 LangGraph Agent。

要求：
- StateGraph
- ToolNode
- Memory（长期记忆 + 短期记忆）
- Human-in-the-loop（关键节点等待人工确认）
- Multi-Agent 协作
- Streaming 输出
- Checkpoint 持久化（PostgreSQL）
- 完整的错误处理与重试策略

请重新设计。
```

### 2.5 RDD 与 Loop Engineering 的关系

RDD 是 Loop Engineering 中 **Reset 决策**的系统化应用。在 Loop Engineering 的循环中，「什么时候 Reset」是一个关键的元决策。RDD 回答了这个问题：**当修补的成本超过重来的成本时，果断 Reset。**两者是互补关系，Loop Engineering 定义了 Agent 应该如何运行，RDD 定义了人应该如何与 Agent 协作。

---

## 3. 总结

软件开发的历史是一部不断上移抽象层次的历史，从汇编到高级语言，从手动内存管理到 GC，从单体到微服务，从手动部署到 CI/CD。

AI Agent 是这个趋势的自然延续：我们不再精确地告诉计算机每一步做什么，而是描述目标，让 Agent 通过循环迭代自己找到路径。在这个新范式下：Loop Engineering 教会我们如何设计让 AI 自主完成任务的系统，RDD 教会我们如何高效地与这个系统协作。

> **把 AI 当成循环，而不是函数。当循环卡住时，Reset 它，不要 Patch 它。**
