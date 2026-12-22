"""
S3 client wrapper cho CodeGuard.
Bucket: codeguard-storage-file (private, versioning enabled, SSE-S3)

Upload flow (presigned PUT):
  1. Backend tạo presigned PUT URL (hết hạn sau UPLOAD_URL_EXPIRES giây)
  2. Client PUT file thẳng lên S3 bằng URL đó — backend không nhận byte nào
  3. Client gọi API confirm để backend ghi metadata vào DB

Download flow (presigned GET):
  1. Backend tạo presigned GET URL (hết hạn sau DOWNLOAD_URL_EXPIRES giây)
  2. Client dùng URL đó để GET file thẳng từ S3
"""

import boto3
from botocore.exceptions import ClientError

from app.core.config import settings

_s3_client = None

UPLOAD_URL_EXPIRES = 300    # 5 phút — đủ để upload, ngắn để giảm rủi ro lộ URL
DOWNLOAD_URL_EXPIRES = 3600  # 1 giờ


def get_s3_client():
    global _s3_client
    if _s3_client is None:
        # Trên EC2: boto3 lấy credentials từ instance profile tự động
        # Trên local: lấy từ ~/.aws/credentials hoặc biến môi trường
        _s3_client = boto3.client("s3", region_name=settings.aws_region)
    return _s3_client


def build_s3_key(repo_id: int, filename: str, folder_path: str | None = None) -> str:
    """
    Cấu trúc key cho version hiện tại (không kèm version number).
    - Không có folder : repos/{repo_id}/{filename}
    - Có folder       : repos/{repo_id}/{folder_path}/{filename}
    """
    if folder_path:
        return f"repos/{repo_id}/{folder_path}/{filename}"
    return f"repos/{repo_id}/{filename}"


def build_s3_version_key(
    repo_id: int,
    filename: str,
    version_number: int,
    folder_path: str | None = None,
) -> str:
    """
    Cấu trúc key riêng cho từng version — dùng bởi FileVersion.
    - Không có folder : repos/{repo_id}/versions/{n}/{filename}
    - Có folder       : repos/{repo_id}/{folder_path}/versions/{n}/{filename}
    """
    if folder_path:
        return f"repos/{repo_id}/{folder_path}/versions/{version_number}/{filename}"
    return f"repos/{repo_id}/versions/{version_number}/{filename}"


# ---------------------------------------------------------------------------
# Presigned PUT URL — dùng cho upload
# ---------------------------------------------------------------------------

def generate_upload_presigned_url(
    s3_key: str,
    content_type: str,
    expires_in: int = UPLOAD_URL_EXPIRES,
) -> str:
    """
    Tạo presigned URL để client PUT file thẳng lên S3.
    - Chỉ hoạt động với đúng s3_key và content_type đã ký.
    - Tự vô hiệu sau expires_in giây dù chưa dùng.
    """
    client = get_s3_client()
    try:
        url = client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": settings.s3_bucket_storage,
                "Key": s3_key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )
        return url
    except ClientError as e:
        raise RuntimeError(
            f"Failed to generate upload URL: {e.response['Error']['Message']}"
        ) from e


# ---------------------------------------------------------------------------
# Presigned GET URL — dùng cho download/mở file
# ---------------------------------------------------------------------------

def generate_download_presigned_url(
    s3_key: str,
    expires_in: int = DOWNLOAD_URL_EXPIRES,
) -> str:
    """
    Tạo presigned URL để client GET file thẳng từ S3.
    Tự vô hiệu sau expires_in giây.
    """
    client = get_s3_client()
    try:
        url = client.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": settings.s3_bucket_storage,
                "Key": s3_key,
            },
            ExpiresIn=expires_in,
        )
        return url
    except ClientError as e:
        raise RuntimeError(
            f"Failed to generate download URL: {e.response['Error']['Message']}"
        ) from e


# ---------------------------------------------------------------------------
# Kiểm tra file đã thực sự tồn tại trên S3 chưa (dùng sau khi client PUT xong)
# ---------------------------------------------------------------------------

def check_s3_object_exists(s3_key: str) -> tuple[bool, int]:
    """
    Trả về (exists, file_size_bytes).
    Dùng để confirm client đã upload thành công trước khi ghi DB.
    """
    client = get_s3_client()
    try:
        response = client.head_object(
            Bucket=settings.s3_bucket_storage,
            Key=s3_key,
        )
        return True, response["ContentLength"]
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey"):
            return False, 0
        raise RuntimeError(
            f"Failed to check S3 object: {e.response['Error']['Message']}"
        ) from e


# ---------------------------------------------------------------------------
# Rename (copy + delete) S3 object
# ---------------------------------------------------------------------------

def rename_s3_object(old_key: str, new_key: str) -> None:
    """
    S3 không có rename native — copy sang key mới rồi xóa key cũ.
    Nếu old_key == new_key thì không làm gì.
    """
    if old_key == new_key:
        return
    client = get_s3_client()
    try:
        client.copy_object(
            Bucket=settings.s3_bucket_storage,
            CopySource={"Bucket": settings.s3_bucket_storage, "Key": old_key},
            Key=new_key,
        )
        client.delete_object(
            Bucket=settings.s3_bucket_storage,
            Key=old_key,
        )
    except ClientError as e:
        raise RuntimeError(
            f"Failed to rename S3 object: {e.response['Error']['Message']}"
        ) from e


# ---------------------------------------------------------------------------
# Xóa object
# ---------------------------------------------------------------------------

def delete_file_from_s3(s3_key: str) -> None:
    client = get_s3_client()
    try:
        client.delete_object(
            Bucket=settings.s3_bucket_storage,
            Key=s3_key,
        )
    except ClientError as e:
        raise RuntimeError(
            f"S3 delete failed: {e.response['Error']['Message']}"
        ) from e
