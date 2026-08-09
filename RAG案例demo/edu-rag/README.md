# Edu-RAG · 教育领域 RAG 综合问答系统

基于 **RAG（检索增强生成）** 架构的教育领域智能问答系统演示，支持多格式文档知识库构建、稠密+稀疏混合检索、重排序，以及多种检索增强策略的自动选择。

## ✨ 功能特性

- **多格式文档支持**：PDF / Word / PPT / 图片（OCR）/ Markdown / TXT
- **中文场景优化**：自定义中文递归文本切分器 + ModelScope 语义切分器
- **分层切分（Parent-Child Chunking）**：文档先切父块、再切子块；检索命中子块、取父块作为上下文
- **混合检索（Hybrid Search）**：BGE-M3 同时生成稠密 + 稀疏向量，在 Milvus 中加权融合检索
- **重排序（Rerank）**：BGE-Reranker-large 对候选文档二次精排，提升相关性
- **多检索增强策略**：直接检索 / HyDE 假设问题检索 / 子查询检索 / 回溯问题检索，由 LLM 自动选择
- **查询分类**：BERT 二分类，区分「通用知识」（直接 LLM 回答）与「专业咨询」（走 RAG 流程）
- **MySQL FAQ 子系统**：BM25 检索 FAQ + Redis 缓存，作为 RAG 知识库的补充

## 🏗️ 系统架构

```
用户查询
   │
   ▼
┌─────────────────┐     通用知识     ┌──────────────────────┐
│ BERT 查询分类器   │ ───────────────►│    直接调用 LLM 回答     │
└────────┬────────┘                 └──────────────────────┘
         │ 专业咨询
         ▼
┌─────────────────┐  自动选择策略   ┌──────────────────────────────┐
│  LLM 策略选择器   │ ─────────────►│ 直接检索 / HyDE / 子查询 / 回溯 │
└────────┬────────┘               └──────────────┬───────────────┘
         │ 检索
         ▼
┌──────────────────────────────────────────────┐
│  Milvus 混合检索（BGE-M3 稠密向量 + 稀疏向量加权）  │
│  BGE-Reranker 重排序 → 取父文档作为上下文         │
└────────────────────────┬─────────────────────┘
         │
         ▼
┌─────────────────┐
│  LLM 基于上下文生成答案 │
└─────────────────┘
```

## 📁 目录结构

```
edu-rag/
├── config.ini                     # 配置文件（已脱敏，需填入自己的密钥）
├── base/                          # 基础模块：配置加载、日志、SSL 补丁
│   ├── config.py
│   ├── logger.py
│   └── ssl_fix.py                 # Windows 证书加载修复
├── rag_qa/                        # RAG 问答子系统
│   ├── main.py                    # 入口（数据处理 / 交互式查询）
│   ├── core/
│   │   ├── document_processor.py  # 文档加载 + 父块/子块分层切分
│   │   ├── vector_store.py        # Milvus 混合检索 + Rerank
│   │   ├── rag_system.py          # RAG 主流程（分类→策略→检索→生成）
│   │   ├── query_classifier.py    # BERT 查询分类（可训练）
│   │   ├── strategy_selector.py   # LLM 检索策略选择
│   │   └── prompts.py             # Prompt 模板
│   ├── edu_document_loaders/      # 教育文档加载器（PDF/Word/PPT/图片 OCR）
│   ├── edu_text_spliter/          # 中文递归切分、ModelScope 语义切分
│   ├── data/ai_data/              # 示例学科文档（LLM基础知识.pdf 等）
│   └── classify_data/             # BERT 分类模型训练数据
├── mysql_qa/                      # MySQL FAQ 问答子系统（BM25 + Redis 缓存）
│   ├── main.py
│   ├── db/mysql_client.py
│   ├── cache/redis_client.py
│   ├── retrieval/bm25_search.py
│   └── data/JP学科知识问答.csv     # FAQ 示例数据
└── old_main.py                    # 整合两个子系统的旧版入口（参考）
```

## 🚀 快速开始

### 1. 环境要求

- Python 3.10+
- 基础服务：
  - **Milvus**（向量数据库，默认 `localhost:19530`）
  - **MySQL**（FAQ 库，默认数据库 `subjects_kg`）
  - **Redis**（缓存，默认 `localhost:6379`）
- **LLM**：一个兼容 OpenAI 接口的大模型服务（默认配置为小米 MiMo 的 DashScope 兼容接口，也支持阿里云 DashScope）

### 2. 安装依赖

