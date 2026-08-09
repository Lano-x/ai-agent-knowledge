## FQA缓存部分

FQA流程图![Snipaste_2026-07-19_21-15-52](./Assets/Snipaste_2026-07-19_21-15-52.png)

## Redis 缓存

### 概念

Redis（Remote Dictionary Server）是一个开源的**内存数据库**，以键值对（Key-Value）形式存储数据。

**核心特性**：

| 特性 | 说明 |
|-----|------|
| **内存存储** | 数据存储在内存中，读写速度极快（微秒级） |
| **单线程模型** | 避免上下文切换，保证原子性操作 |
| **丰富数据结构** | String、Hash、List、Set、Sorted Set、Stream 等 |
| **持久化支持** | RDB 快照 + AOF 日志，防止数据丢失 |
| **高可用** | 支持主从复制、哨兵模式、Cluster 集群 |
| **简单 API** | 命令简洁，支持多种语言 SDK |

**为什么选择 Redis？**

```
传统数据库（MySQL）        Redis
    ↓                      ↓
磁盘读取（毫秒级）        内存读取（微秒级）
    ↓                      ↓
10-100ms 响应            0.1-1ms 响应
```

---

### 在 RAG 中的应用场景

#### 1. FAQ 缓存（高频问答对）

**作用**：相同或相似问题直接返回，跳过检索和 LLM 调用

**数据结构**：Hash

```bash
# 存储问答对
HSET rag:faq "问题的哈希值" '{"question": "...", "answer": "...", "score": 0.98}'

# 查询时先查缓存
HGET rag:faq "问题的哈希值"
```

**流程**：

```
用户问题
    ↓
生成问题 Embedding
    ↓
Redis 缓存查询（语义相似度匹配）
    ↓
┌─────────────┬─────────────┐
↓             ↓             ↓
命中（>0.95）  未命中
↓             ↓
直接返回      走 RAG 流程
缓存结果      并写入 Redis
```

**参数设置**：

| 参数 | 建议值 | 说明 |
|-----|-------|------|
| 相似度阈值 | 0.95 | 高于此值才命中缓存 |
| 过期时间 | 24小时 | 防止缓存数据过时 |
| 最大缓存数 | 10000 条 | 控制内存使用 |

---

#### 2. 对话历史缓存

**作用**：保存用户多轮对话上下文，支持连贯对话

**数据结构**：List（按时间顺序存储）

```bash
# 存储对话历史
LPUSH rag:session:{user_id} '{"role": "user", "content": "...", "timestamp": "..."}'
LPUSH rag:session:{user_id} '{"role": "assistant", "content": "...", "timestamp": "..."}'

# 获取最近 N 轮对话
LRANGE rag:session:{user_id} 0 9  # 最近10条

# 设置过期时间（如30分钟）
EXPIRE rag:session:{user_id} 1800
```

**对话管理**：

```
┌─────────────────────────────────────────┐
│         对话历史存储结构                 │
├─────────────────────────────────────────┤
│ Key: rag:session:user_12345             │
│                                         │
│ List:                                   │
│   [0] 用户: 产品A支持退货吗？            │
│   [1] AI: 支持7天无理由退货...           │
│   [2] 用户: 那退货流程是什么？           │
│   [3] AI: 退货流程如下...               │
│                                         │
│ TTL: 1800秒（30分钟自动清理）            │
└─────────────────────────────────────────┘
```

---

#### 3. 检索结果缓存

**作用**：缓存检索到的文档片段，避免重复检索

**数据结构**：String（JSON 序列化）

```python
import redis
import json

r = redis.Redis(host='localhost', port=6379, db=0)

def cache_retrieval(query_hash, results, ttl=3600):
    """缓存检索结果"""
    key = f"rag:retrieval:{query_hash}"
    r.setex(key, ttl, json.dumps(results))

def get_cached_retrieval(query_hash):
    """获取缓存的检索结果"""
    key = f"rag:retrieval:{query_hash}"
    cached = r.get(key)
    if cached:
        return json.loads(cached)
    return None
```

---

#### 4. 用户会话管理

**作用**：管理用户登录状态、权限、偏好设置

**数据结构**：Hash

```bash
# 存储用户会话
HSET rag:session:abc123 "user_id" "10086"
HSET rag:session:abc123 "role" "admin"
HSET rag:session:abc123 "preferences" '{"model": "gpt-4", "lang": "zh"}'
HSET rag:session:abc123 "last_active" "2026-07-22T10:30:00"

# 设置过期
EXPIRE rag:session:abc123 3600
```

