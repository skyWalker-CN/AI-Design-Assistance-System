from __future__ import annotations

from io import BytesIO
from typing import BinaryIO, Optional

import structlog

from app.config import settings

logger = structlog.get_logger()


class MinioService:
    """MinIO 对象存储服务，用于存储原始文档"""

    def __init__(self):
        self.endpoint = settings.minio_endpoint
        self.access_key = settings.minio_access_key
        self.secret_key = settings.minio_secret_key
        self.bucket = settings.minio_bucket
        self._client = None

    def _get_client(self):
        """获取 MinIO 客户端（延迟初始化）"""
        if self._client is None:
            try:
                from minio import Minio
                self._client = Minio(
                    self.endpoint,
                    access_key=self.access_key,
                    secret_key=self.secret_key,
                    secure=False,
                )
                logger.info("MinIO client initialized", endpoint=self.endpoint)
            except ImportError:
                logger.warning("minio package not installed, object storage disabled")
                return None
            except Exception as e:
                logger.error("Failed to connect to MinIO", error=str(e))
                return None
        return self._client

    def ensure_bucket(self) -> bool:
        """确保 Bucket 存在"""
        client = self._get_client()
        if client is None:
            return False

        try:
            if not client.bucket_exists(self.bucket):
                client.make_bucket(self.bucket)
                logger.info("MinIO bucket created", bucket=self.bucket)
            return True
        except Exception as e:
            logger.error("Failed to ensure bucket", error=str(e))
            return False

    def upload_file(
        self,
        object_name: str,
        file_data: bytes,
        content_type: str = "text/plain",
    ) -> Optional[str]:
        """
        上传文件到 MinIO

        返回: 对象路径，失败返回 None
        """
        client = self._get_client()
        if client is None:
            return None

        try:
            file_stream = BytesIO(file_data)
            file_size = len(file_data)
            client.put_object(
                self.bucket,
                object_name,
                file_stream,
                file_size,
                content_type=content_type,
            )
            logger.info("File uploaded to MinIO", object=object_name, size=file_size)
            return object_name
        except Exception as e:
            logger.error("Failed to upload file to MinIO", object=object_name, error=str(e))
            return None

    def download_file(self, object_name: str) -> Optional[bytes]:
        """从 MinIO 下载文件"""
        client = self._get_client()
        if client is None:
            return None

        try:
            response = client.get_object(self.bucket, object_name)
            data = response.read()
            response.close()
            response.release_conn()
            return data
        except Exception as e:
            logger.error("Failed to download file from MinIO", object=object_name, error=str(e))
            return None

    def delete_file(self, object_name: str) -> bool:
        """删除 MinIO 中的文件"""
        client = self._get_client()
        if client is None:
            return False

        try:
            client.remove_object(self.bucket, object_name)
            logger.info("File deleted from MinIO", object=object_name)
            return True
        except Exception as e:
            logger.error("Failed to delete file from MinIO", object=object_name, error=str(e))
            return False

    def get_presigned_url(self, object_name: str, expires_seconds: int = 3600) -> Optional[str]:
        """获取预签名 URL（用于直接下载）"""
        client = self._get_client()
        if client is None:
            return None

        from datetime import timedelta
        try:
            url = client.presigned_get_object(
                self.bucket,
                object_name,
                expires=timedelta(seconds=expires_seconds),
            )
            return url
        except Exception as e:
            logger.error("Failed to get presigned URL", object=object_name, error=str(e))
            return None

    def is_available(self) -> bool:
        """检查 MinIO 是否可用"""
        try:
            client = self._get_client()
            if client is None:
                return False
            return client.bucket_exists(self.bucket)
        except Exception:
            return False


# 全局单例
_minio_service: Optional[MinioService] = None


def get_minio_service() -> MinioService:
    """获取 MinIO 服务单例"""
    global _minio_service
    if _minio_service is None:
        _minio_service = MinioService()
    return _minio_service
