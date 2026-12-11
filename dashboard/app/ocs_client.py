import asyncio
from datetime import datetime, timezone
import httpx
from app.config import settings
from app.schemas import DashboardSummaryResponse, SummaryMetrics, UserQuotaDTO


class OCSUpstreamError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def normalize_user_quota(user_id: str, ocs_data: dict) -> UserQuotaDTO:
    quota_block = ocs_data.get("quota")
    if not isinstance(quota_block, dict):
        raise ValueError(f"Payload kuota tidak valid untuk pengguna '{user_id}'.")

    used_raw = quota_block.get("used")
    if used_raw is None or isinstance(used_raw, bool):
        raise ValueError(f"Nilai 'used' tidak valid untuk pengguna '{user_id}'.")
    used_bytes = int(used_raw)
    if used_bytes < 0:
        raise ValueError(f"Nilai 'used' negatif untuk pengguna '{user_id}'.")

    quota_raw = quota_block.get("quota")
    is_unlimited = False
    quota_bytes: int | None = None

    if quota_raw is None:
        is_unlimited = True
    elif isinstance(quota_raw, str):
        cleaned = quota_raw.strip().lower()
        if cleaned in {"none", "unlimited", "-3", ""}:
            is_unlimited = True
        else:
            parsed = int(float(cleaned))
            if parsed <= 0:
                is_unlimited = True
            else:
                quota_bytes = parsed
    elif isinstance(quota_raw, (int, float)) and not isinstance(quota_raw, bool):
        if quota_raw <= 0:
            is_unlimited = True
        else:
            quota_bytes = int(quota_raw)
    else:
        raise ValueError(f"Format kuota tidak dikenali untuk pengguna '{user_id}'.")

    if is_unlimited or quota_bytes is None:
        return UserQuotaDTO(
            user_id=user_id,
            used_bytes=used_bytes,
            quota_bytes=None,
            free_bytes=None,
            usage_percentage=0.0,
            is_unlimited=True,
            is_over_quota=False,
        )

    free_bytes = max(quota_bytes - used_bytes, 0)
    usage_percentage = round((used_bytes / quota_bytes) * 100, 2)
    is_over_quota = used_bytes > quota_bytes

    return UserQuotaDTO(
        user_id=user_id,
        used_bytes=used_bytes,
        quota_bytes=quota_bytes,
        free_bytes=free_bytes,
        usage_percentage=usage_percentage,
        is_unlimited=False,
        is_over_quota=is_over_quota,
    )


def calculate_aggregates(users: list[UserQuotaDTO]) -> SummaryMetrics:
    total_users = len(users)
    total_allocated_bytes = sum(
        u.quota_bytes for u in users if not u.is_unlimited and u.quota_bytes is not None
    )
    total_used_bytes = sum(u.used_bytes for u in users)
    limited_used_bytes = sum(u.used_bytes for u in users if not u.is_unlimited)

    overall_usage_percentage = (
        round((limited_used_bytes / total_allocated_bytes) * 100, 2)
        if total_allocated_bytes > 0
        else 0.0
    )

    return SummaryMetrics(
        total_users=total_users,
        total_allocated_bytes=total_allocated_bytes,
        total_used_bytes=total_used_bytes,
        overall_usage_percentage=overall_usage_percentage,
    )


async def fetch_dashboard_summary(client: httpx.AsyncClient | None = None) -> DashboardSummaryResponse:
    base_url = settings.nextcloud_base_url.rstrip("/")
    headers = {
        "OCS-APIRequest": "true",
        "Accept": "application/json",
    }
    auth = httpx.BasicAuth(settings.nextcloud_api_user, settings.nextcloud_api_app_password)

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(
            base_url=base_url,
            headers=headers,
            auth=auth,
            timeout=settings.ocs_timeout_seconds,
        )

    try:
        try:
            list_resp = await client.get("/ocs/v2.php/cloud/users", params={"format": "json"})
        except httpx.TimeoutException:
            raise OCSUpstreamError("Koneksi ke Nextcloud timeout. Silakan coba lagi.", 504)
        except httpx.RequestError:
            raise OCSUpstreamError("Server Nextcloud tidak dapat dijangkau.", 502)

        if list_resp.status_code in (401, 403):
            raise OCSUpstreamError("Autentikasi OCS API ke Nextcloud ditolak.", 502)
        if list_resp.status_code == 404:
            raise OCSUpstreamError("Endpoint OCS users Nextcloud tidak ditemukan.", 502)
        if list_resp.status_code >= 400:
            raise OCSUpstreamError(f"Nextcloud mengembalikan status galat ({list_resp.status_code}).", 502)

        try:
            list_json = list_resp.json()
            user_ids = list_json["ocs"]["data"]["users"]
            if not isinstance(user_ids, list):
                raise TypeError("users bukan list")
        except Exception:
            raise OCSUpstreamError("Format respons daftar pengguna Nextcloud tidak valid.", 502)

        semaphore = asyncio.Semaphore(5)

        async def fetch_single_user(uid: str) -> UserQuotaDTO:
            async with semaphore:
                resp = await client.get(f"/ocs/v2.php/cloud/users/{uid}", params={"format": "json"})
                resp.raise_for_status()
                payload = resp.json()
                data = payload["ocs"]["data"]
                return normalize_user_quota(uid, data)

        results = await asyncio.gather(
            *(fetch_single_user(uid) for uid in user_ids),
            return_exceptions=True,
        )

        valid_users: list[UserQuotaDTO] = []
        failed_count = 0

        for res in results:
            if isinstance(res, Exception):
                failed_count += 1
            else:
                valid_users.append(res)

        if user_ids and not valid_users:
            raise OCSUpstreamError("Seluruh permintaan detail kuota pengguna gagal diproses.", 502)

        summary = calculate_aggregates(valid_users)
        partial_failure = failed_count > 0
        warning_message = (
            f"Sebagian data gagal dimuat ({failed_count} dari {len(user_ids)} akun bermasalah)."
            if partial_failure
            else None
        )

        return DashboardSummaryResponse(
            generated_at=datetime.now(timezone.utc).isoformat(),
            metrics_label="Penggunaan Kuota Nextcloud",
            partial_failure=partial_failure,
            warning_message=warning_message,
            summary=summary,
            users=valid_users,
        )
    finally:
        if owns_client and client is not None:
            await client.aclose()