"""Persistent VTU student sustainability contributions, attachments, and activity-point claims."""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.errors import CampusPulseError, RecordNotFound
from app.schemas.contributions import (
    AttachmentInput,
    AttachmentRecord,
    ClaimContributionRequest,
    ContributionActionResponse,
    ContributionRecord,
    ContributionsOverviewResponse,
    ContributionSubmitRequest,
    RoomOption,
    StudentLoginRequest,
    StudentLoginResponse,
    StudentProfile,
)
from app.services.dataset_repository import CAMPUS_TIMEZONE
from app.services.recommendation_llm import DeepSeekContributionReviewer


_ALLOWED_EXTENSIONS: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
}
_TEXT_EXTENSIONS = {".txt", ".csv", ".md"}
_MAX_ATTACHMENT_BYTES = 2_000_000


_SEED_STUDENTS = [
    {
        "usn": "1CR25CS105",
        "name": "Naitik Raj",
        "department": "Computer Science & Engineering",
        "semester": 3,
        "required_points": 100,
        "base_points": 76,
    },
    {
        "usn": "1CR25CS166",
        "name": "Shashank Kumar",
        "department": "Computer Science & Engineering",
        "semester": 3,
        "required_points": 100,
        "base_points": 84,
    },
    {
        "usn": "1CR25CS162",
        "name": "Saumya Srivastava",
        "department": "Computer Science & Engineering",
        "semester": 3,
        "required_points": 100,
        "base_points": 66,
    },
    {
        "usn": "1CR25CS156",
        "name": "Saksham Sharma",
        "department": "Computer Science & Engineering",
        "semester": 3,
        "required_points": 100,
        "base_points": 90,
    },
]


