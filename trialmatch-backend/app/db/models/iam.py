"""IAM / organization ORM models: organizations, sites, users, roles, user_roles, data_sources."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, Text, JSON, DATETIME, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Organization(Base):
    """Root organization record (sponsor, CRO, hospital, research site, etc.)."""

    __tablename__ = "organizations"

    organization_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_name: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    organization_type: Mapped[str] = mapped_column(String(50), nullable=False, default="hospital")
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="US")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    sites: Mapped[list["Site"]] = relationship("Site", back_populates="organization", lazy="select")
    users: Mapped[list["User"]] = relationship("User", back_populates="organization", lazy="select")
    data_sources: Mapped[list["DataSource"]] = relationship("DataSource", back_populates="organization", lazy="select")


class Site(Base):
    """Clinical or research site belonging to an organization."""

    __tablename__ = "sites"

    site_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.organization_id"), nullable=False)
    site_code: Mapped[str] = mapped_column(String(50), nullable=False)
    site_name: Mapped[str] = mapped_column(String(180), nullable=False)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False, default="UTC")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    organization: Mapped["Organization"] = relationship("Organization", back_populates="sites", lazy="select")
    users: Mapped[list["User"]] = relationship("User", back_populates="site", lazy="select")


class User(Base):
    """System user account associated with an organization and optional site."""

    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.organization_id"), nullable=False)
    site_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("sites.site_id"), nullable=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    organization: Mapped["Organization"] = relationship("Organization", back_populates="users", lazy="select")
    site: Mapped[Optional["Site"]] = relationship("Site", back_populates="users", lazy="select")
    user_roles: Mapped[list["UserRole"]] = relationship(
        "UserRole", foreign_keys="UserRole.user_id", back_populates="user", lazy="select"
    )


class Role(Base):
    """Role definition used for RBAC assignments."""

    __tablename__ = "roles"

    role_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    role_code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    role_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    user_roles: Mapped[list["UserRole"]] = relationship("UserRole", back_populates="role", lazy="select")


class UserRole(Base):
    """RBAC assignment linking a user to a role, optionally scoped to a site."""

    __tablename__ = "user_roles"

    user_role_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    role_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("roles.role_id"), nullable=False)
    site_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("sites.site_id"), nullable=True)
    granted_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)

    # relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], back_populates="user_roles", lazy="select")
    role: Mapped["Role"] = relationship("Role", back_populates="user_roles", lazy="select")
    site: Mapped[Optional["Site"]] = relationship("Site", lazy="select")
    granted_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[granted_by_user_id], lazy="select")


class DataSource(Base):
    """External data source (EHR, FHIR, OMOP, CSV, API, etc.) linked to an organization."""

    __tablename__ = "data_sources"

    data_source_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.organization_id"), nullable=False)
    source_code: Mapped[str] = mapped_column(String(80), nullable=False)
    source_name: Mapped[str] = mapped_column(String(180), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    connection_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    organization: Mapped["Organization"] = relationship("Organization", back_populates="data_sources", lazy="select")
