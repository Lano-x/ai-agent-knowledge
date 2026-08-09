## 1.1 为什么需要异步

EduAgent 后端做的事情，绝大多数是「**发起一个请求，然后等着对方回应**」：

- 调用 DeepSeek 大模型 API，等它把答案算出来（几秒甚至十几秒）；
- 查询 PostgreSQL 数据库，等它返回结果；
- 检索 Milvus 向量库，等它返回相似文档。

这类操作的特点是：**CPU 几乎不干活，时间都花在「等」上面**。我们称之为 **I/O 密集型**任务。

如果用传统的**同步**写法，程序会「一件事等完再做下一件」。我们用 `time.sleep` 模拟「等待一次网络请求」，看看同步版本的耗时：
``` python

import time

def fetch(name, seconds):
    print(f"开始 {name}")
    time.sleep(seconds)          # 模拟一次耗时的网络请求
    print(f"完成 {name}")

start = time.time()
fetch("请求A", 2)
fetch("请求B", 2)
fetch("请求C", 2)
print(f"总耗时：{time.time() - start:.1f} 秒")
```

```python

运行结果（耗时约 **6 秒**）：
开始 请求A
完成 请求A
开始 请求B
完成 请求B
开始 请求C
完成 请求C
总耗时：6.0 秒
```
三个请求各等 2 秒，串行累加成 6 秒。可问题是：**A 在等待的时候，CPU 是空闲的，完全可以同时去发起 B 和 C**。这正是异步要解决的问题——**在等待 I/O 的空档里去做别的事，让多个「等待」重叠起来**。

> **一个生活类比**：你去咖啡店点了三杯咖啡。同步做法是「点第一杯 → 站在那等做完 → 再点第二杯……」；异步做法是「三杯一起下单 → 一起等 → 谁好了拿谁」。后者显然快得多。注意：异步并没有让「做一杯咖啡」本身变快，它只是让你**在等待时不空耗**。

## 1.2 协程、async / await 与 asyncio.run
异步编程的三个最基础概念：

- **协程函数**：用 `async def` 定义的函数。调用它**不会立刻执行**，而是返回一个「协程对象」（可以理解为「一个待办任务」）。
- **`await`**：用来「等待一个协程跑完并拿到它的结果」。只能写在 `async def` 函数内部。
- **`asyncio.run(...)`**：异步世界的「总开关 / 入口」，负责启动事件循环并运行最外层的协程。

最小可运行例子：
```python
import asyncio

async def say_hello():
    print("Hello")
    await asyncio.sleep(1)        # 异步地等 1 秒（不阻塞事件循环）
    print("Async")
    return "完成"

async def main():
    result = await say_hello()    # 用 await 等它跑完并拿到返回值
    print("拿到结果：", result)

asyncio.run(main())               # 从同步世界进入异步世界的唯一入口

```
输出:
```
Hello
Async
拿到结果：完成
```
几个要点：

1. `async def` 定义的是协程，**不 `await`、也不 `asyncio.run`，它就不会真正运行**。
2. `await asyncio.sleep(1)` 和 `time.sleep(1)` 看着像，本质完全不同：前者「让出控制权，事件循环可以去干别的」，后者「死等，谁也别想动」。在异步代码里要等待，必须用前者这类**可等待（awaitable）**的写法。
3. 整个程序通常只有**一个** `asyncio.run` 作为入口。在 EduAgent 里，FastAPI 框架已经帮我们启动了事件循环，所以业务代码里几乎看不到 `asyncio.run`，我们的接口函数直接写成 `async def` 即可。

## 1.3 用 asyncio.gather 实现并发
`asyncio.gather` 能把多个协程**同时启动、一起等待**，这是异步最常用、最能体现价值的能力。把 1.1 的例子改成异步并发版：
```
import asyncio
import time

async def fetch(name, seconds):
    print(f"开始 {name}")
    await asyncio.sleep(seconds)     # 注意：换成异步 sleep
    print(f"完成 {name}")
    return f"{name} 的结果"

async def main():
    start = time.time()
    results = await asyncio.gather(   # 三个任务同时开始，一起等
        fetch("请求A", 2),
        fetch("请求B", 2),
        fetch("请求C", 2),
    )
    print("所有结果：", results)
    print(f"总耗时：{time.time() - start:.1f} 秒")

asyncio.run(main())

```
输出（耗时只有约 **2 秒**，而不是 6 秒）：
```
开始 请求A
开始 请求B
开始 请求C
完成 请求A
完成 请求B
完成 请求C
所有结果：['请求A 的结果', '请求B 的结果', '请求C 的结果']
总耗时：2.0 秒

```
三个请求几乎同时开始，等待时间重叠，总耗时约等于「最慢的那一个」。`gather` 还会**按你传入的顺序**把每个协程的返回值收集成一个列表，方便你后续使用。

## 1.4 在异步里跑同步阻塞代码：run_in_executor

异步的世界有一条铁律：**绝对不能在协程里直接调用「会长时间阻塞」的同步函数**。一旦这么做，整个事件循环会被卡死，所有并发任务全部停摆。

可现实是，我们经常不得不调用一些**只有同步版本**的重活，比如：

- 本地模型（BGE-M3 / BGE-Reranker / MiniLM）的推理是同步的、还挺吃 CPU；
- 解析 PDF、解析 Word 文档是同步的；
- 校验密码（bcrypt）是同步的、且故意设计得很慢。

