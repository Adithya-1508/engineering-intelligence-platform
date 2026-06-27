# Testing & Evaluation Guide

Quality and recall correctness are paramount in the Engineering Intelligence Platform. We verify behavior using unit tests and quantitative evaluation runs.

## 1. Unit Testing

We use `pytest` for unit testing. All tests are configured to run completely offline by mocking API key calls and model interactions.

### Run the Test Suite
```bash
python -m pytest backend/tests/
```

### Mocking AI Router
Instead of mocking the raw HTTP endpoints, we patch the capability router entrypoints to test execution flow:
```python
from unittest.mock import patch

@patch('backend.llm.router.generate')
def test_my_logic(mock_generate):
    mock_generate.return_value = '{"some": "json"}'
    # Run test execution...
```

---

## 2. Automated Evaluations (Eval Suite)

The evaluation framework quantitatively assesses retrieval recall, synthesis hallucination rates, and planner selections.

### Running Evaluations via CLI
To run evaluations on the current Graph Database:
```bash
python backend/evaluation/run_eval.py
```

### Running Evaluations via API
Trigger evaluations via HTTP endpoint:
```bash
curl -X POST http://localhost:8000/api/evaluation/run
```

### Metrics Defined
*   **Recall@K / Precision@K**: Measures percentage of target nodes retrieved by the hybrid search pipeline.
*   **Mean Reciprocal Rank (MRR)**: Measures position of relevant resources in the search result.
*   **Citation Accuracy**: Verifies that cited nodes exist in retrieved contexts to prevent reference hallucinations.
*   **Hallucination Rate**: Heuristically checks keyword overlaps with ground truths.
*   **Compilation Rate**: Assesses if generated python code blocks in answers are syntactically valid.
