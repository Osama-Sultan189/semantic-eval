import random

from app.chaos.perturbation import perturb_fact, scale_numbers, swap_polarity_words


def test_swap_polarity_single_word():
    assert swap_polarity_words("The risk increased sharply.") == "The risk decreased sharply."


def test_swap_polarity_preserves_capitalization():
    assert swap_polarity_words("Higher doses were used.") == "Lower doses were used."


def test_swap_polarity_multiword_phrase_not_double_negated():
    assert swap_polarity_words("The result was not significant.") == "The result was significant."


def test_swap_polarity_bidirectional():
    assert swap_polarity_words("Scores were associated with age.") == (
        "Scores were not associated with age."
    )
    assert swap_polarity_words("Scores were not associated with age.") == (
        "Scores were associated with age."
    )


def test_scale_numbers_applies_one_shared_factor():
    rng = random.Random(42)
    # Large, round inputs keep integer-rounding noise well below the ratio
    # tolerance, unlike small values such as 10 and 20.
    result = scale_numbers("Values of 1000 and 2000 were observed.", rng)
    first, second = (float(x) for x in __import__("re").findall(r"\d+\.?\d*", result))
    assert abs(second / first - 2.0) < 0.01  # 20/10 ratio preserved up to rounding


def test_scale_numbers_preserves_decimal_places():
    rng = random.Random(1)
    result = scale_numbers("A value of 1.50 was measured.", rng)
    assert "." in result
    assert len(result.split(".")[1].split()[0]) == 2


def test_perturb_fact_is_deterministic_for_a_given_seed():
    rng_a = random.Random(7)
    rng_b = random.Random(7)
    text = "The treatment increased survival by 12.5 percent, a significant result."
    assert perturb_fact(text, rng_a) == perturb_fact(text, rng_b)
