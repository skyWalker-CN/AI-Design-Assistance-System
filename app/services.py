from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime
from urllib import error, request

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.config import FILES_DIR, settings
from app.models import (
    AuditLog,
    Conversation,
    Document,
    DocumentChunk,
    KnowledgeBase,
    Message,
    SessionToken,
    SystemConfig,
    User,
    UserKnowledgeAccess,
)
from app.security import decode_token, hash_password, verify_password


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def extract_terms(text: str) -> set[str]:
    text = text.lower()
    terms = {word for word in re.findall(r"[a-z0-9]+", text) if len(word) > 1}
    for seq in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        terms.add(seq)
        for idx in range(len(seq) - 1):
            terms.add(seq[idx : idx + 2])
    return terms


def chunk_text(text: str, size: int = 600, overlap: int = 100) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def cosine_score(left: Counter, right: Counter) -> float:
    if not left or not right:
        return 0.0
    common = set(left) & set(right)
    numerator = sum(left[item] * right[item] for item in common)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if not left_norm or not right_norm:
        return 0.0
    return numerator / (left_norm * right_norm)


def parse_json(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


class AuditService:
    def __init__(self, db: Session):
        self.db = db

    def write(self, event_type: str, payload: dict, user: User | None = None, session_id: str | None = None):
        prev = self.db.execute(select(AuditLog).order_by(desc(AuditLog.id)).limit(1)).scalar_one_or_none()
        prev_hash = prev.row_hash if prev else ""
        payload_json = json.dumps(payload, ensure_ascii=False)
        raw = f"{now_iso()}|{user.id if user else ''}|{event_type}|{payload_json}|{prev_hash}"
        row_hash = __import__("hashlib").sha256(raw.encode("utf-8")).hexdigest()
        row = AuditLog(
            ts_iso=now_iso(),
            user_id=user.id if user else None,
            user_name=user.username if user else None,
            session_id=session_id,
            event_type=event_type,
            payload_json=payload_json,
            prev_hash=prev_hash,
            row_hash=row_hash,
        )
        self.db.add(row)
        self.db.flush()
        return row


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def authenticate(self, username: str, password: str) -> User | None:
        user = self.db.execute(select(User).where(User.username == username)).scalar_one_or_none()
        if not user or not user.is_active:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        user.last_login_at = datetime.utcnow()
        self.db.flush()
        return user

    def create_user(
        self,
        username: str,
        display_name: str,
        password: str,
        email: str | None,
        permission_level: int,
        role_name: str = "设计员",
    ):
        user = User(
            username=username,
            display_name=display_name,
            email=email,
            hashed_password=hash_password(password),
            permission_level=permission_level,
            role_name=role_name,
        )
        self.db.add(user)
        self.db.flush()
        return user

    def update_user(self, user: User, updates: dict):
        for key, value in updates.items():
            if value is not None and hasattr(user, key):
                setattr(user, key, value)
        self.db.flush()
        return user

    def save_session(self, user: User, jti: str, expires_at: datetime, ip_address: str | None, user_agent: str | None):
        session = SessionToken(
            user_id=user.id,
            token_jti=jti,
            expired_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(session)
        self.db.flush()
        return session

    def revoke_session(self, token: str):
        payload = decode_token(token)
        session = self.db.execute(select(SessionToken).where(SessionToken.token_jti == payload["jti"])).scalar_one_or_none()
        if session:
            session.is_revoked = True
            self.db.flush()
        return session

    def verify_current_password(self, user: User, current_password: str) -> bool:
        return verify_password(current_password, user.hashed_password)

    def update_user_password(self, user: User, new_password: str):
        user.hashed_password = hash_password(new_password)
        self.db.flush()
        return user


class KnowledgeService:
    def __init__(self, db: Session):
        self.db = db

    def create_kb(self, name: str, description: str, permission_level: int, domain: str, collection_name: str | None = None):
        kb = KnowledgeBase(
            name=name,
            description=description,
            permission_level=permission_level,
            domain=domain,
            collection_name=collection_name or f"kb_{name.lower().replace(' ', '_')}",
        )
        self.db.add(kb)
        self.db.flush()
        return kb

    def update_kb(self, kb: KnowledgeBase, updates: dict):
        for key, value in updates.items():
            if value is not None and hasattr(kb, key):
                setattr(kb, key, value)
        self.db.flush()
        return kb

    def accessible_knowledge_bases(self, user: User):
        kbs = self.db.execute(select(KnowledgeBase).where(KnowledgeBase.is_active == True).order_by(KnowledgeBase.name)).scalars().all()
        explicit = {
            row.knowledge_base_id
            for row in self.db.execute(
                select(UserKnowledgeAccess).where(UserKnowledgeAccess.user_id == user.id)
            ).scalars()
        }
        return [kb for kb in kbs if kb.permission_level <= user.permission_level or kb.id in explicit]

    def grant(self, user_id: str, knowledge_base_id: str, granted_by: str):
        existed = self.db.execute(
            select(UserKnowledgeAccess).where(
                UserKnowledgeAccess.user_id == user_id,
                UserKnowledgeAccess.knowledge_base_id == knowledge_base_id,
            )
        ).scalar_one_or_none()
        if existed:
            return existed
        row = UserKnowledgeAccess(user_id=user_id, knowledge_base_id=knowledge_base_id, granted_by=granted_by)
        self.db.add(row)
        self.db.flush()
        return row

    def list_documents(self, kb_id: str):
        return self.db.execute(
            select(Document).where(Document.knowledge_base_id == kb_id).order_by(desc(Document.created_at))
        ).scalars().all()

    def store_document(self, kb: KnowledgeBase, filename: str, content: str, source_url: str | None = None):
        doc_dir = FILES_DIR / kb.id
        doc_dir.mkdir(parents=True, exist_ok=True)
        file_path = doc_dir / filename
        file_path.write_text(content, encoding="utf-8")
        summary = content[:180]
        doc = Document(
            knowledge_base_id=kb.id,
            filename=filename,
            file_path=str(file_path),
            source_url=source_url,
            summary=summary,
            file_size=len(content.encode("utf-8")),
        )
        self.db.add(doc)
        self.db.flush()
        chunks = chunk_text(content)
        for index, chunk in enumerate(chunks):
            self.db.add(
                DocumentChunk(
                    document_id=doc.id,
                    knowledge_base_id=kb.id,
                    chunk_index=index,
                    content=chunk,
                    keywords=" ".join(sorted(extract_terms(chunk))),
                )
            )
        doc.chunk_count = len(chunks)
        kb.doc_count = self.db.scalar(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb.id)
        ) or 0
        self.db.flush()
        return doc


class SimpleRetriever:
    def __init__(self, db: Session):
        self.db = db

    def search(self, kb_ids: list[str], query: str, top_k: int = 5):
        if not kb_ids:
            return []
        rows = self.db.execute(
            select(DocumentChunk, Document, KnowledgeBase)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(KnowledgeBase, DocumentChunk.knowledge_base_id == KnowledgeBase.id)
            .where(DocumentChunk.knowledge_base_id.in_(kb_ids))
        ).all()
        q_terms = Counter(extract_terms(query))
        scored = []
        for chunk, doc, kb in rows:
            score = cosine_score(q_terms, Counter(chunk.keywords.split()))
            if score <= 0:
                continue
            scored.append(
                {
                    "score": round(score, 4),
                    "chunk": chunk.content,
                    "document_id": doc.id,
                    "document_name": doc.filename,
                    "document_url": doc.source_url or f"/api/v1/knowledge/documents/{doc.id}/preview",
                    "knowledge_base": kb.name,
                    "knowledge_base_id": kb.id,
                }
            )
        return sorted(scored, key=lambda item: item["score"], reverse=True)[:top_k]


class ExternalDraftService:
    def generate(self, question: str) -> dict:
        if settings.external_draft_enabled and settings.external_draft_url:
            payload = json.dumps({"question": question}, ensure_ascii=False).encode("utf-8")
            req = request.Request(
                settings.external_draft_url,
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            try:
                with request.urlopen(req, timeout=settings.external_draft_timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    return {
                        "content": body.get("answer") or body.get("content") or "外部初答服务已返回，但内容为空。",
                        "mode": "remote",
                    }
            except (error.URLError, json.JSONDecodeError, TimeoutError):
                pass

        if any(word in question for word in ["效率", "损耗", "温升", "efficiency"]):
            return {
                "content": "建议优先核查铜耗、铁耗、槽满率、端部长短、磁密分布和冷却条件，再结合历史整改案例定位主因。",
                "mode": "fallback",
            }
        if any(word in question.lower() for word in ["永磁", "pmsm", "退磁"]):
            return {
                "content": "建议重点检查退磁裕量、磁钢工作点、反电势和高温工况下的磁性能衰减。",
                "mode": "fallback",
            }
        return {
            "content": "建议结合设计指标、历史案例、制造工艺和权限范围内的知识库资料综合判断。",
            "mode": "fallback",
        }


class LocalReviewService:
    def compose_answer(self, question: str, draft: str, refs: list[dict]) -> str:
        if refs:
            analysis = [
                f"{idx + 1}. {ref['knowledge_base']} / {ref['document_name']}：{ref['chunk'][:160]}..."
                for idx, ref in enumerate(refs)
            ]
            ref_lines = [
                f"[来源{idx + 1}] {ref['document_name']} - {ref['document_url']}"
                for idx, ref in enumerate(refs)
            ]
            summary = "已结合本地知识库完成复核，以下结论优先级高于通用经验。"
        else:
            analysis = [
                "1. 当前授权范围内未检索到高相关资料，建议补充文档或切换更专业知识库。",
                f"2. 初答参考：{draft}",
            ]
            ref_lines = ["[来源1] 当前未命中文档，可先在知识库管理中补充资料。"]
            summary = "当前未命中高相关本地文档，以下建议以通用经验和初答为主。"

        return "\n".join(
            [
                "## 结论摘要",
                summary,
                "",
                "## 详细分析",
                f"问题：{question}",
                f"第一阶段初答：{draft}",
                *analysis,
                "",
                "## 引用来源",
                *ref_lines,
                "",
                "## 后续建议",
                "1. 补充额定功率、电压、转速、冷却方式、绝缘等级等关键参数后再继续追问。",
                "2. 如果需要更专业结论，请切换到永磁、失效案例或制造工艺等对应知识库。",
            ]
        )


class ChatService:
    def __init__(self, db: Session):
        self.db = db
        self.retriever = SimpleRetriever(db)
        self.draft_service = ExternalDraftService()
        self.review_service = LocalReviewService()

    def persist_user_message(self, conversation_id: str, content: str):
        row = Message(conversation_id=conversation_id, role="user", content=content, token_count=len(content))
        self.db.add(row)
        self.db.flush()
        return row

    def _build_messages_with_context(self, question: str, references: list[dict], system_prompt: str) -> list[dict]:
        """构建包含知识库上下文的对话消息"""
        context = ""
        if references:
            context = "## 相关知识库资料\n\n"
            for i, ref in enumerate(references, 1):
                chunk = ref.get("chunk", "")
                doc_name = ref.get("document_name", "未知文档")
                kb_name = ref.get("knowledge_base", "未知知识库")
                context += f"[来源{i}] {doc_name} ({kb_name}):\n{chunk}\n\n"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"{context}## 用户问题\n\n{question}"}
        ]
        return messages

    async def answer_with_ollama(self, conversation: Conversation, question: str, kb_ids: list[str], system_prompt: str):
        """使用 Ollama LLM 进行回答"""
        import time
        from app.ollama_client import get_ollama_client

        ollama = get_ollama_client()
        references = self.retriever.search(kb_ids, question, top_k=5)

        messages = self._build_messages_with_context(question, references, system_prompt)

        start_time = time.time()
        try:
            answer = await ollama.chat(messages, temperature=0.3, top_p=0.9)
        except Exception as e:
            answer = f"[Ollama 调用失败: {str(e)}]\n\n基于本地知识库的检索结果：\n\n"
            for ref in references:
                answer += f"- [{ref.get('document_name', '未知')}] {ref.get('chunk', '')[:200]}...\n"

        latency_ms = int((time.time() - start_time) * 1000)

        row = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            references_json=json.dumps(references, ensure_ascii=False),
            stage_notes_json=json.dumps({"model": settings.ollama_model, "latency_ms": latency_ms}, ensure_ascii=False),
            token_count=max(len(answer) // 2, 1),
            latency_ms=latency_ms,
        )
        self.db.add(row)
        if conversation.title == "新会话":
            conversation.title = question[:30]
        conversation.last_question = question
        conversation.updated_at = datetime.utcnow()
        self.db.flush()
        return row, {"model": settings.ollama_model, "latency_ms": latency_ms}, references

    async def answer_stream_with_ollama(self, conversation: Conversation, question: str, kb_ids: list[str], system_prompt: str):
        """使用 Ollama 流式输出进行回答"""
        from app.ollama_client import get_ollama_client

        ollama = get_ollama_client()
        references = self.retriever.search(kb_ids, question, top_k=5)

        messages = self._build_messages_with_context(question, references, system_prompt)

        full_answer = ""
        async for chunk in ollama.chat_stream(messages, temperature=0.3, top_p=0.9):
            full_answer += chunk
            yield chunk

        if full_answer:
            row = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=full_answer,
                references_json=json.dumps(references, ensure_ascii=False),
                stage_notes_json=json.dumps({"model": settings.ollama_model, "stream": True}, ensure_ascii=False),
                token_count=max(len(full_answer) // 2, 1),
                latency_ms=0,
            )
            self.db.add(row)
            if conversation.title == "新会话":
                conversation.title = question[:30]
            conversation.last_question = question
            conversation.updated_at = datetime.utcnow()
            self.db.flush()

    def answer(self, conversation: Conversation, question: str, kb_ids: list[str]):
        """回退到模拟回答（当 LOCAL_LLM_ENABLED=false 时使用）"""
        draft_result = self.draft_service.generate(question)
        references = self.retriever.search(kb_ids, question, top_k=5)
        answer = self.review_service.compose_answer(question, draft_result["content"], references)
        row = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            references_json=json.dumps(references, ensure_ascii=False),
            stage_notes_json=json.dumps(draft_result, ensure_ascii=False),
            token_count=max(len(answer) // 2, 1),
            latency_ms=450 + len(references) * 50,
        )
        self.db.add(row)
        if conversation.title == "新会话":
            conversation.title = question[:30]
        conversation.last_question = question
        conversation.updated_at = datetime.utcnow()
        self.db.flush()
        return row, draft_result, references


class DesignService:
    def __init__(self, db: Session):
        self.db = db
        self.retriever = SimpleRetriever(db)

    def search(self, params: dict, kb_ids: list[str], top_k: int):
        query = " ".join(f"{key}:{value}" for key, value in params.items())
        results = self.retriever.search(kb_ids, query, top_k=top_k)
        return {"query": query, "params": params, "results": results}


class SystemConfigService:
    def __init__(self, db: Session):
        self.db = db

    def list_configs(self):
        return self.db.execute(select(SystemConfig).order_by(SystemConfig.key)).scalars().all()

    def upsert(self, key: str, value, description: str | None, updated_by: str):
        row = self.db.execute(select(SystemConfig).where(SystemConfig.key == key)).scalar_one_or_none()
        if not row:
            row = SystemConfig(key=key)
            self.db.add(row)
        row.value_json = json.dumps(value, ensure_ascii=False)
        if description is not None:
            row.description = description
        row.updated_by = updated_by
        row.updated_at = datetime.utcnow()
        self.db.flush()
        return row


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "role_name": user.role_name,
        "permission_level": user.permission_level,
        "default_kb_id": user.default_kb_id,
        "is_active": user.is_active,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


def serialize_kb(kb: KnowledgeBase) -> dict:
    return {
        "id": kb.id,
        "name": kb.name,
        "description": kb.description,
        "permission_level": kb.permission_level,
        "domain": kb.domain,
        "collection_name": kb.collection_name,
        "doc_count": kb.doc_count,
        "is_active": kb.is_active,
    }


def serialize_document(doc: Document) -> dict:
    return {
        "id": doc.id,
        "knowledge_base_id": doc.knowledge_base_id,
        "filename": doc.filename,
        "source_url": doc.source_url,
        "status": doc.status,
        "summary": doc.summary,
        "chunk_count": doc.chunk_count,
        "file_size": doc.file_size,
        "created_at": doc.created_at.isoformat(),
    }


def serialize_conversation(conv: Conversation) -> dict:
    return {
        "id": conv.id,
        "title": conv.title,
        "last_question": conv.last_question,
        "selected_kb_ids": parse_json(conv.selected_kb_ids, []),
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
    }


def serialize_message(msg: Message) -> dict:
    return {
        "id": msg.id,
        "role": msg.role,
        "content": msg.content,
        "references": parse_json(msg.references_json, []),
        "stage_notes": parse_json(msg.stage_notes_json, {}),
        "token_count": msg.token_count,
        "latency_ms": msg.latency_ms,
        "created_at": msg.created_at.isoformat(),
    }


def serialize_audit(log: AuditLog) -> dict:
    return {
        "id": log.id,
        "ts_iso": log.ts_iso,
        "user_id": log.user_id,
        "user_name": log.user_name,
        "session_id": log.session_id,
        "event_type": log.event_type,
        "payload": parse_json(log.payload_json, {}),
        "prev_hash": log.prev_hash,
        "row_hash": log.row_hash,
    }


def serialize_system_config(row: SystemConfig) -> dict:
    return {
        "key": row.key,
        "value": parse_json(row.value_json, {}),
        "description": row.description,
        "updated_by": row.updated_by,
        "updated_at": row.updated_at.isoformat(),
    }
