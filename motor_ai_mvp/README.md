# 电机 AI 设计助手

面向电机设计工程师的智能问答与知识管理系统，基于 FastAPI + SQLAlchemy + Ollama 构建。

## 功能特性

- 🔐 **JWT 认证 + 五级权限系统**：L1-L5 权限分级，支持知识库显式授权
- 📚 **知识库管理**：支持 .txt、.md、.docx 文档上传、预览、删除、自动分块
- 🤖 **智能问答**：双阶段问答编排，支持普通问答和流式输出（SSE）
-  **本地 LLM 集成**：Ollama 部署，支持 deepseek-r1 系列模型
- 🔍 **设计参数搜索**：JSON 格式参数输入，多库联合检索
- 📊 **审计日志**：全操作记录，哈希链防篡改
- 🎨 **现代化前端**：SPA 单页应用，Toast 通知，打字机效果
- 🐳 **Docker 一键部署**：完整容器化，含后端 + Redis + Ollama
- 🧪 **自动化测试**：pytest + httpx 测试框架

## 技术栈

| 层级 | 技术选型 |
|------|----------|
| Web 框架 | FastAPI + Uvicorn |
| ORM | SQLAlchemy 2.0 |
| 数据库 | SQLite（开发）/ PostgreSQL（生产） |
| 迁移工具 | Alembic |
| 认证 | JWT (python-jose) + bcrypt |
| 配置管理 | Pydantic BaseSettings + .env |
| AI 模型 | Ollama (deepseek-r1) |
| 检索算法 | TF-IDF + 余弦相似度 |
| 前端 | 原生 HTML/CSS/JavaScript (SPA) |
| 日志 | structlog 结构化日志 |
| 测试 | pytest + httpx |
| 容器化 | Docker + Docker Compose |

## 快速开始

### 方式一：传统方式

#### 1. 安装依赖

```powershell
conda create -n motor-ai-mvp-2 python=3.11
conda activate motor-ai-mvp-2
pip install -r requirements.txt
pip install pytest==8.1.1 pytest-asyncio==0.23.5
```

#### 2. 配置环境变量

```powershell
copy .env.example .env
# 编辑 .env，按需修改配置
```

#### 3. 启动 Ollama（如需使用 AI 问答）

```powershell
ollama pull deepseek-r1:1.5b
ollama serve
```

#### 4. 启动应用

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

#### 5. 访问

- Web 界面：http://127.0.0.1:8000
- API 文档：http://127.0.0.1:8000/docs
- 默认账号：`admin` / `admin123`

### 方式二：Docker 部署

```bash
# 一键启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f app

# 停止服务
docker-compose down
```

## 项目结构

```
motor_ai_mvp/
├── app/
│   ├── routes/               # 路由模块（按功能拆分）
│   │   ├── __init__.py       # 路由入口
│   │   ├── auth.py           # 认证路由
│   │   ├── users.py          # 用户管理路由
│   │   ├── knowledge.py      # 知识库管理路由
│   │   ├── conversations.py  # 会话管理路由
│   │   ├── chat.py           # 智能问答路由
│   │   ├── design.py         # 设计搜索路由
│   │   ├── audit.py          # 审计日志路由
│   │   ├── dashboard.py      # 仪表板路由
│   │   └── system.py         # 系统配置路由
│   ├── static/               # 静态资源 (CSS/JS)
│   ├── templates/            # HTML 模板
│   ├── main.py               # 应用入口
│   ├── config.py             # 配置管理
│   ├── database.py           # 数据库连接
│   ├── models.py             # 数据模型
│   ├── schemas.py            # Pydantic Schema
│   ├── security.py           # JWT + bcrypt
│   ├── deps.py               # 依赖注入
│   ├── services.py           # 业务逻辑层
│   ├── logging_config.py     # 结构化日志配置
│   ├── rate_limiter.py       # 请求频率限制
│   ├── exceptions.py         # 异常处理
│   ├── seed.py               # 种子数据
│   └── *.py                  # 可选模块 (Ollama/Milvus/MinIO等)
├── tests/                    # 测试目录
├── alembic/                  # 数据库迁移
├── data/                     # 数据目录 (数据库/日志/文件)
├── docker-compose.yml        # Docker 编排
├── Dockerfile                # 镜像构建
├── requirements.txt          # Python 依赖
├── .env                      # 环境变量 (不提交)
└── README.md                 # 本文件
```

