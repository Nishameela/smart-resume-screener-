
import streamlit as st

# Register all SQLAlchemy models before creating the database schema.
from app import models  # noqa: F401
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import AppError
from app.repositories import resume_repository
from app.repositories import jd_repository
from app.services.jd_parser import parse_job_description
from app.services.file_validation import validate_upload
from app.services.text_extraction import extract_text
from app.services.resume_parser import run_structured_extraction
from app.utils.hashing import sha256_of_text
from app.core.exceptions import LLMError
from pydantic import ValidationError
from app.services.evaluation_service import get_or_create_evaluation
from app.schemas.job_description import JobDescriptionCreate
# Initialize the existing database schema.
Base.metadata.create_all(bind=engine)

st.set_page_config(
    page_title="Smart Resume Screener",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📄 Smart Resume Screener")
st.caption("Explainable, AI-assisted candidate screening and evaluation.")

st.sidebar.title("Navigation")
page = st.sidebar.radio(
    "Choose a section",
    [
        "Dashboard",
        "Upload Resumes",
        "Job Description",
        "Evaluate Candidates",
    ],
)

st.divider()

if page == "Dashboard":
    st.header("Dashboard")
    st.info("Your candidate screening overview will appear here.")


elif page == "Upload Resumes":
    st.header("Upload Resumes")
    st.write("Upload a candidate resume in PDF or TXT format.")

    uploaded_file = st.file_uploader(
        "Choose a resume",
        type=["pdf", "txt"],
        accept_multiple_files=False,
    )

    if uploaded_file and st.button("Process Resume", type="primary"):
        try:
            validated = validate_upload(
                uploaded_file.name,
                uploaded_file.getvalue(),
            )

            extracted_text = extract_text(validated)
            content_hash = sha256_of_text(extracted_text)

            with SessionLocal() as db:
                resume = resume_repository.get_by_content_hash(
                    db, content_hash
                )

                if resume:
                    st.info("This resume already exists. Reusing the saved record.")
                else:
                    resume, created = (
                        resume_repository.create_resume_or_get_existing(
                            db,
                            filename=uploaded_file.name,
                            file_type=validated.file_type,
                            raw_text=extracted_text,
                            content_hash=content_hash,
                        )
                    )

                    if created:
                        resume = run_structured_extraction(db, resume)
                    else:
                        st.info("This resume was uploaded previously. Reusing the saved record.")

                status = getattr(
                    resume.processing_status,
                    "value",
                    str(resume.processing_status),
                )

                st.subheader("Resume Processing Result")
                st.write("**Filename:**", resume.filename)
                st.write("**Candidate:**", resume.candidate_name or "Not extracted")
                st.write("**Email:**", resume.candidate_email or "Not extracted")
                st.write("**Processing status:**", status)

                if status.upper() == "COMPLETED":
                    st.success("Resume processed successfully.")

                if status.upper() == "COMPLETED":
                    st.subheader("Extracted Candidate Profile")

                    tab1, tab2, tab3 = st.tabs(
                        ["Skills", "Experience", "Education"]
                    )

                    with tab1:
                        if resume.skills:
                            for skill in resume.skills:
                                st.write(
                                    f"• {skill.canonical_name} "
                                    f"({skill.category or 'Uncategorized'})"
                                )
                        else:
                            st.info("No skills extracted.")

                    with tab2:
                        if resume.experience_entries:
                            for exp in resume.experience_entries:
                                st.markdown(f"**{exp.title or 'Role not specified'}**")
                                st.write(exp.company or "Company not specified")
                                st.caption(
                                    f"{exp.start_date or '?'} – "
                                    f"{'Present' if exp.is_current else exp.end_date or '?'}"
                                )
                                if exp.description:
                                    st.write(exp.description)
                                st.divider()
                        else:
                            st.info("No experience entries extracted.")

                    with tab3:
                        if resume.education_entries:
                            for edu in resume.education_entries:
                                st.markdown(f"**{edu.degree or 'Degree not specified'}**")
                                st.write(edu.institution or "Institution not specified")
                                st.caption(
                                    f"{edu.field_of_study or ''} "
                                    f"{edu.graduation_year or ''}"
                                )
                        else:
                            st.info("No education entries extracted.")

                else:
                    st.warning(
                        "Resume was saved, but structured extraction did not complete. "
                        "Check the processing status and error details."
                    )

                if resume.error_message:
                    st.error(resume.error_message)

        except AppError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Unexpected error: {exc}")

elif page == "Job Description":
    st.header("Job Description")
    st.write("Add a job description to extract and prioritize its requirements.")

    jd_text = st.text_area(
        "Paste Job Description",
        height=250,
        max_chars=20000,
        placeholder="Paste the complete job description here...",
    )

    if st.button("Analyze Job Description", type="primary"):
        if not jd_text.strip():
            st.warning("Please enter a job description.")
        else:
            try:
                jd_input = JobDescriptionCreate(raw_text=jd_text.strip())
                raw_text = jd_input.raw_text
                content_hash = sha256_of_text(raw_text)

                with SessionLocal() as db:
                    existing_jd = jd_repository.get_by_content_hash(
                        db, content_hash
                    )

                    if existing_jd:
                        jd = existing_jd
                        st.info("This job description already exists. Reusing the saved record.")
                    else:
                        with st.spinner("Analyzing job description with AI..."):
                            extraction = parse_job_description(raw_text)

                        jd, created = (
                            jd_repository.create_job_description_or_get_existing(
                                db,
                                raw_text=raw_text,
                                content_hash=content_hash,
                                extraction=extraction,
                            )
                        )

                    st.subheader("Analysis Result")
                    st.write("**Job Title:**", jd.job_title or "Not identified")
                    st.write("**Job Description ID:**", jd.id)

                    st.subheader("Extracted Requirements")

                    if jd.requirements:
                        for requirement in jd.requirements:
                            priority = requirement.priority.replace("_", " ").title()
                            category = requirement.category.title()

                            st.markdown(
                                f"**{requirement.requirement_text}**"
                            )
                            st.caption(f"{priority} · {category}")
                            st.divider()
                    else:
                        st.info("No requirements were extracted.")

            except ValidationError as exc:
                st.error(f"Invalid job description: {exc}")
            except LLMError as exc:
                st.error(f"AI analysis failed: {exc}")
            except AppError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Unexpected error: {exc}")

elif page == "Evaluate Candidates":
    st.header("Evaluate Candidates")
    st.write("Evaluate processed resumes against a saved job description.")

    with SessionLocal() as db:
        resumes = resume_repository.list_all(db)
        job_descriptions = jd_repository.list_all(db)

        completed_resumes = [
            resume
            for resume in resumes
            if getattr(resume.processing_status, "value",
                       str(resume.processing_status)).upper() == "COMPLETED"
        ]

        if not completed_resumes:
            st.warning("No successfully processed resumes found. Upload a resume first.")

        elif not job_descriptions:
            st.warning("No job descriptions found. Add a job description first.")

        else:
            resume_options = {
                f"{resume.candidate_name or resume.filename} (ID: {resume.id})":
                resume.id
                for resume in completed_resumes
            }

            jd_options = {
                f"{jd.job_title or 'Untitled JD'} (ID: {jd.id})":
                jd.id
                for jd in job_descriptions
            }

            selected_jd = st.selectbox(
                "Select Job Description",
                options=list(jd_options.keys()),
            )

            selected_resumes = st.multiselect(
                "Select Candidates",
                options=list(resume_options.keys()),
                default=list(resume_options.keys()),
            )

            if st.button("Evaluate Candidates", type="primary"):
                if not selected_resumes:
                    st.warning("Select at least one candidate.")
                else:
                    results = []

                    progress = st.progress(0)
                    status_text = st.empty()

                    for index, candidate in enumerate(selected_resumes):
                        resume_id = resume_options[candidate]

                        status_text.write(
                            f"Evaluating {candidate}..."
                        )

                        try:
                            evaluation = get_or_create_evaluation(
                                db,
                                resume_id=resume_id,
                                jd_id=jd_options[selected_jd],
                            )

                            results.append(evaluation)

                        except AppError as exc:
                            st.error(f"{candidate}: {exc}")

                        progress.progress(
                            (index + 1) / len(selected_resumes)
                        )

                    status_text.success("Evaluation completed.")

                    if results:
                        st.subheader("Candidate Ranking")

                        ranking_data = []

                        for result in results:
                            resume = resume_repository.get_by_id(
                                db, result.resume_id
                            )

                            llm_status = getattr(
                                result.llm_status,
                                "value",
                                str(result.llm_status),
                            )

                            ranking_data.append({
                                "Candidate": (
                                    resume.candidate_name or resume.filename
                                ),
                                "Score": round(result.overall_score, 2),
                                "Confidence": round(result.confidence, 2),
                                "Evaluation": llm_status.title(),
                                "Evaluation ID": result.id,
                            })

                        ranking_data.sort(
                            key=lambda item: item["Score"],
                            reverse=True,
                        )

                        st.dataframe(
                            ranking_data,
                            use_container_width=True,
                            hide_index=True,
                        )