class StudentContributionsService:
    """Thread-safe repository + DeepSeek AI reviewer for VTU student sustainability logs."""

    def __init__(
        self,
        *,
        storage_path: str | Path,
        uploads_dir: str | Path,
        reviewer: DeepSeekContributionReviewer,
        room_profiles: dict[str, dict[str, Any]] | None = None,
    ):
        self.storage_path = Path(storage_path)
        self.uploads_dir = Path(uploads_dir)
        self.reviewer = reviewer
        self.room_profiles = room_profiles or {}
        self._lock = threading.Lock()
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_seeded()

    def _now(self) -> datetime:
        return datetime.now(CAMPUS_TIMEZONE)

    def _ensure_seeded(self) -> None:
        with self._lock:
            if self.storage_path.is_file():
                return
            now = self._now()
            seed_attachments = {
                "contrib-seed-105a": self._write_seed_attachment(
                    "contrib-seed-105a",
                    "att-105a",
                    "r012_post_lab_power_audit.txt",
                    (
                        "CampusPulse Voluntary Student Audit Log\n"
                        "USN: 1CR25CS105 | Room: R012 (B03 Laboratory)\n"
                        "Action: Powered down 24 monitors and switched 2 AC units off at 16:35 IST after afternoon lab.\n"
                        "Estimated avoided idle draw: 4.8 kWh over evening window.\n"
                    ).encode("utf-8"),
                ),
                "contrib-seed-105b": self._write_seed_attachment(
                    "contrib-seed-105b",
                    "att-105b",
                    "b01_daylight_corridor_checklist.txt",
                    (
                        "CampusPulse Voluntary Student Audit Log\n"
                        "USN: 1CR25CS105 | Room: R001 (B01 Classroom)\n"
                        "Action: Coordinated daylight blind opening and turned off 8 fluorescent fixtures between 10:00 and 13:00.\n"
                    ).encode("utf-8"),
                ),
                "contrib-seed-166a": self._write_seed_attachment(
                    "contrib-seed-166a",
                    "att-166a",
                    "seminar_hall_hvac_precool_log.txt",
                    (
                        "CampusPulse Voluntary Student Audit Log\n"
                        "USN: 1CR25CS166 | Room: R045 (B03 Seminar Hall)\n"
                        "Action: Turned off seminar hall projector and ACs 15 min after guest lecture ended; logged 6.2 kWh saved.\n"
                    ).encode("utf-8"),
                ),
                "contrib-seed-162a": self._write_seed_attachment(
                    "contrib-seed-162a",
                    "att-162a",
                    "b02_evening_fan_sweep_notes.txt",
                    (
                        "CampusPulse Voluntary Student Audit Log\n"
                        "USN: 1CR25CS162 | Room: R008 (B02 Classroom)\n"
                        "Action: Post-5PM walkthrough turning off idle fans, lights, and projector across 4 B02 classrooms.\n"
                    ).encode("utf-8"),
                ),
                "contrib-seed-156a": self._write_seed_attachment(
                    "contrib-seed-156a",
                    "att-156a",
                    "r018_lab_ac_cutoff_evidence.txt",
                    (
                        "CampusPulse Voluntary Student Audit Log\n"
                        "USN: 1CR25CS156 | Room: R018 (B02 Laboratory)\n"
                        "Action: Reported unattended AC running post-class and shut down idle lab systems before 17:30 lockup.\n"
                    ).encode("utf-8"),
                ),
                "contrib-seed-156b": self._write_seed_attachment(
                    "contrib-seed-156b",
                    "att-156b",
                    "campus_green_drive_poster_notes.txt",
                    (
                        "CampusPulse Voluntary Student Audit Log\n"
                        "USN: 1CR25CS156 | Room: R022 (B01 Classroom)\n"
                        "Action: Conducted 'Switch-Off Before Exit' 5-minute briefing for 48 CSE classmates and checked switches.\n"
                    ).encode("utf-8"),
                ),
            }

            contributions = [
                {
                    "contribution_id": "contrib-seed-105a",
                    "usn": "1CR25CS105",
                    "student_name": "Naitik Raj",
                    "building_id": "B03",
                    "room_id": "R012",
                    "room_type": "laboratory",
                    "method_category": "Lab PC Batch Shutdown",
                    "title": "Post-Lab Idle Monitor & AC Shutdown in R012",
                    "blog_text": (
                        "After our 4:30 PM afternoon lab concluded in R012, 24 monitors and both AC units remained on "
                        "with zero upcoming evening classes scheduled. I coordinated with the lab assistant to power down "
                        "unattended workstations and ACs and logged the checklist to avoid roughly 4.8 kWh of evening waste."
                    ),
                    "estimated_kwh_saved": 4.8,
                    "created_at": (now - timedelta(hours=3)).isoformat(),
                    "attachments": [seed_attachments["contrib-seed-105a"]],
                    "ai_status": "approved",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 8,
                    "ai_impact_summary": "Verified post-lab workstation and AC shutoff in B03 lab R012 preventing multi-hour idle draw.",
                    "ai_review_feedback": "Clear action with room details, timing, and attached audit log; approved for +8 VTU activity points.",
                    "recommendation_reason": "Prevented unattended lab workstation & HVAC draw in R012 (~4.8 kWh saved).",
                    "in_college_recommendation_list": True,
                    "claim_status": "unclaimed",
                    "claimed_at": None,
                    "college_approved_at": None,
                },
                {
                    "contribution_id": "contrib-seed-156a",
                    "usn": "1CR25CS156",
                    "student_name": "Saksham Sharma",
                    "building_id": "B02",
                    "room_id": "R018",
                    "room_type": "laboratory",
                    "method_category": "Idle AC & Lights Shutoff",
                    "title": "Stopped Empty-Lab Cooling & Standby Draw in R018",
                    "blog_text": (
                        "Spotted lights and split AC running in empty B02 laboratory R018 at 17:15 after batch exit. "
                        "Requested lab staff clearance to switch off both units and documented the log for energy tracking."
                    ),
                    "estimated_kwh_saved": 3.6,
                    "created_at": (now - timedelta(hours=5)).isoformat(),
                    "attachments": [seed_attachments["contrib-seed-156a"]],
                    "ai_status": "approved",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 6,
                    "ai_impact_summary": "Confirmed empty-room HVAC cutoff in B02 laboratory R018 with attached audit proof.",
                    "ai_review_feedback": "Well-documented shutoff aligned with CampusPulse off-hour rules; approved for +6 VTU activity points.",
                    "recommendation_reason": "Eliminated unscheduled evening cooling load in empty lab R018.",
                    "in_college_recommendation_list": True,
                    "claim_status": "unclaimed",
                    "claimed_at": None,
                    "college_approved_at": None,
                },
                {
                    "contribution_id": "contrib-seed-166a",
                    "usn": "1CR25CS166",
                    "student_name": "Shashank Kumar",
                    "building_id": "B03",
                    "room_id": "R045",
                    "room_type": "seminar_hall",
                    "method_category": "Post-Event Hall Shutdown",
                    "title": "Seminar Hall R045 Projector & Cooling Wrap-Up",
                    "blog_text": (
                        "Following our department technical talk in seminar hall R045, I ensured the projector, stage lights, "
                        "and cooling units were switched off immediately once attendees exited instead of running through late afternoon."
                    ),
                    "estimated_kwh_saved": 6.2,
                    "created_at": (now - timedelta(days=1, hours=2)).isoformat(),
                    "attachments": [seed_attachments["contrib-seed-166a"]],
                    "ai_status": "approved",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 6,
                    "ai_impact_summary": "Verified post-event shutdown across high-capacity seminar hall R045.",
                    "ai_review_feedback": "Approved and signed off by faculty coordinator for +6 VTU points.",
                    "recommendation_reason": "Reduced high-wattage seminar hall post-event idle runtime in R045.",
                    "in_college_recommendation_list": True,
                    "claim_status": "college_approved",
                    "claimed_at": (now - timedelta(hours=22)).isoformat(),
                    "college_approved_at": (now - timedelta(hours=18)).isoformat(),
                },
                {
                    "contribution_id": "contrib-seed-105b",
                    "usn": "1CR25CS105",
                    "student_name": "Naitik Raj",
                    "building_id": "B01",
                    "room_id": "R001",
                    "room_type": "classroom",
                    "method_category": "Daylight & Fan Optimization",
                    "title": "Morning Daylight Classroom Campaign in B01 R001",
                    "blog_text": (
                        "Opened east-facing blinds before morning lectures in B01 classroom R001 so 8 ceiling LED fixtures stayed off "
                        "from 10:00 AM to 1:00 PM while keeping natural cross-ventilation comfortable."
                    ),
                    "estimated_kwh_saved": 2.1,
                    "created_at": (now - timedelta(days=2)).isoformat(),
                    "attachments": [seed_attachments["contrib-seed-105b"]],
                    "ai_status": "approved",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 6,
                    "ai_impact_summary": "Daylight harvesting replaced artificial classroom lighting during morning lectures.",
                    "ai_review_feedback": "Practical zero-cost classroom daylight practice; approved and claimed toward VTU target.",
                    "recommendation_reason": "Repeatable daylight harvesting workflow for B01 morning classrooms.",
                    "in_college_recommendation_list": True,
                    "claim_status": "claimed",
                    "claimed_at": (now - timedelta(days=1, hours=10)).isoformat(),
                    "college_approved_at": None,
                },
                {
                    "contribution_id": "contrib-seed-162a",
                    "usn": "1CR25CS162",
                    "student_name": "Saumya Srivastava",
                    "building_id": "B02",
                    "room_id": "R008",
                    "room_type": "classroom",
                    "method_category": "Post-Class Lights Sweep",
                    "title": "Evening Classroom Corridor & Projector Switch-Off",
                    "blog_text": (
                        "Organized a 5 PM sweep across 4 B02 classrooms including R008 to switch off left-on ceiling fans, lights, "
                        "and overhead projectors left powered after final hour classes."
                    ),
                    "estimated_kwh_saved": 3.4,
                    "created_at": (now - timedelta(days=2, hours=4)).isoformat(),
                    "attachments": [seed_attachments["contrib-seed-162a"]],
                    "ai_status": "approved",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 8,
                    "ai_impact_summary": "Multi-room end-of-day classroom sweep across Block B02.",
                    "ai_review_feedback": "Strong cross-room verification with attached notes; approved for +8 VTU points.",
                    "recommendation_reason": "Scalable student volunteer evening sweep model for Block B02.",
                    "in_college_recommendation_list": True,
                    "claim_status": "claimed",
                    "claimed_at": (now - timedelta(days=1)).isoformat(),
                    "college_approved_at": None,
                },
                {
                    "contribution_id": "contrib-seed-156b",
                    "usn": "1CR25CS156",
                    "student_name": "Saksham Sharma",
                    "building_id": "B01",
                    "room_id": "R022",
                    "room_type": "classroom",
                    "method_category": "Student Energy Audit / Drive",
                    "title": "Switch-Off Before Exit Classroom Briefing in R022",
                    "blog_text": (
                        "Delivered a 5-minute green-campus briefing to classmates in R022 showing how turning off ACs before "
                        "lunch breaks prevents avoidable CampusPulse amber alerts."
                    ),
                    "estimated_kwh_saved": 2.5,
                    "created_at": (now - timedelta(days=3)).isoformat(),
                    "attachments": [seed_attachments["contrib-seed-156b"]],
                    "ai_status": "approved",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 6,
                    "ai_impact_summary": "Peer sustainability briefing directly linked to lunch-break HVAC shutoff.",
                    "ai_review_feedback": "Good peer awareness impact; claimed toward Saksham's baseline VTU credits.",
                    "recommendation_reason": "Student-led lunch-break switch-off awareness template.",
                    "in_college_recommendation_list": True,
                    "claim_status": "claimed",
                    "claimed_at": (now - timedelta(days=2, hours=12)).isoformat(),
                    "college_approved_at": None,
                },
                {
                    "contribution_id": "contrib-seed-162b",
                    "usn": "1CR25CS162",
                    "student_name": "Saumya Srivastava",
                    "building_id": "B01",
                    "room_id": "R004",
                    "room_type": "classroom",
                    "method_category": "Idle AC & Lights Shutoff",
                    "title": "Saved power in classroom today",
                    "blog_text": "Turned off switches before leaving college today for saving electricity.",
                    "estimated_kwh_saved": None,
                    "created_at": (now - timedelta(hours=8)).isoformat(),
                    "attachments": [],
                    "ai_status": "needs_revision",
                    "ai_reviewer": "deepseek-chat",
                    "suggested_points": 0,
                    "ai_impact_summary": "Insufficient detail and no attached evidence to verify electricity savings.",
                    "ai_review_feedback": (
                        "Needs revision: please specify which equipment (AC/lights/fans), timing, approximate unit count "
                        "in R004, and attach a photo or checklist log before it can join the College Recommendation List."
                    ),
                    "recommendation_reason": "Withheld until student supplies specific room actions and proof attachment.",
                    "in_college_recommendation_list": False,
                    "claim_status": "not_eligible",
                    "claimed_at": None,
                    "college_approved_at": None,
                },
            ]

            state = {"students": _SEED_STUDENTS, "contributions": contributions}
            self._write_state_unlocked(state)

    def _write_seed_attachment(
        self, contribution_id: str, attachment_id: str, filename: str, content: bytes
    ) -> dict[str, Any]:
        target_name = f"{contribution_id}_{attachment_id}_{filename}"
        (self.uploads_dir / target_name).write_bytes(content)
        return {
            "attachment_id": attachment_id,
            "filename": filename,
            "stored_name": target_name,
            "content_type": "text/plain; charset=utf-8",
            "size_bytes": len(content),
            "url": f"/api/contributions/{contribution_id}/attachments/{attachment_id}",
            "text_excerpt": content.decode("utf-8", errors="ignore")[:280],
        }

    def _read_state_unlocked(self) -> dict[str, Any]:
        return json.loads(self.storage_path.read_text(encoding="utf-8"))

    def _write_state_unlocked(self, state: dict[str, Any]) -> None:
        tmp = self.storage_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=True), encoding="utf-8")
        tmp.replace(self.storage_path)

    def _build_student_profile(
        self, raw_student: dict[str, Any], contributions: list[dict[str, Any]]
    ) -> StudentProfile:
        usn = raw_student["usn"]
        mine = [item for item in contributions if item["usn"] == usn]
        approved = [item for item in mine if item["ai_status"] == "approved"]
        claimed = [item for item in approved if item["claim_status"] in {"claimed", "college_approved"}]
        unclaimed = [item for item in approved if item["claim_status"] == "unclaimed"]

        base_pts = int(raw_student["base_points"])
        claimed_pts = sum(int(item["suggested_points"]) for item in claimed)
        unclaimed_pts = sum(int(item["suggested_points"]) for item in unclaimed)
        total_pts = base_pts + claimed_pts
        required = int(raw_student.get("required_points", 100))
        shortfall = max(0, required - total_pts)
        grad_ready = total_pts >= required
        if grad_ready:
            status = "target_achieved"
        elif unclaimed_pts > 0:
            status = "ready_to_claim"
        else:
            status = "needs_more_points"

        return StudentProfile(
            usn=usn,
            name=raw_student["name"],
            department=raw_student.get("department", "Computer Science & Engineering"),
            semester=int(raw_student.get("semester", 3)),
            required_points=required,
            base_points=base_pts,
            claimed_points=claimed_pts,
            approved_unclaimed_points=unclaimed_pts,
            total_points=total_pts,
            shortfall_points=shortfall,
            graduation_ready=grad_ready,
            approved_count=len(approved),
            claimed_count=len(claimed),
            approval_status=status,
        )

    def _to_contribution_record(self, raw: dict[str, Any]) -> ContributionRecord:
        attachments = [
            AttachmentRecord(
                attachment_id=att["attachment_id"],
                filename=att["filename"],
                content_type=att["content_type"],
                size_bytes=int(att["size_bytes"]),
                url=att["url"],
                text_excerpt=att.get("text_excerpt"),
            )
            for att in raw.get("attachments", [])
        ]
        return ContributionRecord(
            contribution_id=raw["contribution_id"],
            usn=raw["usn"],
            student_name=raw["student_name"],
            building_id=raw["building_id"],
            room_id=raw["room_id"],
            room_type=raw.get("room_type"),
            method_category=raw["method_category"],
            title=raw["title"],
            blog_text=raw["blog_text"],
            estimated_kwh_saved=raw.get("estimated_kwh_saved"),
            created_at=datetime.fromisoformat(raw["created_at"]),
            attachments=attachments,
            ai_status=raw["ai_status"],
            ai_reviewer=raw["ai_reviewer"],
            suggested_points=int(raw["suggested_points"]),
            ai_impact_summary=raw["ai_impact_summary"],
            ai_review_feedback=raw["ai_review_feedback"],
            recommendation_reason=raw["recommendation_reason"],
            in_college_recommendation_list=bool(raw["in_college_recommendation_list"]),
            claim_status=raw["claim_status"],
            claimed_at=datetime.fromisoformat(raw["claimed_at"]) if raw.get("claimed_at") else None,
            college_approved_at=(
                datetime.fromisoformat(raw["college_approved_at"])
                if raw.get("college_approved_at")
                else None
            ),
        )

    def _room_options(self) -> list[RoomOption]:
        if self.room_profiles:
            return [
                RoomOption(
                    room_id=room_id,
                    building_id=str(meta.get("building_id") or "B01"),
                    room_type=str(meta.get("room_type") or "classroom"),
                )
                for room_id, meta in sorted(self.room_profiles.items())
            ]
        fallback_rooms: list[RoomOption] = []
        for idx in range(1, 51):
            building = "B01" if idx <= 18 else ("B02" if idx <= 35 else "B03")
            rtype = "laboratory" if idx in {10, 11, 12, 24, 25, 38, 39} else ("seminar_hall" if idx == 45 else "classroom")
            fallback_rooms.append(
                RoomOption(room_id=f"R{idx:03d}", building_id=building, room_type=rtype)
            )
        return fallback_rooms

    async def authenticate(
        self, payload: StudentLoginRequest, expected_password: str
    ) -> StudentLoginResponse:
        with self._lock:
            state = self._read_state_unlocked()
            student_row = next((s for s in state["students"] if s["usn"] == payload.usn), None)
            if student_row is None:
                raise CampusPulseError(
                    "invalid_credentials",
                    f"USN '{payload.usn}' is not registered in the VTU prototype portal.",
                    401,
                )
            if not hmac.compare_digest(payload.password, expected_password):
                raise CampusPulseError(
                    "invalid_credentials",
                    "Invalid VTU portal password.",
                    401,
                )
            profile = self._build_student_profile(student_row, state["contributions"])

        return StudentLoginResponse(
            data_status="simulated",
            message=f"Signed in as {profile.name} ({profile.usn}).",
            student=profile,
        )

    async def overview(self, *, usn: str | None = None) -> ContributionsOverviewResponse:
        normalized_usn = usn.strip().upper() if usn and usn.strip() else None
        with self._lock:
            state = self._read_state_unlocked()
            all_contribs = state["contributions"]
            students = [self._build_student_profile(s, all_contribs) for s in state["students"]]
            if normalized_usn is not None and not any(s.usn == normalized_usn for s in students):
                raise RecordNotFound("Student profile")
            filtered = [
                self._to_contribution_record(item)
                for item in all_contribs
                if normalized_usn is None or item["usn"] == normalized_usn
            ]
            filtered.sort(key=lambda item: item.created_at, reverse=True)
            recommended = [
                self._to_contribution_record(item)
                for item in all_contribs
                if item.get("in_college_recommendation_list")
            ]
            recommended.sort(key=lambda item: item.created_at, reverse=True)

        return ContributionsOverviewResponse(
            data_status="simulated",
            message=(
                "Voluntary student-submitted VTU 100-activity-point sustainability logs reviewed by DeepSeek AI; "
                "official VTU credits remain subject to faculty coordinator verification."
            ),
            target_points=100,
            students=students,
            rooms=self._room_options(),
            contributions=filtered,
            college_recommendation_list=recommended,
        )

    async def submit(self, payload: ContributionSubmitRequest) -> ContributionActionResponse:
        contribution_id = f"contrib-{uuid4().hex[:12]}"
        with self._lock:
            state = self._read_state_unlocked()
            student_row = next((s for s in state["students"] if s["usn"] == payload.usn), None)
            if student_row is None:
                raise RecordNotFound("Student profile")

        saved_attachments: list[dict[str, Any]] = []
        try:
            saved_attachments = [
                self._save_attachment(contribution_id, index, att)
                for index, att in enumerate(payload.attachments)
            ]
        except Exception:
            self._cleanup_attachments(saved_attachments)
            raise

        room_meta = self.room_profiles.get(payload.room_id, {})
        building_id = str(room_meta.get("building_id") or "B01")
        room_type = room_meta.get("room_type") or "classroom"
        facts = {
            "usn": payload.usn,
            "student_name": student_row["name"],
            "room_id": payload.room_id,
            "building_id": building_id,
            "room_type": room_type,
            "room_installed_power_kw": room_meta.get("installed_power_kw"),
            "room_equipment_counts": room_meta.get("equipment_counts"),
            "method_category": payload.method_category,
            "title": payload.title.strip(),
            "blog_text": payload.blog_text.strip(),
            "estimated_kwh_saved": payload.estimated_kwh_saved,
            "attachments": [
                {
                    "filename": item["filename"],
                    "content_type": item["content_type"],
                    "size_bytes": item["size_bytes"],
                    "text_excerpt": item.get("text_excerpt"),
                }
                for item in saved_attachments
            ],
        }
        review = await self.reviewer.review(facts)
        approved = bool(review["approved"])
        record_dict = {
            "contribution_id": contribution_id,
            "usn": payload.usn,
            "student_name": student_row["name"],
            "building_id": building_id,
            "room_id": payload.room_id,
            "room_type": room_type,
            "method_category": payload.method_category,
            "title": payload.title.strip(),
            "blog_text": payload.blog_text.strip(),
            "estimated_kwh_saved": payload.estimated_kwh_saved,
            "created_at": self._now().isoformat(),
            "attachments": saved_attachments,
            "ai_status": "approved" if approved else "needs_revision",
            "ai_reviewer": review["ai_reviewer"],
            "suggested_points": int(review["suggested_points"]),
            "ai_impact_summary": review["impact_summary"],
            "ai_review_feedback": review["review_feedback"],
            "recommendation_reason": review["recommendation_reason"],
            "in_college_recommendation_list": approved,
            "claim_status": "unclaimed" if approved else "not_eligible",
            "claimed_at": None,
            "college_approved_at": None,
        }

        with self._lock:
            state = self._read_state_unlocked()
            state["contributions"].append(record_dict)
            self._write_state_unlocked(state)
            student_profile = self._build_student_profile(student_row, state["contributions"])

        msg = (
            f"DeepSeek approved ({record_dict['ai_reviewer']}) for +{record_dict['suggested_points']} VTU points and added to the College Recommendation List."
            if approved
            else f"AI review ({record_dict['ai_reviewer']}) requested revision before adding to the College Recommendation List."
        )
        return ContributionActionResponse(
            data_status="simulated",
            message=msg,
            contribution=self._to_contribution_record(record_dict),
            student=student_profile,
        )

    async def claim(self, contribution_id: str, payload: ClaimContributionRequest) -> ContributionActionResponse:
        with self._lock:
            state = self._read_state_unlocked()
            target = next(
                (item for item in state["contributions"] if item["contribution_id"] == contribution_id),
                None,
            )
            if target is None:
                raise RecordNotFound("Student contribution")
            if target["usn"] != payload.usn:
                raise CampusPulseError("validation_error", "Contribution belongs to a different student USN.", 422)
            student_row = next((s for s in state["students"] if s["usn"] == payload.usn), None)
            if student_row is None:
                raise RecordNotFound("Student profile")
            profile_before = self._build_student_profile(student_row, state["contributions"])
            if profile_before.shortfall_points <= 0:
                raise CampusPulseError(
                    "already_complete",
                    "Student has already achieved the 100-point VTU activity requirement.",
                    409,
                )
            if target["ai_status"] != "approved" or not target["in_college_recommendation_list"]:
                raise CampusPulseError(
                    "not_approved",
                    "Only DeepSeek-approved contributions in the College Recommendation List can be claimed.",
                    422,
                )
            if target["claim_status"] in {"claimed", "college_approved"}:
                raise CampusPulseError(
                    "already_claimed",
                    "Activity points for this contribution have already been claimed.",
                    409,
                )
            target["claim_status"] = "claimed"
            target["claimed_at"] = self._now().isoformat()
            self._write_state_unlocked(state)
            profile_after = self._build_student_profile(student_row, state["contributions"])
            record = self._to_contribution_record(target)

        return ContributionActionResponse(
            data_status="simulated",
            message=(
                f"Claimed +{record.suggested_points} VTU activity points for {record.usn} "
                f"({profile_after.total_points}/{profile_after.required_points} total)."
            ),
            contribution=record,
            student=profile_after,
        )

    async def approve_college(self, contribution_id: str) -> ContributionActionResponse:
        with self._lock:
            state = self._read_state_unlocked()
            target = next(
                (item for item in state["contributions"] if item["contribution_id"] == contribution_id),
                None,
            )
            if target is None:
                raise RecordNotFound("Student contribution")
            if target["ai_status"] != "approved":
                raise CampusPulseError(
                    "not_approved",
                    "Cannot grant college approval before DeepSeek review approves the entry.",
                    422,
                )
            now_iso = self._now().isoformat()
            target["claimed_at"] = target.get("claimed_at") or now_iso
            target["college_approved_at"] = now_iso
            target["claim_status"] = "college_approved"
            target["in_college_recommendation_list"] = True
            self._write_state_unlocked(state)
            student_row = next(s for s in state["students"] if s["usn"] == target["usn"])
            profile_after = self._build_student_profile(student_row, state["contributions"])
            record = self._to_contribution_record(target)

        return ContributionActionResponse(
            data_status="simulated",
            message=f"Coordinator signed off +{record.suggested_points} VTU points for {record.usn}.",
            contribution=record,
            student=profile_after,
        )

    def get_attachment(self, contribution_id: str, attachment_id: str) -> tuple[Path, str, str]:
        with self._lock:
            state = self._read_state_unlocked()
            target = next(
                (item for item in state["contributions"] if item["contribution_id"] == contribution_id),
                None,
            )
            if target is None:
                raise RecordNotFound("Student contribution")
            att = next(
                (item for item in target.get("attachments", []) if item["attachment_id"] == attachment_id),
                None,
            )
            if att is None:
                raise RecordNotFound("Attachment")
            stored = att.get("stored_name") or ""
        resolved = (self.uploads_dir / stored).resolve()
        base = self.uploads_dir.resolve()
        if not resolved.is_relative_to(base) or not resolved.is_file():
            raise RecordNotFound("Attachment file")
        return resolved, str(att["content_type"]), str(att["filename"])

    def _save_attachment(self, contribution_id: str, index: int, att: AttachmentInput) -> dict[str, Any]:
        safe_name = Path(att.filename).name.replace(" ", "_")
        ext = Path(safe_name).suffix.lower()
        if ext not in _ALLOWED_EXTENSIONS:
            raise CampusPulseError(
                "validation_error",
                f"Unsupported attachment type '{ext or 'none'}'. Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}.",
                422,
            )
        raw_b64 = att.data_base64.split(",", 1)[-1].strip()
        try:
            raw_bytes = base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise CampusPulseError("validation_error", "Attachment contains invalid base64 payload.", 422) from exc
        if len(raw_bytes) > _MAX_ATTACHMENT_BYTES:
            raise CampusPulseError("validation_error", "Attachment exceeds 2 MB size limit.", 422)

        attachment_id = f"att-{index}-{uuid4().hex[:8]}"
        stored_name = f"{contribution_id}_{attachment_id}_{safe_name}"
        (self.uploads_dir / stored_name).write_bytes(raw_bytes)
        excerpt = raw_bytes.decode("utf-8", errors="ignore")[:280] if ext in _TEXT_EXTENSIONS else None
        return {
            "attachment_id": attachment_id,
            "filename": safe_name,
            "stored_name": stored_name,
            "content_type": _ALLOWED_EXTENSIONS[ext],
            "size_bytes": len(raw_bytes),
            "url": f"/api/contributions/{contribution_id}/attachments/{attachment_id}",
            "text_excerpt": excerpt,
        }

    def _cleanup_attachments(self, attachments: list[dict[str, Any]]) -> None:
        for att in attachments:
            stored = att.get("stored_name")
            if stored:
                try:
                    (self.uploads_dir / stored).unlink(missing_ok=True)
                except OSError:
                    pass
