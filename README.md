# 反馈记忆智能体

**[观看智能学习助手 APP 演示（B 站）](https://www.bilibili.com/video/BV1WnkHz4E25/)**

**[观看项目演示视频（B 站）](https://www.bilibili.com/video/BV1HskHz9EPt/)**

一个以反馈记忆为核心的轻量 Agent：它会从对话中提取用户偏好和场景规则，将记忆保存到本地 JSON，并在后续相似任务中通过向量检索自动注入相关上下文。

本项目面向「开发一个具备反馈记忆能力的轻量 Agent 系统」场景，提供对话、记忆管理和知识库三个可直接演示的界面。

## 核心能力

- **自动记忆**：使用大模型从输入中提取通用记忆与场景记忆；
- **语义检索**：通过 Sentence Transformers 生成 embedding，按余弦相似度召回相关记忆；
- **反馈更新**：相似记忆自动覆盖，减少重复内容；
- **可视化管理**：查看、编辑、删除记忆，维护静态知识库；
- **轻量持久化**：使用 JSON 文件保存数据，不依赖外部数据库；
- **本地演示**：支持前后端分离运行，也可通过命令行体验对话。

## 工作流程

```mermaid
flowchart LR
    A[用户输入] --> B[LLM 提取记忆]
    B --> C[(JSON 记忆库)]
    A --> D[文本 Embedding]
    C --> E[余弦相似度检索]
    D --> E
    E --> F[相关记忆注入 Prompt]
    A --> F
    F --> G[DeepSeek 生成回答]
    G --> H[用户反馈与后续更新]
```

## 主要技术栈

| 层级 | 技术 | 用途 |
| --- | --- | --- |
| 前端 | React 18、Vite 5、Tailwind CSS 3 | 交互界面与生产构建 |
| API | FastAPI、Uvicorn、Pydantic | REST API、校验与服务运行 |
| 大模型 | DeepSeek API、OpenAI Python SDK | 记忆提取和对话生成 |
| 向量检索 | Sentence Transformers、PyTorch、NumPy | 本地 embedding 与相似度计算 |
| 存储 | JSON 文件 | 记忆与知识持久化 |

## 仓库结构

```text
.
├── frontend/                 # React 前端
│   ├── src/components/       # 对话、记忆、知识库面板
│   └── package-lock.json     # 前端依赖锁文件
├── json_memory_agent.py      # 记忆提取、检索、更新与回复逻辑
├── server.py                 # FastAPI 接口
├── requirements.txt          # Python 依赖
└── .env.example              # 后端环境变量示例
```

## 本地运行

### 环境要求

- Python 3.10-3.12（推荐 3.11）；
- Node.js 20.19+ 或 22.12+（推荐当前 LTS）；
- 一个有效的 DeepSeek API 密钥；
- 首次运行可访问 Hugging Face，以下载 embedding 模型。

### 1. 启动后端

首次配置时，从仓库根目录执行以下命令。

Windows PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，填写 DEEPSEEK_API_KEY
python server.py
```

macOS / Linux：

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# 编辑 .env，填写 DEEPSEEK_API_KEY
python server.py
```

后端默认在本机监听 `http://127.0.0.1:8000`，接口文档位于 `http://127.0.0.1:8000/docs`。

### 2. 启动前端

打开另一个终端：

```bash
cd frontend
npm ci
npm run dev
```

访问 `http://localhost:3000`。开发服务器会把 `/api` 请求代理到本机的后端服务。

### 3. 构建前端

```bash
cd frontend
npm ci
npm run build
```

构建产物写入 `frontend/dist`。要在本地体验完整应用，请按前两步分别启动后端和前端开发服务器。

### 命令行对话

完成 Python 依赖和 `.env` 配置后，可从仓库根目录启动命令行对话。

```bash
python json_memory_agent.py
```

## 环境变量

| 变量 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `DEEPSEEK_API_KEY` | 是 | 无 | DeepSeek API 密钥 |

可将密钥填入从 `.env.example` 复制的根目录 `.env`，也可在启动前设置同名环境变量。

## API 概览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/chat` | 对话、提取记忆并注入上下文 |
| `GET` | `/api/memories` | 获取记忆列表 |
| `PUT` | `/api/memories/{memory_id}` | 编辑记忆 |
| `DELETE` | `/api/memories/{memory_id}` | 删除记忆 |
| `GET` | `/api/knowledge` | 获取知识库 |
| `POST` | `/api/knowledge` | 添加知识 |
| `DELETE` | `/api/knowledge/{knowledge_id}` | 删除知识 |

## 数据与安全

- 首次启动使用空记忆和空知识库，保存时在本地生成 `memory.json`。
- `.env` 和 `memory.json` 均由 `.gitignore` 排除，分别用于存放密钥和运行数据。
- 当前版本没有用户认证，公开部署前应在网关增加登录、访问控制和限流。
- 若密钥曾经写入源码，应先在服务商控制台撤销，再生成新密钥。

## 已知限制

- JSON 存储适合演示和单实例运行，不适合多实例并发写入；
- embedding 模型首次下载会增加启动时间；
- 记忆提取与回答分别调用模型，会产生额外 token 消耗；
- 相似度阈值需要按真实数据继续评估和调优。