---

### Redis 数据结构选择指南

| 场景 | 推荐数据结构 | 原因 |
|-----|-------------|------|
| FAQ 缓存 | Hash | 支持单个字段读写，节省内存 |
| 对话历史 | List | 保持插入顺序，支持范围查询 |
| 检索结果缓存 | String | 简单直接，序列化存储 |
| 用户会话 | Hash | 字段独立过期，灵活管理 |
| 热门问题排行 | Sorted Set | 按分数排序，支持排名查询 |
| 实时统计 | Stream | 支持消息队列，可持久化 |

---

### 缓存策略

#### 1. 缓存更新策略

| 策略 | 说明 | 适用场景 |
|-----|------|---------|
| **Cache Aside** | 先更新数据库，再删除缓存 | 通用场景（推荐） |
| **Write Through** | 写入时同步更新缓存和数据库 | 数据一致性要求高 |
| **Write Behind** | 写入时只更新缓存，异步同步数据库 | 写入频繁场景 |

#### 2. 缓存穿透防护

**问题**：查询不存在的数据，缓存永远命中不了

**解决方案**：

```python
# 布隆过滤器（Bloom Filter）
from pybloom_live import BloomFilter

bf = BloomFilter(capacity=1000000, error_rate=0.001)

# 添加有效的问题哈希
bf.add("valid_query_hash_1")
bf.add("valid_query_hash_2")

def query_with_bloom_filter(query_hash):
    if query_hash not in bf:
        return None  # 一定不存在，直接返回
    return redis.get(f"rag:faq:{query_hash}")  # 可能存在，查缓存
```

#### 3. 缓存雪崩防护

**问题**：大量缓存同时过期，请求全部打到数据库

**解决方案**：

```python
import random

# 过期时间加随机值
base_ttl = 3600  # 1小时
random_offset = random.randint(0, 300)  # 0-5分钟随机
actual_ttl = base_ttl + random_offset

redis.setex(key, actual_ttl, value)
```

---

### 性能优化

#### 1. 批量操作

```python
# 批量读取（减少网络往返）
pipe = redis.pipeline()
for query_hash in query_hashes:
    pipe.hget(f"rag:faq:{query_hash}", "answer")
results = pipe.execute()

# 批量写入
pipe = redis.pipeline()
for item in items:
    pipe.hset(f"rag:faq:{item['hash']}", mapping=item)
pipe.execute()
```

#### 2. 连接池

```python
from redis import ConnectionPool, Redis

# 创建连接池
pool = ConnectionPool(
    host='localhost',
    port=6379,
    db=0,
    max_connections=20,  # 最大连接数
    decode_responses=True
)

# 复用连接
r = Redis(connection_pool=pool)
```

#### 3. 内存优化

```bash
# 查看内存使用
INFO memory

# 设置内存上限
CONFIG SET maxmemory 1gb

# 选择淘汰策略
CONFIG SET maxmemory-policy allkeys-lru
```

---

### 监控指标

| 指标 | 命令 | 告警阈值 |
|-----|------|---------|
| 命中率 | `INFO stats` → `keyspace_hits` | 低于 70% 需优化 |
| 内存使用 | `INFO memory` → `used_memory` | 超过 80% 需扩容 |
| 连接数 | `INFO clients` → `connected_clients` | 超过 max_connections 的 80% |
| 慢查询 | `SLOWLOG GET` | 出现慢查询需排查 |

---

### RAG + Redis 完整架构

```
┌─────────────────────────────────────────────────────────┐
│                    RAG + Redis 架构                      │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  用户请求                                               │
│      ↓                                                  │
│  ┌─────────────┐                                        │
│  │ Redis 缓存  │ ← 命中？                              │
│  │ (语义缓存)  │   ├─ 是 → 直接返回                     │
│  └─────────────┘   └─ 否 ↓                             │
│                          ↓                              │
│  ┌─────────────┐   ┌─────────────┐   ┌─────────────┐   │
│  │ Embedding   │ → │ 向量检索    │ → │ Reranker    │   │
│  └─────────────┘   └─────────────┘   └─────────────┘   │
│                          ↓                              │
│  ┌─────────────┐   ┌─────────────┐                     │
│  │ 检索结果    │ ← │ LLM 生成    │                     │
│  │ 缓存(Redis)│   └─────────────┘                     │
│  └─────────────┘        ↓                              │
│                    返回答案                             │
│                    + 写入缓存                           │
│                                                         │
└─────────────────────────────────────────────────────────┘
```



