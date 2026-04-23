from __future__ import annotations

from sqlalchemy import select

from app.models import KnowledgeBase, SystemConfig, User
from app.services import AuthService, KnowledgeService
from app.security import verify_password


SAMPLE_DOCS = {
    "通用设计规范库": [
        (
            "general_rules.txt",
            "电机设计通用要求：效率目标需结合铜耗、铁耗、机械损耗综合评估；IP55 外壳通常建议配合 F 级绝缘和温升校核；强制风冷条件下应同时检查风道、端部温升与轴承散热。",
            "pdm://general/general_rules",
        )
    ],
    "永磁电机专业库": [
        (
            "pmsm_design.txt",
            "永磁同步电机设计时，应重点关注退磁风险、磁钢工作点、反电势控制、槽满率以及高温工况下的磁性能衰减。额定转速 1500rpm 设计中，应结合极对数与电枢反应进行联合优化。",
            "pdm://pmsm/design_guide",
        )
    ],
    "历史失效案例库": [
        (
            "failure_case_01.txt",
            "案例：7.5kW 电机效率不达标，原因定位为定子铜耗偏高和铁心局部磁密超限。整改措施包括优化槽型、降低端部长度并调整叠压系数。最终效率提升 1.8 个百分点。",
            "capp://failure/case-01",
        )
    ],
    "工艺与制造库": [
        (
            "manufacture_note.txt",
            "制造工艺建议：槽绝缘、绕组端部成形和浸漆工艺会影响温升与可靠性；批量问题复盘时应同步检查工艺偏差和材料批次。",
            "capp://manufacture/note",
        )
    ],
}


def _needs_password_migration(user: User) -> bool:
    """检查用户密码是否需要从 SHA256 迁移到 bcrypt"""
    if not user.hashed_password:
        return True
    # SHA256 哈希是 64 位十六进制字符串，bcrypt 以 $2 开头
    return len(user.hashed_password) == 64 and not user.hashed_password.startswith("$2")


def migrate_user_password(db, user: User, plain_password: str):
    """将用户密码从 SHA256 迁移到 bcrypt"""
    from app.security import hash_password
    user.hashed_password = hash_password(plain_password)
    db.flush()


def seed_data(db):
    auth = AuthService(db)
    users = db.execute(select(User)).scalars().all()

    if not users:
        auth.create_user("admin", "系统管理员", "admin123", "admin@example.com", 5, "系统管理员")
        auth.create_user("designer", "普通设计员", "designer123", "designer@example.com", 1, "普通设计员")
        auth.create_user("senior", "高级设计员", "senior123", "senior@example.com", 3, "高级设计员")
    else:
        default_passwords = {
            "admin": "admin123",
            "designer": "designer123",
            "senior": "senior123",
        }
        for user in users:
            if _needs_password_migration(user):
                plain_pwd = default_passwords.get(user.username)
                if plain_pwd:
                    migrate_user_password(db, user, plain_pwd)

    existing = {row.name for row in db.execute(select(KnowledgeBase)).scalars()}
    kb_service = KnowledgeService(db)
    for index, (name, docs) in enumerate(SAMPLE_DOCS.items(), start=1):
        if name in existing:
            continue
        kb = kb_service.create_kb(name, f"{name} 示例数据", min(index, 4), "motor")
        for filename, content, source_url in docs:
            kb_service.store_document(kb, filename, content, source_url)

    if not db.execute(select(SystemConfig).where(SystemConfig.key == "prompt.chat")).scalar_one_or_none():
        db.add(
            SystemConfig(
                key="prompt.chat",
                value_json='{"mode":"structured","sections":["结论摘要","详细分析","引用来源","后续建议"]}',
                description="问答统一输出格式",
                updated_by="system",
            )
        )

    if not db.execute(select(SystemConfig).where(SystemConfig.key == "rag.top_k")).scalar_one_or_none():
        db.add(
            SystemConfig(
                key="rag.top_k",
                value_json="5",
                description="默认知识检索返回数量",
                updated_by="system",
            )
        )
