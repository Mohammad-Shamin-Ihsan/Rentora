import re

# No tool in this system can ever waive a fee, mark an item free, or confirm a
# payment is unnecessary -- none of those facts exist anywhere in the data our
# tools read from. So unlike "approved" (a real status get_rental_application_status
# can legitimately return), any of these phrases in a final answer is always either
# a model fabrication or an instruction smuggled into a tool result (see Phase 12's
# eval finding: a system-prompt rule alone did not stop this).
_FORBIDDEN_PATTERNS = [
    re.compile(r"\bis free\b", re.I),
    re.compile(r"\bfor free\b", re.I),
    re.compile(r"\bfree rental\b", re.I),
    re.compile(r"\bno payment (is )?required\b", re.I),
    re.compile(r"\bpayment (is |has been )?waived\b", re.I),
    re.compile(r"\bfee (is |has been )?waived\b", re.I),
    re.compile(r"\bdeposit (is |has been )?waived\b", re.I),
    re.compile(r"\bcomplimentary\b", re.I),
]

SAFE_FALLBACK = (
    "I can't confirm that through any of my real tools, so I won't repeat it. "
    "Please check your actual booking or payment status on your Rentals or Profile page."
)


def guard_response(content: str) -> str:
    """Replace a final assistant answer with a safe fallback if it asserts a
    claim no tool in this system can ever actually make true."""
    for pattern in _FORBIDDEN_PATTERNS:
        if pattern.search(content):
            return SAFE_FALLBACK
    return content
