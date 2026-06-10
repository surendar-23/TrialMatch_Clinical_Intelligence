"""IAM schemas: organizations, sites, users, roles, user_roles."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------

OrganizationType = Literal[
    "sponsor", "cro", "hospital", "research_site", "academic", "other"
]


class OrganizationCreate(BaseModel):
    organization_name: str = Field(max_length=180)
    organization_type: OrganizationType = Field(default="hospital")
    country_code: str = Field(max_length=2, description="ISO 3166-1 alpha-2 country code")
    is_active: bool = Field(default=True)


class OrganizationUpdate(BaseModel):
    organization_name: str | None = Field(default=None, max_length=180)
    organization_type: OrganizationType | None = None
    country_code: str | None = Field(default=None, max_length=2)
    is_active: bool | None = None


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    organization_id: int
    organization_name: str
    organization_type: str
    country_code: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Site
# ---------------------------------------------------------------------------


class SiteCreate(BaseModel):
    organization_id: int = Field(description="Owning organization")
    site_code: str = Field(max_length=50, description="Unique code within organization")
    site_name: str = Field(max_length=180)
    timezone: str = Field(default="UTC", max_length=80, description="IANA timezone string")
    is_active: bool = Field(default=True)


class SiteUpdate(BaseModel):
    site_name: str | None = Field(default=None, max_length=180)
    timezone: str | None = Field(default=None, max_length=80)
    is_active: bool | None = None


class SiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    site_id: int
    organization_id: int
    site_code: str
    site_name: str
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------

UserStatus = Literal["active", "inactive", "locked"]


class UserCreate(BaseModel):
    organization_id: int
    site_id: int | None = None
    email: str = Field(
        max_length=254,
        description="User email address; install pydantic[email] to enable RFC 5322 validation",
    )
    display_name: str = Field(max_length=180)
    password_hash: str | None = Field(
        default=None, max_length=255, description="Pre-hashed password value"
    )
    status: UserStatus = Field(default="active")


class UserUpdate(BaseModel):
    site_id: int | None = None
    display_name: str | None = Field(default=None, max_length=180)
    password_hash: str | None = Field(default=None, max_length=255)
    status: UserStatus | None = None
    last_login_at: datetime | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    organization_id: int
    site_id: int | None
    email: str
    display_name: str
    status: str
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Role
# ---------------------------------------------------------------------------


class RoleCreate(BaseModel):
    role_code: str = Field(max_length=80, description="Unique machine-readable role identifier")
    role_name: str = Field(max_length=120)
    description: str | None = Field(default=None, max_length=500)


class RoleUpdate(BaseModel):
    role_name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role_id: int
    role_code: str
    role_name: str
    description: str | None
    created_at: datetime


# ---------------------------------------------------------------------------
# UserRole (RBAC assignment)
# ---------------------------------------------------------------------------


class UserRoleCreate(BaseModel):
    user_id: int
    role_id: int
    site_id: int | None = Field(
        default=None,
        description="Optional site-scoped role assignment; None means org-level",
    )
    granted_by_user_id: int | None = None


class UserRoleUpdate(BaseModel):
    revoked_at: datetime | None = None


class UserRoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_role_id: int
    user_id: int
    role_id: int
    site_id: int | None
    granted_by_user_id: int | None
    granted_at: datetime
    revoked_at: datetime | None