## RAG部分

### 1.1 什么是 RAG



RAG（Retrieval-Augmented Generation，检索增强生成）是一种把 **信息检索** 与 **大模型生成** 结合起来的应用架构。

它的核心思路并不复杂：

1. 用户先提问。
2. 系统先去外部知识源里找相关资料。
3. 把“问题 + 资料”一起发给大模型。
4. 由大模型基于这些资料生成答案。

RAG 的重点不是“重新训练模型”，而是**在运行时给模型补充它当前需要的上下文**。入门阶段先记住：

> **RAG = 先查资料，再回答问题。**

再说得更工程化一点：

- **Retrieval（检索）**：先找到和问题最相关的资料片段。
- **Augmented（增强）**：把检索到的资料拼进当前 Prompt 或消息上下文。
- **Generation（生成）**：让大模型基于这些资料生成最终答案。

所以，RAG 常被形容成“让模型开卷答题”，而不是“再学一遍新知识”。它不改模型参数，不改变模型的“大脑”；它做的是给模型外挂一个可检索的资料层。

### 1.2 为什么需要 RAG



第一次接触知识库时，很多人会把 RAG 当成更高级的聊天技巧。这个理解不准确。RAG 出现的根本原因，是大模型单独使用时天然有几类限制，而这些限制在真实项目里很常见。

常见问题有三类：

- **知识冻结**：模型训练完成后，知识并不会自动随现实世界更新。
- **私有知识缺失**：企业制度、内部文档、项目资料、课程讲义这类内容，模型训练时通常没见过。
- **幻觉与不可追溯**：模型没把握时容易“猜一个像样答案”，而且很难告诉你依据来自哪里。

可以从两个角度理解这件事。

**第一，时间维度。** 随着模型规模增大，训练成本和周期也更高，因此大模型不可能天天重新训练。于是“最新信息、刚变更的信息、实时更新的信息”天然不是它的强项。

**第二，数据来源维度。** 大模型主要学到的是公开语料，而企业内部资料、个人笔记、项目规范、客户材料、课程总结，往往根本不在训练范围内。你直接问模型，它要么不知道，要么半猜半答。

**举例 1：**

随着 LLM 规模扩大，训练成本与周期相应增加。因此，包含最新信息的数据难以融入模型训练过程，无法及时反映最新的信息或动态变化，导致 LLM 难以应对诸如“请推荐当前热门影片”等时间敏感性问题。

**举例 2：**

大型语言模型（LLM）的训练依赖于网络上`海量公开的静态数据`，而某些`特定领域`（如企业内部资料、专有技术文档等）的数据通常不会作为公开的训练数据，导致模型在面对这些领域的查询时，可能因缺乏足够的信息而生成不准确甚至虚构的回复。

RAG 的价值就在这里：它不要求模型“自己就知道”，而是让系统在回答前先去你的资料里找证据。

**解决方案：**

为了解决这一问题，RAG 技术通过引入`向量数据库（Vector Database）`等外部知识源，把模型缺失的知识以结构化、可检索的方式提供出来。完整的 RAG 不只是“向量数据库”四个字，它背后还包括文档加载、清洗、切块、Embedding、检索、Prompt 组装和最终生成等一整条链路。

**举例 1：**

LLM 在考试的时候面对陌生的领域，答复能力有限，然后就准备放飞自我了，而此时 RAG 给了一些提示和思路，让 LLM 懂了开始往这个提示的方向做，最终考试的正确率从 60%到了 90%！

![Snipaste_2026-07-19_21-26-38](./Assets/Snipaste_2026-07-19_21-26-38.png)

### 1.3RAG 工程质量框架

理解流程之后，再看一个更贴近真实项目的问题：**为什么同样叫知识库，有的回答很稳，有的却经常胡说？**

可以用这个公式做排查：**RAG 效果 = 文档质量 x 解析质量 x 切分质量 x 检索质量 x 重排质量 x Prompt 组织质量 x 生成模型质量 x 评测闭环**

这里的乘号表示：只要某个环节特别差，整体效果就会被明显拉低。

知识库答不准时，不要一上来就怪模型。可以先看现象，再往回查：

![image-20260713164812687](./Assets/image-20260713164812687.png)