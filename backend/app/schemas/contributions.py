"""Pydantic contracts for the VTU Student Sustainability Contributions & Activity Points module."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, NonNegativeFloat, field_validator

from app.schemas.common import APIModel, RoomIdentifier, ServiceResponse


USNString = Annotated[str, Field(min_length=6, max_length=20, pattern=r"^[0-9A-Za-z]+$")]
NonBlankTitle = Annotated[str, Field(min_length=4, max_length=140, pattern=r"^.*\S.*$")]
NonBlankBlog = Annotated[str, Field(min_length=15, max_length=4000, pattern=r"^.*\S.*$")]


class StudentProfile(APIModel):
    usn: USNString
    name: str
    department: str = "Computer Science & Engineering"
    semester: int = Field(default=3, ge=1, le=8)
    required_points: int = Field(default=100, ge=1, le=200)
    base_points: int = Field(default=0, ge=0)
    claimed_points: int = Field(default=0, ge=0)
    approved_unclaimed_points: int = Field(default=0, ge=0)
    total_points: int = Field(default=0, ge=0)
    shortfall_points: int = Field(default=0, ge=0)
    graduation_ready: bool = False
    approved_count: int = Field(default=0, ge=0)
    claimed_count: int = Field(default=0, ge=0)
    approval_status: Literal["needs_more_points", "ready_to_claim", "target_achieved"] = "needs_more_points"


class AttachmentInput(APIModel):
    filename: Annotated[str, Field(min_length=1, max_length=160)]
    content_type: Annotated[str, Field(min_length=1, max_length=120)] = "application/octet-stream"
    data_base64: Annotated[str, Field(min_length=1, max_length=3_000_000)]

    @field_validator("filename")
    @classmethod
    def clean_filename(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("filename must not be blank")
        return name


class AttachmentRecord(APIModel):
    attachment_id: str
    filename: str
    content_type: str
    size_bytes: int = Field(ge=0)
    url: str
    text_excerpt: str | None = None


class ContributionSubmitRequest(APIModel):
    usn: USNString
    room_id: RoomIdentifier = "R001"
    method_category: Annotated[str, Field(min_length=2, max_length=80)] = "Idle AC & Lights Shutoff"
    title: NonBlankTitle
    blog_text: NonBlankBlog
    estimated_kwh_saved: NonNegativeFloat | None = None
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=3)

    @field_validator("usn")
    @classmethod
    def normalize_usn(cls, value: str) -> str:
        return value.strip().upper()


class ClaimContributionRequest(APIModel):
    usn: USNString

    @field_validator("usn")
    @classmethod
    def normalize_usn(cls, value: str) -> str:
        return value.strip().upper()


class StudentLoginRequest(APIModel):
    usn: USNString
    password: Annotated[str, Field(min_length=1, max_length=64)]

    @field_validator("usn")
    @classmethod
    def normalize_usn(cls, value: str) -> str:
        return value.strip().upper()


class RoomOption(APIModel):
    room_id: RoomIdentifier
    building_id: str
    room_type: str = "classroom"


class ContributionRecord(APIModel):
    contribution_id: str
    usn: USNString
    student_name: str
    building_id: str
    room_id: RoomIdentifier
    room_type: str | None = None
    method_category: str
    title: str
    blog_text: str
    estimated_kwh_saved: NonNegativeFloat | None = None
    created_at: datetime
    attachments: list[AttachmentRecord] = Field(default_factory=list)
    ai_status: Literal["approved", "needs_revision"]
    ai_reviewer: str
    suggested_points: int = Field(ge=0, le=10)
    ai_impact_summary: str
    ai_review_feedback: str
    recommendation_reason: str
    in_college_recommendation_list: bool = False
    claim_status: Literal["not_eligible", "unclaimed", "claimed", "college_approved"] = "not_eligible"
    claimed_at: datetime | None = None
    college_approved_at: datetime | None = None


class ContributionsOverviewResponse(ServiceResponse):
    target_points: int = 100
    students: list[StudentProfile] = Field(default_factory=list)
    rooms: list[RoomOption] = Field(default_factory=list)
    contributions: list[ContributionRecord] = Field(default_factory=list)
    college_recommendation_list: list[ContributionRecord] = Field(default_factory=list)


class StudentLoginResponse(ServiceResponse):
    student: StudentProfile


class ContributionActionResponse(ServiceResponse):
    contribution: ContributionRecord
    student: StudentProfile