## API 接口一览

| 分组 | 接口 | 说明 |
|------|------|------|
| **认证** | POST /api/v1/auth/login | 用户登录 |
| | POST /api/v1/auth/logout | 用户登出 |
| | POST /api/v1/auth/refresh | Token 续期 |
| **用户** | GET /api/v1/users/me | 当前用户信息 |
| | PUT /api/v1/users/me/password | 修改密码 |
| | GET /api/v1/users | 用户列表（管理员） |
| | POST /api/v1/users | 创建用户（管理员） |
| | PATCH /api/v1/users/{id} | 更新用户（管理员） |
| **知识库** | GET /api/v1/knowledge/bases | 知识库列表 |
| | POST /api/v1/knowledge/bases | 创建知识库（管理员） |
| | PATCH /api/v1/knowledge/bases/{id} | 更新知识库（管理员） |
| | POST /api/v1/knowledge/grants | 授权知识库（管理员） |
| | GET /api/v1/knowledge/bases/{id}/documents | 文档列表 |
| | POST /api/v1/knowledge/documents | 上传文档 |
| | GET /api/v1/knowledge/documents/{id}/preview | 预览文档 |
| | DELETE /api/v1/knowledge/documents/{id} | 删除文档 |
| **会话** | POST /api/v1/conversations | 创建会话 |
| | GET /api/v1/conversations | 会话列表 |
| | PATCH /api/v1/conversations/{id} | 重命名会话 |
| | DELETE /api/v1/conversations/{id} | 删除会话 |
| | GET /api/v1/conversations/{id}/messages | 消息历史 |
| **问答** | POST /api/v1/chat | 普通问答 |
| | POST /api/v1/chat/stream | 流式问答 (SSE) |
| **其他** | POST /api/v1/design/search | 设计参数搜索 |
| | POST /api/v1/audit/query | 审计日志查询（管理员） |
| | GET /api/v1/dashboard | 用户概览 |
| | GET /api/v1/system/configs | 系统配置（管理员） |
| | PUT /api/v1/system/configs/{key} | 更新配置（管理员） |

## 开发指南

### 运行测试

```powershell
# 运行所有测试
python -m pytest

# 运行单个测试文件
python -m pytest tests/test_auth.py -v

# 显示覆盖率
python -m pytest --cov=app
```

### 添加新路由

在 `app/routes/` 下新建模块，然后在 `app/routes/__init__.py` 中注册：

```python
# app/routes/my_new_feature.py
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/my-feature", tags=["新功能"])

@router.get("/")
def my_endpoint():
    return {"message": "Hello"}
```

```python
# app/routes/__init__.py
from app.routes.my_new_feature import router as my_new_feature_router

router.include_router(my_new_feature_router)
```

### 日志

所有请求会自动记录到控制台和 `data/logs/motor_ai.log`：

```python
from app.logging_config import get_logger

logger = get_logger("my_module")
logger.info("操作成功", user_id="xxx")
```

## 常见问题

### Q: 数据库表不存在？

```powershell
alembic upgrade head
# 或重置数据库
del data\motor_ai.db
uvicorn app.main:app --reload
```

### Q: Ollama 连接失败？

```powershell
ollama list              # 检查模型是否已下载
ollama pull deepseek-r1:1.5b  # 下载模型
```

### Q: 如何重置管理员密码？

删除数据库后重启应用，种子数据会自动重建：

```powershell
del data\motor_ai.db
uvicorn app.main:app --reload
```

### Q: 如何查看应用日志？

```powershell
Get-Content data\logs\motor_ai.log -Tail 50
```

## 许可证

MIT