解决办法是 **`loop.run_in_executor`**：把这个同步函数**丢进一个线程池里执行**，主事件循环在它跑的时候继续处理别的任务，等它跑完再用 `await` 取回结果。
```
import asyncio
import time

def heavy_sync_work(n):              # 一个阻塞的同步函数（模拟本地模型推理）
    print("同步重活开始……")
    time.sleep(2)                    # 故意阻塞 2 秒
    print("同步重活结束")
    return n * n

async def main():
    loop = asyncio.get_running_loop()        # 拿到当前事件循环
    # 第一个参数 None 表示用默认线程池；后面依次是「要执行的函数」和「它的参数」
    result = await loop.run_in_executor(None, heavy_sync_work, 10)
    print("结果：", result)

asyncio.run(main())

```
输出：
```
同步重活开始……
同步重活结束
结果：100
```
记住这个固定套路：
```
loop = asyncio.get_running_loop()
结果 = await loop.run_in_executor(None, 同步函数, 参数1, 参数2, ...)

```
## 1.5 后台任务与「消失的任务」陷阱

有些活儿很慢，但用户不需要傻等结果。比如**试卷批改**：接口可以先告诉用户「已收到，正在后台批改」，立刻返回，批改任务在后台慢慢跑。这就要用到 **`asyncio.create_task`**——它把一个协程「扔到后台去跑」，不阻塞当前流程。

但这里有一个非常隐蔽、新手必踩的坑：
```
`asyncio.create_task` 返回一个 `Task` 对象。如果你**没有用变量持有它的强引用**，Python 的垃圾回收器可能在任务还没跑完时就把它回收掉，导致**后台任务无声无息地消失**。
```
正确的做法是：用一个**模块级的 `set`** 持有所有后台任务的引用，并在任务完成时把它从 set 里移除（避免内存泄漏）：
```
import asyncio

# 模块级集合：持有所有后台任务的强引用，防止被 GC 提前回收
_background_tasks: set[asyncio.Task] = set()

async def grade_exam(exam_id):
    print(f"开始批改试卷 {exam_id}……")
    await asyncio.sleep(2)               # 模拟耗时的批改过程
    print(f"试卷 {exam_id} 批改完成")

async def submit():
    task = asyncio.create_task(grade_exam("EX-001"))  # 丢到后台
    _background_tasks.add(task)                         # 关键①：强引用，防 GC
    task.add_done_callback(_background_tasks.discard)   # 关键②：跑完自动移除
    print("接口立即返回：已收到，正在后台批改")

async def main():
    await submit()
    await asyncio.sleep(3)    # 模拟服务持续运行，给后台任务跑完的时间
    print("当前后台任务数：", len(_background_tasks))

asyncio.run(main())

```
输出：
```
接口立即返回：已收到，正在后台批改
开始批改试卷 EX-001……
试卷 EX-001 批改完成
当前后台任务数：0

```
注意：`submit` 没有等批改完成就先打印了「接口立即返回」，批改是在后台进行的；任务跑完后通过回调从集合里自动移除，集合最终为空。

## 1.6 异步上下文管理器：@asynccontextmanager

普通的 `with` 语句用来「进入时做点准备、退出时做点清理」（比如开文件、关文件）。异步世界里对应的是 `async with`，而创建它最方便的方式是 `@asynccontextmanager` 装饰器：
```
import asyncio
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan():
    print("【启动】加载模型 / 建立数据库连接")
    yield                              # yield 之前 = 启动逻辑；之后 = 关闭逻辑
    print("【关闭】释放资源 / 清理缓存")

async def main():
    async with lifespan():
        print("应用运行中，处理请求……")

asyncio.run(main())

```
输出：
```
【启动】加载模型 / 建立数据库连接
应用运行中，处理请求……
【关闭】释放资源 / 清理缓存
```

理解的关键就一句话：**`yield` 上面的代码在「进入」时执行，下面的代码在「退出」时执行**。

## 1.7 三个常见坑

**坑一：忘记 `await`，拿到的是协程对象而不是结果。**
```
async def get_value():
    return 42

# 错误：result 是一个 <coroutine object>，不是 42
result = get_value()
# 正确：必须 await
result = await get_value()      # 42

```
如果你发现某个变量打印出来是 `<coroutine object ...>`，十有八九是漏写了 `await`。

**坑二：在已经运行的事件循环里再调用 `asyncio.run`。**

`asyncio.run` 只能用在「最外层入口」。在一个已经由 FastAPI 启动了事件循环的接口函数里再调 `asyncio.run`，会直接报错。本项目的规约是：**需要在同步代码里兜底调用异步逻辑时，用 `asyncio.run(...)`；但不要用 `asyncio.new_event_loop()` 手动创建事件循环**（容易和框架已有的循环打架）。

**坑三：在协程里直接写阻塞调用。**

```
async def bad():
    time.sleep(5)          # 错误！会卡死整个事件循环
    requests.get(url)      # 错误！同步网络库同样会阻塞

async def good():
    await asyncio.sleep(5)                          # 正确：异步等待
    await loop.run_in_executor(None, requests.get, url)  # 正确：丢线程池

```

凡是同步的、阻塞的调用，要么换成异步版本（`await asyncio.sleep`），要么用 `run_in_executor` 包起来。

## 总结

- **异步的价值**：在等待 I/O 的空档里去做别的事，让多个「等待」重叠，从而大幅提速（同步 6 秒 → 并发 2 秒）。
- **三个基础**：`async def` 定义协程、`await` 等待结果、`asyncio.run` 作为入口。
- **`asyncio.gather`**：把多个互不依赖的协程同时跑、一起等——对应项目里的并行预热模型、六维并行评分、三轨并行批改。
- **`run_in_executor`**：把同步阻塞的重活丢进线程池，避免卡死事件循环——对应项目里所有本地模型推理、文档解析、密码校验。
- **`create_task` + `_background_tasks` 集合**：安全地跑后台任务，靠强引用防止任务被 GC 回收——对应项目里的后台批改与审查。
- **`@asynccontextmanager`**：管理「启动 / 关闭」逻辑——对应项目的 lifespan。