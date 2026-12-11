from pydantic import BaseModel


class LoginRequest(BaseModel):
    username: str
    password: str


class UserQuotaDTO(BaseModel):
    user_id: str
    used_bytes: int
    quota_bytes: int | None
    free_bytes: int | None
    usage_percentage: float
    is_unlimited: bool
    is_over_quota: bool = False


class SummaryMetrics(BaseModel):
    total_users: int
    total_allocated_bytes: int
    total_used_bytes: int
    overall_usage_percentage: float


class DashboardSummaryResponse(BaseModel):
    generated_at: str
    metrics_label: str = "Penggunaan Kuota Nextcloud"
    partial_failure: bool = False
    warning_message: str | None = None
    summary: SummaryMetrics
    users: list[UserQuotaDTO]