```bash
pip install openai \
    pymilvus "pymilvus[model]" \
    langchain langchain-community langchain-text-splitters langchain-core \
    transformers torch sentence-transformers \
    modelscope \
    rank-bm25 pymysql pandas redis \
    python-docx python-pptx PyMuPDF opencv-python \
    Pillow numpy scikit-learn certifi tqdm

# OCR 引擎（二选一）
pip install rapidocr-onnxruntime     # CPU 环境推荐
# pip install rapidocr-paddle        # GPU 环境（需另装 PaddlePaddle）
```

### 3. 下载模型（未纳入仓库）

模型权重因体积较大未随仓库上传（已在 `.gitignore` 中忽略），需自行下载到如下目录：

```
rag_qa/models/
├── bge-m3/                              # BGE-M3 嵌入模型（稠密 + 稀疏向量）
├── bge-reranker-large/                  # BGE-Reranker 重排序模型
├── bert-base-chinese/bert-base-chinese/ # BERT 中文基础模型（查询分类器）
└── bert_query_classifier/               # 微调后的查询分类模型
```

```bash
git lfs install
git clone https://huggingface.co/BAAI/bge-m3             rag_qa/models/bge-m3
git clone https://huggingface.co/BAAI/bge-reranker-large rag_qa/models/bge-reranker-large
git clone https://huggingface.co/google-bert/bert-base-chinese \
    rag_qa/models/bert-base-chinese/bert-base-chinese
```

> 若网络受限，可使用 [ModelScope](https://modelscope.cn) 镜像下载对应模型。
> `bert_query_classifier` 不存在时，系统会自动用 BERT-base 初始化；未微调时预测默认返回「通用知识」，可使用 `rag_qa/classify_data/model_generic_5000.json` 训练。

### 4. 配置

编辑 `config.ini`，填入你自己的密钥与连接信息（仓库中的 `config.ini` 已脱敏）：

```ini
[mysql]
password = your_mysql_password
[redis]
password = your_redis_password
[llm]
dashscope_api_key = your_dashscope_api_key
```

支持用环境变量覆盖配置，例如：

```bash
export DASHSCOPE_API_KEY=sk-xxxx
export MYSQL_PASSWORD=xxxx
export MILVUS_HOST=localhost
```

### 5. 知识库数据入库

按学科组织文档目录，`data/<学科>_data/` 下放置该学科文档（`<学科>` 需在 `config.ini` 的 `app.valid_sources` 中，如 `ai`、`java`）：

```
data/
├── ai_data/       # AI 学科文档
└── java_data/     # Java 学科文档
```

在 `RAG案例demo/edu-rag` 目录下执行：

```bash
# 数据处理模式：解析文档、切分、向量化并写入 Milvus
python -m integrated_qa_system.rag_qa.main --data-processing --data-dir ./data
```

### 6. 交互式查询

```bash
python -m integrated_qa_system.rag_qa.main
```

按提示输入问题，可指定学科过滤（如 `ai`、`java`），输入 `exit` 退出。

### 7. MySQL FAQ 子系统（可选）

基于 BM25 + Redis 缓存的 FAQ 问答，作为 RAG 知识库的补充。由于该子系统使用相对导入，请在 `mysql_qa` 目录下运行：

```bash
cd integrated_qa_system/mysql_qa

# ① 初始化 MySQL 表（jpkb）并导入 FAQ 数据 data/JP学科知识问答.csv
PYTHONPATH=../.. python db/mysql_client.py

# ② 启动 BM25 FAQ 问答
PYTHONPATH=../.. python main.py
```

## 🔍 检索增强策略说明

| 策略 | 说明 | 适用场景 |
| --- | --- | --- |
| 直接检索 | 直接对用户查询做混合检索 | 查询意图明确，检索特定信息，如「AI 学科学费是多少？」 |
| HyDE 假设问题检索 | 先用 LLM 生成假设答案，再用其检索 | 查询较抽象，直接检索效果不佳 |
| 子查询检索 | 将复杂查询拆分为多个子查询分别检索并合并 | 涉及多个实体/方面，需分别检索 |
| 回溯问题检索 | 将复杂查询简化为更基础的问题再检索 | 查询较复杂，需先简化 |

策略由 `StrategySelector` 调用 LLM 自动选择。

## 📝 注意事项

- `base/ssl_fix.py`：Windows 下证书加载的补丁，会在导入 `transformers` / `langchain` 前自动生效。
- 代码通过 `integrated_qa_system.*` 包名相互导入，请在包含 `integrated_qa_system` 目录的上级目录下运行上述命令。
- `rag_qa/core/vector_store.py`、`document_processor.py` 等文件底部的 `__main__` 自测代码块含本机绝对路径，仅供本地调试，不影响主流程。
- `old_main.py` 为整合 MySQL + RAG 两子系统的旧版入口，仅供参考。

## 📄 许可证

本项目仅作学习与演示用途。
