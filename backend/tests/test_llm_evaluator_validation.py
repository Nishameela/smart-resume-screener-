
import pytest

from app.core.exceptions import LLMError
from app.schemas.evaluation_llm import (
    EvaluationLLMResult,
    EvaluationSummaryLLM,
    RequirementMatchLLM,
)
from app.services.llm_evaluator import _validate_llm_evaluation


RESUME = "Built REST APIs using Python and FastAPI at Acme Corp."


def make_result(*matches):
    return EvaluationLLMResult(
        requirement_matches=list(matches),
        summary=EvaluationSummaryLLM(
            executive_summary="Candidate has relevant technical experience."
        ),
    )


def make_match(index, level="strong", evidence=None):
    return RequirementMatchLLM(
        requirement_index=index,
        match_level=level,
        evidence=evidence if evidence is not None else [RESUME[:39]],
        reasoning="Relevant evidence was identified.",
        confidence=0.9,
    )


def test_valid_verbatim_evidence_is_accepted():
    result = make_result(make_match(1))

    _validate_llm_evaluation(
        result,
        resume_text=RESUME,
        expected_indices={1},
    )


def test_fabricated_evidence_is_rejected():
    result = make_result(
        make_match(1, evidence=["Expert in Kubernetes and Docker"])
    )

    with pytest.raises(LLMError, match="not found verbatim"):
        _validate_llm_evaluation(
            result,
            resume_text=RESUME,
            expected_indices={1},
        )


def test_missing_requirement_index_is_rejected():
    result = make_result(make_match(1))

    with pytest.raises(LLMError, match="coverage is invalid"):
        _validate_llm_evaluation(
            result,
            resume_text=RESUME,
            expected_indices={1, 2},
        )


def test_duplicate_requirement_indices_are_rejected():
    result = make_result(
        make_match(1),
        make_match(1),
    )

    with pytest.raises(LLMError, match="duplicate requirement indices"):
        _validate_llm_evaluation(
            result,
            resume_text=RESUME,
            expected_indices={1},
        )


def test_demonstrated_match_without_evidence_is_rejected():
    result = make_result(make_match(1, evidence=[]))

    with pytest.raises(LLMError, match="has no supporting evidence"):
        _validate_llm_evaluation(
            result,
            resume_text=RESUME,
            expected_indices={1},
        )


def test_not_demonstrated_with_evidence_is_rejected():
    result = make_result(
        make_match(1, level="not_demonstrated")
    )

    with pytest.raises(LLMError, match="must not contain evidence"):
        _validate_llm_evaluation(
            result,
            resume_text=RESUME,
            expected_indices={1},
        )


def test_not_demonstrated_without_evidence_is_accepted():
    result = make_result(
        make_match(1, level="not_demonstrated", evidence=[])
    )

    _validate_llm_evaluation(
        result,
        resume_text=RESUME,
        expected_indices={1},
    )
