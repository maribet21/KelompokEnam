"""Scoring, awareness categorization, and personalized recommendation logic."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

VALID_SCORES: Tuple[int, ...] = (10, 5, 0)
MAX_SCORE_PER_SCENARIO: int = 10
DEFAULT_SCENARIO_COUNT: int = 10
DEFAULT_MAX_SCORE: int = DEFAULT_SCENARIO_COUNT * MAX_SCORE_PER_SCENARIO

CATEGORY_AMAN: str = "AMAN"
CATEGORY_WASPADA: str = "WASPADA"
CATEGORY_RENTAN: str = "RENTAN"

SCORE_STATUS_LABELS: Dict[int, str] = {
    10: "BENAR / PALING AMAN",
    5: "SEBAGIAN AMAN / WASPADA",
    0: "BERISIKO / RENTAN",
}

CATEGORY_RECOMMENDATIONS: Dict[str, str] = {
    CATEGORY_AMAN: (
        "Kesadaran keamanan MFA Anda sangat baik. Pertahankan penggunaan Authenticator "
        "App/FIDO2, tolak push MFA tak dikenal, dan selalu laporkan indikasi phishing."
    ),
    CATEGORY_WASPADA: (
        "Anda memiliki dasar kewaspadaan MFA yang cukup baik, namun masih ada beberapa "
        "celah kebiasaan yang perlu diperbaiki sesuai rekomendasi personal di bawah ini."
    ),
    CATEGORY_RENTAN: (
        "Akun Anda berada pada risiko tinggi terhadap pembajakan dan bypass MFA. Segera "
        "terapkan langkah mitigasi prioritas pada rekomendasi personal di bawah ini."
    ),
}


@dataclass(frozen=True)
class AnswerDetail:
    """Captures the user's answer and educational outcome for a single scenario."""

    scenario_id: int
    scenario_title: str
    chosen_key: str
    score: int
    category: str
    status_label: str
    feedback: str
    recommendation: str


@dataclass(frozen=True)
class PersonalizedAdvice:
    """Actionable personalized recommendation tailored to a user's choice."""

    priority: str
    scenario_id: int
    scenario_title: str
    chosen_key: str
    score: int
    category: str
    recommendation: str


@dataclass(frozen=True)
class EvaluationResult:
    """Aggregated scoring outcome for one completed simulation session."""

    participant_name: str
    scenario_scores: Tuple[int, ...]
    total_score: int
    max_score: int
    percentage: float
    category: str
    recommendation: str
    personalized_advice: Tuple[PersonalizedAdvice, ...] = ()


def validate_score(score: int) -> int:
    """Validate that a scenario score is strictly one of 10, 5, or 0."""
    if score not in VALID_SCORES:
        raise ValueError(f"Skor tidak valid: {score}. Harus salah satu dari {VALID_SCORES}.")
    return score


def categorize_single_score(score: int) -> str:
    """Map an individual scenario score (10, 5, 0) to AMAN, WASPADA, or RENTAN."""
    validate_score(score)
    if score == 10:
        return CATEGORY_AMAN
    if score == 5:
        return CATEGORY_WASPADA
    return CATEGORY_RENTAN


def get_score_status_label(score: int) -> str:
    """Return a human-readable security status label for an answer score."""
    validate_score(score)
    return SCORE_STATUS_LABELS[score]


def categorize_total_score(total_score: int, max_score: int = DEFAULT_MAX_SCORE) -> str:
    """Categorize total simulation score into AMAN, WASPADA, or RENTAN.

    With 10 scenarios (max_score=100):
    - AMAN    : 80 - 100 (>= 80.0%)
    - WASPADA : 50 - 79  (50.0% - 79.9%)
    - RENTAN  :  0 - 49  (< 50.0%)
    """
    if max_score <= 0:
        raise ValueError("max_score harus lebih besar dari 0.")
    if total_score < 0 or total_score > max_score:
        raise ValueError(
            f"total_score ({total_score}) harus berada di antara 0 dan {max_score}."
        )

    percentage = (total_score / max_score) * 100.0
    if percentage >= 80.0:
        return CATEGORY_AMAN
    if percentage >= 50.0:
        return CATEGORY_WASPADA
    return CATEGORY_RENTAN


def get_recommendation(category: str) -> str:
    """Return general security advice corresponding to an awareness category."""
    if category not in CATEGORY_RECOMMENDATIONS:
        raise ValueError(f"Kategori tidak dikenal: {category}")
    return CATEGORY_RECOMMENDATIONS[category]


def build_personalized_recommendations(
    answer_details: Sequence[AnswerDetail],
) -> Tuple[PersonalizedAdvice, ...]:
    """Generate prioritized personalized advice based on each user choice.

    Risky answers (score 0) are prioritized as 'PRIORITAS TINGGI', partially safe
    answers (score 5) as 'PERLU PERBAIKAN', and if all answers scored 10, a
    reinforcement summary is returned.
    """
    risky: List[PersonalizedAdvice] = []
    partial: List[PersonalizedAdvice] = []

    for detail in answer_details:
        validate_score(detail.score)
        if detail.score == 0:
            risky.append(
                PersonalizedAdvice(
                    priority="PRIORITAS TINGGI",
                    scenario_id=detail.scenario_id,
                    scenario_title=detail.scenario_title,
                    chosen_key=detail.chosen_key,
                    score=detail.score,
                    category=CATEGORY_RENTAN,
                    recommendation=detail.recommendation,
                )
            )
        elif detail.score == 5:
            partial.append(
                PersonalizedAdvice(
                    priority="PERLU PERBAIKAN",
                    scenario_id=detail.scenario_id,
                    scenario_title=detail.scenario_title,
                    chosen_key=detail.chosen_key,
                    score=detail.score,
                    category=CATEGORY_WASPADA,
                    recommendation=detail.recommendation,
                )
            )

    combined = risky + partial
    if combined:
        return tuple(combined)

    if answer_details:
        return (
            PersonalizedAdvice(
                priority="PERTAHANKAN",
                scenario_id=0,
                scenario_title="Seluruh Skenario MFA (1-10)",
                chosen_key="-",
                score=10,
                category=CATEGORY_AMAN,
                recommendation=(
                    "Semua pilihan Anda pada 10 skenario sudah paling aman. Terus terapkan "
                    "prinsip zero-trust terhadap OTP/link asing, gunakan TOTP/FIDO2, dan "
                    "perbarui keamanan perangkat secara berkala."
                ),
            ),
        )
    return ()


def evaluate_session(
    participant_name: str,
    scenario_scores: Sequence[int],
    answer_details: Optional[Sequence[AnswerDetail]] = None,
) -> EvaluationResult:
    """Compute total score, percentage, category, and personalized advice."""
    clean_name = participant_name.strip()
    if not clean_name:
        raise ValueError("Nama peserta tidak boleh kosong.")
    if not scenario_scores:
        raise ValueError("Daftar skor skenario tidak boleh kosong.")

    validated = tuple(validate_score(score) for score in scenario_scores)
    total_score = sum(validated)
    max_score = len(validated) * MAX_SCORE_PER_SCENARIO
    percentage = round((total_score / max_score) * 100.0, 1)
    category = categorize_total_score(total_score, max_score=max_score)
    recommendation = get_recommendation(category)
    personalized = (
        build_personalized_recommendations(answer_details)
        if answer_details is not None
        else ()
    )

    return EvaluationResult(
        participant_name=clean_name,
        scenario_scores=validated,
        total_score=total_score,
        max_score=max_score,
        percentage=percentage,
        category=category,
        recommendation=recommendation,
        personalized_advice=personalized,
    )
