from __future__ import annotations

from typing import Optional, Dict

import structlog

from app.config import settings

logger = structlog.get_logger()


def ldap_authenticate(username: str, password: str) -> Optional[Dict]:
    """
    通过 LDAP/AD 验证用户名密码

    返回格式: {'dn': ..., 'email': ..., 'display_name': ...}
    如果 LDAP 未启用或认证失败，返回 None
    """
    if not settings.ldap_enabled:
        logger.debug("LDAP is not enabled")
        return None

    if not settings.ldap_server:
        logger.warning("LDAP server not configured")
        return None

    try:
        from ldap3 import Server, Connection, ALL, SUBTREE

        server = Server(settings.ldap_server, get_info=ALL)

        # 使用服务账号进行初始绑定
        bind_dn = settings.ldap_bind_dn
        bind_password = settings.ldap_bind_password

        if not bind_dn or not bind_password:
            logger.warning("LDAP bind credentials not configured")
            return None

        # 第一步：用服务账号查找用户 DN
        with Connection(server, bind_dn, bind_password, auto_bind=True) as conn:
            search_filter = f"(|(sAMAccountName={username})(uid={username})(cn={username}))"
            conn.search(
                settings.ldap_base_dn,
                search_filter,
                search_scope=SUBTREE,
                attributes=["distinguishedName", "mail", "displayName", "cn", "sn", "givenName"],
            )

            if not conn.entries:
                logger.info("LDAP user not found", username=username)
                return None

            entry = conn.entries[0]
            user_dn = str(entry.distinguishedName)

            # 提取用户信息
            email = str(entry.mail) if hasattr(entry, "mail") and entry.mail else None
            display_name = (
                str(entry.displayName)
                if hasattr(entry, "displayName") and entry.displayName
                else str(entry.cn) if hasattr(entry, "cn") and entry.cn else username
            )

        # 第二步：用用户自身 DN + 密码进行绑定，验证密码
        with Connection(server, user_dn, password, auto_bind=True) as user_conn:
            logger.info("LDAP authentication successful", username=username, dn=user_dn)

        return {
            "dn": user_dn,
            "email": email,
            "display_name": display_name,
        }

    except ImportError:
        logger.error("ldap3 package not installed. Install with: pip install ldap3")
        return None

    except Exception as e:
        logger.warning("LDAP authentication failed", username=username, error=str(e))
        return None


async def ldap_authenticate_async(username: str, password: str) -> Optional[Dict]:
    """异步版本的 LDAP 认证（使用同步调用）"""
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, ldap_authenticate, username, password)
