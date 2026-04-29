"""Rules routes — CRUD + dry-run preview."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db
from mailmind.api.schemas import (
    RuleCreateRequest,
    RuleOut,
    RulePreviewMatch,
    RulePreviewResponse,
    RuleUpdateRequest,
)
from mailmind.models.email import Email
from mailmind.models.rule import Rule
from mailmind.services.label_engine import apply_rules

router = APIRouter(prefix="/rules", tags=["Rules"])


@router.get("", response_model=list[RuleOut], summary="List rules")
def list_rules(db: Session = Depends(get_db)) -> list[RuleOut]:
    """Return all rules ordered by priority."""
    rules = list(db.scalars(select(Rule).order_by(Rule.priority.asc(), Rule.id.asc())))
    return [RuleOut.model_validate(r) for r in rules]


@router.post("", response_model=RuleOut, status_code=201, summary="Create rule")
def create_rule(body: RuleCreateRequest, db: Session = Depends(get_db)) -> RuleOut:
    """Create a new labeling rule."""
    rule = Rule(
        name=body.name,
        priority=body.priority,
        sender_contains=body.sender_contains,
        subject_contains=body.subject_contains,
        body_contains=body.body_contains,
        sender_not_contains=body.sender_not_contains,
        older_than_days=body.older_than_days,
        apply_label=body.apply_label,
        also_apply_label=body.also_apply_label,
        stop_processing=1 if body.stop_processing else 0,
        is_active=1,
    )
    db.add(rule)
    db.flush()
    return RuleOut.model_validate(rule)


@router.put("/{rule_id}", response_model=RuleOut, summary="Update rule")
def update_rule(
    rule_id: int, body: RuleUpdateRequest, db: Session = Depends(get_db)
) -> RuleOut:
    """Update an existing rule. Only provided fields are changed."""
    rule = db.scalar(select(Rule).where(Rule.id == rule_id))
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")

    if body.name is not None:
        rule.name = body.name
    if body.priority is not None:
        rule.priority = body.priority
    if body.is_active is not None:
        rule.is_active = 1 if body.is_active else 0
    if body.sender_contains is not None:
        rule.sender_contains = body.sender_contains
    if body.subject_contains is not None:
        rule.subject_contains = body.subject_contains
    if body.body_contains is not None:
        rule.body_contains = body.body_contains
    if body.sender_not_contains is not None:
        rule.sender_not_contains = body.sender_not_contains
    if body.older_than_days is not None:
        rule.older_than_days = body.older_than_days
    if body.apply_label is not None:
        rule.apply_label = body.apply_label
    if body.also_apply_label is not None:
        rule.also_apply_label = body.also_apply_label
    if body.stop_processing is not None:
        rule.stop_processing = 1 if body.stop_processing else 0

    db.flush()
    return RuleOut.model_validate(rule)


@router.delete("/{rule_id}", status_code=204, summary="Delete rule")
def delete_rule(rule_id: int, db: Session = Depends(get_db)) -> None:
    """Permanently delete a rule."""
    rule = db.scalar(select(Rule).where(Rule.id == rule_id))
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    db.delete(rule)


@router.post("/preview", response_model=RulePreviewResponse, summary="Preview rule matches")
def preview_rules(
    limit: int = Query(100, ge=1, le=1000, description="Max emails to check"),
    db: Session = Depends(get_db),
) -> RulePreviewResponse:
    """Dry-run all active rules against recent emails and show what would be labeled."""
    emails = list(
        db.scalars(
            select(Email).order_by(Email.received_at.desc()).limit(limit)
        )
    )

    matches: list[RulePreviewMatch] = []

    for email in emails:
        rule_match = apply_rules(email, db, dry_run=True)
        if rule_match is not None:
            matches.append(
                RulePreviewMatch(
                    email_id=email.id,
                    subject=email.subject,
                    sender_email=email.sender_email,
                    matched_rule_id=rule_match.rule_id,
                    matched_rule_name=rule_match.rule_name,
                    would_apply_label=rule_match.apply_label,
                    would_also_apply=rule_match.also_apply_label,
                )
            )

    return RulePreviewResponse(
        total_checked=len(emails),
        total_matched=len(matches),
        matches=matches,
    )
