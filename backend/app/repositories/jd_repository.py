from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job_description import JDRequirement, JobDescription
from app.schemas.job_description import JDExtractionResult


def get_by_content_hash(db: Session, content_hash: str) -> JobDescription | None:
    return db.scalar(select(JobDescription).where(JobDescription.content_hash == content_hash))


def get_by_id(db: Session, jd_id: int) -> JobDescription | None:
    return db.get(JobDescription, jd_id)


def create_job_description(
    db: Session,
    *,
    raw_text: str,
    content_hash: str,
    extraction: JDExtractionResult,
) -> JobDescription:
    jd = JobDescription(raw_text=raw_text, job_title=extraction.job_title, content_hash=content_hash)
    for r in extraction.requirements:
        jd.requirements.append(
            JDRequirement(
                requirement_text=r.requirement_text,
                priority=r.priority,
                category=r.category,
            )
        )
    db.add(jd)
    db.commit()
    db.refresh(jd)
    return jd
